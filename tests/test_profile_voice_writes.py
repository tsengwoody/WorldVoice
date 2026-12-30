"""A configuration profile stores only the voice settings changed in it.

Every test runs on NVDA's own AggregatedSection: the normal configuration below one profile or more.
"""

import copy
import importlib
import sys
from types import SimpleNamespace

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st
from nvda_profiles import ProfiledConf, nvda_init_settings, nvda_load_settings
from nvda_stubs import StubModules, nvda_extension_points
from pipeline_harness import Base, auto_properties, load_synth
from worldvoice_harness import load_presenter

VARIANTS = {"a": ("old", "new"), "b": ("own",)}


@pytest.fixture
def build(composition):
	"""Make a manager with the voices a (en) and b (zh) of one engine, VE:a and VE:b, over a ProfiledConf.

	Each voice offers its own VARIANTS besides the default.
	"""
	c = composition

	def make(base, *, engine="VE", wait_factor=False, capabilities=(), **profiles):
		c.store._states.clear()  # A property test builds a new manager for every example.
		conf = ProfiledConf(base, **profiles)
		repository = importlib.import_module(c.package + ".voices.settingsRepository")
		c.store._repository = repository.ConfigVoiceSettingsRepository(lambda: conf)
		c.config.conf = conf
		c.engines.clear()
		voice = c.engine(engine)
		voice.extraCapabilities = frozenset({*capabilities, *(("waitfactor",) if wait_factor else ())})
		voice.variants = property(lambda self: [{"id": item, "name": item} for item in VARIANTS[self.id]])
		manager = c.create()
		return SimpleNamespace(
			conf=conf,
			base=base,
			manager=manager,
			roles=manager.roles,
			store=c.store,
			package=c.package,
		)

	return make


def role_section(profile):
	return profile.get("WorldVoice", {}).get("role", {})


def base_roles(**roles):
	return {"WorldVoice": {"role": {locale: {"voice": voice} for locale, voice in roles.items()}}}


def test_a_profile_with_its_own_main_voice_gets_only_the_main_locales_role(build):
	word = {}
	env = build(base_roles(en="VE:a", ja="VE:b"), word=word)
	env.conf.activate("word")
	env.manager.default_voice_name = "VE:b"  # As NVDA's loadSettings does for the profile's voice.
	assert role_section(word) == {"zh": {"voice": "VE:b"}}
	env.conf.activate()
	env.manager.default_voice_name = "VE:a"
	env.roles.assign("ja", "VE:a")
	env.conf.activate("word")
	assert env.roles.voice_for("ja") == "VE:a"


def test_a_role_removed_in_a_profile_stays_removed_there(build):
	word = {}
	env = build(base_roles(en="VE:a", ja="VE:b"), word=word)
	env.conf.activate("word")
	env.roles.save({"en": "VE:a"})
	assert role_section(word) == {"ja": {"voice": ""}}
	env.manager.default_voice_name = "VE:b"
	assert env.roles.voice_for("ja") is None
	assert env.roles.assignments() == {"en": "VE:a", "zh": "VE:b"}
	env.conf.activate()
	assert env.roles.voice_for("ja") == "VE:b"


def test_saving_the_same_roles_writes_nothing(build):
	word = {}
	env = build(base_roles(en="VE:a", ja="VE:b"), word=word)
	before = copy.deepcopy(env.base)
	env.conf.dirty.clear()
	for names in ((), ("word",)):
		env.conf.activate(*names)
		env.roles.save(env.roles.assignments())
	assert (env.base, word, env.conf.dirty) == (before, {}, set())


def test_a_legacy_full_locale_role_is_emptied_in_a_profile(build):
	word = {}
	env = build(base_roles(zh_TW="VE:a", zh="VE:b"), word=word)
	env.conf.activate("word")
	assert env.roles.voice_for("zh_TW") == "VE:a"
	env.roles.assign("zh", "VE:a")
	assert role_section(word) == {"zh_TW": {"voice": ""}, "zh": {"voice": "VE:a"}}
	env.roles.assign("zh", "VE:b")
	assert env.roles.voice_for("zh_TW") == "VE:b"


def voices_section(profile):
	return profile.get("WorldVoice", {}).get("voices", {})


