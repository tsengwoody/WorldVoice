"""Correlated RHVoice completion at the real installed outer wrapper."""

import ctypes
import gc
import sys
import weakref
from threading import Event, Thread, current_thread, get_ident

import pytest
from rhvoice_drain_harness import NativeFunction, finish, load_rhvoice, speak, tracked_segments, tts_thread
from runtime_harness import accepted_operations, delivery_thread, segment_host, segment_lifecycle
from waiting import HOLD_TIMEOUT, WAIT_TIMEOUT, eventually, quiet_period


@pytest.fixture
def env(monkeypatch, tmp_path):
	monkeypatch.delitem(sys.modules, "synthDrivers.WorldVoice.runtime._segmentLifecycle", raising=False)
	monkeypatch.delitem(sys.modules, "synthDrivers.WorldVoice.runtime.segmentHost", raising=False)
	result = load_rhvoice(monkeypatch, tmp_path)
	yield result
	finish(result)


def assert_no_successor_native_call(env, timeout=0.1):
	with env.native.condition:
		assert not env.native.condition.wait_for(lambda: len(env.native.calls) > 1, timeout)


def test_done_before_native_return_waits_for_final_idle_and_retirement(env):
	env.native.scripts.append({})
	_token, context, events = speak(env)
	call = env.native.wait_call()
	assert call.done.wait(WAIT_TIMEOUT)
	assert events == []
	player = env.players[0]
	player.block_idle_number = 2
	player.idle_release.clear()
	call.return_release.set()
	assert call.returned.wait(WAIT_TIMEOUT)
	assert player.second_idle_entered.wait(WAIT_TIMEOUT)
	assert player.idle_count == 2
	assert events == []
	player.idle_release.set()
	event = events.wait_one()
	assert event.kind is env.rt.models.EventKind.SEGMENT_DRAINED
	assert (event.source_id, event.segment_id) == (context.source_id, context.segment_id)
	assert env.native.deleted == [1]
	assert env.indexes == [7]
	assert env.driver.lastIndex is None  # The inner callback's existing state.
	assert len(events) == 1


def test_a_message_rhvoice_did_not_create_fails_the_segment_without_speaking(env):
	# The inner SpeakText calls RHVoice_speak only for a created message, so AUDIO_FED
	# already implies one; the wrapper fails the record by the null message itself.
	env.native.RHVoice_new_message = NativeFunction(lambda *args: 0)
	_, _, events = speak(env)
	event = events.wait_one()
	assert event.kind is env.rt.models.EventKind.SEGMENT_FAILED
	assert str(event.error) == "RHVoice did not create a message"
	assert env.native.calls == []


def test_missing_done_does_not_drain_after_native_return(env):
	env.native.scripts.append({"missing_done": True, "auto_return": True})
	_, _, events = speak(env)
	call = env.native.wait_call()
	assert call.returned.wait(WAIT_TIMEOUT)
	event = events.wait_one()
	assert event.kind is env.rt.models.EventKind.SEGMENT_FAILED
	# Compared as a set: the names come from a frozenset, whose order depends on the hash seed.
	# PLAYED_OUT must be missing too, so a worker that reaches it without its idle() is caught.
	missing = (
		str(event.error).removeprefix("RHVoice synthesis retired without its ").removesuffix(" barriers")
	)
	assert set(missing.split(", ")) == {env.outer.ENGINE_DONE, env.outer.PLAYED_OUT}, str(event.error)
	# Without the done callback the worker skips its final idle(): only the inner SpeakText's
	# own idle ran, so a failure is not delayed until earlier audio has played.
	assert env.players[0].idle_count == 1


def test_message_delete_failure_fails_closed_for_contextual_and_legacy_successors(env):
	def fail_delete(message):
		raise OSError("delete failed")

	env.native.RHVoice_delete_message.function = fail_delete
	env.native.scripts.append({"auto_return": True})
	_, _, old_events = speak(env, text="old")
	old_call = env.native.wait_call()
	assert old_call.returned.wait(WAIT_TIMEOUT)
	event = old_events.wait_one()
	assert event.kind is env.rt.models.EventKind.SEGMENT_FAILED
	assert isinstance(event.error, OSError)
	assert str(event.error) == "delete failed"
	assert len(old_events) == 1
	env.native.scripts.append({"auto_return": True})
	_, _, next_events = speak(env, segment=2, text="next")
	assert next_events.wait_one().kind is env.rt.models.EventKind.SEGMENT_FAILED
	assert_no_successor_native_call(env)
	with pytest.raises(OSError, match="delete failed"):
		env.driver.speak(("legacy", env.commands.IndexCommand(7)))
	assert_no_successor_native_call(env)
	assert len(env.native.calls) == 1


def test_terminal_sink_can_terminate_from_the_delivery_thread(env):
	# The sink runs outside the native and worker stacks, so it may terminate the driver.
	delivered = Event()
	threads, errors = [], []

	def sink(event):
		threads.append(current_thread())
		try:
			env.driver.terminate()
		except Exception as error:  # noqa: BLE001 - collected and asserted in the test thread
			errors.append(error)
		delivered.set()

	env.native.scripts.append({"auto_return": True})
	speak(env, sink=sink)
	call = env.native.wait_call()
	assert delivered.wait(WAIT_TIMEOUT)
	assert threads[0] is not call.thread
	assert threads[0] is not tts_thread(env.driver)
	assert call.returned.is_set()
	assert errors == []
	assert env.native.engine_deleted


