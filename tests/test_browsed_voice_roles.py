"""Browsing voices in NVDA's Voice panel changes a speech role only when the user confirms.

With "Keep main voice and locale voice consistent" the role of the main voice's language follows it.
NVDA changes the main voice for every voice the user passes in the list, so what the roles store must
wait for OK or Apply. The real panel, voice manager and role storage run over NVDA's profiles.
"""

import copy
from types import SimpleNamespace

import pytest
from nvda_profiles import ProfiledConf
from ui_harness import DriverSetting, fire, load_voice_panel

VOICES = {"en1": "en", "en2": "en", "ja1": "ja", "zh1": "zh", "zh2": "zh"}


class Driver:
	"""WorldVoice's engine and voice settings over a real voice manager.

	It saves its voice in conf and loads it from there, as NVDA does.
	"""

	name = "WorldVoice"
	allSupportedSettings = supportedSettings = (DriverSetting("engine"), DriverSetting("voice"))

	def __init__(self, manager, conf):
		self.voiceManager, self._conf = manager, conf

	def isSupported(self, name):
		return name in ("engine", "voice")

	@property
	def voice(self):
		return self.voiceManager.default_voice_name

	@voice.setter
	def voice(self, name):
		self.voiceManager.default_voice_name = name

	@property
	def engine(self):
		return self.voiceManager.engine_of(self.voice)

	@engine.setter
	def engine(self, name):
		self.voice = self.voiceManager.voice_name_for_engine(name, "zh_TW")

	@property
	def availableVoices(self):
		names = self.voiceManager.voice_infos_for_engine(self.engine)
		return {name: SimpleNamespace(id=name, displayName=name) for name in names}

	@property
	def availableEngines(self):
		return {name: SimpleNamespace(id=name, displayName=name) for name in self.voiceManager.engines}

	def saveSettings(self):
		self._conf["speech"]["WorldVoice"]["voice"] = self.voice

	def loadSettings(self):
		self.voice = self._conf["speech"]["WorldVoice"]["voice"]


@pytest.fixture
def open_panel(monkeypatch, composition):
	"""Open the Voice panel on the main voice VE:zh1 with the given roles, in a profile if one is named."""

	def make(roles, *, consistent=True, profile=None):
		base = {
			"speech": {"WorldVoice": {"voice": "VE:zh1"}},
			"WorldVoice": {
				"role": {locale: {"voice": voice} for locale, voice in roles.items()},
				"autoLanguageSwitching": {"keepMainLocaleVoiceConsistent": consistent},
			},
		}
		conf = ProfiledConf(base, **({} if profile is None else {"word": profile}))
		composition.config.conf = conf
		composition.engine("VE", voices=VOICES)
		composition.engine("IBM", voices=VOICES)
		manager = composition.create(get_language=lambda: "zh_TW")
		manager.default_voice_name = "VE:zh1"
		if profile is not None:
			conf.activate("word")
		conf.dirty.clear()
		env = load_voice_panel(monkeypatch)
		driver = Driver(manager, conf)
		env.panel = env.module.WorldVoiceVoiceSettingsPanel(driver)
		env.panel.makeSettings(env.panel.settingsSizer)
		env.base, env.conf, env.manager, env.driver = base, conf, manager, driver
		env.roles = manager.roles
		return env

	return make


def choose(control, text):
	control.Select(control.choices.index(text))
	fire(control, "EVT_CHOICE")


def browse(env, *voices):
	for voice in voices:
		choose(env.panel.voiceList, voice)
		assert env.driver.voice == voice


def stored_roles(configuration):
	return {
		locale: value["voice"]
		for locale, value in configuration.get("WorldVoice", {}).get("role", {}).items()
	}


def test_cancel_leaves_every_role_as_it_was(open_panel):
	env = open_panel({"zh": "VE:zh1", "en": "VE:en1"})
	before = copy.deepcopy(env.base)

	browse(env, "VE:en2", "VE:ja1")
	env.panel.onDiscard()

	assert env.driver.voice == "VE:zh1"
	assert env.roles.assignments() == {"zh": "VE:zh1", "en": "VE:en1"}
	assert (env.base, env.conf.dirty) == (before, set())


def test_ok_changes_only_the_role_of_the_chosen_voice(open_panel):
	env = open_panel({"zh": "VE:zh1", "en": "VE:en1"})

	browse(env, "VE:en2", "VE:ja1", "VE:zh2")
	env.panel.onSave()

	assert env.driver.voice == "VE:zh2"
	assert stored_roles(env.base) == {"zh": "VE:zh2", "en": "VE:en1"}


def test_browsing_other_engines_leaves_their_roles(open_panel):
	env = open_panel({"zh": "VE:zh1", "en": "IBM:en1"})
	before = copy.deepcopy(env.base)

	browse(env, "VE:zh2")  # A role only tried does not hold back the engine.
	choose(env.panel.engineList, "IBM")
	assert env.driver.engine == "IBM"
	browse(env, "IBM:en2")
	env.panel.onDiscard()

	assert env.driver.voice == "VE:zh1"
	assert env.base == before


def test_a_browsed_voice_speaks_its_own_language_meanwhile(open_panel):
	# NVDA reads the name of each voice with that voice; with the stored role another would read it.
	env = open_panel({"zh": "VE:zh1", "en": "VE:en1"})
	speaks = env.manager.get_voice_name_for_language

	browse(env, "VE:en2")
	assert (speaks("en"), speaks("en_US"), speaks("zh")) == ("VE:en2", "VE:en2", "VE:zh1")
	assert env.roles.assignments() == {"zh": "VE:zh1", "en": "VE:en2"}
	browse(env, "VE:ja1")
	assert (speaks("en"), speaks("ja")) == ("VE:en1", "VE:ja1")
	env.panel.onDiscard()
	assert (speaks("en"), speaks("ja")) == ("VE:en1", "VE:zh1")


