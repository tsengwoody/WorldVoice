"""Scheduler contracts, including deterministic cancellation interleavings."""

import builtins
from concurrent.futures import CancelledError
from threading import Event, Lock, Thread

import pytest
from runtime_harness import FakePlayback, RecordingOutput, load_scheduler, tracked_requests, worker_alive
from waiting import HOLD_TIMEOUT, WAIT_TIMEOUT, eventually, stays_false, stays_unset


@pytest.fixture
def scheduler(monkeypatch, rt):
	original = builtins.__import__

	def pure_import(name, *args, **kwargs):
		assert name not in {"synthDriverHandler", "config", "logHandler"}
		assert "synthDrivers" not in name and ".bridge" not in name
		return original(name, *args, **kwargs)

	monkeypatch.setattr(builtins, "__import__", pure_import)
	return load_scheduler(monkeypatch, rt)


@pytest.fixture
def output():
	return RecordingOutput()


@pytest.fixture
def manager(scheduler, output):
	manager = scheduler.TaskManager(output)
	yield manager
	manager.shutdown()


@pytest.fixture
def port():
	return FakePlayback()


def event(manager, rt, port, kind="DONE", index=None):
	manager.on_event(rt.models.PlaybackEvent(getattr(rt.models.EventKind, kind), port.source_id, index))


def speech(manager, port):
	request = manager.new_request()
	future = manager.append_speech(request, port, "Fake:a", ("hello",))
	assert manager.submit_request(request)
	assert port.entered.wait(WAIT_TIMEOUT)
	return request, future


def test_synchronous_done_finishes_once(manager, port, output, rt, scheduler):
	port.on_speak = lambda: (event(manager, rt, port), event(manager, rt, port))
	request, future = speech(manager, port)
	assert future.result(WAIT_TIMEOUT) is True
	assert output.wait_done() == 1
	assert request.state is scheduler.RequestState.COMPLETED
	assert request.remaining == 0
	assert manager.submit_request(request) is False
	assert port.activated == ["Fake:a"]
	assert port.spoken == [(("hello",), request.token)]


def test_synchronous_done_advances_only_after_speak_returns(manager, port, output, rt):
	second = FakePlayback()
	release = Event()
	accepted = Event()

	def speak_done():
		event(manager, rt, port)
		accepted.set()
		assert release.wait(HOLD_TIMEOUT)

	port.on_speak = speak_done
	request = manager.new_request()
	first = manager.append_speech(request, port, "Fake:a", ("one",))
	manager.append_speech(request, second, "Fake:b", ("two",))
	try:
		assert manager.submit_request(request)
		assert accepted.wait(WAIT_TIMEOUT)
		assert not first.done()
		assert not second.entered.is_set()
	finally:
		release.set()
	assert second.entered.wait(WAIT_TIMEOUT)
	assert output.done_count == 0
	event(manager, rt, second)
	event(manager, rt, second)
	assert output.wait_done() == 1


def test_wrong_source_event_cannot_release_current_segment(manager, port, output, rt):
	_request, future = speech(manager, port)
	wrong = FakePlayback()
	event(manager, rt, wrong)
	event(manager, rt, wrong, "INDEX", 7)
	assert not future.done()
	assert output.indexes == []
	event(manager, rt, port)
	assert output.wait_done() == 1


def test_valid_index_is_forwarded_once(manager, port, output, rt):
	speech(manager, port)
	event(manager, rt, port, "INDEX", 7)
	event(manager, rt, port, "INDEX", 7)
	assert output.indexes == [7]
	assert output.done_count == 0


def test_index_after_done_is_not_forwarded(manager, port, output, rt):
	port.on_speak = lambda: (event(manager, rt, port), event(manager, rt, port, "INDEX", 11))
	speech(manager, port)
	assert output.wait_done() == 1
	assert output.indexes == []


def test_trailing_break_delays_completion(manager, port, output, rt):
	entered, release = Event(), Event()
	port.on_speak = lambda: event(manager, rt, port)
	request = manager.new_request()
	manager.append_speech(request, port, "Fake:a", ("hello",))
	future = manager.append_break(request, 60)

	def wait(seconds):
		assert seconds == 60
		entered.set()
		assert release.wait(HOLD_TIMEOUT)
		return False

	request.token.wait = wait
	try:
		assert manager.submit_request(request)
		assert entered.wait(WAIT_TIMEOUT)
		assert output.done_count == 0
	finally:
		release.set()
	assert future.result(WAIT_TIMEOUT) is None
	assert output.wait_done() == 1


@pytest.mark.parametrize("kind", ["empty", "break"])
def test_non_speech_request_completes_without_output(manager, output, scheduler, kind):
	request = manager.new_request()
	if kind == "break":
		manager.append_break(request, 0)
	assert manager.submit_request(request)
	manager._q.join()
	assert request.state is scheduler.RequestState.COMPLETED
	assert request.request_id not in tracked_requests(manager)
	assert output.done_count == 0


