"""The WorldVoice synth exposes pipeline settings stored only in the pipeline config."""

import contextlib
import sys
import types

import pytest
from nvda_stubs import RefusingSection, worldvoice_conf
from pipeline_harness import Base, load_synth
from worldvoice_harness import number_language_choice_class


def manager(capabilities=frozenset()):
	recorded = []
	return types.SimpleNamespace(
		default_voice_name="v",
		get_voice_capabilities=lambda name: types.SimpleNamespace(settings=capabilities),
		reload=lambda: recorded.append("reload"),
		recorded=recorded,
	)


EXPECTED_IDS = [
	"engine",
	"voice",
	"variant",
	"rate",
	"rateBoost",
	"pitch",
	"inflection",
	"volume",
	"uwv",
	"globalWaitFactor",
	"numlan",
	"nummod",
	"numberWaitFactor",
	"itemWaitFactor",
	"sayAllWaitFactor",
	"unspacedScriptSpaceWaitFactor",
	"punctuationPauseEnabled",
	"removePunctuationCharacters",
	"punctuationWaitFactor",
	"segmentWaitFactor",
]


def test_settings_lists_keep_their_order_and_store_pipeline_values_outside_speech_config(monkeypatch):
	conf = {"WorldVoice": {"pipeline": {}}}
	synth_class, _ = load_synth(monkeypatch, conf)
	synth = object.__new__(synth_class)
	synth._voiceManager = manager()
	assert [s.id for s in synth.allSupportedSettings] == EXPECTED_IDS
	assert [s.id for s in synth.supportedSettings] == [
		i for i in EXPECTED_IDS if i not in {"rateBoost", "inflection"}
	]
	synth._voiceManager = manager(frozenset({"rateBoost", "inflection"}))
	assert [s.id for s in synth.supportedSettings] == EXPECTED_IDS
	pipeline_ids = set(EXPECTED_IDS[9:]) - {"numlan"}
	# The engine follows the voice, so nothing stores it (spec D1).
	unstored = pipeline_ids | {"engine"}
	for setting in synth.allSupportedSettings:
		assert setting.options.get("useConfig", True) is (setting.id not in unstored)
	assert all(setting.options["availableInSettingsRing"] for setting in synth.allSupportedSettings[9:])
	# The group size is set in the panels only: no synth setting, no descriptor, not in the ring.
	assert not hasattr(synth_class, "groupsize")
	wait = next(s for s in synth.allSupportedSettings if s.id == "globalWaitFactor")
	assert (wait.kind, wait.options["minStep"], wait.options["defaultVal"]) == ("int", 10, 10)


def test_number_language_is_a_driver_setting_nvda_stores(monkeypatch):
	conf = {"WorldVoice": {"pipeline": {}}}
	synth_class, _ = load_synth(monkeypatch, conf)
	synth = object.__new__(synth_class)
	synth._voiceManager = manager()
	(numlan,) = [setting for setting in synth.allSupportedSettings if setting.id == "numlan"]
	assert (numlan.kind, numlan.label) == ("str", "Number &language")
	assert numlan.options["displayName"] == "Number language"
	assert numlan.options["defaultVal"] == "default"
	assert numlan.options["availableInSettingsRing"] is True
	# NVDA stores it in [speech][WorldVoice]: useConfig keeps its default, True.
	assert numlan.options.get("useConfig", True) is True
	# The driver's own numlan property stays; no pipeline descriptor replaces it.
	assert "numlan" not in vars(synth_class)


def test_numeric_settings_carry_the_spec_bounds(monkeypatch):
	conf = {"WorldVoice": {"pipeline": {}}}
	synth_class, settings_module = load_synth(monkeypatch, conf)
	synth = object.__new__(synth_class)
	synth._voiceManager = manager()
	numeric = [s for s in synth.allSupportedSettings if s.kind == "int"]
	assert numeric
	for setting in numeric:
		spec = next(spec for spec in settings_module.PIPELINE_SETTINGS if spec.driver_id == setting.id)
		assert (setting.options["minVal"], setting.options["maxVal"]) == (spec.min_value, spec.max_value)


