"""WorldVoice's context-aware boundary around the vendored RHVoice worker."""

import os
import weakref
from dataclasses import dataclass
from threading import Condition, RLock

import addonHandler
from logHandler import log
from synthDrivers.WorldVoice.driver import Voice as BaseVoice

from ...runtime.barriers import AUDIO_FED, ENGINE_DONE, PLAYED_OUT
from ...runtime.engineControl import ControlFaultPolicy, StopGate, release_newest_first
from ...runtime.playbackWork import DrainProfile, DrainSupport, runtime_profile, unverified_drain_support
from ...runtime.segmentHost import LeasedPlayer, NativeStrategy, SegmentHost, SegmentHostSpeaker
from . import driver as rhvoice


@dataclass(eq=False)
class _RHVoiceMessage:
	"""RHVoice data carried on a NativeRecord: its callback identity and library."""

	identity: int
	library: "_NativeLibrary | None" = None


class _RHVoiceInner:
	"""The vendored RHVoice SynthDriver's name-mangled state this wrapper uses.

	The inner driver stays unmodified; every access to its private names goes
	through here, so an update of the vendored driver is checked in one place.
	"""

	CALLBACK_NAMES = frozenset(
		{
			"_SynthDriver__sample_rate_callback",
			"_SynthDriver__speech_callback",
			"_SynthDriver__mark_callback",
			"_SynthDriver__done_callback",
		},
	)
	DONE_CALLBACK = "_SynthDriver__done_callback"

	def __init__(self, driver):
		self._driver = weakref.ref(driver)

	@property
	def player(self):
		return self._driver()._SynthDriver__player

	@property
	def lib(self):
		return self._driver()._SynthDriver__lib

	@property
	def ttsEngine(self):
		return self._driver()._SynthDriver__tts_engine

	@ttsEngine.setter
	def ttsEngine(self, value):
		self._driver()._SynthDriver__tts_engine = value

	@property
	def ttsQueue(self):
		return self._driver()._SynthDriver__tts_queue

	@property
	def ttsThread(self):
		return self._driver()._SynthDriver__tts_thread

	@property
	def cancelFlag(self):
		return self._driver()._SynthDriver__cancel_flag

	@property
	def profile(self):
		return self._driver()._SynthDriver__profile

	@property
	def rate(self):
		return self._driver()._SynthDriver__rate

	@property
	def pitch(self):
		return self._driver()._SynthDriver__pitch

	@property
	def volume(self):
		return self._driver()._SynthDriver__volume

	@property
	def rateBoost(self):
		return self._driver()._SynthDriver__rate_boost

	def segmentDone(self):
		"""Run the inner DoneCallback's player steps without its synthDoneSpeaking.

		Mirrors DoneCallback.__call__: a set cancel flag skips the steps; on_done
		feeds the held-back last chunk, then idle. Errors propagate to the caller,
		including player creation failures, which the inner callback swallowed.
		"""
		if self.cancelFlag.is_set():
			return
		player = self.player
		player.on_done()
		player.idle()


class _NativeCallback:
	"""Preserve the inner callback's public state, including lastIndex."""

	def __init__(self, owner, callback, isDone):
		self._owner = weakref.ref(owner)
		self._callback = callback
		self._isDone = isDone

	def __getattr__(self, name):
		return getattr(self._callback, name)

	def __call__(self, *args):
		owner = self._owner()
		if owner is None:
			# The C library may call back after the driver was collected.
			return None if self._isDone else 0
		return owner._nativeCallback(self._callback, self._isDone, *args)