def test_a_voice_first_used_in_a_profile_follows_the_normal_configuration(build):
	word = {}
	env = build({}, word=word)
	env.conf.activate("word")
	assert env.manager.resolve_playback("VE:b") is not None
	assert (word, env.base, env.conf.dirty) == ({}, {}, set())
	env.conf.activate()
	env.store.state("VE:b").update(rate=80)
	env.store.commit("VE:b")
	assert voices_section(env.base) == {"VE:b": {"rate": 80}}
	env.conf.activate("word")
	env.store.reload("VE:b")
	assert env.store.snapshot("VE:b").rate == 80


@pytest.mark.parametrize("before", [(), ("word",)])
def test_ending_the_synth_after_a_switch_writes_nothing(build, before):
	# A profile with another synthesizer: NVDA switches the configuration, then ends WorldVoice.
	voices = {"VE:a": {"rate": "40"}, "VE:b": {"rate": "50"}}
	word = {"WorldVoice": {"voices": {"VE:b": {"rate": "80", "variant": "bright"}}}}
	other = {"speech": {"synth": "espeak"}, "WorldVoice": {"voices": {"VE:a": {"rate": "60"}}}}
	env = build({"WorldVoice": {"voices": voices}}, wait_factor=True, word=word, other=other)
	stored = copy.deepcopy((env.base, word, other))
	env.conf.activate(*before)
	env.manager.waitfactor = 3  # Loads every voice of an engine with a wait factor, as VE's.
	env.store.reload("VE:b")
	env.conf.activate("other") if not before else env.conf.activate()
	env.manager.terminate()
	assert ((env.base, word, other), env.conf.dirty) == (stored, set())


NVDA_SETTINGS = ("voice", "variant", "rate", "pitch", "volume")


def connect_detection(monkeypatch, synth, env):
	"""Give synth the filter and the stored timing that decide where detection runs.

	env.detections() speaks one utterance, through NVDA's filter and then the synth, and returns how
	often language detection ran for it.
	"""
	speech_filter = nvda_extension_points(monkeypatch, StubModules(monkeypatch)).Filter()
	detected = []

	def detect(sequence):
		detected.append(sequence)
		return sequence

	def timing():
		stored = env.conf["WorldVoice"]["autoLanguageSwitching"]
		return SimpleNamespace(timing=stored.get("detectLanguageTiming", "after"))

	unchanged = lambda sequence, *args: sequence
	for name, value in {
		"detection_settings": SimpleNamespace(get=timing),
		"inject_langchange_reorder": unchanged,
		"deduplicate_language_command": unchanged,
		"lang_cmd_to_voice": unchanged,
		"normalizeNvdaCommands": unchanged,
		"isSilent": None,
		"queue_speech_sequence": lambda *args, **options: None,
	}.items():
		monkeypatch.setitem(type(synth).speak.__globals__, name, value)
	synth._detectLanguages = detect
	speech_filter.register(synth._detectBeforeNvda)  # As the driver does when it is constructed.
	synth.speechContext = lambda: None
	synth._terminated, synth._taskManager = False, None

	def detections():
		detected.clear()
		synth.speak(speech_filter.apply(["text"]))
		return len(detected)

	env.detections = detections