@pytest.mark.parametrize("fault", ["native", "result", "feed", "idle"])
def test_swallowed_native_and_audio_failures_never_publish_success(env, fault):
	script = {"auto_return": True}
	if fault == "native":
		script["raise_native"] = True
	if fault == "result":
		script["result"] = 0
	if fault in ("feed", "idle"):
		original = env.inner.nvwave.WavePlayer

		def player(**kwargs):
			result = original(**kwargs)
			result.error = fault
			return result

		env.inner.nvwave.WavePlayer = player
	env.native.scripts.append(script)
	_, _, events = speak(env)
	assert events.wait_one().kind is env.rt.models.EventKind.SEGMENT_FAILED
	assert env.native.deleted == [1]


def test_cancelled_old_callbacks_do_not_complete_or_index_successor(env):
	_, _old_context, old_events = speak(env, segment=1, text="old")
	old_call = env.native.wait_call()
	assert old_call.done.wait(WAIT_TIMEOUT)
	cancel_thread = Thread(target=env.driver.cancel)
	cancel_thread.start()
	old_call.return_release.set()
	cancel_thread.join(WAIT_TIMEOUT)
	assert not cancel_thread.is_alive()
	env.native.scripts.append({"auto_return": True})
	_, new_context, new_events = speak(env, segment=2, text="new")
	env.native.wait_call(2)
	env.native.callbacks.process_mark(b"99", old_call.user_data)
	env.native.callbacks.done(old_call.user_data)
	event = new_events.wait_one()
	assert event.segment_id == new_context.segment_id
	assert event.kind is env.rt.models.EventKind.SEGMENT_DRAINED
	assert old_events == []
	assert env.indexes == [7, 7]


def test_stop_failure_fails_closed_for_later_work(env):
	_, _, old_events = speak(env, text="old")
	call = env.native.wait_call()
	assert call.done.wait(WAIT_TIMEOUT)
	player = env.players[0]
	player.stop_error = OSError("stop failed")
	# cancel() waits for the native call to settle; the real engine returns once cancel has
	# stopped the player, so release the fake then instead of letting its hold run out.
	Thread(
		target=lambda: player.stop_entered.wait(WAIT_TIMEOUT) and call.return_release.set(),
		daemon=True,
	).start()
	with pytest.raises(OSError, match="stop failed"):
		env.driver.cancel()
	env.native.scripts.append({"auto_return": True})
	_, _, next_events = speak(env, text="new")
	assert next_events.wait_one().kind is env.rt.models.EventKind.SEGMENT_FAILED
	assert old_events == []


def test_cancel_sees_operation_accepted_before_wrapper_registration(env, monkeypatch):
	accepted, release_accept = Event(), Event()
	run_entered, release_run, run_finished = Event(), Event(), Event()
	lifecycle = env.driver._segmentHost._lifecycle
	real_accept = lifecycle.accept
	real_run = env.driver._segmentHost._run

	def held_accept(*args, **kwargs):
		operation = real_accept(*args, **kwargs)
		accepted.set()
		assert release_accept.wait(HOLD_TIMEOUT)
		return operation

	def held_run(*args):
		run_entered.set()
		assert release_run.wait(HOLD_TIMEOUT)
		try:
			return real_run(*args)
		finally:
			run_finished.set()

	monkeypatch.setattr(lifecycle, "accept", held_accept)
	monkeypatch.setattr(env.driver._segmentHost, "_run", held_run)
	token = env.scheduler.CancellationToken()
	context = env.rt.models.PlaybackContext(object(), 17)
	events = []
	speaking = Thread(
		target=lambda: env.driver.speak_segment(
			("hello",),
			token,
			context=context,
			on_event=events.append,
		),
		daemon=True,
	)
	speaking.start()
	try:
		assert accepted.wait(WAIT_TIMEOUT)
		# The speaking thread must hold the admission lock through wrapper
		# registration. A nonblocking probe from this thread detects the gap.
		admission = env.driver._segmentHost._admission
		acquired = admission.acquire(blocking=False)
		if acquired:
			admission.release()
		assert not acquired
		cancelling = Thread(target=env.driver.cancel, daemon=True)
		cancelling.start()
		release_accept.set()
		speaking.join(WAIT_TIMEOUT)
		cancelling.join(WAIT_TIMEOUT)
		assert not speaking.is_alive() and not cancelling.is_alive()
		assert run_entered.wait(WAIT_TIMEOUT)
		release_run.set()
		assert run_finished.wait(WAIT_TIMEOUT)
		assert env.native.calls == []
		assert events == []
	finally:
		release_accept.set()
		release_run.set()


def test_cancel_releases_queued_work_without_running_its_native_message(env):
	speak(env, text="active")
	call = env.native.wait_call()
	events = speak(env, text="queued")[2]
	reference = weakref.ref(events)
	stopper = Thread(target=env.driver.cancel)
	stopper.start()
	call.return_release.set()
	stopper.join(WAIT_TIMEOUT)
	assert not stopper.is_alive()
	del events

	def collected():
		gc.collect()
		return reference() is None

	eventually(collected)
	assert len(env.native.calls) == 1