@pytest.mark.parametrize("failure_at", ["activate", "speak"])
def test_failure_stops_playback_and_completes_once(manager, port, output, scheduler, failure_at):
	other = FakePlayback()

	def fail():
		raise ValueError(failure_at)

	setattr(port, "on_" + failure_at, fail)
	request = manager.new_request()
	first = manager.append_speech(request, port, "Fake:a", ("one",))
	second = manager.append_speech(request, other, "Fake:b", ("two",))
	assert manager.submit_request(request)
	with pytest.raises(ValueError, match=failure_at):
		first.result(WAIT_TIMEOUT)
	assert output.wait_done() == 1
	with pytest.raises(CancelledError):
		second.result(WAIT_TIMEOUT)
	manager._q.join()
	assert request.state is scheduler.RequestState.FAILED
	assert request.token.is_cancelled()
	assert request.remaining == 0
	assert port.cancel_count == 1
	assert not other.entered.is_set()


def test_cancelled_request_built_before_submit_is_not_enqueued(manager, port, scheduler, output):
	request = manager.new_request()
	future = manager.append_speech(request, port, "Fake:a", ("old",))
	manager.cancel([port])
	assert request.state is scheduler.RequestState.CANCELLED
	assert future.cancelled()
	assert manager.submit_request(request) is False
	assert port.spoken == []
	assert output.done_count == 0


def test_append_after_submit_is_rejected(manager, port, scheduler):
	request, _ = speech(manager, port)
	with pytest.raises(scheduler.InvalidRequestState):
		manager.append_speech(request, port, "Fake:a", ())
	with pytest.raises(scheduler.InvalidRequestState):
		manager.append_break(request, 0)
	assert manager.submit_request(request) is False
	with pytest.raises(scheduler.InvalidRequestState):
		manager.abort_request(request, ValueError())


def test_abort_building_releases_tracking_and_futures(manager, port, scheduler, output):
	request = manager.new_request()
	futures = [manager.append_speech(request, port, "Fake:a", ()), manager.append_break(request, 0)]
	error = ValueError("build failed")
	manager.abort_request(request, error)
	assert request.state is scheduler.RequestState.FAILED
	assert request.request_id not in tracked_requests(manager)
	assert request.token.is_cancelled()
	assert all(future.exception(WAIT_TIMEOUT) is error for future in futures)
	manager.abort_request(request, RuntimeError())
	manager.cancel()
	assert request.state is scheduler.RequestState.FAILED
	assert output.done_count == 0


@pytest.mark.parametrize("kind", ["INDEX", "DONE"])
def test_cancel_between_acceptance_and_output_suppresses_index_and_done(manager, port, output, rt, kind):
	request, _ = speech(manager, port)
	accepted, release = Event(), Event()
	original = manager._deliver_index if kind == "INDEX" else manager._deliver_done

	def blocked(*args):
		accepted.set()
		assert release.wait(HOLD_TIMEOUT)
		original(*args)

	setattr(manager, "_deliver_index" if kind == "INDEX" else "_deliver_done", blocked)
	thread = Thread(target=event, args=(manager, rt, port, kind, 23))
	try:
		thread.start()
		assert accepted.wait(WAIT_TIMEOUT)
		if kind == "INDEX":
			# Delivery now serializes cancel with the entire event batch.
			# Direct token cancellation still races the output validity check.
			request.token.cancel()
		else:
			manager.cancel([port])
	finally:
		release.set()
		thread.join(WAIT_TIMEOUT)
	manager.cancel([port])
	manager._q.join()
	assert not thread.is_alive()
	assert output.indexes == []
	assert output.done_count == 0


def test_future_callback_can_cancel_and_submit(manager, port, rt, output):
	callback_done = Event()
	other = FakePlayback()
	other.on_speak = lambda: event(manager, rt, other)
	request = manager.new_request()
	future = manager.append_speech(request, port, "Fake:a", ())

	def callback(_):
		# A second thread must acquire state: an RLock alone cannot hide violations.
		thread = Thread(target=manager.cancel)
		thread.start()
		thread.join(WAIT_TIMEOUT)
		assert not thread.is_alive()
		new = manager.new_request()
		manager.append_speech(new, other, "Fake:b", ("new",))
		assert manager.submit_request(new)
		callback_done.set()

	future.add_done_callback(callback)
	assert manager.submit_request(request)
	assert port.entered.wait(WAIT_TIMEOUT)
	event(manager, rt, port)
	assert callback_done.wait(WAIT_TIMEOUT)
	assert output.wait_done() == 1


def test_shutdown_rejects_new_request(manager, scheduler, port):
	request = manager.new_request()
	future = manager.append_speech(request, port, "Fake:a", ())
	manager.shutdown()
	assert future.cancelled()
	with pytest.raises(scheduler.InvalidRequestState):
		manager.new_request()
	assert manager.submit_request(request) is False