@pytest.fixture
def start(build, monkeypatch):
	"""Start the real SynthDriver over a ProfiledConf, loading its settings with NVDA's own loadSettings.

	With init, through NVDA's own initSettings, which stores the defaults when nothing is stored yet.
	"""

	def make(base, *names, engine="VE", optional=(), init=False, **profiles):
		env = build(base, engine=engine, wait_factor=True, capabilities=optional, **profiles)
		offered = (*NVDA_SETTINGS, *optional, "uwv")
		synth_class, _ = load_synth(monkeypatch, env.conf)

		def change_voice(synth, voice):
			if voice:
				synth.voice = voice

		monkeypatch.setattr(Base, "loadSettings", nvda_load_settings(change_voice, env.conf))
		for name, method in nvda_init_settings(change_voice, env.conf).items():
			monkeypatch.setattr(Base, name, method, raising=False)
		auto_properties(monkeypatch, synth_class, *offered)
		synth = object.__new__(synth_class)
		defaults = {setting.id: setting.options.get("defaultVal") for setting in synth._driverSettings(None)}
		supported = [SimpleNamespace(id=name, useConfig=True, defaultVal=defaults[name]) for name in offered]
		monkeypatch.setattr(synth_class, "supportedSettings", supported)
		synth.isSupported = lambda name: name in offered
		synth.name, synth._configSection = "WorldVoice", "speech"
		synth._voiceManager, synth._voice = env.manager, None
		connect_detection(monkeypatch, synth, env)
		env.conf.activate(*names)
		synth.initSettings() if init else synth.loadSettings()

		def switch(*names):
			env.conf.activate(*names)
			synth.loadSettings(onlyChanged=True)

		def ring(name, value):
			"""NVDA's settings ring changes one setting (synthSettingsRing.py)."""
			setattr(synth, name, value)
			env.conf["speech"]["WorldVoice"][name] = value

		def role_panel():
			"""Open the Speech Role panel (panels/role.py)."""

			def set_main_voice(name):
				change_voice(synth, name)
				env.conf["speech"]["WorldVoice"]["voice"] = name

			voice_settings = sys.modules[env.package + ".runtime.voiceSettings"]
			return load_presenter(monkeypatch, voice_settings)(
				env.manager,
				speechSection=lambda: env.conf["speech"]["WorldVoice"],
				setMainVoice=set_main_voice,
			)

		env.synth, env.switch, env.ring, env.role_panel = synth, switch, ring, role_panel
		return env

	return make


def configuration(voices=None, consistent=None, **speech):
	"""A stored configuration: per-voice values, the parameter consistency option, NVDA's speech settings."""
	result = {"WorldVoice": {}, "speech": {"WorldVoice": speech}}
	if voices is not None:
		result["WorldVoice"]["voices"] = voices
	if consistent is not None:
		result["WorldVoice"]["autoLanguageSwitching"] = {"keepMainLocaleParameterConsistent": str(consistent)}
	return result


def with_timing(profile, timing):
	"""profile with a stored language detection timing."""
	profile["WorldVoice"]["autoLanguageSwitching"] = {"detectLanguageTiming": timing}
	return profile


@pytest.mark.parametrize(("normal", "word"), [("after", "before"), ("before", "after")])
def test_detection_runs_once_after_a_switch_to_another_timing(start, normal, word):
	# uwv is on in both, so NVDA does not set it on the switch.
	env = start(
		with_timing(configuration(voice="VE:a"), normal),
		word=with_timing(configuration(), word),
	)
	runs = [env.detections()]
	for names in (("word",), ()):
		env.switch(*names)
		runs.append(env.detections())
	assert runs == [1, 1, 1]


@pytest.mark.parametrize(("normal", "word"), [("after", "before"), ("before", "after")])
def test_detection_runs_once_before_the_synth_learns_of_a_switch(start, normal, word):
	# NVDA changes the configuration first and has the synth reload its settings afterwards.
	env = start(
		with_timing(configuration(voice="VE:a"), normal),
		word=with_timing(configuration(), word),
	)
	env.conf.activate("word")
	assert env.detections() == 1


def test_a_voice_loaded_but_not_used_follows_the_profile(start):
	word = configuration({"VE:b": {"rate": "80"}})
	env = start(configuration({"VE:b": {"rate": "50"}}, voice="VE:a"), word=word)
	rates = []
	for names in (("word",), (), ("word",)):
		env.switch(*names)
		rates.append(env.store.snapshot("VE:b").rate)
	assert rates == [80, 50, 80]


def test_switching_between_profiles_keeps_no_value_of_the_previous_one(start):
	word = configuration({"VE:a": {"pitch": "60"}}, pitch="60")
	excel = configuration(rate="70")
	env = start(configuration({}, voice="VE:a"), word=word, excel=excel)
	env.switch("word")
	assert (env.synth.rate, env.synth.pitch) == (50, 60)
	env.switch("excel")
	assert (env.synth.rate, env.synth.pitch) == (70, 50)
	assert voices_section(excel) == {}


def test_the_main_voice_speaks_with_nvdas_value_without_storing_it(start):
	# The profile only selects a voice, so it follows the normal configuration's rate, up and down.
	word = configuration(voice="VE:b")
	env = start(configuration(voice="VE:a"), word=word)
	for rate in (60, 50):
		env.switch()
		env.ring("rate", rate)
		env.switch("word")
		assert (env.synth.voice, env.synth.rate) == ("VE:b", rate)
	assert voices_section(word) == {}