def test_delayed_old_index_callback_cannot_index_successor(env):
	speak(env, text="old")
	call = env.native.wait_call()
	assert call.done.wait(WAIT_TIMEOUT)
	old_index = env.players[0].retained_callbacks[0] if env.players[0].retained_callbacks else None
	# The real WavePlayer may retain an onDone closure even after stop.
	assert old_index is not None
	stopper = Thread(target=env.driver.cancel)
	stopper.start()
	call.return_release.set()
	stopper.join(WAIT_TIMEOUT)
	env.native.scripts.append({"auto_return": True})
	_, _, events = speak(env, text="new")
	env.native.wait_call(2)
	old_index()
	assert events.wait_one().kind is env.rt.models.EventKind.SEGMENT_DRAINED
	assert env.indexes == [7, 7]


def test_support_is_enabled_for_every_reported_profile_with_evidence_caveat(env):
	for version, audio in (("2025.1", "waveOut"), ("2026.3", "wasapi"), (None, None)):
		support = env.driver.get_segment_drain_support(nvda_version=version, audio_mode=audio)
		assert support.supported is True
		assert "unverified" in support.reason.lower()
		assert "RHVoice" in support.profile


def test_legacy_done_callback_can_cancel_without_deadlocking_worker(env):
	cancelled = Event()

	def cancel_from_done(**kwargs):
		env.driver.cancel()
		cancelled.set()

	env.inner.synthDoneSpeaking.notify = cancel_from_done
	env.native.scripts.append({"auto_return": True})
	# Only ordinary (legacy) speech notifies DONE; a segment's end is the runtime's.
	env.driver.speak(("legacy", env.commands.IndexCommand(7)))
	call = env.native.wait_call()
	assert cancelled.wait(WAIT_TIMEOUT)
	assert call.returned.wait(WAIT_TIMEOUT)


def test_cancel_waits_for_admitted_feed_and_stops_late_audio_before_successor(env):
	# The scheduler starts a successor on any engine once cancel() returns, so the
	# late feed must have returned and been stopped again by then.
	created = Event()
	original = env.inner.nvwave.WavePlayer
	order, at_return = [], []

	def blocked_player(**kwargs):
		player = original(**kwargs)
		player.feed_release.clear()
		feed, stop = player.feed, player.stop

		def recorded_feed(*args, **kwargs):
			result = feed(*args, **kwargs)
			order.append("fed")
			return result

		def recorded_stop():
			order.append("stop")
			return stop()

		player.feed, player.stop = recorded_feed, recorded_stop
		created.set()
		return player

	env.inner.nvwave.WavePlayer = blocked_player
	_, _, old_events = speak(env, text="old")
	old_call = env.native.wait_call()
	assert created.wait(WAIT_TIMEOUT)
	player = env.players[0]
	assert player.feed_entered.wait(WAIT_TIMEOUT)
	stopper = Thread(target=lambda: (env.driver.cancel(), at_return.extend(order)))
	stopper.start()
	assert player.stop_entered.wait(WAIT_TIMEOUT)
	assert stopper.is_alive()
	player.feed_release.set()
	old_call.return_release.set()
	stopper.join(WAIT_TIMEOUT)
	assert not stopper.is_alive()
	assert "fed" in at_return
	assert "stop" in at_return[at_return.index("fed") + 1 :]
	assert player.stops >= 2
	env.native.scripts.append({"auto_return": True})
	_, _, next_events = speak(env, text="new")
	assert next_events.wait_one().kind is env.rt.models.EventKind.SEGMENT_DRAINED
	assert old_events == []


def test_cancel_stops_again_after_settling_when_its_first_stop_failed(env):
	# Audio already queued keeps playing after a failed stop; the stop cancel()
	# makes once the worker settled is the one ordered before it returns.
	speak(env, text="old")
	call = env.native.wait_call()
	assert call.done.wait(WAIT_TIMEOUT)
	player = env.players[0]
	canceller = current_thread()
	stop, stops, first_stop = player.stop, [], Event()

	def failing_once_stop():
		# The lifecycle also stops from its own thread; only this thread's stops count.
		if current_thread() is not canceller:
			return stop()
		stops.append(call.returned.is_set())
		stop()
		if len(stops) == 1:
			first_stop.set()
			raise OSError("stop failed")

	player.stop = failing_once_stop
	# cancel() waits for the native call to settle; release the fake once its first stop ran.
	Thread(
		target=lambda: first_stop.wait(WAIT_TIMEOUT) and call.return_release.set(),
		daemon=True,
	).start()
	with pytest.raises(OSError, match="stop failed"):
		env.driver.cancel()
	# The inner cancel's stop ran before the native call returned; another followed after it.
	assert stops[0] is False
	assert True in stops[1:]


def test_terminate_releases_engine_after_stop_failure(env):
	env.native.scripts.append({"auto_return": True})
	_, _, events = speak(env)
	assert events.wait_one().kind is env.rt.models.EventKind.SEGMENT_DRAINED
	env.players[0].stop_error = OSError("stop failed")
	with pytest.raises(OSError, match="stop failed"):
		env.driver.terminate()
	assert env.native.engine_deleted
	assert env.players[0].closed