@pytest.mark.parametrize("end", ["onSave", "onDiscard"])
def test_going_back_to_the_first_voice_changes_no_role(open_panel, end):
	# Turning the option on does not touch a role by itself, so the role may differ from the main voice.
	env = open_panel({"zh": "VE:zh1", "en": "VE:en1"})
	env.roles.assign("zh", "VE:zh2")
	speaks = env.manager.get_voice_name_for_language

	browse(env, "VE:en2", "VE:zh1")
	assert speaks("zh") == "VE:zh2"
	getattr(env.panel, end)()

	assert stored_roles(env.base) == {"zh": "VE:zh2", "en": "VE:en1"}


def test_cancel_after_apply_keeps_what_was_applied(open_panel):
	env = open_panel({"zh": "VE:zh1", "en": "VE:en1"})

	browse(env, "VE:en2")
	env.panel.onSave()
	browse(env, "VE:ja1")
	env.panel.onDiscard()

	assert env.driver.voice == "VE:en2"
	assert stored_roles(env.base) == {"zh": "VE:zh1", "en": "VE:en2"}


def test_after_ok_the_roles_follow_the_settings_ring_again(open_panel):
	env = open_panel({"zh": "VE:zh1", "en": "VE:en1"})

	browse(env, "VE:en2")
	env.panel.onSave()
	env.driver.voice = "VE:en1"

	assert env.manager.get_voice_name_for_language("en") == "VE:en1"
	assert stored_roles(env.base) == {"zh": "VE:zh1", "en": "VE:en1"}


def test_a_browsed_role_that_may_not_be_used_counts_as_unassigned(open_panel):
	env = open_panel({"zh": "VE:zh1", "en": "VE:en1"})
	browse(env, "VE:en2")
	assert env.roles.voice_for("en", lambda name: name != "VE:en2") is None


def test_a_voice_stored_by_the_settings_ring_while_browsing_survives_cancel(open_panel):
	env = open_panel({"zh": "VE:zh1", "en": "VE:en1"})

	browse(env, "VE:ja1")
	env.driver.voice = "VE:en2"  # NVDA's settings ring stores the voice at once.
	env.driver.saveSettings()
	env.panel.onDiscard()

	assert env.driver.voice == "VE:en2"
	assert stored_roles(env.base) == {"zh": "VE:zh1", "en": "VE:en2"}


def test_outside_the_panel_a_role_follows_at_once(open_panel):
	env = open_panel({"zh": "VE:zh1", "en": "VE:en1"})
	env.driver.voice = "VE:en2"
	assert stored_roles(env.base) == {"zh": "VE:zh1", "en": "VE:en2"}


def test_browsing_in_a_profile_and_cancelling_writes_nothing_to_it(open_panel):
	word = {}
	env = open_panel({"zh": "VE:zh1", "en": "VE:en1"}, profile=word)
	before = copy.deepcopy(env.base)

	browse(env, "VE:en2", "VE:ja1")
	env.panel.onDiscard()

	assert stored_roles(word) == {}
	assert env.base == before


def test_ok_in_a_profile_stores_only_the_chosen_voices_role_there(open_panel):
	word = {}
	env = open_panel({"zh": "VE:zh1", "en": "VE:en1"}, profile=word)

	browse(env, "VE:en2", "VE:ja1", "VE:zh2")
	env.panel.onSave()

	assert stored_roles(word) == {"zh": "VE:zh2"}
	assert stored_roles(env.base) == {"zh": "VE:zh1", "en": "VE:en1"}


def test_without_the_option_browsing_and_ok_change_no_role(open_panel):
	env = open_panel({"zh": "VE:zh1", "en": "VE:en1"}, consistent=False)

	browse(env, "VE:en2")
	assert env.manager.get_voice_name_for_language("en") == "VE:en1"
	env.panel.onSave()

	assert stored_roles(env.base) == {"zh": "VE:zh1", "en": "VE:en1"}


def test_the_speech_role_panel_saved_first_keeps_only_the_chosen_role(open_panel):
	# OK saves the panels in the order they were opened; this one stores all the roles it reads.
	env = open_panel({"zh": "VE:zh1", "en": "VE:en1"})

	browse(env, "VE:ja1", "VE:en2")
	env.roles.save({**env.roles.assignments(), "zh": "VE:zh2"})
	assert stored_roles(env.base) == {"zh": "VE:zh2", "en": "VE:en2"}
	env.panel.onSave()

	assert stored_roles(env.base) == {"zh": "VE:zh2", "en": "VE:en2"}


def test_a_synth_change_while_browsing_drops_the_browsed_roles(open_panel):
	env = open_panel({"zh": "VE:zh1", "en": "VE:en1"})
	before = copy.deepcopy(env.base)

	browse(env, "VE:en2")
	voices = {"eva": SimpleNamespace(id="eva", displayName="Eva")}
	env.panel._driver = SimpleNamespace(
		name="espeak",
		voice="eva",
		availableVoices=voices,
		supportedSettings=(DriverSetting("voice"),),
		isSupported=lambda name: name == "voice",
	)
	env.panel.refreshGui()
	fire(env.panel.voiceList, "EVT_CHOICE")
	env.panel.onDiscard()

	assert env.base == before