def test_parameter_consistency_follows_the_main_voice_without_storing_it(start):
	word = configuration(rate="70")
	base = configuration({"VE:b": {"rate": "20", "variant": "own"}}, consistent=True, voice="VE:a")
	stored = copy.deepcopy(base["WorldVoice"]["voices"])
	env = start(base, word=word)
	env.switch("word")
	other = env.store.snapshot("VE:b")
	assert (env.synth.rate, other.rate, other.variant) == (70, 70, "own")
	env.switch()
	assert (env.synth.rate, env.store.snapshot("VE:b").rate) == (50, 50)
	assert (voices_section(word), voices_section(env.base)) == ({}, stored)


@pytest.mark.parametrize("consistent", [False, True])
def test_cancel_restores_the_values_tried_in_the_voice_panel(start, consistent):
	word = configuration({"VE:b": {"pitch": "61"}})
	env = start(configuration({}, consistent=consistent, voice="VE:a"), "word", word=word)
	env.synth.rate = 80  # The panel sets the synth at once and NVDA's section only on OK.
	assert voices_section(word)["VE:a"] == {"rate": 80}
	env.synth.loadSettings()  # The panel's Cancel.
	assert env.synth.rate == 50
	env.switch("word")
	assert (env.synth.rate, env.store.snapshot("VE:b").rate) == (50, 50)
	assert voices_section(word)["VE:a"] == {"rate": 50}
	assert voices_section(word)["VE:b"] == ({"pitch": "61", "rate": 50} if consistent else {"pitch": "61"})


@pytest.fixture
def word_speaks_with_nvdas_rate(start):
	"""In Word the main voice is VE:b. It speaks with NVDA's rate 60, though its own is 40."""

	def make(consistent):
		word = configuration(voice="VE:b")
		base = configuration(
			{"VE:b": {"rate": "40"}},
			consistent=consistent,
			voice="VE:a",
			variant="default",
			rate="60",
		)
		env = start(base, word=word)
		env.switch("word")
		env.word = word
		env.conf.dirty.clear()
		assert (env.synth.voice, env.synth.rate) == ("VE:b", 60)
		return env

	return make


@pytest.mark.parametrize("consistent", [False, True])
def test_cancel_with_nothing_tried_writes_nothing(word_speaks_with_nvdas_rate, consistent):
	env = word_speaks_with_nvdas_rate(consistent)
	env.synth.loadSettings()  # The Voice panel's Cancel.
	assert (env.synth.rate, voices_section(env.word), env.conf.dirty) == (60, {}, set())


def test_cancel_after_trying_another_voice_writes_no_voice_parameter(word_speaks_with_nvdas_rate):
	env = word_speaks_with_nvdas_rate(False)
	env.synth.voice = "VE:a"
	env.synth.loadSettings()
	assert (env.synth.voice, env.synth.rate, voices_section(env.word)) == ("VE:b", 60, {})


@pytest.mark.parametrize("consistent", [False, True])
def test_cancel_stores_only_the_parameter_that_was_tried(word_speaks_with_nvdas_rate, consistent):
	env = word_speaks_with_nvdas_rate(consistent)
	env.synth.pitch = 80
	env.synth.loadSettings()
	assert (env.synth.rate, env.synth.pitch) == (60, 50)
	followers = {"VE:a": {"pitch": 50}} if consistent else {}
	assert voices_section(env.word) == {"VE:b": {"pitch": 50}, **followers}


@pytest.mark.parametrize("apply", [False, True])
def test_cancel_leaves_an_open_speech_role_panel_its_pending_edits(word_speaks_with_nvdas_rate, apply):
	# NVDA's settings and WorldVoice's are two dialogs, and neither is modal.
	env = word_speaks_with_nvdas_rate(False)
	panel = env.role_panel()
	panel.setParameter("VE:a", "pitch", 80)
	env.synth.loadSettings()
	assert env.store.snapshot("VE:a").pitch == 80
	panel.apply() if apply else panel.discard()
	assert env.store.snapshot("VE:a").pitch == (80 if apply else 50)
	assert voices_section(env.word) == ({"VE:a": {"pitch": 80}} if apply else {})
	panel.close()