class ErrorLog:
	"""A scheduler logger that keeps its error messages."""

	def __init__(self):
		self.errors = []

	def error(self, message, *args, exc_info=False):
		self.errors.append(message % args if args else message)

	def debug(self, message, *args, exc_info=False):
		pass


@pytest.fixture
def logged_manager(scheduler, output):
	logger = ErrorLog()
	manager = scheduler.TaskManager(output, logger=logger)
	yield manager, logger
	manager.shutdown()


def test_an_event_batch_error_between_tasks_is_logged_not_raised(logged_manager, port, output, rt):
	manager, logger = logged_manager

	def broken():
		raise RuntimeError("supplier failed")

	manager.on_events(broken)
	assert logger.errors == ["Speech event delivery error"]
	port.on_speak = lambda: event(manager, rt, port)
	_request, future = speech(manager, port)
	assert future.result(WAIT_TIMEOUT) is True
	assert output.wait_done() == 1


def test_shutdown_from_the_worker_thread_does_not_join_itself(logged_manager, port):
	manager, logger = logged_manager
	port.on_speak = manager.shutdown
	speech(manager, port)
	eventually(lambda: not worker_alive(manager), message="the worker thread did not exit")
	assert logger.errors == []


def test_a_task_error_after_cancellation_leaves_the_request_cancelled(
	logged_manager,
	port,
	output,
	scheduler,
	rt,
):
	manager, logger = logged_manager

	def cancel_then_fail():
		manager.cancel([port])
		raise RuntimeError("speak failed")

	port.on_speak = cancel_then_fail
	request, future = speech(manager, port)
	assert done_event(future).wait(WAIT_TIMEOUT)
	assert logger.errors == ["Speech scheduler task error"]
	assert request.state is scheduler.RequestState.CANCELLED
	stays_false(output.condition, lambda: output.done_count > 0)
	# The worker survived the error: the next request speaks and completes.
	fresh = FakePlayback()
	fresh.on_speak = lambda: event(manager, rt, fresh)
	_request, fresh_future = speech(manager, fresh)
	assert fresh_future.result(WAIT_TIMEOUT) is True
	assert output.wait_done() == 1


def test_old_epoch_events_are_discarded(manager, port, output, rt):
	_old, old_future = speech(manager, port)
	manager.cancel([port])
	other = FakePlayback()
	_new, new_future = speech(manager, other)
	event(manager, rt, port)
	event(manager, rt, port, "INDEX", 9)
	assert not new_future.done()
	assert output.indexes == []
	assert output.done_count == 0
	event(manager, rt, other)
	assert output.wait_done() == 1
	assert old_future.cancelled()


@pytest.mark.parametrize("stop_count", [2])
def test_all_concurrent_stops_finish_before_new_speech(manager, port, rt, output, stop_count):
	speech(manager, port)
	entered = [Event() for _ in range(stop_count)]
	release = [Event() for _ in range(stop_count)]
	exited = [Event() for _ in range(stop_count)]
	counter, lock = [], Lock()

	def stop():
		with lock:
			index = len(counter)
			counter.append(index)
		entered[index].set()
		assert release[index].wait(HOLD_TIMEOUT)
		exited[index].set()

	port.on_cancel = stop
	threads = [Thread(target=manager.cancel, args=([port],)) for _ in entered]
	other = FakePlayback()
	try:
		for thread in threads:
			thread.start()
		assert all(e.wait(WAIT_TIMEOUT) for e in entered)
		new = manager.new_request()
		manager.append_speech(new, other, "Fake:b", ())
		assert manager.submit_request(new)
		for index in range(stop_count):
			stays_unset(other.entered)
			release[index].set()
			assert exited[index].wait(WAIT_TIMEOUT)
		assert other.entered.wait(WAIT_TIMEOUT)
		event(manager, rt, other)
		assert output.wait_done() == 1
	finally:
		for e in release:
			e.set()
		for thread in threads:
			thread.join(1)
		port.on_cancel = None


def test_cancel_wakes_break_token_and_allows_new_request(manager, port):
	request = manager.new_request()
	entered = Event()
	original = request.token.wait

	def wait(seconds):
		entered.set()
		return original(seconds)

	request.token.wait = wait
	future = manager.append_break(request, 60)
	assert manager.submit_request(request)
	assert entered.wait(WAIT_TIMEOUT)
	manager.pause_current(True)
	manager.cancel()
	speech(manager, port)
	assert future.cancelled()
	assert port.paused == []


def test_cancel_stops_shared_source_once_and_current_first(manager, port):
	speech(manager, port)
	alias, other = FakePlayback(), FakePlayback()
	alias.source_id = port.source_id
	stopped = []
	port.on_cancel = lambda: stopped.append("current")
	other.on_cancel = lambda: stopped.append("other")
	alias.on_cancel = lambda: stopped.append("alias")
	manager.cancel([other, alias, port])
	assert stopped == ["current", "other"]


