"""Public driver hooks the settings panels use instead of private members."""

import types

import pytest
from pipeline_harness import (
	auto_properties,
	load_pipeline_module,
	load_synth,
	punctuation_settings,
	registered_pipeline,
)


@pytest.fixture
def synth(monkeypatch):
	# Timing lives only behind the detection settings service, never in the config the class sees.
	conf = {"WorldVoice": {"pipeline": {}}}
	synth_class, _ = load_synth(monkeypatch, conf)
	detection = types.SimpleNamespace(timing="before")
	monkeypatch.setitem(
		synth_class.speak.__globals__,
		"detection_settings",
		types.SimpleNamespace(
			get=lambda: types.SimpleNamespace(timing=detection.timing),
		),
	)
	instance = object.__new__(synth_class)
	instance._detectLanguages = lambda sequence: ["detected", *sequence]
	return types.SimpleNamespace(synth=instance, detection=detection)


def test_voice_manager_is_the_private_manager_or_none(synth):
	manager = object()
	synth.synth._voiceManager = manager
	assert synth.synth.voiceManager is manager
	synth.synth._voiceManager = None
	assert synth.synth.voiceManager is None


def test_detection_before_nvda_reads_uwv_and_the_timing_at_each_call(synth):
	sequence = ["text"]
	for uwv, timing in [
		(True, "before"),
		(True, "after"),
		(False, "before"),
		(True, "before"),
		(False, "after"),
	]:
		synth.synth.uwv, synth.detection.timing = uwv, timing
		result = synth.synth._detectBeforeNvda(sequence)
		if uwv and timing == "before":
			assert result == ["detected", "text"]
		else:
			assert result is sequence


def test_without_uwv_the_detection_filter_changes_nothing(synth, monkeypatch):
	# Before the first load of the settings uwv has to stay missing: NVDA stores the default, on, only
	# for a missing setting.
	auto_properties(monkeypatch, type(synth.synth), "uwv")
	sequence = ["text"]
	assert synth.synth._detectBeforeNvda(sequence) is sequence
	assert "_uwv" not in vars(synth.synth)


@pytest.fixture
def nvda_filter(synth, monkeypatch):
	"""The synth and the real stage table over one of NVDA's own filters."""
	module, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))
	speech_filter = registered_pipeline(monkeypatch, module)
	stages = list(speech_filter.handlers)
	module.unregister_stages()
	synth.synth.uwv = True
	monkeypatch.setitem(type(synth.synth).speak.__globals__, "originalSpeech", module.originalSpeech)
	return types.SimpleNamespace(filter=speech_filter, registry=module.registry, stages=stages)


def test_a_timing_change_moves_no_filter(synth, nvda_filter):
	detect = synth.synth._detectBeforeNvda
	nvda_filter.filter.register(detect)
	nvda_filter.registry.register_stages()
	other = lambda sequence: ["other", *sequence]
	nvda_filter.filter.register(other)
	nvda_filter.filter.moveToEnd(other, False)
	for timing in ("before", "before", "after", "before"):
		synth.detection.timing = timing
		detected = ["detected"] if timing == "before" else []
		assert nvda_filter.filter.apply(["text"]) == [*detected, "other", "text"]
		assert list(nvda_filter.filter.handlers) == [other, *nvda_filter.stages, detect]


def test_detection_runs_after_the_stages_registered_later(synth, nvda_filter):
	# WorldVoice registers detection first and the stages last.
	detect = synth.synth._detectBeforeNvda
	nvda_filter.filter.register(detect)
	nvda_filter.registry.register_stages()
	assert list(nvda_filter.filter.handlers) == [*nvda_filter.stages, detect]


@pytest.mark.parametrize("timing", ["before", "after"])
def test_handlers_of_pre_speech_get_the_text_before_detection(synth, nvda_filter, timing):
	heard = []
	speech = nvda_filter.registry.originalSpeech.speech.speech
	speech.pre_speech = types.SimpleNamespace(notify=lambda speechSequence: heard.append(speechSequence))
	synth.detection.timing = timing
	detect = synth.synth._detectBeforeNvda
	nvda_filter.filter.register(detect)
	nvda_filter.registry.register_stages()
	passed = nvda_filter.filter.apply(["text"])
	assert passed == (["detected", "text"] if timing == "before" else ["text"])
	speech.pre_speech.notify(speechSequence=passed)
	assert heard == [["text"]]