def test_message_cleanup_waits_for_admitted_native_callback(env):
	callback_entered, release_callback = Event(), Event()
	real_set_sample_rate = env.driver._SynthDriver__player.set_sample_rate
	calls = 0

	def held_set_sample_rate(rate):
		nonlocal calls
		calls += 1
		if calls == 2:
			callback_entered.set()
			assert release_callback.wait(HOLD_TIMEOUT)
		return real_set_sample_rate(rate)

	env.driver._SynthDriver__player.set_sample_rate = held_set_sample_rate

	def async_callback(callbacks, user_data):
		Thread(target=lambda: callbacks.set_sample_rate(22050, user_data), daemon=True).start()
		assert callback_entered.wait(WAIT_TIMEOUT)

	env.native.scripts.append({"auto_return": True, "async_callback": async_callback})
	_, _, events = speak(env)
	call = env.native.wait_call()
	assert call.returned.wait(WAIT_TIMEOUT)
	assert env.native.deleted == []
	assert events == []
	release_callback.set()
	assert events.wait_one().kind is env.rt.models.EventKind.SEGMENT_DRAINED
	assert env.native.deleted == [1]


def test_legacy_speak_keeps_inner_settings_snapshot_and_queue(env):
	env.driver.rate = 70
	env.driver.pitch = 30
	env.driver.volume = 80
	env.driver.rateBoost = True
	env.native.scripts.append({"auto_return": True})
	env.driver.speak(("legacy", env.commands.IndexCommand(7)))
	call = env.native.wait_call()
	assert call.returned.wait(WAIT_TIMEOUT)
	assert call.text == b"<speak>legacy</speak>"
	assert call.options.voice_profile == b"Alice"
	assert (call.options.rate, call.options.pitch, call.options.volume) == pytest.approx((0.4, -0.4, 0.6))
	assert call.options.boost == 2.5
	assert call.options.flags == env.inner.RHVoice_synth_flag.dont_clip_rate
	assert env.dones == [env.driver]


def test_rhvoice_shared_lifecycle_waits_for_nested_feed_and_final_idle(env):
	callback_entered, release_callback = Event(), Event()
	original_rate = env.driver._SynthDriver__player.set_sample_rate
	calls = 0

	def delayed_rate(rate):
		nonlocal calls
		calls += 1
		if calls == 2:
			callback_entered.set()
			assert release_callback.wait(HOLD_TIMEOUT)
			env.driver._SynthDriver__player.do_play(b"nested")
		return original_rate(rate)

	env.driver._SynthDriver__player.set_sample_rate = delayed_rate

	def callback(callbacks, user_data):
		Thread(target=lambda: callbacks.set_sample_rate(22050, user_data), daemon=True).start()
		assert callback_entered.wait(WAIT_TIMEOUT)
		env.players[0].block_idle_number = 3
		env.players[0].idle_release.clear()

	env.native.scripts.append({"auto_return": True, "async_callback": callback})
	_, _, old_events = speak(env, text="old")
	old_call = env.native.wait_call()
	assert old_call.returned.wait(WAIT_TIMEOUT)
	player = env.players[0]
	env.native.scripts.append({"auto_return": True})
	_, _, new_events = speak(env, segment=2, text="new")
	assert_no_successor_native_call(env)
	assert old_events == []
	release_callback.set()
	assert player.third_idle_entered.wait(WAIT_TIMEOUT)
	assert_no_successor_native_call(env)
	assert old_events == []
	player.idle_release.set()
	assert old_events.wait_one().kind is env.rt.models.EventKind.SEGMENT_DRAINED
	env.native.wait_call(2)
	assert new_events.wait_one().kind is env.rt.models.EventKind.SEGMENT_DRAINED


def test_rhvoice_shared_cancel_keeps_old_identity_until_retirement(env):
	created = Event()
	original = env.inner.nvwave.WavePlayer

	def blocked_player(**kwargs):
		player = original(**kwargs)
		player.feed_release.clear()
		created.set()
		return player

	env.inner.nvwave.WavePlayer = blocked_player
	_, _, old_events = speak(env, text="old")
	old_call = env.native.wait_call()
	assert created.wait(WAIT_TIMEOUT)
	player = env.players[0]
	assert player.feed_entered.wait(WAIT_TIMEOUT)
	original_id = old_call.user_data
	stopper = Thread(target=env.driver.cancel)
	stopper.start()
	assert player.stop_entered.wait(WAIT_TIMEOUT)
	env.native.scripts.append({"auto_return": True})
	_, _, new_events = speak(env, segment=2, text="new")
	assert_no_successor_native_call(env)
	assert original_id in tracked_segments(env.driver)
	player.feed_release.set()
	old_call.return_release.set()
	stopper.join(WAIT_TIMEOUT)
	assert not stopper.is_alive()
	env.native.wait_call(2)
	assert new_events.wait_one().kind is env.rt.models.EventKind.SEGMENT_DRAINED
	assert old_events == []
	assert original_id not in tracked_segments(env.driver)


def test_rhvoice_shared_token_cancel_clears_native_flag_before_successor(env):
	token, _, old_events = speak(env, text="old")
	old_call = env.native.wait_call()
	assert old_call.done.wait(WAIT_TIMEOUT)
	token.cancel()
	old_call.return_release.set()
	assert old_call.returned.wait(WAIT_TIMEOUT)
	env.native.scripts.append({"auto_return": True})
	_, _, next_events = speak(env, segment=2, text="new")
	env.native.wait_call(2)
	assert next_events.wait_one().kind is env.rt.models.EventKind.SEGMENT_DRAINED
	assert old_events == []


