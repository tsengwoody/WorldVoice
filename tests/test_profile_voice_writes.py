"""A configuration profile stores only the voice settings changed in it.

Every test runs on NVDA's own AggregatedSection: the normal configuration below one profile or more.
"""

import copy
import importlib
from types import SimpleNamespace

import pytest
from nvda_profiles import ProfiledConf


@pytest.fixture
def build(composition):
	"""Make a manager with engine VE's voices VE:a (en) and VE:b (zh) over a ProfiledConf."""
	c = composition

	def make(base, *, wait_factor=False, settings=(), **profiles):
		conf = ProfiledConf(base, **profiles)
		repository = importlib.import_module(c.package + ".voices.settingsRepository")
		c.store._repository = repository.ConfigVoiceSettingsRepository(lambda: conf)
		c.config.conf = conf
		voice = c.engine("VE")
		voice.extraCapabilities = frozenset({*settings, *(("waitfactor",) if wait_factor else ())})
		manager = c.create()
		return SimpleNamespace(conf=conf, base=base, manager=manager, roles=manager.roles, store=c.store)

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