def test_cancel_during_activate_skips_speak_and_stale_events(manager, port, rt, output):
	entered, release = Event(), Event()

	def activate():
		entered.set()
		assert release.wait(HOLD_TIMEOUT)

	port.on_activate = activate
	request = manager.new_request()
	future = manager.append_speech(request, port, "Fake:a", ("old",))
	try:
		assert manager.submit_request(request)
		assert entered.wait(WAIT_TIMEOUT)
		manager.cancel([port])
	finally:
		release.set()
	with pytest.raises(CancelledError):
		future.result(WAIT_TIMEOUT)
	assert port.spoken == []
	first, second = FakePlayback(), FakePlayback()
	new = manager.new_request()
	manager.append_speech(new, first, "Fake:b", ())
	manager.append_speech(new, second, "Fake:c", ())
	assert manager.submit_request(new)
	assert first.entered.wait(WAIT_TIMEOUT)
	event(manager, rt, port)
	event(manager, rt, port, "INDEX", 9)
	assert not second.entered.is_set()
	assert not new.tasks[0].future.done()
	event(manager, rt, first, "INDEX", 12)
	event(manager, rt, first)
	assert second.entered.wait(WAIT_TIMEOUT)
	event(manager, rt, second, "INDEX", 13)
	event(manager, rt, second)
	assert output.wait_done() == 1
	assert output.indexes == [12, 13]


@pytest.mark.parametrize("cancels", [1, 2])
def test_cancel_during_speak_stops_again_and_discards_synchronous_done(manager, port, rt, output, cancels):
	entered, release = Event(), Event()

	def speak_done():
		entered.set()
		assert release.wait(HOLD_TIMEOUT)
		event(manager, rt, port)

	port.on_speak = speak_done
	try:
		_request, future = speech(manager, port)
		assert entered.wait(WAIT_TIMEOUT)
		# NVDA often cancels again while an earlier cancel is still settling.
		for _ in range(cancels):
			manager.cancel([port])
	finally:
		release.set()
	with pytest.raises(CancelledError):
		future.result(WAIT_TIMEOUT)
	# Before the join: the future completes only after the engine was stopped again.
	assert port.cancel_count == cancels + 1
	manager._q.join()
	assert output.done_count == 0


def test_pending_speech_is_cancelled_but_new_request_runs(manager, port, rt):
	speech(manager, port)
	queued = FakePlayback()
	old = manager.new_request()
	old_future = manager.append_speech(old, queued, "Fake:b", ())
	assert manager.submit_request(old)
	manager.cancel([port])
	new_port = FakePlayback()
	_, new_future = speech(manager, new_port)
	assert old_future.cancelled()
	assert not queued.entered.is_set()
	assert queued.activated == []
	event(manager, rt, new_port)
	assert new_future.result(WAIT_TIMEOUT) is True


def test_pause_forwarding_follows_the_current_segment(manager, port):
	manager.pause_current(True)
	manager.pause_current(False)
	speech(manager, port)
	manager.pause_current(True)
	manager.pause_current(False)
	manager.cancel([port])
	manager.pause_current(True)
	manager.pause_current(False)
	assert port.paused == [True, False]


def test_a_pause_while_the_voice_is_activated_reaches_its_engine(manager, port, rt):
	entered, release = Event(), Event()

	def activate():
		entered.set()
		assert release.wait(HOLD_TIMEOUT)

	port.on_activate = activate
	request = manager.new_request()
	future = manager.append_speech(request, port, "Fake:a", ("hello",))
	try:
		assert manager.submit_request(request)
		assert entered.wait(WAIT_TIMEOUT)
		manager.pause_current(True)
		assert port.paused == [True]
		manager.pause_current(False)
		assert port.paused == [True, False]
	finally:
		release.set()
	assert port.entered.wait(WAIT_TIMEOUT)
	event(manager, rt, port)
	assert future.result(WAIT_TIMEOUT) is True


def test_direct_playback_stop_does_not_cancel_request(manager, port, rt, output):
	def speak_done():
		port.cancel()
		event(manager, rt, port)

	port.on_speak = speak_done
	request = manager.new_request()
	futures = [manager.append_speech(request, port, "Fake:a", (text,)) for text in ("first", "second")]
	assert manager.submit_request(request)
	assert output.wait_done() == 1
	assert [commands for commands, _ in port.spoken] == [("first",), ("second",)]
	assert all(future.result(WAIT_TIMEOUT) is True for future in futures)
	assert not request.token.is_cancelled()


def test_token_cancellation_inside_speak_suppresses_done(manager, port, output, scheduler):
	request = manager.new_request()
	future = manager.append_speech(request, port, "Fake:a", ())
	port.on_speak = request.token.cancel
	assert manager.submit_request(request)
	with pytest.raises(CancelledError):
		future.result(WAIT_TIMEOUT)
	manager._q.join()
	assert request.state is scheduler.RequestState.CANCELLED
	assert output.done_count == 0