def test_descriptors_read_and_write_through_the_service(monkeypatch):
	conf = {"WorldVoice": {"pipeline": {}}}
	synth_class, _ = load_synth(monkeypatch, conf)
	synth = object.__new__(synth_class)
	assert synth.itemWaitFactor == 10
	synth.itemWaitFactor = 30
	synth.globalWaitFactor = 57
	synth.nummod = "number"
	assert conf["WorldVoice"]["pipeline"] == {
		"itemWaitFactor": 30,
		"globalWaitFactor": 50,
		"numberMode": "number",
	}
	assert (synth.itemWaitFactor, synth.globalWaitFactor, synth.nummod) == (30, 50, "number")
	assert "speech" not in conf


def test_a_ring_change_writes_only_its_own_key(monkeypatch):
	# The settings ring and NVDA's Voice panel set one synth attribute at a time; that writes its
	# key and nothing else, even beside a stored value NVDA refuses.
	section = RefusingSection({"groupSize": 11, "numberWaitFactor": 40})
	conf = {"WorldVoice": {"pipeline": section}}
	synth_class, _ = load_synth(monkeypatch, conf)
	section.refused["groupSize"] = sys.modules["configobj.validate"].VdtValueTooBigError(11)
	synth = object.__new__(synth_class)
	synth.itemWaitFactor = 30
	assert section.written == ["itemWaitFactor"]
	assert dict(section) == {"groupSize": 11, "numberWaitFactor": 40, "itemWaitFactor": 30}


@pytest.mark.parametrize("written", ["pair", "group"])
def test_an_old_or_unknown_number_mode_is_stored_and_read_as_value(monkeypatch, written):
	# Decided by the user (2026-11-01, U7): group mode is gone; a stored "group" reads as value and
	# writing it stores value, so the settings ring never meets an unknown mode. An unknown mode does
	# the same.
	conf = {"WorldVoice": {"pipeline": {"numberMode": "group"}}}
	synth_class, _ = load_synth(monkeypatch, conf)
	synth = object.__new__(synth_class)
	assert synth.nummod == "value"
	synth.nummod = written
	assert conf["WorldVoice"]["pipeline"]["numberMode"] == "value"
	assert synth.nummod == "value"


@pytest.mark.parametrize("aborted", [False, True])
def test_load_settings_reapplies_waitfactor_without_writing_pipeline(monkeypatch, aborted):
	class Section(dict):
		def __setitem__(self, key, value):
			raise AssertionError(f"loadSettings wrote {key}")

	conf = {"WorldVoice": {"pipeline": Section(globalWaitFactor=0)}}
	synth_class, _ = load_synth(monkeypatch, conf)
	synth = object.__new__(synth_class)
	writes = []
	recorded = []

	class Manager:
		def reload(self):
			recorded.append(("reload", list(writes)))

		def adopt_loaded_parameters(self):
			recorded.append(("adopt", list(writes)))

		@property
		def waitfactor(self):
			return 0

		@waitfactor.setter
		def waitfactor(self, value):
			writes.append(value)

	synth._voiceManager = Manager()
	if aborted:

		def abort(self, onlyChanged=False):
			raise KeyError("inflection")

		monkeypatch.setattr(Base, "loadSettings", abort, raising=False)
	with pytest.raises(KeyError) if aborted else contextlib.nullcontext():
		synth.loadSettings(onlyChanged=True)
	# Re-applied even though the value did not change: after the voices reload, and before their
	# values count as loaded, so a panel's Cancel goes back to this wait factor.
	assert writes == [0]
	assert recorded == [("reload", []), ("adopt", [0])]


def test_global_wait_change_reaches_the_voice_manager(monkeypatch):
	conf = {"WorldVoice": {"pipeline": {}}}
	synth_class, settings_module = load_synth(monkeypatch, conf)
	synth = object.__new__(synth_class)
	manager = types.SimpleNamespace(waitfactor=None)
	synth._voiceManager = manager
	settings_module.pipeline_settings.subscribe(synth._applyPipelineSettings)
	synth.globalWaitFactor = 100
	assert manager.waitfactor == 9
	synth._voiceManager = None
	synth.globalWaitFactor = 30