def test_reentrant_successor_during_concurrent_cancel_does_not_deadlock(env):
	done_entered, successor_queued = Event(), Event()
	successor_events = []

	def enqueue_from_done(**kwargs):
		if done_entered.is_set():
			return
		done_entered.set()
		assert env.players[0].stop_entered.wait(WAIT_TIMEOUT)
		successor_events.append(speak(env, segment=2, text="successor")[2])
		successor_queued.set()

	# A segment notifies no DONE; its done callback's idle still releases the
	# index on the worker, inside that callback.
	env.inner.synthIndexReached.notify = enqueue_from_done
	env.native.scripts.extend(({"auto_return": True}, {"auto_return": True}))
	speak(env, segment=1, text="old")
	env.native.wait_call()
	assert done_entered.wait(WAIT_TIMEOUT)
	stopper = Thread(target=env.driver.cancel)
	stopper.start()
	assert successor_queued.wait(WAIT_TIMEOUT)
	stopper.join(WAIT_TIMEOUT)
	assert not stopper.is_alive()
	env.native.wait_call(2)
	assert successor_events[0].wait_one().kind is env.rt.models.EventKind.SEGMENT_DRAINED


def test_cancel_invalidates_completion_waiting_for_async_delivery(env, monkeypatch):
	delivery_waiting, release_delivery = Event(), Event()
	lifecycle = env.driver._segmentHost._lifecycle
	queue_delivery = lifecycle._queue_delivery_locked

	def delayed_delivery(operation):
		delivery_waiting.set()
		assert release_delivery.wait(HOLD_TIMEOUT)
		queue_delivery(operation)

	monkeypatch.setattr(lifecycle, "_queue_delivery_locked", delayed_delivery)
	env.native.scripts.append({"auto_return": True})
	_, _, events = speak(env)
	assert delivery_waiting.wait(WAIT_TIMEOUT)
	stopper = Thread(target=env.driver.cancel)
	stopper.start()
	try:
		eventually(lambda: any(accepted_operations(segment_host(env.driver)).values()))
	finally:
		release_delivery.set()
	stopper.join(WAIT_TIMEOUT)
	assert not stopper.is_alive()
	assert events == []


def test_audio_index_listener_can_cancel_from_its_own_callback_thread(env):
	created = Event()
	real_player = env.inner.nvwave.WavePlayer

	def threaded_player(**kwargs):
		player = real_player(**kwargs)
		player.threaded_callbacks = True
		created.set()
		return player

	env.inner.nvwave.WavePlayer = threaded_player
	index_thread, cancelled = [], Event()

	def cancel_from_index(**kwargs):
		index_thread.append(current_thread())
		env.driver.cancel()
		cancelled.set()

	env.inner.synthIndexReached.notify = cancel_from_index
	env.native.scripts.append({"auto_return": True})
	_, _, events = speak(env)
	call = env.native.wait_call()
	assert created.wait(WAIT_TIMEOUT)
	assert cancelled.wait(WAIT_TIMEOUT)
	assert call.returned.wait(WAIT_TIMEOUT)
	assert index_thread[0] is not call.thread
	assert events == []


def test_stop_fault_before_deferred_terminal_delivery_fails_closed(env, monkeypatch):
	delivery_waiting, release_delivery = Event(), Event()
	lifecycle = env.driver._segmentHost._lifecycle
	queue_delivery = lifecycle._queue_delivery_locked

	def delayed_delivery(operation):
		delivery_waiting.set()
		assert release_delivery.wait(HOLD_TIMEOUT)
		queue_delivery(operation)

	monkeypatch.setattr(lifecycle, "_queue_delivery_locked", delayed_delivery)
	env.native.scripts.append({"auto_return": True})
	_, _, events = speak(env)
	assert delivery_waiting.wait(WAIT_TIMEOUT)
	env.players[0].stop_error = OSError("stop failed")
	stop_errors = []

	def stop_player():
		try:
			env.driver._SynthDriver__player.stop()
		except OSError as error:
			stop_errors.append(error)

	stopper = Thread(target=stop_player)
	stopper.start()
	try:
		eventually(lambda: segment_host(env.driver).control_error is not None)
	finally:
		release_delivery.set()
	stopper.join(WAIT_TIMEOUT)
	assert len(stop_errors) == 1
	assert events.wait_one().kind is env.rt.models.EventKind.SEGMENT_FAILED


def test_callback_cancel_does_not_wait_for_delivery_cancel_awaiting_that_callback(env):
	delivery_started, index_entered, delivery_stopped = Event(), Event(), Event()
	delivery_cancelled, index_cancelled = Event(), Event()
	delivery_thread = []
	original_stop = env.driver._SynthDriver__player.stop

	def observed_stop():
		if delivery_thread and current_thread() is delivery_thread[0]:
			delivery_stopped.set()
		return original_stop()

	env.driver._SynthDriver__player.stop = observed_stop

	def on_index(**kwargs):
		if not delivery_started.is_set():
			return
		index_entered.set()
		assert delivery_stopped.wait(WAIT_TIMEOUT)
		env.driver.cancel()
		index_cancelled.set()

	env.inner.synthIndexReached.notify = on_index

	def on_first_event(event):
		delivery_thread.append(current_thread())
		env.players[0].threaded_callbacks = True
		delivery_started.set()
		assert index_entered.wait(WAIT_TIMEOUT)
		env.driver.cancel()
		delivery_cancelled.set()

	env.native.scripts.extend(
		(
			{"auto_return": True},
			{"auto_return": True, "before_callbacks": lambda: delivery_started.wait(WAIT_TIMEOUT)},
		),
	)
	speak(env, segment=1, text="first", sink=on_first_event)
	speak(env, segment=2, text="second")
	assert env.native.wait_call(2)
	assert index_entered.wait(WAIT_TIMEOUT)
	assert delivery_cancelled.wait(WAIT_TIMEOUT)
	assert index_cancelled.wait(WAIT_TIMEOUT)


