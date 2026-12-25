"""An RHVoice constructor that raises releases what it built and re-raises.

As test_wrapper_init_cleanup.py: once the inner constructor has returned, the inner driver is terminated,
and always the segment delivery thread. A failing release step is logged and the rest still run.
"""

import pytest
from init_cleanup_harness import (
	Boom,
	assert_host_released,
	assert_one_cleanup_error_logged,
	fresh_runtime,
	record_cleanup,
)
from rhvoice_drain_harness import NativeFunction as RHVoiceFunction, finish as finish_rhvoice, load_rhvoice


@pytest.fixture
def rhvoice(monkeypatch, tmp_path):
	fresh_runtime(monkeypatch)
	env = load_rhvoice(monkeypatch, tmp_path)
	finish_rhvoice(env)
	record = record_cleanup(monkeypatch, env.outer)
	record.threads, record.players = [], []

	class RecordingThread(env.inner.TTSThread):
		def __init__(self, queue):
			super().__init__(queue)
			record.threads.append(self)

		def join(self, *args, **kwargs):
			record.calls.append("thread")
			return super().join(*args, **kwargs)

	class RecordingPlayer(env.inner.AudioPlayer):
		def __init__(self, *args):
			super().__init__(*args)
			record.players.append(self)

		def close(self):
			record.calls.append("player")
			super().close()

	def deleteEngine(engine):
		record.calls.append("engine")

	monkeypatch.setattr(env.inner, "TTSThread", RecordingThread)
	monkeypatch.setattr(env.inner, "AudioPlayer", RecordingPlayer)
	env.native.RHVoice_delete_tts_engine = RHVoiceFunction(deleteEngine)
	return env, record


def _fail_rhvoice_player_lookup_once(monkeypatch, env):
	# The wrapper's first step after the inner constructor; later lookups (cancel) still work.
	original = env.outer._RHVoiceInner.player
	failed = []

	def player(inner):
		if not failed:
			failed.append(True)
			raise Boom("player lookup failed")
		return original.fget(inner)

	monkeypatch.setattr(env.outer._RHVoiceInner, "player", property(player))


def test_rhvoice_a_failing_inner_constructor_releases_the_host(rhvoice):
	env, record = rhvoice
	env.native.RHVoice_new_tts_engine = RHVoiceFunction(lambda params: 0)
	with pytest.raises(RuntimeError, match="RHVoice: initialization error"):
		env.outer.SynthDriver()
	assert_host_released(record)
	assert record.threads == []
	assert record.calls == ["host"]


def test_rhvoice_a_failing_step_after_the_inner_constructor_terminates_the_inner_and_host(
	rhvoice,
	monkeypatch,
):
	env, record = rhvoice
	_fail_rhvoice_player_lookup_once(monkeypatch, env)
	with pytest.raises(Boom, match="player lookup failed"):
		env.outer.SynthDriver()
	assert_host_released(record)
	(thread,) = record.threads
	assert not thread.is_alive()
	assert record.calls == ["thread", "player", "engine", "host"]
	assert record.logged == []


def test_rhvoice_a_failing_cleanup_step_is_logged_and_the_host_still_released(rhvoice, monkeypatch):
	env, record = rhvoice

	def deleteEngine(engine):
		record.calls.append("engine")
		raise RuntimeError("delete failed")

	env.native.RHVoice_delete_tts_engine = RHVoiceFunction(deleteEngine)
	_fail_rhvoice_player_lookup_once(monkeypatch, env)
	with pytest.raises(Boom, match="player lookup failed"):
		env.outer.SynthDriver()
	assert_host_released(record)
	assert record.calls == ["thread", "player", "engine", "host"]
	assert_one_cleanup_error_logged(record, "RHVoice")
