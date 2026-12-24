"""How the audio of VE and Cerence reaches the player, and how their worker thread lives.

Every block passes Sonic, also at normal speed, and is fed in pieces large enough to play without gaps. A
FakeSonic turns every byte over, so a test can tell what passed it.
"""

import gc
import sys
import threading
import weakref

import pytest
from runtime_harness import live_operations, segment_host, segment_lifecycle
from waiting import HOLD_TIMEOUT, WAIT_TIMEOUT, eventually
from worldvoice_cancel_wrapper_harness import (
	ADDON_SONIC,
	NVDA_SONIC,
	Token,
	background_idle,
	emit,
	end_process,
	install_sonic,
	load_usable_engine,
	native_message,
	queued_begins,
	real_player,
	set_and_wait,
	speak_and_wait,
	through_sonic,
)

FEED_SIZE = 8192


@pytest.fixture
def before():
	"""The threads that ran before the engine was opened."""
	return set(threading.enumerate())


@pytest.fixture(params=["VE", "Cerence"])
def env(request, monkeypatch, before):
	env = load_usable_engine(monkeypatch, request.param)
	env.core = env.new_core()
	yield env
	env.core.terminate()


def problems(env):
	return [entry for entry in env.logged if entry[0] in ("warning", "error")]


@pytest.mark.parametrize(
	("nvda", "used", "other"),
	[(2024, ADDON_SONIC, NVDA_SONIC), (2025, NVDA_SONIC, ADDON_SONIC), (2026, NVDA_SONIC, ADDON_SONIC)],
)
def test_speech_at_normal_speed_passes_the_sonic_of_this_nvda(env, monkeypatch, nvda, used, other):
	streams = {name: install_sonic(monkeypatch, name) for name in (used, other)}
	monkeypatch.setattr(sys.modules["buildVersion"], "version_year", nvda)
	env.audio = [b"\x01\x02" * 8]
	speak_and_wait(env.core, "first")
	speak_and_wait(env.core, "second")
	# Each text has a stream of its own, so none starts with the rest of another.
	assert [(stream.format, stream.speeds) for stream in streams[used]] == [((22050, 1), [1.0])] * 2
	assert streams[other] == []
	assert real_player(env.core).fed == [through_sonic(env.audio[0])] * 2
	assert problems(env) == []


def test_audio_is_fed_in_large_blocks_and_the_tail_at_the_end(env, monkeypatch):
	install_sonic(monkeypatch)
	env.audio = [bytes((number * 31 + place) % 251 for place in range(3000)) for number in range(10)]
	fed_before_the_end = []

	def native(instance, text):
		for block in env.audio:
			emit(env, instance, payload=block, end=False)
		fed_before_the_end.extend(real_player(env.core).fed)
		end_process(env, instance)

	monkeypatch.setattr(env.native, "processText2Speech", native)
	speak_and_wait(env.core, "long text")
	fed = real_player(env.core).fed
	assert b"".join(fed) == through_sonic(b"".join(env.audio))
	# The user hears long text while the engine still speaks it.
	assert len(fed_before_the_end) == 3
	assert fed[:-1] == fed_before_the_end
	assert all(FEED_SIZE <= len(block) < FEED_SIZE + 3000 for block in fed_before_the_end)


def test_a_boosted_rate_is_heard_in_the_text_being_spoken(env, monkeypatch):
	streams = install_sonic(monkeypatch)
	core = env.core
	set_and_wait(core, "rateBoost", True)
	set_and_wait(core, "rate", 50)

	def native(instance, text):
		emit(env, instance, end=False)
		# The worker is busy here, so a value that waits in its queue would come after the text.
		core.rate = 100
		emit(env, instance, end=False)
		core.rateBoost = False
		emit(env, instance, end=False)
		end_process(env, instance)

	monkeypatch.setattr(env.native, "processText2Speech", native)
	speak_and_wait(core, "long text")
	assert [stream.speeds for stream in streams] == [[3.25, 6.0, 1.0]]


def test_cancelled_speech_leaves_no_audio_for_the_next(env, monkeypatch):
	streams = install_sonic(monkeypatch)
	core, types = env.core, env.types
	set_and_wait(core, "rateBoost", True)
	set_and_wait(core, "rate", 50)
	results = []

	def native(instance, text):
		emit(env, instance, payload=b"\x01\x02" * 100, end=False)
		if text == "old":
			core.cancel()
			results.extend(emit(env, instance, payload=b"\x03\x04" * 100, end=False))
		end_process(env, instance)

	monkeypatch.setattr(env.native, "processText2Speech", native)
	speak_and_wait(core, "old")
	assert results == [types.NUAN_E_TTS_USERSTOP]
	assert real_player(core).fed == []
	speak_and_wait(core, "new")
	assert real_player(core).fed == [through_sonic(b"\x01\x02" * 100)]
	assert [stream.speeds for stream in streams] == [[3.25], [3.25]]
	assert problems(env) == []