def test_admitted_late_feed_gets_final_idle_and_index_before_drain(env):
	late_callbacks = []

	def late_pcm_and_mark(callbacks, user_data):
		player = env.players[0]
		player.feed_release.clear()

		def emit_late():
			samples = (ctypes.c_short * 2)(3, 4)
			callbacks.play_speech(samples, 2, user_data)
			callbacks.process_mark(b"99", user_data)

		thread = Thread(target=emit_late, daemon=True)
		late_callbacks.append(thread)
		thread.start()
		assert player.second_feed_entered.wait(WAIT_TIMEOUT)

	env.native.scripts.append({"auto_return": True, "async_callback": late_pcm_and_mark})
	_, _, events = speak(env)
	call = env.native.wait_call()
	speech = tracked_segments(env.driver)[call.user_data]
	assert call.done.wait(WAIT_TIMEOUT)
	player = env.players[0]
	assert call.returned.wait(WAIT_TIMEOUT)
	assert player.second_idle_completed.wait(WAIT_TIMEOUT)
	eventually(lambda: not speech.admitting)
	assert events == []
	assert player.fed == [b"\x01\x00\x02\x00"]
	player.block_idle_number = 3
	player.idle_release.clear()
	player.feed_release.set()
	late_callbacks[0].join(WAIT_TIMEOUT)
	assert not late_callbacks[0].is_alive()
	try:
		assert player.third_idle_entered.wait(WAIT_TIMEOUT)
		assert events == []
	finally:
		player.idle_release.set()
	assert events.wait_one().kind is env.rt.models.EventKind.SEGMENT_DRAINED
	assert player.fed == [b"\x01\x00\x02\x00", b"\x03\x00\x04\x00"]
	assert env.indexes == [7, 99]
	assert player.stops == 0
	assert player.idle_count >= 3


def test_admitted_native_mark_can_enter_nested_feed_after_callback_gate_closes(env):
	mark_entered, release_mark = Event(), Event()
	mark_threads = []
	audio = env.driver._SynthDriver__player
	real_get_player = audio.get_player

	def held_get_player():
		player = real_get_player()
		if mark_threads and current_thread() is mark_threads[0]:
			mark_entered.set()
			assert release_mark.wait(HOLD_TIMEOUT)
		return player

	audio.get_player = held_get_player

	def late_mark(callbacks, user_data):
		def emit():
			samples = (ctypes.c_short * 2)(3, 4)
			callbacks.play_speech(samples, 2, user_data)
			callbacks.process_mark(b"99", user_data)

		thread = Thread(target=emit, daemon=True)
		mark_threads.append(thread)
		thread.start()
		assert mark_entered.wait(WAIT_TIMEOUT)

	env.native.scripts.append({"auto_return": True, "async_callback": late_mark})
	_, _, events = speak(env)
	call = env.native.wait_call()
	speech = tracked_segments(env.driver)[call.user_data]
	assert call.done.wait(WAIT_TIMEOUT)
	assert call.returned.wait(WAIT_TIMEOUT)
	player = env.players[0]
	assert player.second_idle_completed.wait(WAIT_TIMEOUT)
	eventually(lambda: not speech.admitting)
	assert speech.consumers == 1  # The admitted mark still owns its native lease.
	assert env.native.callbacks.process_mark(b"100", call.user_data) == 0
	assert player.fed == [b"\x01\x00\x02\x00"]
	assert env.indexes == [7]
	assert events == []
	player.block_idle_number = 3
	player.idle_release.clear()
	try:
		release_mark.set()
		mark_threads[0].join(WAIT_TIMEOUT)
		assert not mark_threads[0].is_alive()
		assert player.third_idle_entered.wait(WAIT_TIMEOUT)
		assert events == []
	finally:
		player.idle_release.set()
	assert events.wait_one().kind is env.rt.models.EventKind.SEGMENT_DRAINED
	assert player.fed == [b"\x01\x00\x02\x00", b"\x03\x00\x04\x00"]
	assert env.indexes == [7, 99]
	assert player.stops == 0


def test_ordinary_speech_waits_for_contextual_final_idle(env):
	# Parity probe for the VE/Cerence ordinary-speech ownership finding: the
	# single RHVoice worker keeps ordinary text behind the contextual final idle.
	env.native.scripts.append({})
	_, context, events = speak(env)
	call = env.native.wait_call()
	assert call.done.wait(WAIT_TIMEOUT)
	player = env.players[0]
	player.block_idle_number = 2
	player.idle_release.clear()
	call.return_release.set()
	assert player.second_idle_entered.wait(WAIT_TIMEOUT)
	entries = []
	assert env.dones == []
	env.native.scripts.append(
		{
			"auto_return": True,
			"before_callbacks": lambda: entries.append(player.idle_release.is_set()),
		},
	)
	env.driver.speak(("ordinary", env.commands.IndexCommand(11)))
	assert len(env.native.calls) == 1, "Ordinary speech entered native during the final idle"
	assert events == []
	player.idle_release.set()
	event = events.wait_one()
	ordinary = env.native.wait_call(2)
	assert ordinary.returned.wait(WAIT_TIMEOUT)
	assert entries == [True]
	eventually(lambda: env.dones)
	assert env.dones == [env.driver]
	assert event.kind is env.rt.models.EventKind.SEGMENT_DRAINED
	assert (event.source_id, event.segment_id) == (context.source_id, context.segment_id)
	assert len(events) == 1


