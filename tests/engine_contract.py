"""What WorldVoice asks of every engine wrapper, tested once for all of them.

Each repository runs these tests for its own engines: a test module imports them with
``from engine_contract import *`` and gives the fixture engine, an opened EngineAdapter
(engine_contract_harness.py). WorldVoice-engines does so for the engines it keeps.
"""

import importlib
import sys
from pathlib import Path
from threading import Condition, Thread, get_ident
from types import ModuleType, SimpleNamespace

import pytest
from runtime_harness import lifecycle_hooks, pending_records, segment_host, segment_lifecycle
from waiting import WAIT_TIMEOUT, eventually, stays_false


class Events(list):
	def __init__(self, adapter):
		super().__init__()
		self.condition = Condition()
		self.threads = []
		self.on_delivery_thread = []
		self._adapter = adapter

	def append(self, event):
		on_delivery_thread = self._adapter.on_delivery_thread()
		with self.condition:
			super().append(event)
			self.threads.append(get_ident())
			self.on_delivery_thread.append(on_delivery_thread)
			self.condition.notify_all()

	def wait_one(self, timeout=WAIT_TIMEOUT):
		eventually(lambda: bool(self), timeout, message="no terminal event delivered")
		# A duplicate delivered shortly after the first event must still be caught.
		stays_false(
			self.condition,
			lambda: len(self) > 1,
			message=lambda: f"expected one terminal event, got {list(self)}",
		)
		return self[0]


def _start_speak(adapter, token, context, events):
	errors = []

	def run():
		try:
			adapter.speak(("hello",), token, context, events.append)
		except Exception as error:  # noqa: BLE001 - the test reports any caller-thread failure
			errors.append(error)

	thread = Thread(target=run, name="contract caller", daemon=True)
	thread.start()
	return thread, errors


def test_segment_after_terminate_fails_once_without_native_call(engine):
	engine.terminate()
	context = engine.PlaybackContext(object(), 19)
	events = Events(engine)
	caller, errors = _start_speak(engine, engine.new_token(), context, events)

	event = events.wait_one()
	caller.join(WAIT_TIMEOUT)

	assert not caller.is_alive() and errors == []
	assert event.kind is engine.EventKind.SEGMENT_FAILED
	assert event.source_id is context.source_id
	assert event.segment_id == 19
	assert str(event.error) == f"{engine.display_name} driver has terminated"
	assert events.on_delivery_thread == [True]
	assert events.threads[0] != caller.ident
	assert engine.native_call_count() == 0


def test_cancelled_token_never_reaches_native_or_sink(engine):
	token = engine.new_token()
	token.cancel()
	events = Events(engine)
	caller, errors = _start_speak(engine, token, engine.PlaybackContext(object(), 21), events)

	caller.join(WAIT_TIMEOUT)
	stays_false(events.condition, lambda: bool(events), message=lambda: f"unexpected events {list(events)}")
	assert not caller.is_alive() and errors == []
	assert engine.native_call_count() == 0


def test_speak_segment_returns_before_delivery(engine):
	context = engine.PlaybackContext(object(), 23)
	events = Events(engine)
	caller, errors = _start_speak(engine, engine.new_token(), context, events)

	caller.join(WAIT_TIMEOUT)
	returned_early = not caller.is_alive()
	delivered_early = list(events)
	engine.complete()
	event = events.wait_one()
	caller.join(WAIT_TIMEOUT)

	assert delivered_early == []
	assert errors == []
	assert event.kind is engine.EventKind.SEGMENT_DRAINED
	assert event.source_id is context.source_id
	assert event.segment_id == 23
	assert events.on_delivery_thread == [True]
	assert events.threads[0] != caller.ident
	# Checked last so every other assertion still applies when speak_segment blocks (refactor.md C3).
	assert returned_early, "speak_segment did not return before the segment completed"


def test_every_core_speaks_segments_through_the_shared_mixin(engine):
	# Nothing in a loaded wrapper's MRO shadows the shared entry (a parent driver gaining one would).
	core = type(engine.core)
	assert core.speak_segment is sys.modules[core.__module__].SegmentHostSpeaker.speak_segment


def test_ordinary_speak_after_terminate_raises(engine):
	engine.terminate()
	calls = engine.native_call_count()
	with pytest.raises(RuntimeError, match="driver has terminated"):
		engine.speak_ordinary(("hello",))
	assert engine.native_call_count() == calls


