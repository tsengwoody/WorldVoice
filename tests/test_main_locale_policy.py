"""The three keepMainLocale* policies."""

from types import SimpleNamespace

import pytest
from addon_loader import WORLDVOICE, alias_package, load_source
from nvda_profiles import ProfiledConf
from nvda_stubs import worldvoice_conf


def load_policy(monkeypatch):
	alias_package(monkeypatch, "policy_pkg", WORLDVOICE)
	return load_source(
		monkeypatch,
		"policy_pkg.voices.mainLocalePolicy",
		WORLDVOICE / "voices/mainLocalePolicy.py",
	)


def flags(**values):
	given = {
		"keepMainLocaleEngineConsistent": values.get("engine"),
		"keepMainLocaleVoiceConsistent": values.get("voice"),
		"keepMainLocaleParameterConsistent": values.get("parameter"),
	}
	# A flag the test leaves out keeps the confspec default.
	switching = {key: value for key, value in given.items() if value is not None}
	return {**worldvoice_conf(autoLanguageSwitching=switching), "speech": {"WorldVoice": {"rate": 70}}}


@pytest.mark.parametrize(
	("name", "arguments", "key", "default"),
	[
		("EngineConsistency", (), "keepMainLocaleEngineConsistent", True),
		("VoiceConsistency", (None, None), "keepMainLocaleVoiceConsistent", True),
		("ParameterConsistency", (), "keepMainLocaleParameterConsistent", False),
	],
)
def test_an_option_is_stored_in_the_profile_that_is_active_now(monkeypatch, name, arguments, key, default):
	normal, word = {}, {}
	conf = ProfiledConf(normal, word=word)
	policy = getattr(load_policy(monkeypatch), name)(lambda: conf, *arguments)
	assert policy.enabled is default
	policy.enabled = default
	conf.activate("word")
	policy.enabled = not default
	assert policy.enabled is not default
	assert (normal, word) == ({}, {"WorldVoice": {"autoLanguageSwitching": {key: not default}}})
	assert conf.dirty == {"word"}
	conf.activate()
	assert policy.enabled is default


def test_engine_consistency_admits_other_engines_only_when_saved_off(monkeypatch):
	module = load_policy(monkeypatch)
	conf = flags(engine=True)
	policy = module.EngineConsistency(lambda: conf)
	assert policy.admits("A", "A") is True
	assert policy.admits("B", "A") is False
	# A settings panel's unsaved choice only changes the lists, not which role voices speak.
	policy.preview = False
	assert policy.admits("B", "A") is False
	policy.preview = None
	policy.enabled = False
	assert policy.admits("B", "A") is True
	policy.preview = True
	assert policy.admits("B", "A") is True


def test_engine_consistency_follows_a_profile_switch(monkeypatch):
	module = load_policy(monkeypatch)
	profiles = {"normal": flags(engine=False), "app": flags(engine=True)}
	active = {"name": "normal"}
	policy = module.EngineConsistency(lambda: profiles[active["name"]])
	assert policy.enabled is False
	active["name"] = "app"
	assert policy.enabled is True


def test_voice_consistency_follows_the_main_voice_only_when_enabled(monkeypatch):
	module = load_policy(monkeypatch)
	conf = flags(voice=False)
	assigned = []
	roles = SimpleNamespace(assign=lambda locale, voice: assigned.append((locale, voice)))
	policy = module.VoiceConsistency(lambda: conf, roles, language=lambda: "zh_TW")
	voice = SimpleNamespace(name="A:a", language="en_US")
	policy.follow(voice)
	assert assigned == []
	policy.enabled = True
	assert conf["WorldVoice"]["autoLanguageSwitching"]["keepMainLocaleVoiceConsistent"] is True
	policy.follow(voice)
	policy.follow(SimpleNamespace(name="B:b", language=None))
	assert assigned == [("en", "A:a"), ("zh", "B:b")]


def test_parameter_copy_updates_each_voice_once(monkeypatch):
	module = load_policy(monkeypatch)
	updates = {}

	class State:
		def __init__(self, key):
			self.key = key

		def update(self, **values):
			updates.setdefault(self.key, []).append(values)

	base = SimpleNamespace(rate=72, pitch=60, volume=70, inflection=55, rateBoost=True, variant="x")
	store = SimpleNamespace(
		snapshot=lambda key: base,
		names=lambda: ("a", "b"),
		state=State,
	)
	module.ParameterConsistency(lambda: flags()).copy_from(store, "a")
	expected = [{"rate": 72, "pitch": 60, "volume": 70, "inflection": 55, "rateBoost": True}]
	assert updates == {"a": expected, "b": expected}


def test_inherited_parameters_follow_the_main_voice_only_when_enabled(monkeypatch):
	module = load_policy(monkeypatch)
	conf = flags(parameter=False)
	policy = module.ParameterConsistency(lambda: conf)
	base = SimpleNamespace(rate=72, pitch=60, volume=70, inflection=55, rateBoost=True, variant="x")
	store = SimpleNamespace(snapshot=lambda key: base if key == "a" else None)
	assert policy.inherited(store, "a") == {}
	policy.enabled = True
	assert policy.inherited(store, "a") == {
		"rate": 72,
		"pitch": 60,
		"volume": 70,
		"inflection": 55,
		"rateBoost": True,
	}