def test_engine_calls_and_output_run_outside_state_lock(manager, port, rt, output):
	acquired = []

	def probe():
		done = Event()

		def enter():
			with manager._state_cond:
				done.set()

		thread = Thread(target=enter)
		thread.start()
		try:
			assert done.wait(WAIT_TIMEOUT)
			acquired.append(True)
		finally:
			thread.join(1)

	port.on_activate = probe
	port.on_speak = lambda: (probe(), event(manager, rt, port, "INDEX", 3), event(manager, rt, port))
	original_index, original_done = output.index_reached, output.done_speaking
	output.index_reached = lambda index: (probe(), original_index(index))
	output.done_speaking = lambda: (probe(), original_done())
	speech(manager, port)
	assert output.wait_done() == 1
	assert acquired == [True, True, True, True]


def test_abort_and_cancel_building_callbacks_run_outside_state_lock(manager, port):
	for operation in (lambda r: manager.abort_request(r, ValueError()), lambda r: manager.cancel()):
		request = manager.new_request()
		future = manager.append_speech(request, port, "Fake:a", ())
		completed = Event()

		def callback(_, completed=completed):
			thread = Thread(target=lambda: (manager.new_request(), completed.set()))
			thread.start()
			thread.join(WAIT_TIMEOUT)

		future.add_done_callback(callback)
		operation(request)
		assert completed.is_set()


def test_stop_failure_does_not_block_other_ports_or_new_request(manager, port, rt, output):
	speech(manager, port)
	other = FakePlayback()

	def fail_stop():
		raise ValueError("stop failed")

	port.on_cancel = fail_stop
	manager.cancel([port, other])
	assert other.cancel_count == 1
	other.on_speak = lambda: event(manager, rt, other)
	speech(manager, other)
	assert output.wait_done() == 1


@pytest.mark.parametrize("with_tasks", [False, True])
def test_submit_token_cancelled_building_request_releases_tracking_and_futures(
	manager,
	port,
	scheduler,
	output,
	with_tasks,
):
	request = manager.new_request()
	futures = []
	callback_completed = Event()
	callback_unlocked = []
	if with_tasks:
		futures = [
			manager.append_speech(request, port, "Fake:a", ("old",)),
			manager.append_break(request, 0),
		]

		def callback(_):
			def acquire_state():
				with manager._state_cond:
					callback_completed.set()

			thread = Thread(target=acquire_state)
			thread.start()
			callback_unlocked.append(callback_completed.wait(WAIT_TIMEOUT))
			thread.join(1)

		futures[0].add_done_callback(callback)
	request.token.cancel()
	assert manager.submit_request(request) is False
	assert request.state is scheduler.RequestState.CANCELLED
	assert request.request_id not in tracked_requests(manager)
	assert request.remaining == 0
	assert all(future.cancelled() for future in futures)
	if with_tasks:
		assert callback_unlocked == [True]
	assert not port.entered.is_set()
	assert output.done_count == 0
	assert manager.submit_request(request) is False


@pytest.mark.parametrize("cancel_at", ["speak", "awaiting_done"])
def test_cancelled_speech_future_does_not_stall_following_tasks(manager, port, rt, output, cancel_at):
	request = manager.new_request()
	first = manager.append_speech(request, port, "Fake:a", ("first",))
	next_port = FakePlayback()
	second = manager.append_speech(request, next_port, "Fake:b", ("second",))
	next_port.on_speak = lambda: event(manager, rt, next_port)
	waiting = Event()

	def speak_hook():
		if cancel_at == "speak":
			assert first.cancel()
			event(manager, rt, port)
		else:
			done = manager._current_done_event
			original_wait = done.wait

			def observed_wait():
				waiting.set()
				return original_wait()

			done.wait = observed_wait

	port.on_speak = speak_hook
	try:
		assert manager.submit_request(request)
		if cancel_at == "awaiting_done":
			assert waiting.wait(WAIT_TIMEOUT)
			assert first.cancel()
			event(manager, rt, port)
		assert next_port.entered.wait(WAIT_TIMEOUT)
		assert second.result(WAIT_TIMEOUT) is True
		assert output.wait_done() == 1
		assert first.cancelled()
		assert request.remaining == 0
	finally:
		# A regression must fail promptly instead of hanging fixture shutdown.
		manager.cancel()


@pytest.mark.parametrize("outcome", ["result", "exception"])
def test_public_cancel_racing_settlement_keeps_worker_alive(
	manager,
	port,
	rt,
	monkeypatch,
	outcome,
):
	request = manager.new_request()
	first = manager.append_speech(request, port, "Fake:a", ("first",))
	tail = manager.append_break(request, 0)
	entered, release = Event(), Event()
	setter = getattr(first, "set_" + outcome)

	def settle(value):
		entered.set()
		assert release.wait(HOLD_TIMEOUT)
		setter(value)

	monkeypatch.setattr(first, "set_" + outcome, settle)

	def speak_hook():
		if outcome == "exception":
			raise ValueError("playback failed")
		event(manager, rt, port)

	port.on_speak = speak_hook
	next_port = FakePlayback()
	next_port.on_speak = lambda: event(manager, rt, next_port)
	following = manager.new_request()
	next_future = manager.append_speech(following, next_port, "Fake:b", ("next",))
	try:
		assert manager.submit_request(request)
		assert entered.wait(WAIT_TIMEOUT)
		assert first.cancel()
		assert manager.submit_request(following)
		release.set()
		assert next_future.result(WAIT_TIMEOUT) is True
		assert worker_alive(manager)
		assert first.cancelled()
		assert tail.done()
		assert request.remaining == following.remaining == 0
	finally:
		release.set()
		manager.cancel()