@pytest.mark.parametrize("consistent", [False, True])
def test_ok_in_the_speech_role_panel_with_nothing_changed_writes_nothing(
	word_speaks_with_nvdas_rate,
	consistent,
):
	env = word_speaks_with_nvdas_rate(consistent)
	panel = env.role_panel()
	panel.apply()
	panel.close()
	assert (voices_section(env.word), env.conf.dirty) == ({}, set())


def test_ending_worldvoice_drops_values_that_were_only_tried(start):
	word = {}
	env = start(configuration({"VE:b": {"rate": "40"}}, voice="VE:a"), "word", word=word)
	env.manager.get_voice_instance("VE:b")
	env.conf.dirty.clear()
	stored = copy.deepcopy((env.base, word))
	panel = env.role_panel()
	panel.setParameter("VE:b", "rate", 80)
	panel.setVariant("VE:a", "bright")
	env.manager.terminate()
	assert ((env.base, word), env.conf.dirty) == (stored, set())
	assert (env.store.snapshot("VE:b").rate, env.store.snapshot("VE:a").variant) == (40, "default")
	panel.close()  # The panel may outlive WorldVoice.


def test_values_changed_before_the_edit_are_still_stored(start):
	env = start(configuration({}, voice="VE:a"))
	env.manager.get_voice_instance("VE:b").rate = 61
	panel = env.role_panel()
	panel.setParameter("VE:b", "rate", 80)
	panel.setParameter("VE:b", "pitch", 20)
	env.manager.terminate()
	assert voices_section(env.base) == {"VE:b": {"rate": 61}}


@pytest.mark.parametrize("closed", [False, True])
def test_ending_worldvoice_after_apply_keeps_the_applied_values(start, closed):
	env = start(configuration({}, voice="VE:a"))
	panel = env.role_panel()
	panel.setParameter("VE:b", "rate", 80)
	panel.apply()
	if closed:
		panel.close()
	else:
		panel.setParameter("VE:b", "rate", 90)  # Tried after Apply.
	env.manager.terminate()
	assert voices_section(env.base) == {"VE:b": {"rate": 80}}


def test_a_ring_change_during_an_open_edit_is_kept_by_nvda(start):
	env = start(configuration({}, voice="VE:a"))
	panel = env.role_panel()
	panel.setParameter("VE:b", "pitch", 80)
	env.ring("rate", 70)
	env.manager.terminate()
	assert env.conf["speech"]["WorldVoice"]["rate"] == 70
	assert voices_section(env.base) == {"VE:a": {"rate": 70}}


def test_cancel_keeps_a_wait_factor_changed_meanwhile(start):
	# In the settings ring, which works while the dialog is open. The panel does not edit it.
	env = start(configuration({}, voice="VE:a"))
	env.manager.waitfactor = 2
	panel = env.role_panel()
	panel.setParameter("VE:a", "rate", 80)
	env.manager.waitfactor = 5
	panel.discard()
	for key in ("VE:a", "VE:b"):
		snapshot = env.store.snapshot(key)
		assert (snapshot.rate, snapshot.waitfactor) == (50, 5), key


def test_a_variant_chosen_in_the_speech_role_panel_survives_a_profile_switch(start):
	base = configuration({"VE:a": {"variant": "old"}}, voice="VE:a", variant="old")
	env = start(base, word={})
	panel = env.role_panel()
	panel.setVariant("VE:a", "new")
	panel.apply()
	panel.close()
	env.switch("word")
	env.switch()
	assert env.synth.variant == "new"


@pytest.mark.parametrize("own", ["own", "default"])
def test_a_main_voice_chosen_in_the_speech_role_panel_keeps_its_own_variant(start, own):
	base = configuration({"VE:b": {"variant": own}}, voice="VE:a", variant="old")
	env = start(base, word={})
	panel = env.role_panel()
	panel.selectVoice("en", "VE:b")  # The main locale's role: the main voice follows it.
	panel.apply()
	panel.close()
	assert (env.synth.voice, env.synth.variant) == ("VE:b", own)
	env.switch("word")
	env.switch()
	assert (env.synth.voice, env.synth.variant) == ("VE:b", own)