def test_without_sonic_the_engines_own_audio_is_played(env, monkeypatch):
	monkeypatch.setitem(sys.modules, ADDON_SONIC, None)
	env.audio = [b"\x01\x02" * 8, b"\x03\x04" * 8]
	set_and_wait(env.core, "rateBoost", True)
	speak_and_wait(env.core, "first")
	speak_and_wait(env.core, "second")
	assert real_player(env.core).fed == env.audio * 2
	((level, (message, *_), options),) = problems(env)
	assert level == "warning"
	assert "Sonic" in message
	assert options == {"exc_info": True}


def test_cancel_drops_the_running_and_the_waiting_speech(env, monkeypatch):
	install_sonic(monkeypatch)
	entered, release, events = threading.Event(), threading.Event(), []

	def native(instance, text):
		env.spoken.append(text)
		if text == "one":
			entered.set()
			assert release.wait(HOLD_TIMEOUT)
		emit(env, instance, payload=text.encode() * 2)

	def speak_segment(number, text):
		context = env.rt.models.PlaybackContext(object(), number)
		env.core.speak_segment((text,), Token(), context=context, on_event=events.append)

	monkeypatch.setattr(env.native, "processText2Speech", native)
	speak_segment(1, "one")
	try:
		assert entered.wait(WAIT_TIMEOUT)
		# Later segments wait in the lifecycle, and speech without a segment in the worker's queue.
		speak_segment(2, "two")
		speak_segment(3, "three")
		env.core.speak(("ordinary",))
		assert len(live_operations(segment_lifecycle(segment_host(env.core)))) == 3
		assert len(queued_begins(env.core)) == 1
		env.core.cancel()
		speak_segment(4, "four")
	finally:
		release.set()
	eventually(lambda: events and background_idle(env.core))
	assert env.spoken == ["one", "four"]
	assert [(event.segment_id, event.kind) for event in events] == [
		(4, env.rt.models.EventKind.SEGMENT_DRAINED),
	]
	assert real_player(env.core).fed == [through_sonic(b"four" * 2)]
	assert problems(env) == []


def test_the_engine_ends_with_all_its_threads(env, monkeypatch, before):
	workers = []

	def native(instance, text):
		workers.append(threading.current_thread())
		end_process(env, instance)

	monkeypatch.setattr(env.native, "processText2Speech", native)
	speak_and_wait(env.core, "text")
	started = set(threading.enumerate()) - before
	# A thread that is no daemon would keep NVDA from quitting if the engine hangs. How it was made
	# one matters too: Thread.setDaemon is deprecated, and pyproject.toml makes that an error.
	assert set(workers) <= started
	assert len(workers) == 1
	assert all(thread.daemon for thread in started)
	env.core.terminate()
	env.core.terminate()
	eventually(lambda: not set(threading.enumerate()) - before)
	assert env.closed == [1, "library"]
	assert real_player(env.core).closes == 1
	assert problems(env) == []


def test_an_ended_engine_is_not_kept(env):
	speak_and_wait(env.core, "text")
	env.core.terminate()
	ended = weakref.ref(env.core)
	env.core = env.new_core()

	def gone():
		gc.collect()
		return ended() is None

	# The native callback is kept for good (_RETAINED_CALLBACKS); it must not keep the engine with it.
	eventually(gone)


def test_an_ended_engine_leaves_the_library_a_harmless_callback(env):
	speak_and_wait(env.core, "text")
	_voice, instance, callback = env.opened.pop()
	kept, player = weakref.ref(callback), weakref.ref(real_player(env.core))
	env.core.terminate()
	env.core = env.new_core()
	del callback

	def player_gone():
		gc.collect()
		return player() is None

	eventually(player_gone)
	# The library may still hold its address: freed memory there would crash NVDA.
	late = kept()
	assert late is not None
	message = native_message(env.types, env.types.VE_MSG_ENDPROCESS, env.types.VE_OUTDATA())
	assert late(instance, None, message) == env.types.NUAN_E_TTS_USERSTOP