def test_public_cancel_racing_abort_settles_remaining_futures(manager, monkeypatch):
	request = manager.new_request()
	first = manager.append_break(request, 0)
	second = manager.append_break(request, 0)
	setter = first.set_exception

	def settle(error):
		assert first.cancel()
		setter(error)

	monkeypatch.setattr(first, "set_exception", settle)
	manager.abort_request(request, ValueError("build failed"))
	assert first.cancelled()
	with pytest.raises(ValueError, match="build failed"):
		second.result(WAIT_TIMEOUT)
	assert request.request_id not in tracked_requests(manager)


@pytest.mark.parametrize("outcome", ["result", "error"])
def test_settle_future_lets_a_racing_public_cancel_win(scheduler, monkeypatch, caplog, outcome):
	future = scheduler.SpeechFuture()
	setter = "set_exception" if outcome == "error" else "set_result"
	original = getattr(future, setter)

	def cancel_then_settle(value):
		# Public cancellation lands after _settle_future checked done().
		assert future.cancel()
		original(value)

	monkeypatch.setattr(future, setter, cancel_then_settle)
	if outcome == "error":
		scheduler._settle_future(future, error=ValueError("late"))
	else:
		scheduler._settle_future(future, result=42)
	assert future.cancelled()
	assert not caplog.records


def test_request_tokens_log_callback_errors_to_the_manager_logger(scheduler, output):
	logged = []

	class Logger:
		def error(self, message, *args, exc_info=False):
			logged.append((message, exc_info))

	manager = scheduler.TaskManager(output, logger=Logger())
	try:
		request = manager.new_request()
		request.token.add_callback(lambda: 1 / 0)
		request.token.cancel()
	finally:
		manager.shutdown()
	assert logged == [("cancellation callback failed", True)]


def test_cancellation_token_callbacks_run_once_in_registration_order(scheduler):
	token = scheduler.CancellationToken()
	calls = []
	token.add_callback(lambda: calls.append("first"))
	token.add_callback(lambda: calls.append("second"))
	assert calls == []
	token.cancel()
	token.cancel()
	assert calls == ["first", "second"]


def test_cancellation_token_callback_on_cancelled_token_runs_immediately(scheduler):
	token = scheduler.CancellationToken()
	token.cancel()
	calls = []
	remove = token.add_callback(lambda: calls.append("late"))
	assert calls == ["late"]
	remove()
	remove()


def test_removed_cancellation_callback_is_not_called(scheduler):
	token = scheduler.CancellationToken()
	calls = []
	remove = token.add_callback(lambda: calls.append("removed"))
	token.add_callback(lambda: calls.append("kept"))
	remove()
	remove()
	token.cancel()
	assert calls == ["kept"]


def test_cancellation_callback_error_is_logged_and_others_still_run(scheduler, caplog):
	token = scheduler.CancellationToken()
	calls = []

	def broken():
		raise RuntimeError("callback failed")

	token.add_callback(broken)
	token.add_callback(lambda: calls.append("after"))
	token.cancel()
	assert calls == ["after"]
	assert token.is_cancelled()
	assert any("callback failed" in str(record.exc_info[1]) for record in caplog.records if record.exc_info)


def test_cancellation_callback_runs_outside_the_token_lock(scheduler):
	token = scheduler.CancellationToken()
	seen = []

	def reentrant():
		seen.append(token.is_cancelled())
		token.add_callback(lambda: seen.append("nested"))

	token.add_callback(reentrant)
	finished = Event()
	Thread(target=lambda: (token.cancel(), finished.set()), daemon=True).start()
	assert finished.wait(WAIT_TIMEOUT), "cancel() deadlocked inside a callback"
	assert seen == [True, "nested"]


def test_callback_removed_during_dispatch_is_not_called(scheduler):
	token = scheduler.CancellationToken()
	calls = []
	removers = {}

	def first():
		calls.append("first")
		removers["second"]()

	token.add_callback(first)
	removers["second"] = token.add_callback(lambda: calls.append("second"))
	token.cancel()
	assert calls == ["first"]


# Pause at segment boundaries: the scheduler holds a completed segment and
# the next task while the session is paused (phase 54, C3).


def drain_port(rt):
	models = rt.models
	return FakePlayback(models.CompletionContract(models.CompletionMode.DRAIN, models.IndexRange(1, 1000)))


