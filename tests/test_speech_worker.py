"""SpeechWorker with a real SegmentHost and player lease, over an engine that a test can hold and fail.

What must not happen is checked by the complete list of what did happen: the worker takes one utterance
after another, so anything late of one would come before the end of the next.
"""

import importlib
import sys
from concurrent.futures import Future
from functools import partial
from threading import Event, Thread, enumerate as threads
from types import SimpleNamespace

import pytest
from addon_loader import WORLDVOICE, alias_package
from runtime_harness import pending_records
from waiting import HOLD_TIMEOUT, WAIT_TIMEOUT, eventually, stays_unset

PACKAGE = "speech_worker_worldvoice"
THREAD_NAME = "WorldVoice Fake speech"


class Index:
	def __init__(self, index):
		self.index = index


class Hold:
	"""A place where the engine waits until the test lets it go on."""

	def __init__(self):
		self.entered, self.released = Event(), Event()

	def __call__(self):
		self.entered.set()
		assert self.released.wait(HOLD_TIMEOUT), "the test never released the engine"

	def wait_entered(self):
		assert self.entered.wait(WAIT_TIMEOUT), "the engine never came here"


class FakeEngine:
	"""A core on SpeechWorker. steps lists what happened, in order."""

	def __init__(self, load):
		self.steps, self.records, self.logged, self.events = [], [], [], []
		runtime, barriers = load("runtime.segmentHost"), load("runtime.barriers")
		self._models, self._scheduler = load("runtime.models"), load("runtime.scheduler")
		self.AUDIO_FED = barriers.AUDIO_FED
		# What synthesis and playback do after they are written down; a test puts its own there.
		self.synthesizing = lambda record: None
		self.playing = lambda: None
		self.stop_error = None
		engine = self

		class Strategy(runtime.NativeStrategy):
			barriers = frozenset({"audio_fed", "played_out"})

			def submit(self, host, record, commands):
				engine.records.append(record)
				engine.worker.submit(record, commands, partial(engine.synthesize, record, commands))

			def stop_native(self, host, record):
				engine.player.stop()

			def stop_player(self, host):
				engine.player.stop()

		self._segmentHost = self.host = runtime.SegmentHost("Fake", Strategy())
		self.player = runtime.LeasedPlayer(
			self.host,
			SimpleNamespace(idle=lambda: self.playing(), stop=self._stop),
		)
		self.worker = load("driver.speechWorker").SpeechWorker(self, self._idle)
		self.worker.start()
		(self.thread,) = [thread for thread in threads() if thread.name == THREAD_NAME]

	def synthesize(self, record, commands):
		self.steps += [command for command in commands if isinstance(command, str)]
		self.synthesizing(record)

	def _idle(self):
		assert self.host.current().barriers[self.AUDIO_FED]
		self.steps.append("idle")
		self.player.idle()

	def _stop(self):
		if self.stop_error is not None:
			raise self.stop_error

	def speak(self, *commands):
		self.host.enqueue(commands)

	def speak_segment(self, *commands):
		self.host.speak_segment(
			commands,
			self._scheduler.CancellationToken(),
			context=self._models.PlaybackContext(object(), 1),
			on_event=self.events.append,
		)
		eventually(lambda: bool(self.records), message="the segment never reached the engine")

	def cancel(self):
		with self.host.admission():
			current = self.worker.cancel()
			self.player.stop()
		return current

	def terminate(self):
		return self.worker.terminate(self.cancel)

	def wait_event(self):
		eventually(lambda: bool(self.events), message="the segment never ended")
		return self.events.pop()

	def assert_next_is_complete(self, before=()):
		"""Speak once more: steps has before, then all of that and nothing else, and the host keeps nothing."""
		self.synthesizing, self.playing = lambda record: None, lambda: None
		self.speak("next", Index(9))
		eventually(lambda: self.steps[-1:] == ["done"], message=lambda: f"never done: {self.steps}")
		eventually(lambda: pending_records(self.host) == (), message="the host kept an utterance")
		assert self.steps == [*before, "next", 9, "idle", "done"]


