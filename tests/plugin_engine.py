"""A small engine in the form of a WorldVoice plugin, for tests of the runtime around an engine.

It imports from WorldVoice only what engine packages import, by the full names a plugin has to use.
native.speak(voice, text) returns once the engine has spoken; its audio is one block, and the indexes of
a request follow that block.
"""

from functools import partial
from types import SimpleNamespace

import nvwave
from synthDriverHandler import SynthDriver as BaseSynthDriver
from synthDrivers.WorldVoice.driver import Voice as BaseVoice
from synthDrivers.WorldVoice.driver.speechWorker import SpeechWorker
from synthDrivers.WorldVoice.runtime.barriers import AUDIO_FED, PLAYED_OUT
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


class _PluginStrategy(NativeStrategy):
	barriers = frozenset({AUDIO_FED, PLAYED_OUT})

	def __init__(self, driver):
		self._driver = driver

	def submit(self, host, record, commands):
		driver = self._driver
		# The voice of now: it may have changed when the worker comes to this record.
		driver._worker.submit(record, commands, partial(driver._synthesize, commands, driver.voice))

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
		self._segmentHost = SegmentHost("Plugin", _PluginStrategy(self))
		self._player = LeasedPlayer(self._segmentHost, nvwave.WavePlayer())
		self._worker = SpeechWorker(self, self._player.idle)
		self._worker.start()

	def get_segment_drain_support(self, *, nvda_version, audio_mode):
		return unverified_drain_support(runtime_profile("Plugin", nvda_version, audio_mode), "playback is")

	def _synthesize(self, commands, voice):
		text = "".join(command for command in commands if isinstance(command, str))
		if text.strip():
			native.speak(voice, text)
			# The player takes nothing for a record that was cancelled meanwhile.
			self._player.feed(b"audio")

	def speak(self, commands):
		self._segmentHost.enqueue(commands)

	def cancel(self):
		with self._segmentHost.admission():
			# A real engine stops the synthesis of the record this returns.
			self._worker.cancel()
			self._player.stop()

	def pause(self, switch):
		self._player.pause(switch)

	def terminate(self):
		self._worker.terminate(self.cancel)


class Voice(BaseVoice):
	engine = "Plugin"
	synthDriverClass = SynthDriver
	extraCapabilities = frozenset({"waitfactor"})
	drainProfile = DrainProfile()