class _NativeLibrary:
	"""Observe synchronous native outcomes that SpeakText does not inspect."""

	def __init__(self, host, native, record, fail):
		self._host = host
		self._native = native
		self._record = record
		# The driver's control-fault entry (ControlFaultPolicy.fail).
		self._fail = fail
		self._message = None

	def __getattr__(self, name):
		return getattr(self._native, name)

	def RHVoice_new_message(self, *args):
		host = self._host
		try:
			message = self._native.RHVoice_new_message(*args[:-1], self._record.native.identity)
			self._message = message
			if not message:
				host.record_error(self._record, RuntimeError("RHVoice did not create a message"))
			return message
		except Exception as error:
			host.record_error(self._record, error)
			raise

	def RHVoice_speak(self, message):
		host = self._host
		try:
			result = self._native.RHVoice_speak(message)
			if not result:
				host.record_error(self._record, RuntimeError("RHVoice synthesis failed"))
			else:
				# No further audio callback will come, but the inner player still holds back the
				# last chunk until the done callback feeds it: only with ENGINE_DONE is all audio fed.
				host.reach(self._record, AUDIO_FED)
			return result
		except Exception as error:
			host.record_error(self._record, error)
			raise

	def RHVoice_delete_message(self, message):
		# SpeakText invokes this before its outer task can join callbacks.
		# Defer the real delete until every admitted native/audio consumer exits.
		return None

	def cleanup(self):
		if self._message:
			try:
				self._native.RHVoice_delete_message(self._message)
				self._message = None
			except Exception as error:
				# The native message may still own resources after a failed delete.
				# Stop reusing this engine and player, even if stop succeeds.
				self._fail(error)
				raise


class _WavePlayer(LeasedPlayer):
	"""Keep a queued index callback tied to its originating native message."""

	def __init__(self, driver, player):
		super().__init__(driver._segmentHost, player)
		self._driver = weakref.ref(driver)

	def _stop_failed(self, error):
		driver = self._driver()
		if driver is None:
			return super()._stop_failed(error)
		driver._failSegmentControl(error)

	def feed(self, data, onDone=None):
		host = self._host
		bound = host.callback_record()
		if bound is None:
			return None
		with host.consumer(bound) as record:
			if record is None:
				return None
			return self._feed_admitted(record, data, None, onDone)

	def _callback(self, record, onDone):
		host = self._host

		def indexDone():
			# The worker's final idle may release this after the native gate closes.
			with host.consumer(record, audio=True) as admitted:
				if admitted is None:
					return
				with host.bound_callback(record):
					try:
						onDone()
					except Exception as error:  # noqa: BLE001 - recorded on the record; the segment fails
						host.record_error(record, error)

		return indexDone

	def idle(self):
		host = self._host
		record = host.callback_record()
		try:
			return self._player.idle()
		except Exception as error:
			host.record_error(record, error)
			raise


class _QueuedSpeech:
	"""One record's turn on the RHVoice worker: native task, final idle, cleanup."""

	def __init__(self, owner, record, task):
		self._owner = weakref.ref(owner)
		self._record = record
		self._task = task

	def __call__(self):
		owner = self._owner()
		if owner is None:
			return
		host = owner._segmentHost
		record = self._record
		with owner._segmentCondition:
			owner._segmentCondition.wait_for(lambda: record.closed or owner._stopGate.clear)
			if record.closed:
				# NVDA cancel already abandoned this queued record.
				return
			host.begin(record)
		try:
			if record.is_valid() and host.control_error is None:
				with host.bound_callback(record):
					self._task()
		except Exception as error:  # noqa: BLE001 - recorded on the record; the segment fails
			host.record_error(record, error)
		# Stop new native callbacks, but let admitted ones finish their player
		# work before the final idle.
		host.close(record)
		host.wait_consumers(record)
		if (
			record.barriers[ENGINE_DONE]
			and record.barriers[AUDIO_FED]
			and record.is_valid()
			and record.error is None
			and host.control_error is None
		):
			try:
				owner._inner.player.idle()
				host.reach(record, PLAYED_OUT)
			except Exception as error:  # noqa: BLE001 - recorded on the record; the segment fails
				host.record_error(record, error)
		host.retire(record, finish=record.native.library.cleanup)
		with owner._segmentCondition:
			owner._segmentById.pop(record.native.identity, None)
		if record.operation is not None:
			owner._inner.cancelFlag.clear()
		else:
			host.forget(record)