def test_a_segment_and_an_ordinary_utterance_notify_exactly_one_done(env):
	env.native.scripts.append({"auto_return": True})
	_, _, events = speak(env)
	assert events.wait_one().kind is env.rt.models.EventKind.SEGMENT_DRAINED
	assert env.dones == []
	env.native.scripts.append({"auto_return": True})
	env.driver.speak(("legacy", env.commands.IndexCommand(8)))
	assert env.native.wait_call(2).returned.wait(WAIT_TIMEOUT)
	eventually(lambda: env.dones)
	assert env.dones == [env.driver]


def test_completed_ordinary_speech_does_not_stop_the_player(env):
	# Ordinary speech reaches every barrier; the host must not stop it.
	env.native.scripts.extend(({"auto_return": True},) * 3)
	env.driver.speak(("first",))
	env.driver.speak(("second",))
	_, _, events = speak(env, text="segment")
	assert events.wait_one().kind is env.rt.models.EventKind.SEGMENT_DRAINED
	assert env.players[0].stops == 0


def test_failed_ordinary_speech_stops_the_player(env):
	# Like the other host engines, a failed ordinary message discards its audio.
	env.native.scripts.extend(({"auto_return": True, "result": 0}, {"auto_return": True}))
	env.driver.speak(("failed",))
	_, _, events = speak(env, text="segment")
	assert events.wait_one().kind is env.rt.models.EventKind.SEGMENT_DRAINED
	assert env.players[0].stops == 1


def test_speak_after_terminate_fails_through_lifecycle_delivery(env):
	env.driver.terminate()
	env.driver.terminate()  # Repeated terminate must stay idempotent.
	caller = get_ident()
	events, threads = [], []
	received = Event()
	token = env.scheduler.CancellationToken()
	context = env.rt.models.PlaybackContext(object(), 19)

	def sink(event):
		events.append(event)
		threads.append(get_ident())
		received.set()

	env.driver.speak_segment(
		("after terminate", env.commands.IndexCommand(7)),
		token,
		context=context,
		on_event=sink,
	)
	assert received.wait(WAIT_TIMEOUT), "terminated driver dropped the segment silently"
	# Give a duplicate failure time to arrive before counting.
	quiet_period()
	assert len(events) == 1
	assert events[0].kind is env.rt.models.EventKind.SEGMENT_FAILED
	assert events[0].source_id is context.source_id
	assert events[0].segment_id == 19
	assert str(events[0].error) == "RHVoice driver has terminated"
	assert threads == [delivery_thread(segment_lifecycle(segment_host(env.driver))).ident]
	assert threads[0] != caller
	assert env.native.calls == []


def test_native_callback_after_owner_collection_refuses(env):
	module = sys.modules[type(env.driver).__module__]

	class Gone:
		pass

	owner = Gone()
	calls = []
	done = module._NativeCallback(owner, lambda *args: calls.append(args), True)
	speech = module._NativeCallback(owner, lambda *args: calls.append(args), False)
	del owner
	gc.collect()
	assert done(1, 2, 7) is None
	assert speech(1, 2, 7) == 0
	assert calls == []


def hold_conversion(env, monkeypatch):
	"""Hold SsmlConverter.convertToXml until the returned release event is set."""
	entered, release = Event(), Event()
	convert = env.inner.SsmlConverter.convertToXml

	def held(converter, commands):
		entered.set()
		assert release.wait(HOLD_TIMEOUT), "test did not release the conversion"
		return convert(converter, commands)

	monkeypatch.setattr(env.inner.SsmlConverter, "convertToXml", held)
	return entered, release


def returns_while_held(action, release):
	"""Run action on a thread; True when it returned before the conversion was released."""
	done = Event()
	Thread(target=lambda: (action(), done.set()), daemon=True).start()
	try:
		return done.wait(WAIT_TIMEOUT)
	finally:
		release.set()


def test_cancel_does_not_wait_for_a_segment_conversion(env, monkeypatch):
	entered, release = hold_conversion(env, monkeypatch)
	_, _, events = speak(env, text="held")
	assert entered.wait(WAIT_TIMEOUT)
	assert returns_while_held(env.driver.cancel, release), "cancel() waited for the SSML conversion"
	quiet_period()
	assert env.native.calls == []
	assert events == []
	assert tracked_segments(env.driver) == {}
	# The cancelled segment's XML never reaches RHVoice; its successor speaks its own text.
	env.native.scripts.append({"auto_return": True})
	_, _, successor = speak(env, segment=2, text="next")
	assert successor.wait_one().kind is env.rt.models.EventKind.SEGMENT_DRAINED
	assert len(env.native.calls) == 1
	assert env.native.calls[0].text == b"<speak>next</speak>"


def test_terminate_does_not_wait_for_a_segment_conversion(env, monkeypatch):
	entered, release = hold_conversion(env, monkeypatch)
	speak(env, text="held")
	assert entered.wait(WAIT_TIMEOUT)
	assert returns_while_held(env.driver.terminate, release), "terminate() waited for the SSML conversion"
	quiet_period()
	assert env.native.calls == []
	assert tracked_segments(env.driver) == {}