@pytest.fixture
def engine(stub_modules, monkeypatch):
	def index_reached(synth, index):
		assert synth is result
		# So a listener that cancels speech does not wait for the record that called it.
		assert result.host.callback_record() is result.host.current()
		result.steps.append(index)

	def done(synth):
		assert synth is result
		result.steps.append("done")

	log = SimpleNamespace(error=lambda message, exc_info: result.logged.append(message))
	stub_modules.module("logHandler", log=log)
	stub_modules.module("languageHandler", getLanguageDescription=lambda language: language)
	stub_modules.package("speech", "speech")
	stub_modules.module("speech.commands", IndexCommand=Index)
	notifications = stub_modules.module(
		"synthDriverHandler",
		synthIndexReached=SimpleNamespace(notify=index_reached),
		synthDoneSpeaking=SimpleNamespace(notify=done),
	)
	# A module kept from the last test has that test's notifications and log.
	for name in tuple(sys.modules):
		if name.startswith(PACKAGE + "."):
			monkeypatch.delitem(sys.modules, name)
	alias_package(monkeypatch, PACKAGE, WORLDVOICE)
	result = FakeEngine(lambda module: importlib.import_module(f"{PACKAGE}.{module}"))
	result.notifications = notifications
	yield result
	result.stop_error = None
	result.terminate()
	assert not result.thread.is_alive()


def test_a_segment_runs_its_steps_in_order(engine):
	engine.speak_segment("one", Index(1), Index(2))
	assert engine.wait_event().kind is engine._models.EventKind.SEGMENT_DRAINED
	# Without synthDoneSpeaking: the segment's own event ends it.
	engine.assert_next_is_complete(["one", 1, 2, "idle"])
	assert engine.logged == []


def test_ordinary_speech_is_done_once_after_it_was_played(engine):
	playing = engine.playing = Hold()
	engine.speak("one", Index(1))
	playing.wait_entered()
	assert engine.steps == ["one", 1, "idle"]
	playing.released.set()
	eventually(lambda: engine.steps[-1:] == ["done"])
	engine.assert_next_is_complete(["one", 1, "idle", "done"])
	assert engine.logged == []


def test_indexes_follow_the_engine_and_the_rest_the_audio(engine):
	def synthesizing(record):
		engine.worker.reportIndexes(engine.host.new_record())
		engine.steps.append("first")
		engine.worker.reportIndexes(record, 2)
		engine.steps.append("last")

	engine.synthesizing = synthesizing
	engine.speak("one", Index(1), Index(2), Index(3))
	eventually(lambda: engine.steps[-1:] == ["done"])
	assert engine.steps == ["one", "first", 1, 2, "last", 3, "idle", "done"]


@pytest.mark.parametrize("moment", ["before synthesis", "during synthesis", "during playback"])
def test_cancelled_speech_reports_nothing_more(engine, moment):
	hold = Hold()
	if moment == "before synthesis":
		begin = engine.host.begin

		def begin_late(record):
			begin(record)
			hold()

		engine.host.begin = begin_late
	elif moment == "during synthesis":
		engine.synthesizing = lambda record: hold()
	else:
		engine.playing = hold
	engine.speak("old", Index(1))
	hold.wait_entered()
	before = {
		"before synthesis": [],
		"during synthesis": ["old"],
		"during playback": ["old", 1, "idle"],
	}[moment]
	# begin() runs under the worker's condition, which cancel() needs, so only the host learns of it there.
	(engine.host if moment == "before synthesis" else engine).cancel()
	hold.released.set()
	engine.host.wait_settled(engine.records[0])
	engine.assert_next_is_complete(before)


def test_a_queued_record_that_is_cancelled_is_never_begun(engine):
	hold = Hold()
	engine.synthesizing = lambda record: hold()
	engine.speak("current")
	hold.wait_entered()
	engine.speak("queued", Index(1))
	current, queued = engine.records
	begin, begun = engine.host.begin, []
	engine.host.begin = lambda record: (begun.append(record), begin(record))
	assert engine.cancel() is current
	assert queued.abandoned and not current.abandoned
	hold.released.set()
	engine.host.wait_settled(current)
	engine.assert_next_is_complete(["current"])
	assert begun == [engine.records[-1]]


def test_speech_cancelled_after_it_was_played_is_not_done(engine):
	retire, cancelled = engine.host.retire, Event()

	def retire_and_cancel(record):
		outcome = retire(record)
		if not cancelled.is_set():
			engine.cancel()
			cancelled.set()
		return outcome

	engine.host.retire = retire_and_cancel
	engine.speak("old")
	assert cancelled.wait(WAIT_TIMEOUT)
	engine.assert_next_is_complete(["old", "idle"])


def test_a_failed_stop_drops_what_is_queued(engine):
	hold, error = Hold(), OSError("the device is gone")
	engine.synthesizing = lambda record: hold()
	engine.speak("current")
	hold.wait_entered()
	engine.speak("queued")
	current, queued = engine.records
	engine.stop_error = error
	with pytest.raises(OSError, match="the device is gone"):
		engine.player.stop()
	assert queued.abandoned and not current.abandoned
	hold.released.set()
	eventually(lambda: engine.steps[-1:] == ["done"])
	assert engine.steps == ["current", "done"]
	assert (current.error, queued.error) == (error, error)