def test_pause_after_terminate_keeps_each_engine_behaviour(engine):
	engine.terminate()
	expected = engine.pause_after_terminate
	if expected is None:
		assert engine.core.pause(True) is None
	elif expected is RuntimeError:
		with pytest.raises(RuntimeError, match=f"^{engine.engine} driver has terminated$"):
			engine.core.pause(True)
	else:
		with pytest.raises(expected):
			engine.core.pause(True)


def test_segment_after_player_stop_failure_fails(engine):
	engine.fail_next_stop()
	# Cancel reports the failed stop to its caller, and the failure stays latched.
	with pytest.raises(OSError, match="^player stop failed$"):
		engine.core.cancel()
	native_calls = engine.native_call_count()
	context = engine.PlaybackContext(object(), 25)
	events = Events(engine)
	caller, errors = _start_speak(engine, engine.new_token(), context, events)

	event = events.wait_one()
	caller.join(WAIT_TIMEOUT)

	assert not caller.is_alive() and errors == []
	assert event.kind is engine.EventKind.SEGMENT_FAILED
	assert event.source_id is context.source_id
	assert event.segment_id == 25
	assert events.on_delivery_thread == [True]
	assert events.threads[0] != caller.ident
	# Failed because of the latched stop failure, not for another reason.
	assert str(event.error) == "player stop failed"
	assert engine.native_call_count() == native_calls


def test_segment_after_a_cancel_whose_stop_is_refused_once_drains(engine):
	# NVDA 2024.2 to 2025.1 cannot stop its player while another thread writes to the device:
	# AUDCLNT_E_BUFFER_OPERATION_PENDING (0x8889000B).
	def speak(segment):
		calls, token, events = engine.native_call_count(), engine.new_token(), Events(engine)
		engine.speak(("hello",), token, engine.PlaybackContext(object(), segment), events.append)
		eventually(lambda: engine.native_call_count() > calls, message="nothing reached the native engine")
		return token, events

	token, cancelled = speak(25)
	error = OSError("the device is being written to")
	error.winerror = -2004287477
	engine.fail_next_stop(error)
	token.cancel()
	engine.core.cancel()
	engine.complete()
	_, events = speak(26)
	engine.complete()

	assert events.wait_one().kind is engine.EventKind.SEGMENT_DRAINED
	assert cancelled == []
	assert segment_host(engine.core).control_error is None


@pytest.mark.parametrize("switch", [True, False])
def test_segment_after_a_failed_pause_or_resume_drains(engine, switch):
	if not switch:
		engine.core.pause(True)
	error = OSError("player pause failed")
	engine.fail_next_pause(error)
	with pytest.raises(OSError) as raised:
		engine.core.pause(switch)
	assert raised.value is error
	# The user goes on with a key: NVDA cancels.
	engine.core.cancel()
	events = Events(engine)
	caller, errors = _start_speak(engine, engine.new_token(), engine.PlaybackContext(object(), 27), events)
	caller.join(WAIT_TIMEOUT)
	engine.complete()

	assert events.wait_one().kind is engine.EventKind.SEGMENT_DRAINED
	assert errors == []


def test_a_resume_that_finds_the_player_playing_succeeds(engine):
	# NVDA's player ignores a pause before the first audio, so the resume finds it playing:
	# AUDCLNT_E_NOT_STOPPED (0x88890005).
	engine.core.pause(True)
	error = OSError("already playing")
	error.winerror = -2004287483
	switches = engine.fail_next_pause(error)
	engine.core.pause(False)
	assert switches == [False, True, False]


def test_segment_after_ordinary_speech_drains(engine):
	# A direct caller may speak ordinary speech and then a segment on one core; every engine runs
	# the segment after it. Production never mixes the two on one core: the engine adapter's
	# completion contract is fixed before it speaks (bridge/engineAdapter.py configureCompletion).
	engine.speak_ordinary(("first",))
	engine.complete_ordinary()
	ordinary_calls = engine.native_call_count()
	context = engine.PlaybackContext(object(), 27)
	events = Events(engine)
	caller, errors = _start_speak(engine, engine.new_token(), context, events)
	eventually(
		lambda: engine.native_call_count() > ordinary_calls,
		message="the segment never reached native synthesis",
	)
	engine.complete()
	event = events.wait_one()
	caller.join(WAIT_TIMEOUT)
	assert not caller.is_alive() and errors == []
	assert event.kind is engine.EventKind.SEGMENT_DRAINED
	assert event.segment_id == 27


