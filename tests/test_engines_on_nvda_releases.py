"""WorldVoice's eSpeak, OneCore and SAPI5 wrappers over the drivers of each NVDA release they support.

Small checks for each release. nvda_releases.py says how to run the full engine tests on one.
"""

from types import SimpleNamespace

import pytest
from engine_contract import Events, fresh_policies
from engine_contract_harness import EspeakAdapter, OneCoreAdapter, SAPI5Adapter, nvda_driver_folders
from nvda_releases import wrapper_releases
from waiting import eventually

CASES = [
	(adapter, release)
	for adapter in (EspeakAdapter, OneCoreAdapter, SAPI5Adapter)
	for release in wrapper_releases(adapter.engine)
]


@pytest.fixture(params=CASES, ids=[f"{adapter.engine}-{release}" for adapter, release in CASES])
def engine(request, monkeypatch, tmp_path):
	adapter_class, release = request.param
	adapter = adapter_class()
	adapter.release = release
	adapter.open(monkeypatch, tmp_path)
	yield adapter
	adapter.close()


def test_the_drivers_are_those_of_the_release(engine):
	# The other checks pass on any release, so they would not notice a wrong one.
	assert nvda_driver_folders(engine) == {f"release-{engine.release}/synthDrivers"}


def test_the_wrapper_is_ready(engine):
	voice = engine.outer.Voice
	assert voice.ready() is True
	assert voice.synthDriverClass is engine.outer.SynthDriver


def test_drain_is_selected_without_a_warning(engine, monkeypatch):
	warnings = []
	policy = fresh_policies(monkeypatch).CompletionPolicy(
		nvdaVersion=engine.release,
		logger=SimpleNamespace(warning=lambda message, *args: warnings.append(message % args)),
	)
	contract = policy.select(engine.outer.Voice, engine.core)
	assert warnings == []
	assert contract.mode.name == "DRAIN"


def test_a_segment_ends_and_a_cancelled_one_does_not(engine):
	def speak(segment):
		calls, token, events = engine.native_call_count(), engine.new_token(), Events(engine)
		engine.speak(("hello",), token, engine.PlaybackContext(object(), segment), events.append)
		eventually(lambda: engine.native_call_count() > calls, message="nothing reached the native engine")
		return token, events

	_, first = speak(1)
	engine.complete()
	assert first.wait_one().kind is engine.EventKind.SEGMENT_DRAINED
	token, cancelled = speak(2)
	token.cancel()
	engine.core.cancel()
	engine.complete()
	_, third = speak(3)
	engine.complete()
	assert third.wait_one().kind is engine.EventKind.SEGMENT_DRAINED
	assert cancelled == []
