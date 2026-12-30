"""Engine adapters for the shared segment contract tests.

Each adapter loads one real outer engine wrapper with that engine's existing
fakes. After ``open`` the fakes hold every segment before its final playback
barrier; only ``complete`` lets the current segment finish. Runtime access
stays here so later phases only need to update the adapters.
"""

import os.path
import sys

from espeak_drain_harness import finish as finish_espeak, load_espeak
from onecore_drain_harness import in_thread, load_onecore
from sapi5_drain_harness import load_sapi5
from waiting import WAIT_TIMEOUT


def fresh_lifecycle_module(monkeypatch):
	# Each loader reloads runtime models; reload the coordinator too so its
	# event enum belongs to that same runtime copy.
	monkeypatch.delitem(sys.modules, "synthDrivers.WorldVoice.runtime._segmentLifecycle", raising=False)
	monkeypatch.delitem(sys.modules, "synthDrivers.WorldVoice.runtime.segmentHost", raising=False)


def nvda_driver_folders(adapter):
	"""The folders the NVDA drivers under an opened eSpeak, OneCore or SAPI5 wrapper were read from.

	For a release, nvda_releases.py compiles the source as release-<version>/synthDrivers/<name>.py.
	"""
	functions = [adapter.env.base.SynthDriver.__init__]
	if adapter.engine == "Espeak":
		functions.append(adapter.env.inner.initialize)
	return {os.path.dirname(function.__code__.co_filename) for function in functions}


class EngineAdapter:
	engine = ""
	# (audio mode, whether drain is supported in it): the engine contract checks each of them.
	audio_modes = (("default", True),)
	# What pause() does after terminate(): None when it returns, or the error it raises. One behaviour
	# for all would change a shutdown race, so each engine keeps its own, and a change is deliberate.
	pause_after_terminate = None
	# The NVDA release whose drivers open() runs; None for the default of nvda_releases.py.
	release = None

	@property
	def display_name(self):
		"""The name a terminated driver gives in its error."""
		return self.engine

	@property
	def outer(self):
		"""The module of the outer layer."""
		return self.env.outer

	def bind(self, env, core):
		self.env = env
		self.core = core
		self.models = env.rt.models
		self.EventKind = env.rt.models.EventKind
		self.PlaybackContext = env.rt.models.PlaybackContext

	def new_token(self):
		return self.env.scheduler.CancellationToken()

	def speak(self, commands, token, context, sink):
		self.core.speak_segment(commands, token, context=context, on_event=sink)

	def terminate(self):
		self.core.terminate()

	def on_delivery_thread(self):
		return self.core._segmentHost.on_delivery_thread()

	def speak_ordinary(self, commands):
		self.core.speak(commands)

	def complete_ordinary(self):
		"""Let ordinary speech queued by speak_ordinary finish."""
		self.complete()

	def _player(self):
		return self.env.player

	def _wave_player(self):
		"""NVDA's WavePlayer, when _player gives something around it."""
		return self._player()

	def fail_next_stop(self, error=None):
		"""Make a player of the engine fail its next stop() once.

		With an error, NVDA's WavePlayer raises it, below the LeasedPlayer. Without one, it is what _player
		gives: where that is something around the WavePlayer, the engine itself has to notice the failure.
		"""
		player = self._player() if error is None else self._wave_player()
		original = player.stop
		failures = [error or OSError("player stop failed")]

		def stop(*args, **kwargs):
			if failures:
				raise failures.pop()
			return original(*args, **kwargs)

		player.stop = stop

	def fail_next_pause(self, error):
		"""Make the engine's real player raise error once from pause(); return the switches it gets."""
		player = self._wave_player()
		original = player.pause
		failures, switches = [error], []

		def pause(switch):
			switches.append(switch)
			if failures:
				raise failures.pop()
			return original(switch)

		player.pause = pause
		return switches


class EspeakAdapter(EngineAdapter):
	engine = "Espeak"
	display_name = "eSpeak"
	audio_modes = (("default", True), ("legacy", True), ("unknown", True))
	# From NVDA's _espeak.pause on the player that terminate set to None.
	pause_after_terminate = AttributeError

	def open(self, monkeypatch, tmp_path):
		fresh_lifecycle_module(monkeypatch)
		env = load_espeak(monkeypatch, tmp_path, release=self.release)
		self.bind(env, env.driver)

	def complete(self):
		self.env.native.wait_calls(1)
		self.env.player.idle_release.set()
		self.env.native.release()

	def native_call_count(self):
		return len(self.env.native.calls)

	def close(self):
		finish_espeak(self.env)


class SAPI5Adapter(EngineAdapter):
	engine = "SAPI5"
	audio_modes = (("wasapi", True), ("legacy", False), ("unknown", False))

	def open(self, monkeypatch, tmp_path):
		fresh_lifecycle_module(monkeypatch)
		env = load_sapi5(monkeypatch, release=self.release)
		self.bind(env, env.driver)

	def complete(self):
		self.env.native.wait_calls(1)
		self.env.native.end(self.env.native.calls[-1][0])
		self.env.player.idle_release.set()

	def native_call_count(self):
		return len(self.env.native.calls)

	def close(self):
		for player in self.env.players:
			player.feed_release.set()
			player.idle_release.set()
			player.stop_error = None
		for native in self.env.natives:
			native.purge_error = None
		self.core.terminate()


class OneCoreAdapter(EngineAdapter):
	engine = "OneCore"
	audio_modes = (("default", True),)

	def open(self, monkeypatch, tmp_path):
		fresh_lifecycle_module(monkeypatch)
		env = load_onecore(monkeypatch, release=self.release)
		self.bind(env, env.driver)

	def complete(self):
		self.env.native.wait_calls(1)
		response = in_thread(lambda: self.env.native.respond(frames=8, markers=""))
		assert response.done.wait(WAIT_TIMEOUT), "OneCore callback did not return"
		assert response.errors == []
		self.env.player.sync_release.set()

	def native_call_count(self):
		return len(self.env.native.calls)

	def complete_ordinary(self):
		# Legacy OneCore speech syncs and idles the player inside its callback.
		self.env.player.sync_release.set()
		self.complete()

	def close(self):
		self.env.player.feed_release.set()
		self.env.player.sync_release.set()
		self.core.terminate()