class _RHVoiceStrategy(NativeStrategy):
	"""RHVoice's native queue: the inner tts queue and its single worker."""

	barriers = frozenset({ENGINE_DONE, AUDIO_FED, PLAYED_OUT})

	def __init__(self, driver):
		self._driver = weakref.ref(driver)

	def prepare(self, host, commands, operation):
		# Segments and ordinary speech alike: RHVoice's speak() passes raw commands to enqueue().
		driver = self._driver()
		return rhvoice.SsmlConverter(driver, driver.language).convertToXml(commands)

	def submit(self, host, record, text):
		driver = self._driver()
		with driver._segmentCondition:
			identity = driver._segmentNextId
			driver._segmentNextId += 1
			record.native = _RHVoiceMessage(identity)
			driver._segmentById[identity] = record
		try:
			inner = driver._inner
			library = record.native.library = _NativeLibrary(
				host,
				inner.lib,
				record,
				driver._failSegmentControl,
			)
			task = rhvoice.SpeakText(library, inner.ttsEngine, text, inner.cancelFlag, inner.player)
			task.set_voice_profile(inner.profile)
			task.set_rate(inner.rate)
			task.set_pitch(inner.pitch)
			task.set_volume(inner.volume)
			task.configure_rate_boost(inner.rateBoost)
			inner.ttsQueue.put(_QueuedSpeech(driver, record, task))
		except Exception:
			with driver._segmentCondition:
				driver._segmentById.pop(identity, None)
			raise

	def stop_native(self, host, record):
		driver = self._driver()
		driver._inner.cancelFlag.set()
		driver._inner.player.stop()

	def stop_player(self, host):
		self._driver()._inner.player.stop()


class SynthDriver(rhvoice.SynthDriver, SegmentHostSpeaker):
	"""Retain RHVoice's single worker and observe its actual completion barriers."""

	def __init__(self):
		self._segmentHost = SegmentHost("RHVoice", _RHVoiceStrategy(self))
		releases = [self._segmentHost.terminate]
		try:
			self._segmentCondition = Condition(RLock())
			self._stopGate = StopGate(self._segmentCondition)
			# Queued records need no drop: each skips its task once an error is latched.
			self._controlFault = ControlFaultPolicy(self._segmentHost, self._segmentCondition)
			self._segmentById = {}
			self._segmentNextId = 1
			self._inner = _RHVoiceInner(self)
			super().__init__()
			# The inner driver is whole once its constructor returns; its terminate
			# stops the tts thread, closes the player and deletes the engine.
			releases.append(super().terminate)
			self._wrapPlayer()
		except BaseException:
			# VoiceClassAdapter.open gets no core to terminate when the
			# constructor raises: release what was built, newest first.
			release_newest_first(
				releases,
				logger=log,
				message="WorldVoice RHVoice initialization cleanup failed",
			)
			raise

	def _wrapPlayer(self):
		player = self._inner.player
		originalGetPlayer = player.get_player
		wrapped = {}

		def getPlayer():
			real = originalGetPlayer()
			if real is None:
				return None
			if real not in wrapped:
				wrapped[real] = _WavePlayer(self, real)
			return wrapped[real]

		player.get_player = getPlayer

	def _failSegmentControl(self, error):
		return self._controlFault.fail(error)

	def __setattr__(self, name, value):
		# Inner init creates C callbacks just after assigning Python callables.
		if name in _RHVoiceInner.CALLBACK_NAMES:
			value = _NativeCallback(self, value, name == _RHVoiceInner.DONE_CALLBACK)
		super().__setattr__(name, value)

	def _nativeCallback(self, callback, isDone, *args):
		host = self._segmentHost
		identity = args[-1]
		with self._segmentCondition:
			record = self._segmentById.get(identity)
		refused = None if isDone else 0
		if record is None:
			return refused
		with host.consumer(record) as admitted:
			if admitted is None:
				return refused
			with host.bound_callback(record):
				try:
					if isDone and record.operation is not None:
						# The runtime reports a segment's end: keep the inner done
						# callback's player steps, not its anonymous DONE.
						result = self._inner.segmentDone()
					else:
						result = callback(*args)
					if isDone:
						host.reach(record, ENGINE_DONE)
					elif not result:
						host.record_error(record, RuntimeError("RHVoice callback failed"))
					return result
				except Exception as error:  # noqa: BLE001 - recorded on the record; the segment fails
					host.record_error(record, error)
					return refused

	def get_segment_drain_support(self, *, nvda_version: str, audio_mode: str) -> DrainSupport:
		return unverified_drain_support(
			runtime_profile("RHVoice", nvda_version, audio_mode),
			"callback retirement and physical playback are",
		)

	def speak(self, speechSequence):
		self._segmentHost.enqueue(speechSequence)

	def cancel(self):
		host = self._segmentHost
		with self._stopGate.hold():
			with host.admission():
				host.cancel()
				with self._segmentCondition:
					current = host.current()
					dropped = [record for record in self._segmentById.values() if record is not current]
					for record in dropped:
						self._segmentById.pop(record.native.identity, None)
				# Every record but the current one: queued (the inner cancel also empties
				# ttsQueue), held at the stop gate, or retired but not yet popped. Abandon
				# closes each, so a worker waiting at the gate returns without speaking.
				for record in dropped:
					host.abandon(record)
				error = None
				try:
					super().cancel()
				except Exception as exc:  # noqa: BLE001 - latched, and kept to raise after the remaining cleanup
					self._failSegmentControl(exc)
					error = exc
			# The scheduler starts the next task, on any engine, once every cancel()
			# returned. A feed admitted before the cancel can still queue audio after
			# the stop above; its own re-stop (LeasedPlayer._feed_admitted) runs on
			# the worker, so wait for the worker to leave the record. A successor on
			# RHVoice is already ordered by the single worker. The wait is bounded:
			# every callback is refused now, so RHVoice_speak aborts at its next
			# callback (how soon it returns is unmeasured). A callback bound to the
			# record skips the wait.
			host.wait_settled(current)
			# The only stop on this thread after the worker settled: if the inner
			# cancel raised before or in its stop, queued audio is still playing.
			try:
				self._inner.player.stop()
			except Exception as exc:  # noqa: BLE001 - latched, and kept to raise after the remaining cleanup
				self._failSegmentControl(exc)
				if error is None:
					error = exc
		if error is not None:
			raise error

	def terminate(self):
		with self._segmentHost.admission():
			if self._inner.ttsEngine is None:
				return
			self._segmentHost.terminate()
		error = None
		try:
			self.cancel()
		except Exception as exc:  # noqa: BLE001 - kept and raised after the remaining cleanup
			error = exc
		inner = self._inner
		inner.ttsQueue.put(None)
		inner.ttsThread.join()
		try:
			inner.player.close()
		finally:
			inner.lib.RHVoice_delete_tts_engine(inner.ttsEngine)
			inner.ttsEngine = None
		if error is not None:
			raise error