def fresh_policies(monkeypatch):
	monkeypatch.delitem(sys.modules, "synthDrivers.WorldVoice.bridge.completionPolicies", raising=False)
	return importlib.import_module("synthDrivers.WorldVoice.bridge.completionPolicies")


def real_completion_selector(policies, warnings, *, version="2026.1"):
	"""The driver's selector: CompletionPolicy.select with NVDA's version and logger."""
	policy = policies.CompletionPolicy()
	policy.nvdaVersion = version
	policy._logger = SimpleNamespace(warning=lambda *args: warnings.append(args))
	return policy.select


def test_the_drain_profile_uses_the_shared_lifecycle(engine, monkeypatch):
	"""The actual opened outer core must select DRAIN before any segment starts."""
	outer, core = engine.outer, engine.core
	policies = fresh_policies(monkeypatch)
	modes = engine.models.CompletionMode
	assert outer.Voice.synthDriverClass is type(core)
	assert outer.Voice.drainProfile is not None
	# The host owns the lifecycle and implements its hooks.
	host = segment_host(core)
	assert isinstance(host, sys.modules["synthDrivers.WorldVoice.runtime.segmentHost"].SegmentHost)
	assert lifecycle_hooks(segment_lifecycle(host)) is host
	policy = policies.CompletionPolicy()
	for audio_mode, expected in engine.audio_modes:
		contract, support = policy.contractFor(
			outer.Voice,
			core,
			nvdaVersion="2026.1",
			audioMode=audio_mode,
		)
		assert support.supported is expected and support.reason
		assert contract.mode is (modes.DRAIN if expected else modes.LEGACY_DONE)
		if expected:
			# Every wrapper's drain profile is enabled on unverified evidence.
			assert "unverified" in support.reason
			assert contract.index_range == policies.IndexRange(1, 9999)
	# The driver's own selector, with the audio mode the core reports; a fallback would log a warning.
	warnings = []
	selected = real_completion_selector(policies, warnings)(outer.Voice, core)
	assert selected.mode is modes.DRAIN
	assert selected.index_range is not None
	assert warnings == []
	assert engine.native_call_count() == 0


def test_with_drain_switched_off_ordinary_speech_is_done_once(engine, monkeypatch):
	"""With the hidden setting legacyDone, WorldVoice speaks through speak() and synthDoneSpeaking."""
	policy = fresh_policies(monkeypatch).CompletionPolicy(
		nvdaVersion="2026.1",
		logger=SimpleNamespace(warning=lambda *args: None),
		forceUnverifiedDrain=False,
	)
	assert policy.select(engine.outer.Voice, engine.core).mode is engine.models.CompletionMode.LEGACY_DONE
	# The modules of an engine may hold different stand-ins for NVDA's notification.
	notifications = {
		id(notification): notification
		for module in tuple(sys.modules.values())
		if (notification := getattr(module, "__dict__", {}).get("synthDoneSpeaking")) is not None
	}
	done, condition = [], Condition()
	for notification in notifications.values():
		monkeypatch.setattr(notification, "notify", lambda synth=None, **others: done.append(synth))

	engine.speak_ordinary(("hello",))
	engine.complete_ordinary()

	eventually(lambda: bool(done), message="speech was never done")
	stays_false(condition, lambda: len(done) > 1, message=lambda: f"done more than once: {done}")
	assert done == [engine.core]
	eventually(lambda: pending_records(segment_host(engine.core)) == (), message="the host kept the speech")


def fresh_discovery(monkeypatch):
	"""engineRegistry/discovery.py without the package __init__, which scans the disk through NVDA."""
	registry = "synthDrivers.WorldVoice.engineRegistry"
	package = ModuleType(registry)
	package.__path__ = [str(Path(sys.modules["synthDrivers.WorldVoice"].__path__[0]) / "engineRegistry")]
	monkeypatch.setitem(sys.modules, registry, package)
	monkeypatch.delitem(sys.modules, registry + ".discovery", raising=False)
	return importlib.import_module(registry + ".discovery")


def test_the_loaded_voice_passes_the_pre_rename_check(engine, monkeypatch):
	# Discovery skips a Voice that has a pre-rename contract name, inherited ones included (hasattr),
	# so the loaded class is checked the same way, not only the names its class body defines.
	try:
		discovery = fresh_discovery(monkeypatch)
		assert discovery._pre_rename_contract_names(engine.outer.Voice) == []
	finally:
		sys.modules.pop("synthDrivers.WorldVoice.engineRegistry.discovery", None)