def test_cancel_does_not_wait_for_an_ordinary_conversion(env, monkeypatch):
	entered, release = hold_conversion(env, monkeypatch)
	env.native.scripts.append({"auto_return": True})
	speaking = Thread(target=lambda: env.driver.speak(("legacy",)), daemon=True)
	speaking.start()
	assert entered.wait(WAIT_TIMEOUT)
	assert returns_while_held(env.driver.cancel, release), "cancel() waited for the SSML conversion"
	speaking.join(WAIT_TIMEOUT)
	assert not speaking.is_alive()
	# The cancel returned before the utterance existed, so it is queued; production's second
	# stop is the scheduler's after speak returns.
	call = env.native.wait_call()
	assert call.text == b"<speak>legacy</speak>"
	assert call.returned.wait(WAIT_TIMEOUT)
	env.driver.cancel()
	eventually(lambda: tracked_segments(env.driver) == {})


def failing_conversion(converter, commands):
	raise ValueError("conversion failed")


def test_a_failing_segment_conversion_fails_the_segment_and_leaks_nothing(env, monkeypatch):
	monkeypatch.setattr(env.inner.SsmlConverter, "convertToXml", failing_conversion)
	_, _, failed = speak(env)
	event = failed.wait_one()
	assert event.kind is env.rt.models.EventKind.SEGMENT_FAILED
	assert isinstance(event.error, ValueError)
	assert env.native.calls == []
	assert tracked_segments(env.driver) == {}
	monkeypatch.undo()
	env.native.scripts.append({"auto_return": True})
	_, _, events = speak(env, segment=2)
	assert events.wait_one().kind is env.rt.models.EventKind.SEGMENT_DRAINED


def test_speech_the_inner_queue_refuses_leaks_nothing(env, monkeypatch):
	def refuse(task):
		raise OSError("queue refused")

	monkeypatch.setattr(env.driver._inner.ttsQueue, "put", refuse)
	with pytest.raises(OSError, match="queue refused"):
		env.driver.speak(("bad",))
	assert tracked_segments(env.driver) == {}
	monkeypatch.undo()
	env.native.scripts.append({"auto_return": True})
	_, _, events = speak(env)
	assert events.wait_one().kind is env.rt.models.EventKind.SEGMENT_DRAINED


def test_a_failing_ordinary_conversion_raises_and_leaks_nothing(env, monkeypatch):
	monkeypatch.setattr(env.inner.SsmlConverter, "convertToXml", failing_conversion)
	with pytest.raises(ValueError, match="conversion failed"):
		env.driver.speak(("bad",))
	assert tracked_segments(env.driver) == {}
	monkeypatch.undo()
	env.native.scripts.append({"auto_return": True})
	env.driver.speak(("good",))
	assert env.native.wait_call().returned.wait(WAIT_TIMEOUT)
	eventually(lambda: env.dones == [env.driver])


@pytest.mark.parametrize("kind", ["ordinary", "segment"])
def test_a_final_idle_failure_fails_only_that_record(env, kind):
	error = OSError("final idle failed")
	env.native.scripts.append({})
	if kind == "segment":
		_, _, events = speak(env)
	else:
		host, retired = segment_host(env.driver), []
		retire = host.retire

		def recording_retire(record, **kwargs):
			retired.append(record)
			return retire(record, **kwargs)

		host.retire = recording_retire
		env.driver.speak(("ordinary", env.commands.IndexCommand(11)))
	call = env.native.wait_call()
	assert call.done.wait(WAIT_TIMEOUT)
	player = env.players[0]
	idle = player.idle

	def final_idle_fails():
		# The inner callback and the inner SpeakText idle first; the third idle is the worker's
		# final idle, after the native call returned.
		idle()
		if player.idle_count == 3:
			raise error

	player.idle = final_idle_fails
	call.return_release.set()
	if kind == "segment":
		event = events.wait_one()
		assert event.kind is env.rt.models.EventKind.SEGMENT_FAILED
		assert event.error is error
	else:
		eventually(lambda: retired)
		assert retired[0].error is error
	# The worker survived: the next request speaks and drains.
	player.idle = idle
	env.native.scripts.append({"auto_return": True})
	_, context, following = speak(env, segment=2, text="next")
	event = following.wait_one()
	assert (event.kind, event.segment_id) == (env.rt.models.EventKind.SEGMENT_DRAINED, context.segment_id)


def test_a_cancel_stop_failure_latches_and_raises(env):
	speak(env, text="old")
	call = env.native.wait_call()
	assert call.done.wait(WAIT_TIMEOUT)
	player = env.players[0]
	canceller = current_thread()
	stop, first_stop, error = player.stop, Event(), OSError("final stop failed")

	def stop_failing_after_settle():
		stop()
		if current_thread() is canceller:
			first_stop.set()
			# Only the stop cancel() makes once the worker settled fails; the inner cancel's succeeded.
			if call.returned.is_set():
				raise error

	player.stop = stop_failing_after_settle
	Thread(target=lambda: first_stop.wait(WAIT_TIMEOUT) and call.return_release.set(), daemon=True).start()
	with pytest.raises(OSError) as raised:
		env.driver.cancel()
	player.stop = stop
	assert raised.value is error
	assert segment_host(env.driver).control_error is error