def _voiceFolder():
	"""WorldVoice-workspace/RHVoice/voice as the inner __get_resource_paths derives it, not from workspace_path().

	It takes NVDA's config directory as the folder eight levels above driver/__init__.py;
	following it keeps ready() and the engine on the same folders.
	"""
	root = rhvoice.__file__
	for _ in range(8):
		root = os.path.dirname(root)
	return os.path.join(root, "WorldVoice-workspace", "RHVoice", "voice")


def _dataFolders(path):
	return [
		os.path.join(path, name)
		for name in ("data", "langdata", "lang2data")
		if os.path.isdir(os.path.join(path, name))
	]


def _resourcePaths():
	"""The voice data folders the inner __get_resource_paths gives the engine, in its order.

	Running RHVoice voice or language add-ons first, then the voices in the workspace folder
	(driver/RHVoice/driver/__init__.py:496-513); as text, where the inner encodes them.
	"""
	pattern = rhvoice.data_addon_name_pattern
	addons = [
		folder
		for addon in addonHandler.getRunningAddons()
		if pattern.match(addon.name)
		for folder in _dataFolders(addon.path)
	]
	voiceFolder = _voiceFolder()
	workspaces = []
	if os.path.isdir(voiceFolder):
		workspaces = [
			folder
			for name in sorted(os.listdir(voiceFolder))
			if pattern.match(name)
			for folder in _dataFolders(os.path.join(voiceFolder, name))
		]
	return addons + workspaces


class Voice(BaseVoice):
	engine = "RHVoice"
	drainProfile = DrainProfile()
	synthDriverClass = SynthDriver

	@classmethod
	def ready(cls):
		"""Whether the engine would get any voice data folder; checks the folders, never loads the library.

		Without one, RHVoice_new_tts_engine fails, so the engine is skipped at synth load and
		hidden in the Speech Engine panel, with one log line naming where it looked.
		"""
		if _resourcePaths():
			return True
		log.info(
			"WorldVoice %s engine is unavailable: no voice data in running RHVoice add-ons or %s",
			cls.engine,
			_voiceFolder(),
		)
		return False
