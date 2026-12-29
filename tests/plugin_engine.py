"""A small engine in the form of a WorldVoice plugin, for tests of the runtime around an engine.

It imports from WorldVoice only what engine packages import, by the full names a plugin has to use.
native.speak(voice, text) returns once the engine has spoken; its audio is one block, and the indexes of
a request follow that block.
"""

import queue
from threading import Condition, RLock, Thread
from types import SimpleNamespace

import nvwave
from logHandler import log
from speech.commands import IndexCommand
from synthDriverHandler import SynthDriver as BaseSynthDriver, synthDoneSpeaking, synthIndexReached
from synthDrivers.WorldVoice.driver import Voice as BaseVoice
from synthDrivers.WorldVoice.runtime.barriers import AUDIO_FED, PLAYED_OUT
from synthDrivers.WorldVoice.runtime.engineControl import ControlFaultPolicy, QueuedRecords
from synthDrivers.WorldVoice.runtime.playbackWork import (
	DrainProfile,
	runtime_profile,
	unverified_drain_support,
)
from synthDrivers.WorldVoice.runtime.segmentHost import (
	LeasedPlayer,
	NativeStrategy,
	SegmentHost,
	SegmentHostSpeaker,
)

native = SimpleNamespace(speak=lambda voice, text: None)


class _Player(LeasedPlayer):
	def __init__(self, driver, player):
		super().__init__(driver._segmentHost, player)
		self._driver = driver

	def _stop_failed(self, error):
		self._driver._controlFault.fail(error)


class _PluginStrategy(NativeStrategy):
	barriers = frozenset({AUDIO_FED, PLAYED_OUT})

	def __init__(self, driver):
		self._driver = driver

	def submit(self, host, record, commands):
		driver = self._driver
		with driver._condition:
			driver._queued.add(id(record), record)
		driver._tasks.put((record, commands, driver.voice))

	def stop_native(self, host, record):
		self.stop_player(host)

	def stop_player(self, host):
		self._driver._player.stop()


class SynthDriver(BaseSynthDriver, SegmentHostSpeaker):
	supportedSettings = tuple(SimpleNamespace(id=id) for id in ("voice", "rate", "pitch", "volume"))
	voice = "one"

	def __init__(self):
		self.availableVoices = {
			id: SimpleNamespace(id=id, displayName=id, language="en") for id in ("one", "two")
		}
		self._condition = Condition(RLock())
		self._queued = QueuedRecords()
		self._tasks = queue.Queue()
		self._segmentHost = SegmentHost("Plugin", _PluginStrategy(self))
		self._controlFault = ControlFaultPolicy(self._segmentHost, self._condition, self._queued.take_all)
		self._player = _Player(self, nvwave.WavePlayer())
		self._worker = Thread(target=self._work, name="plugin engine", daemon=True)
		self._worker.start()

	def get_segment_drain_support(self, *, nvda_version, audio_mode):
		return unverified_drain_support(runtime_profile("Plugin", nvda_version, audio_mode), "playback is")

	def _work(self):
		host = self._segmentHost
		while (task := self._tasks.get()) is not None:
			record, commands, voice = task
			with self._condition:
				self._queued.pop(id(record))
				if record.closed:
					continue  # cancel() already abandoned it.
				host.begin(record)
			try:
				if record.is_valid() and host.control_error is None:
					self._speak(record, commands, voice)
			except Exception as error:  # noqa: BLE001 - recorded on the record; the segment fails
				host.record_error(record, error)
			host.close(record)
			outcome = host.retire(record)
			if outcome is None:
				continue
			try:
				if not outcome.cancelled and not record.cancelled and not host.terminated:
					synthDoneSpeaking.notify(synth=self)
			except Exception:
				log.error("Plugin: reporting the end of speech failed", exc_info=True)
			finally:
				host.forget(record)

	def _speak(self, record, commands, voice):
		host = self._segmentHost
		text = "".join(command for command in commands if isinstance(command, str))
		if text.strip():
			native.speak(voice, text)
			if not record.is_valid():
				return
			self._player.feed(b"audio")
		for command in commands:
			if isinstance(command, IndexCommand) and record.is_valid():
				synthIndexReached.notify(synth=self, index=command.index)
		host.reach(record, AUDIO_FED)
		self._player.idle()  # reaches PLAYED_OUT

	def speak(self, commands):
		self._segmentHost.enqueue(commands)

	def cancel(self):
		host = self._segmentHost
		with host.admission():
			host.cancel()
			for record in self._queued.take_all():
				host.abandon(record)
			self._player.stop()

	def pause(self, switch):
		self._player.pause(switch)

	def terminate(self):
		if self._segmentHost.terminate():
			self.cancel()
			self._tasks.put(None)
			self._worker.join()


class Voice(BaseVoice):
	engine = "Plugin"
	synthDriverClass = SynthDriver
	extraCapabilities = frozenset({"waitfactor"})
	drainProfile = DrainProfile()
