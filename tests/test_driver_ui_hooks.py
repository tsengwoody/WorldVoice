"""Public driver hooks the settings panels use instead of private members."""

import types

import pytest
from nvda_stubs import StubModules
from pipeline_harness import load_pipeline_module, load_synth, punctuation_settings
from ui_harness import nvda_extension_points


@pytest.fixture
def synth(monkeypatch):
	# Timing lives only behind the detection settings service, never in the config the class sees.
	conf = {"WorldVoice": {"pipeline": {}}}
	synth_class, _ = load_synth(monkeypatch, conf)
	calls = []
	globals_ = synth_class.refreshLanguageDetection.__globals__
	detection = types.SimpleNamespace(timing="before")
	monkeypatch.setitem(
		globals_,
		"detection_settings",
		types.SimpleNamespace(
			get=lambda: types.SimpleNamespace(timing=detection.timing),
		),
	)
	monkeypatch.setitem(
		globals_,
		"filter_speechSequence",
		types.SimpleNamespace(
			register=lambda handler: calls.append(("register", handler)),
			unregister=lambda handler: calls.append(("unregister", handler)),
		),
	)
	instance = object.__new__(synth_class)
	instance.addDetectedLanguageCommands = handler = object()
	return types.SimpleNamespace(synth=instance, calls=calls, detection=detection, handler=handler)


def test_voice_manager_is_the_private_manager_or_none(synth):
	manager = object()
	synth.synth._voiceManager = manager
	assert synth.synth.voiceManager is manager
	synth.synth._voiceManager = None
	assert synth.synth.voiceManager is None


def test_refresh_unregisters_for_detection_after_nvda(synth):
	synth.detection.timing = "after"
	synth.synth.uwv = True
	synth.synth.refreshLanguageDetection()
	assert [call[0] for call in synth.calls] == ["unregister"]


def test_setting_uwv_refreshes_language_detection(synth, monkeypatch):
	# NVDA's AutoPropertyObject maps uwv to _get_uwv; the exec harness has no such metaclass.
	monkeypatch.setattr(type(synth.synth), "uwv", property(lambda self: self._get_uwv()), raising=False)
	synth.synth._set_uwv(False)
	assert synth.synth.uwv is False
	assert synth.calls == [("unregister", synth.handler)]


def test_a_timing_change_refreshes_language_detection(synth):
	synth.synth.uwv = True
	synth.synth._onDetectionSettings(object(), frozenset({"timing"}))
	assert [call[0] for call in synth.calls] == ["register"]


@pytest.fixture
def nvda_filter(synth, monkeypatch):
	"""The synth and the real stage table over one of NVDA's own filters."""
	registry = load_pipeline_module(monkeypatch, punctuation_settings(0))[0].registry
	speech_filter = nvda_extension_points(monkeypatch, StubModules(monkeypatch)).Filter()
	monkeypatch.setattr(registry, "filter_speechSequence", speech_filter)
	for name in ("install", "uninstall"):
		monkeypatch.setattr(registry.speechDictionary, name, lambda: None)
	hooks = synth.synth.refreshLanguageDetection.__globals__
	monkeypatch.setitem(hooks, "filter_speechSequence", speech_filter)
	synth.synth.uwv = True
	synth.synth.addDetectedLanguageCommands = detect = lambda sequence: sequence
	stages = [stage.handler for stage in registry.STAGES]
	return types.SimpleNamespace(filter=speech_filter, registry=registry, detect=detect, stages=stages)


def test_profile_switches_leave_another_add_ons_filter_in_front(synth, nvda_filter):
	nvda_filter.registry.register_stages()
	other = lambda sequence: sequence
	nvda_filter.filter.register(other)
	nvda_filter.filter.moveToEnd(other, False)
	for timing in ("before", "before", "after", "before"):
		synth.detection.timing = timing
		synth.synth.refreshLanguageDetection()  # As each load of the settings does.
		detection = [nvda_filter.detect] if timing == "before" else []
		assert list(nvda_filter.filter.handlers) == [other, *nvda_filter.stages, *detection]


def test_detection_runs_after_the_stages_registered_later(synth, nvda_filter):
	synth.synth.refreshLanguageDetection()
	nvda_filter.registry.register_stages()
	assert list(nvda_filter.filter.handlers) == [*nvda_filter.stages, nvda_filter.detect]


def test_other_detection_changes_leave_the_filter_order_alone(synth):
	synth.synth.uwv = True
	synth.synth._onDetectionSettings(object(), frozenset({"script_language"}))
	assert synth.calls == []