@pytest.mark.parametrize(
	("consistent", "name"),
	[
		*((False, name) for name in ["volume", "rate", "pitch", "inflection", "variant", "rateBoost"]),
		(True, "volume"),
	],
)
def test_voice_parameters_commit_and_follow_the_consistency_policy(monkeypatch, name, consistent):
	conf = worldvoice_conf(autoLanguageSwitching={"keepMainLocaleParameterConsistent": consistent})
	synth_class, _ = load_synth(monkeypatch, conf)
	synth = object.__new__(synth_class)
	calls = []
	instance = types.SimpleNamespace(commit=lambda: calls.append("commit"))
	synth._voiceManager = types.SimpleNamespace(
		default_voice_instance=instance,
		parameter_consistency=types.SimpleNamespace(enabled=consistent),
		on_voice_parameter_consistent=lambda voice: calls.append(("consistent", voice)),
	)
	# The AST-loaded class has no NVDA auto-property metaclass; call the setter itself.
	getattr(synth, f"_set_{name}")(42)
	assert getattr(instance, name) == 42
	assert calls == ["commit"] + ([("consistent", instance)] if consistent else [])


@pytest.mark.parametrize(
	("name", "value"),
	[
		("volume", 11),
		("rate", 22),
		("pitch", 33),
		("inflection", 44),
		("variant", "v55"),
		("rateBoost", True),
	],
)
def test_parameter_getters_read_the_main_voice(monkeypatch, name, value):
	conf = worldvoice_conf()
	synth_class, _ = load_synth(monkeypatch, conf)
	synth = object.__new__(synth_class)
	# Every parameter starts with a value of its own, so a getter reading another one fails.
	instance = types.SimpleNamespace(
		volume=1,
		rate=2,
		pitch=3,
		inflection=4,
		variant="v5",
		rateBoost=False,
		commit=lambda: None,
	)
	synth._voiceManager = types.SimpleNamespace(
		default_voice_instance=instance,
		parameter_consistency=types.SimpleNamespace(enabled=False),
	)
	# The AST-loaded class has no NVDA auto-property metaclass; call the accessors themselves.
	get = getattr(synth, f"_get_{name}")
	initial = getattr(instance, name)
	# Two different reads, so a getter returning a constant fails too. The type too: True == 1,
	# so rateBoost reading volume would otherwise pass.
	assert (type(get()), get()) == (type(initial), initial)
	getattr(synth, f"_set_{name}")(value)
	assert (type(get()), get()) == (type(value), value)


def test_pipeline_settings_are_descriptors_on_the_class(monkeypatch):
	conf = {"WorldVoice": {"pipeline": {}}}
	synth_class, settings_module = load_synth(monkeypatch, conf)
	reads = []
	get = settings_module.pipeline_settings.get
	monkeypatch.setattr(settings_module.pipeline_settings, "get", lambda: reads.append("get") or get())
	stored = [
		spec
		for spec in settings_module.PIPELINE_SETTINGS
		if spec.driver_id is not None and spec.pipeline_config
	]
	assert stored
	for spec in stored:
		descriptor = getattr(synth_class, spec.driver_id)
		assert descriptor is vars(synth_class)[spec.driver_id]
		assert type(descriptor).__name__ == "_PipelineSetting"
	assert reads == []


def test_speech_context_falls_back_while_the_synth_is_not_running(monkeypatch):
	conf = {"WorldVoice": {"pipeline": {}}}
	synth_class, _ = load_synth(monkeypatch, conf)
	generic = object()
	monkeypatch.setitem(synth_class.speechContext.__globals__, "GENERIC_CONTEXT", generic)
	monkeypatch.setitem(synth_class.speechContext.__globals__, "SpeechContext", lambda **kwargs: kwargs)
	synth = object.__new__(synth_class)
	# What __init__ sets before any stage can run.
	synth._numberLanguageChoice = None
	synth._voiceManager = None
	assert synth.speechContext() is generic
	voice = types.SimpleNamespace(name="A:en", language="en")
	synth._voiceManager = manager = types.SimpleNamespace(
		default_voice_instance=voice,
		get_voice_name_for_language=lambda lang: None,
		get_voice_locale_for_language=lambda lang: "zh_TW",
	)
	# What _initialize builds right after the voice manager.
	synth._numberLanguageChoice = number_language_choice_class()(manager)
	synth.language = "en"
	context = synth.speechContext()
	assert context["number_language"] == "default"
	assert (context["default_voice_name"], context["default_voice_language"]) == ("A:en", "en")
	assert context["voice_locale_for_language"] is manager.get_voice_locale_for_language
	assert "speech_symbols" not in context
	# Each speak builds its own context, so a new default voice reaches the next one.
	manager.default_voice_instance = types.SimpleNamespace(name="B:zh", language="zh")
	context = synth.speechContext()
	assert (context["default_voice_name"], context["default_voice_language"]) == ("B:zh", "zh")