def test_a_variant_the_profiles_voice_does_not_have_reads_as_the_default(start):
	# NVDA hands the variant of the normal configuration to the profile's voice, which may be of another
	# engine. NVDA's settings ring and Voice panel find no value that availableVariants does not list.
	word = configuration(voice="VE:b")
	env = start(configuration(voice="VE:a", variant="old"), word=word)
	assert env.synth.variant == "old"
	env.switch("word")
	assert (env.synth.voice, env.synth.variant) == ("VE:b", "default")
	env.switch()
	assert (env.synth.voice, env.synth.variant) == ("VE:a", "old")
	assert (word["speech"], voices_section(word)) == ({"WorldVoice": {"voice": "VE:b"}}, {})


def test_a_stored_variant_no_voice_has_any_more_reads_as_the_default(start):
	base = configuration({"VE:a": {"variant": "gone"}}, voice="VE:a", variant="gone")
	stored = copy.deepcopy(base)
	env = start(base)
	assert env.synth.variant == "default"
	assert (env.base, env.conf.dirty) == (stored, set())
	env.ring("variant", "new")
	assert env.synth.variant == "new"


@pytest.mark.parametrize("consistent", [False, True])
def test_a_change_after_a_switch_stores_only_that_parameter(start, consistent):
	word = configuration(voice="VE:b", rate="70")
	base = configuration({"VE:b": {"volume": "90"}}, consistent=consistent, voice="VE:a")
	env = start(base, word=word)
	env.switch("word")
	env.ring("pitch", 61)
	followers = {"VE:a": {"pitch": 61}} if consistent else {}
	assert voices_section(word) == {"VE:b": {"pitch": 61}, **followers}
	assert voices_section(env.base) == {"VE:b": {"volume": "90"}}


def test_a_value_nvda_has_no_spec_for_is_converted(start):
	# NVDA's spec has only the settings of the engine WorldVoice started with. After a switch to a
	# profile whose voice has more of them, NVDA hands over their stored text.
	word = configuration(voice="VE:b", inflection="70", rateBoost="False")
	base = configuration(voice="VE:a", inflection="30", rateBoost="True")
	env = start(base, optional=("inflection", "rateBoost"), word=word)
	assert (env.synth.inflection, env.synth.rateBoost) == (30, True)
	env.switch("word")
	snapshot = env.store.snapshot("VE:b")
	assert (snapshot.inflection, snapshot.rateBoost) == (70, False)


def test_a_setting_nvda_cannot_load_leaves_the_others_unstored(start):
	word = configuration(voice="VE:b", rate="70")
	env = start(configuration(voice="VE:a", inflection="30"), optional=("inflection",), word=word)
	del env.base["speech"]["WorldVoice"]["inflection"]
	with pytest.raises(KeyError):
		env.switch("word")
	assert env.synth.rate == 70
	env.ring("pitch", 61)
	assert voices_section(word) == {"VE:b": {"pitch": 61}}


def with_engine_settings(profile, roles, **engines):
	"""profile with stored speech roles and the on/off state of engines."""
	profile["WorldVoice"]["role"] = {locale: {"voice": voice} for locale, voice in roles.items()}
	profile["WorldVoice"]["engine"] = engines
	return profile


def test_a_first_load_that_fails_early_keeps_its_own_error(start):
	# NVDA's spec has no inflection here, so its loadSettings stops before it reaches uwv.
	with pytest.raises(KeyError, match="inflection"):
		start(configuration(voice="VE:a"), optional=("inflection",))


@pytest.mark.parametrize("timing", ["after", "before"])
def test_a_new_installation_starts_with_language_detection_on(start, timing):
	# NVDA gives a setting its default only if the synth has no such attribute yet, then stores it.
	env = start(with_timing({"WorldVoice": {}}, timing), init=True)
	# Read back as the next start does: NVDA leaves a value equal to the default out of the file.
	assert (env.synth.uwv, env.conf["speech"]["WorldVoice"]["uwv"]) == (True, True)
	assert env.detections() == 1


@pytest.mark.parametrize("stored", ["True", "False"])
def test_a_stored_language_detection_choice_is_kept_at_start(start, stored):
	env = start(configuration(voice="VE:a", uwv=stored), init=True)
	assert str(env.synth.uwv) == env.base["speech"]["WorldVoice"]["uwv"] == stored


