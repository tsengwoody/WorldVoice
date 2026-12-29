"""The queue and the worker of an engine that has none of its own and speaks one record after another.

SpeechWorker takes each record from begin() to its end in the order a SegmentHost needs. The engine
brings what is native: a function that synthesizes one record, and how to stop it.

Installed engines use this module: docs/engine-interface.md says what is public and how it may change.
"""

from collections import deque
from collections.abc import Callable
from queue import SimpleQueue
from threading import Condition, RLock, Thread

from logHandler import log
from speech.commands import IndexCommand
from synthDriverHandler import synthDoneSpeaking, synthIndexReached

from ..runtime.barriers import AUDIO_FED
from ..runtime.engineControl import ControlFaultPolicy, QueuedRecords, StopGate
from ..runtime.segmentHost import NativeRecord


class SpeechWorker:
	"""Speaks the records of one core on a thread of its own.

	The core has its SegmentHost in _segmentHost, whose strategy declares AUDIO_FED and PLAYED_OUT. idle()
	is called on the worker once all audio of a record is fed; it waits until that was played and reaches
	PLAYED_OUT, as LeasedPlayer.idle does.
	"""

	def __init__(self, core, idle: Callable[[], object]):
		self._core = core
		self._host = host = core._segmentHost
		self._idle = idle
		self.condition = Condition(RLock())
		self._queued = QueuedRecords()
		self._indexes: deque[int] = deque()
		self._tasks: SimpleQueue = SimpleQueue()
		self._thread = Thread(target=self._run, name=f"WorldVoice {host.engine} speech", daemon=True)
		# Hold it while a native stop runs that could hit the next record.
		self.stopGate = StopGate(self.condition)
		self.controlFault = ControlFaultPolicy(host, self.condition, self._queued.take_all)

	def start(self) -> None:
		"""Start speaking; call at the end of the core's constructor."""
		self._thread.start()

	def submit(self, record: NativeRecord, commands, synthesize: Callable[[], object]) -> None:
		"""Queue record. synthesize() returns once all its audio was fed or it was cancelled, or raises."""
		indexes = deque(command.index for command in commands if isinstance(command, IndexCommand))
		with self.condition:
			self._queued.add(id(record), record)
		self._tasks.put((record, indexes, synthesize))

	def reportIndexes(self, record: NativeRecord, upTo: int | None = None) -> None:
		"""Report the indexes of record up to this one, or all that are left for None."""
		with self._host.consumer(record) as admitted:
			if admitted is None:
				return
			with self._host.bound_callback(admitted):
				while self._indexes:
					index = self._indexes.popleft()
					synthIndexReached.notify(synth=self._core, index=index)
					if index == upTo:
						break

	def cancel(self) -> NativeRecord | None:
		"""Cancel all speech and return the record on the worker, whose native work the engine has to stop.

		Call it under the host's admission(), and stop the player before leaving that.
		"""
		self._host.cancel()
		with self.condition:
			current = self._host.current()
			queued = self._queued.take_all()
		for record in queued:
			self._host.abandon(record)
		return current

	def terminate(self, cancel: Callable[[], object]) -> bool:
		"""End all speech through cancel(), the core's, and the worker; return False when that was done before.

		Call it on NVDA's main thread. It waits for the worker without a limit, because the worker uses what
		the engine releases next. So a cancel() that fails must still have stopped the native work.
		"""
		if not self._host.terminate():
			return False
		try:
			cancel()
		except Exception:
			log.error(f"WorldVoice {self._host.engine}: stopping at terminate failed", exc_info=True)
		self._tasks.put(None)
		self._thread.join()
		return True

	def _run(self) -> None:
		while (task := self._tasks.get()) is not None:
			try:
				self._speak(*task)
			except Exception:
				log.error(f"WorldVoice {self._host.engine}: error while processing speech", exc_info=True)

	def _speak(self, record: NativeRecord, indexes: deque[int], synthesize: Callable[[], object]) -> None:
		host = self._host
		with self.condition:
			self.condition.wait_for(lambda: self.stopGate.clear)
			self._queued.pop(id(record))
			if record.closed:
				# cancel() or a control error already abandoned this queued record.
				return
			self._indexes = indexes
			host.begin(record)
		try:
			if record.is_valid() and host.control_error is None:
				synthesize()
				if record.is_valid() and record.error is None:
					host.reach(record, AUDIO_FED)
					# The engine may report none for the last indexes.
					self.reportIndexes(record)
					self._idle()
		except Exception as error:  # noqa: BLE001 - recorded on the record; the segment fails
			host.record_error(record, error)
		host.close(record)
		if host.retire(record) is None:
			# A segment: its own event says that it has ended.
			return
		try:
			# The host still marks the record at a cancel or terminate, until forget().
			if not record.cancelled:
				synthDoneSpeaking.notify(synth=self._core)
		finally:
			host.forget(record)