def drain_event(rt, port, kind="SEGMENT_DRAINED"):
	context = port.contexts[-1]
	return rt.models.PlaybackEvent(
		getattr(rt.models.EventKind, kind),
		port.source_id,
		segment_id=context.segment_id,
	)


def drained(manager, rt, port, *, then=None):
	"""Deliver the port's drain; ``then`` runs after it is processed, inside the same batch."""

	def events():
		yield drain_event(rt, port)
		if then is not None:
			then()

	manager.on_events(events)


def done_event(future):
	event = Event()
	future.add_done_callback(lambda _future: event.set())
	return event


def drain_speech(manager, port, text="hello"):
	request = manager.new_request()
	future = manager.append_speech(request, port, "Fake:a", (text,))
	assert manager.submit_request(request)
	assert port.entered.wait(WAIT_TIMEOUT)
	return request, future


def test_pause_after_drain_holds_next_engine_until_resume(manager, rt, output):
	first, second = drain_port(rt), drain_port(rt)
	request = manager.new_request()
	first_future = manager.append_speech(request, first, "Fake:a", ("one",))
	manager.append_speech(request, second, "Fake:b", ("two",))
	assert manager.submit_request(request)
	assert first.entered.wait(WAIT_TIMEOUT)
	drained(manager, rt, first, then=lambda: manager.pause_current(True))
	stays_unset(done_event(first_future))
	assert not second.entered.is_set()
	assert first.paused == []
	manager.pause_current(False)
	assert second.entered.wait(WAIT_TIMEOUT)
	assert first_future.result(WAIT_TIMEOUT) is True
	drained(manager, rt, second)
	assert output.wait_done() == 1


def test_pause_during_segment_is_forwarded_and_resume_returns_to_it(manager, rt):
	port = drain_port(rt)
	_request, future = drain_speech(manager, port)
	manager.pause_current(True)
	assert port.paused == [True]
	drained(manager, rt, port)
	stays_unset(done_event(future))
	manager.pause_current(False)
	assert port.paused == [True, False]
	assert future.result(WAIT_TIMEOUT) is True


def test_failed_pause_restores_unpaused_state(manager, rt):
	port = drain_port(rt)
	_request, future = drain_speech(manager, port)

	def pause(switch):
		raise RuntimeError("pause failed")

	port.pause = pause
	with pytest.raises(RuntimeError, match="pause failed"):
		manager.pause_current(True)
	drained(manager, rt, port)
	assert future.result(WAIT_TIMEOUT) is True


def test_a_pause_failing_after_a_cancel_does_not_restore_the_old_pause(manager, rt, output):
	port = drain_port(rt)
	_request, future = drain_speech(manager, port)
	manager.pause_current(True)
	assert port.paused == [True]

	def cancel_then_fail(switch):
		manager.cancel([port])
		raise RuntimeError("pause failed")

	port.pause = cancel_then_fail
	with pytest.raises(RuntimeError, match="pause failed"):
		manager.pause_current(True)
	assert done_event(future).wait(WAIT_TIMEOUT)
	assert future.cancelled()
	# The cancel cleared the pause: the next request runs without a resume.
	fresh = drain_port(rt)
	_request, fresh_future = drain_speech(manager, fresh)
	drained(manager, rt, fresh)
	assert fresh_future.result(WAIT_TIMEOUT) is True
	assert output.wait_done() == 1


def test_failed_resume_keeps_the_pause(manager, rt):
	port = drain_port(rt)
	_request, future = drain_speech(manager, port)
	manager.pause_current(True)
	original = port.pause

	def pause(switch):
		if not switch:
			raise RuntimeError("resume failed")
		original(switch)

	port.pause = pause
	with pytest.raises(RuntimeError, match="resume failed"):
		manager.pause_current(False)
	drained(manager, rt, port)
	done = done_event(future)
	stays_unset(done)
	manager.cancel([port])
	assert done.wait(WAIT_TIMEOUT)
	assert future.cancelled()


def test_cancel_releases_completion_hold_and_clears_pause(manager, rt, output):
	port = drain_port(rt)
	_request, future = drain_speech(manager, port)
	manager.pause_current(True)
	drained(manager, rt, port)
	done = done_event(future)
	stays_unset(done)
	manager.cancel([port])
	assert done.wait(WAIT_TIMEOUT)
	assert future.cancelled()
	fresh = drain_port(rt)
	_request, fresh_future = drain_speech(manager, fresh)
	drained(manager, rt, fresh)
	assert fresh_future.result(WAIT_TIMEOUT) is True
	assert output.wait_done() == 1


def test_cancelled_future_releases_completion_hold(manager, rt):
	port = drain_port(rt)
	_request, future = drain_speech(manager, port)
	finished = Event()
	port.finish_segment = lambda context: finished.set()
	manager.pause_current(True)
	drained(manager, rt, port)
	stays_unset(finished)
	assert future.cancel()
	assert finished.wait(WAIT_TIMEOUT), "a cancelled Future stayed held by the pause"