def test_the_settings_of_a_missing_engine_wait_for_its_return(start):
	# The update to a WorldVoice without VE, which the user imports later (the changelog says what is kept).
	base = with_engine_settings(
		configuration({"VE:a": {"rate": "70", "variant": "own"}, "VE:b": {"pitch": "61"}}, voice="VE:a"),
		{"en": "VE:a", "ja": "VE:b"},
		VE="True",
		RHVoice="False",
	)
	word = with_engine_settings(
		configuration({"VE:b": {"rate": "80"}}, voice="VE:b"),
		{"zh": "VE:b", "ja": "VE:a"},
		VE="False",
	)
	stored = copy.deepcopy((base["WorldVoice"], word["WorldVoice"]))
	env = start(base, engine="Espeak", word=word)
	env.switch("word")
	env.switch()
	assert env.synth.voice == "Espeak:a"
	assert env.manager.get_voice_name_for_language("ja") == "Espeak:a"
	env.manager.terminate()
	assert (base["WorldVoice"], word["WorldVoice"]) == stored
	# NVDA has replaced the main voices; these have to be chosen again.
	assert [profile["speech"]["WorldVoice"]["voice"] for profile in (base, word)] == ["Espeak:a"] * 2

	env = start(base, word=word)
	assert env.manager.get_voice_name_for_language("ja") == "VE:b"
	assert (env.store.snapshot("VE:b").rate, env.store.snapshot("VE:b").pitch) == (50, 61)
	env.switch("word")
	assert env.manager.get_voice_name_for_language("ja") == "VE:a"
	assert (env.store.snapshot("VE:b").rate, env.store.snapshot("VE:b").pitch) == (80, 61)


numbers = st.integers(0, 100).map(str)
variants = st.sampled_from(("v1", "v2"))
stored_voice = st.fixed_dictionaries(
	{},
	optional={"rate": numbers, "pitch": numbers, "volume": numbers, "variant": variants},
)
stored_configurations = st.builds(
	configuration,
	st.dictionaries(st.sampled_from(("VE:a", "VE:b")), stored_voice),
	st.none() | st.booleans(),
	voice=st.sampled_from(("VE:a", "VE:b")),
) | st.builds(
	lambda voices, consistent, speech: configuration(voices, consistent, **speech),
	st.dictionaries(st.sampled_from(("VE:a", "VE:b")), stored_voice),
	st.none() | st.booleans(),
	stored_voice,
)
switches = st.lists(st.sampled_from(((), ("word",), ("excel",), ("word", "excel"))), min_size=1, max_size=5)


@settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(base=stored_configurations, word=stored_configurations, excel=stored_configurations, sequence=switches)
def test_switching_and_cancelling_write_no_voice_parameter(start, base, word, excel, sequence):
	base, word, excel = copy.deepcopy((base, word, excel))
	base["speech"]["WorldVoice"].setdefault("voice", "VE:a")
	stored = copy.deepcopy([voices_section(profile) for profile in (base, word, excel)])
	env = start(base, *sequence[0], word=word, excel=excel)
	try:
		for names in sequence:
			env.switch(*names)
			env.synth.loadSettings()  # The Voice panel, opened and cancelled.
			assert [voices_section(profile) for profile in (base, word, excel)] == stored
			# The model: later profiles override earlier ones, key by key.
			own = {"VE:a": {}, "VE:b": {}}
			speech, consistent = {}, "False"
			for profile in (base, *({"word": word, "excel": excel}[name] for name in names)):
				speech |= profile["speech"]["WorldVoice"]
				options = profile["WorldVoice"].get("autoLanguageSwitching", {})
				consistent = options.get("keepMainLocaleParameterConsistent", consistent)
				for name, values in voices_section(profile).items():
					own[name] |= values
			main = speech["voice"]
			assert env.synth.voice == main
			for name, values in own.items():
				snapshot = env.store.snapshot(name)
				followed = speech if name == main or consistent == "True" else values
				for parameter in ("rate", "pitch", "volume"):
					assert getattr(snapshot, parameter) == int(followed.get(parameter, 50)), (name, parameter)
				variant = values.get("variant", "default")
				if name == main:
					variant = speech.get("variant", variant)
				assert snapshot.variant == variant, name
	finally:
		env.manager.terminate(commit=False)