def test_nothing_begins_while_a_stop_is_in_flight(engine):
	synthesized = Event()
	engine.synthesizing = lambda record: synthesized.set()
	with engine.worker.stopGate.hold():
		engine.speak("one")
		stays_unset(synthesized)
		assert engine.host.current() is None
	eventually(lambda: engine.steps[-1:] == ["done"])
	assert engine.steps == ["one", "idle", "done"]


def _fail_once(owner, name, error):
	"""The next call of owner.name raises error instead."""
	original = getattr(owner, name)

	def fail(*args, **options):
		setattr(owner, name, original)
		raise error

	setattr(owner, name, fail)


@pytest.mark.parametrize(
	("failing", "steps", "logged"),
	[
		("synthesis", ["one", "done"], 0),
		("index listener", ["one", "done"], 0),
		("playback", ["one", 1, "idle", "done"], 0),
		("done listener", ["one", 1, "idle"], 1),
		("begin", [], 1),
		("close", ["one", 1, "idle"], 1),
		("retire", ["one", 1, "idle"], 1),
	],
)
def test_an_error_costs_one_record(engine, failing, steps, logged):
	error = OSError(failing)

	def fail(*args):
		raise error

	if failing == "synthesis":
		engine.synthesizing = fail
	elif failing == "playback":
		engine.playing = fail
	elif failing == "index listener":
		_fail_once(engine.notifications.synthIndexReached, "notify", error)
	elif failing == "done listener":
		_fail_once(engine.notifications.synthDoneSpeaking, "notify", error)
	else:
		_fail_once(engine.host, failing, error)
	engine.speak("one", Index(1))
	(record,) = engine.records
	eventually(lambda: record.error is error or bool(engine.logged), message="the error left no trace")
	eventually(lambda: engine.steps == steps, message=lambda: f"steps: {engine.steps}")
	assert engine.logged == ["WorldVoice Fake: error while processing speech"] * logged
	if failing in ("begin", "close", "retire"):
		# These never fail in the host. If one did, the host would keep the record, but the thread lives.
		engine.host.forget(record)
	engine.assert_next_is_complete(steps)


@pytest.mark.parametrize("ordinary", [False, True], ids=["segment", "ordinary"])
def test_a_latched_error_lets_nothing_be_synthesized(engine, ordinary):
	begin, error = engine.host.begin, OSError("the stop failed")

	def begin_and_fail(record):
		begin(record)
		engine.worker.controlFault.fail(error)

	engine.host.begin = begin_and_fail
	if ordinary:
		engine.speak("one", Index(1))
		eventually(lambda: engine.steps[-1:] == ["done"])
		assert engine.steps == ["done"]
		return
	engine.speak_segment("one", Index(1))
	event = engine.wait_event()
	assert (event.kind, event.error) == (engine._models.EventKind.SEGMENT_FAILED, error)
	assert engine.steps == []


@pytest.fixture
def terminate(engine, monkeypatch):
	"""Start engine.terminate() on a thread and return its Future, so that a test cannot hang."""
	join = engine.thread.join
	# A join with a limit returns at once, as if the limit were over: only one without waits.
	monkeypatch.setattr(engine.thread, "join", lambda timeout=None: join(None if timeout is None else 0))

	def start():
		result = Future()

		def run():
			try:
				result.set_result(engine.terminate())
			except BaseException as error:  # noqa: BLE001 - raised where the test takes the result
				result.set_exception(error)

		Thread(target=run, daemon=True).start()
		return result

	return start


@pytest.mark.parametrize("state", ["idle", "busy", "failing cancel"])
def test_terminate_ends_the_worker(engine, terminate, state):
	# NVDA can end although nobody ended the engine.
	assert engine.thread.daemon
	hold = Hold()
	if state == "idle":
		hold.released.set()
	else:
		engine.synthesizing = lambda record: hold()
		engine.speak("one", Index(1))
		hold.wait_entered()
	if state == "failing cancel":
		engine.stop_error = OSError("the device is gone")
	ended = Event()
	result = terminate()
	result.add_done_callback(lambda result: ended.set())
	if state != "idle":
		stays_unset(ended)
		assert engine.thread.is_alive()
	hold.released.set()
	assert result.result(WAIT_TIMEOUT) is True
	assert not engine.thread.is_alive()
	assert engine.steps == ([] if state == "idle" else ["one"])
	expected = ["WorldVoice Fake: stopping at terminate failed"] if state == "failing cancel" else []
	assert engine.logged == expected


def test_terminate_twice_does_it_once(engine, terminate):
	assert terminate().result(WAIT_TIMEOUT) is True
	engine.cancel = None
	assert terminate().result(WAIT_TIMEOUT) is False
	assert engine.logged == []