def test_pause_without_current_task_holds_next_task(manager, port):
	manager.pause_current(True)
	request = manager.new_request()
	manager.append_speech(request, port, "Fake:a", ("hello",))
	assert manager.submit_request(request)
	stays_unset(port.entered)
	assert port.paused == []
	manager.pause_current(False)
	assert port.entered.wait(WAIT_TIMEOUT)
	assert port.paused == []


def test_pause_during_break_holds_following_speech(manager, port):
	entered, release = Event(), Event()
	request = manager.new_request()
	manager.append_break(request, 60)
	manager.append_speech(request, port, "Fake:a", ("hello",))

	def wait(seconds):
		entered.set()
		assert release.wait(HOLD_TIMEOUT)
		return False

	request.token.wait = wait
	assert manager.submit_request(request)
	assert entered.wait(WAIT_TIMEOUT)
	manager.pause_current(True)
	release.set()
	stays_unset(port.entered)
	manager.pause_current(False)
	assert port.entered.wait(WAIT_TIMEOUT)


def test_resume_reaches_paused_engine_before_successor_starts(manager, rt):
	# The forwarded pause(False) blocks: the successor must not start before it returns.
	port = drain_port(rt)
	release, second_speak = Event(), Event()
	calls = []
	original = port.pause

	def pause(switch):
		original(switch)
		if not switch:
			calls.append("resume-entered")
			assert release.wait(HOLD_TIMEOUT)
			calls.append("resume-returned")

	def on_speak():
		calls.append("speak")
		if calls.count("speak") == 2:
			second_speak.set()

	port.pause = pause
	port.on_speak = on_speak
	request = manager.new_request()
	manager.append_speech(request, port, "Fake:a", ("one",))
	manager.append_speech(request, port, "Fake:a", ("two",))
	assert manager.submit_request(request)
	assert port.entered.wait(WAIT_TIMEOUT)
	manager.pause_current(True)
	drained(manager, rt, port)
	resuming = Thread(target=lambda: manager.pause_current(False), daemon=True)
	resuming.start()
	try:
		eventually(lambda: "resume-entered" in calls)
		stays_unset(second_speak, message="the successor started before the forwarded resume returned")
	finally:
		release.set()
	resuming.join(WAIT_TIMEOUT)
	assert second_speak.wait(WAIT_TIMEOUT)
	assert calls == ["speak", "resume-entered", "resume-returned", "speak"]


def test_cancel_releases_start_hold(manager, port, rt):
	manager.pause_current(True)
	request = manager.new_request()
	future = manager.append_speech(request, port, "Fake:a", ("held",))
	assert manager.submit_request(request)
	stays_unset(port.entered)
	manager.cancel([port])
	assert done_event(future).wait(WAIT_TIMEOUT)
	assert future.cancelled()
	fresh = FakePlayback()
	fresh.on_speak = lambda: event(manager, rt, fresh)
	_request, fresh_future = speech(manager, fresh)
	assert fresh_future.result(WAIT_TIMEOUT) is True
	assert not port.entered.is_set()


def test_failed_paused_task_holds_next_request_and_resume_reaches_failed_engine(manager, rt):
	port, other = drain_port(rt), drain_port(rt)
	_request, future = drain_speech(manager, port)
	manager.pause_current(True)
	manager.on_event(drain_event(rt, port, "SEGMENT_FAILED"))
	request = manager.new_request()
	manager.append_speech(request, other, "Fake:b", ("next",))
	assert manager.submit_request(request)
	stays_unset(other.entered)
	assert not future.done()
	manager.pause_current(False)
	assert port.paused == [True, False]
	with pytest.raises(RuntimeError):
		future.result(WAIT_TIMEOUT)
	assert other.entered.wait(WAIT_TIMEOUT)


def test_cancelled_future_releases_start_hold(manager, port, output):
	manager.pause_current(True)
	request = manager.new_request()
	future = manager.append_speech(request, port, "Fake:a", ("held",))
	assert manager.submit_request(request)
	stays_unset(port.entered)
	assert future.cancel()
	assert output.wait_done() == 1, "a cancelled Future stayed held by the pause"
	assert not port.entered.is_set()
	manager.pause_current(False)


def test_resume_reaches_a_pause_target_that_is_falsy(manager, rt):
	# PlaybackPort is a Protocol: a port with __len__ == 0 is still the pause target.
	models = rt.models

	class EmptyLookingPlayback(FakePlayback):
		def __len__(self):
			return 0

	port = EmptyLookingPlayback(
		models.CompletionContract(models.CompletionMode.DRAIN, models.IndexRange(1, 1000)),
	)
	_request, future = drain_speech(manager, port)
	manager.pause_current(True)
	drained(manager, rt, port)
	manager.pause_current(False)
	assert port.paused == [True, False]
	assert future.result(WAIT_TIMEOUT) is True
