"""Routing and all-or-nothing request construction contracts."""

import builtins
import importlib
import sys
from threading import Event
from types import SimpleNamespace

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st
from runtime_harness import (
	FakePlayback,
	RecordingOutput,
	load_scheduler,
	tracked_requests,
	worker_queue_empty,
)
from waiting import HOLD_TIMEOUT, WAIT_TIMEOUT


@pytest.fixture
def builder(monkeypatch, rt):
	original = builtins.__import__

	def pure_import(name, *args, **kwargs):
		assert name not in {
			"driver",
			"speech",
			"speech.commands",
			"config",
			"synthDriverHandler",
			"logHandler",
		}
		assert ".driver" not in name and ".bridge" not in name
		return original(name, *args, **kwargs)

	monkeypatch.setattr(builtins, "__import__", pure_import)
	load_scheduler(monkeypatch, rt)
	name = rt.package.__name__ + ".requestBuilder"
	monkeypatch.delitem(sys.modules, name, raising=False)
	return importlib.import_module(name)


@pytest.fixture
def recording_manager(builder):
	class RecordingManager:
		def __init__(self):
			self.speech = []
			self.breaks = []
			self.tasks = []
			self.submit_count = 0
			self.ports = {key: FakePlayback() for key in ("Fake:a", "Fake:b")}

		def new_request(self):
			self.request = object()
			return self.request

		def append_speech(self, request, playback, key, commands):
			assert request is self.request
			assert playback is self.ports[key]
			assert isinstance(commands, tuple)
			self.speech.append((key, commands))
			self.tasks.append(("speech", key, commands))

		def append_break(self, request, seconds):
			assert request is self.request
			self.breaks.append(seconds)
			self.tasks.append(("break", seconds))

		def submit_request(self, request):
			assert request is self.request
			self.submit_count += 1
			return True

		def run(self, sequence, default="Fake:a", **options):
			return builder.queue_speech_sequence(self, sequence, default, self.ports.get, **options)

	return RecordingManager


@pytest.fixture
def recording_builder(recording_manager):
	return recording_manager()


def test_unavailable_segment_does_not_block_next_voice(recording_builder, rt):
	select, pause = rt.models.SelectVoice, rt.models.Pause
	assert recording_builder.run(
		[
			"A",
			select("missing:x"),
			"skip",
			999,
			pause(1),
			select("Fake:b"),
			"B",
			pause(0.2),
		],
	)
	assert recording_builder.speech == [("Fake:a", ("A",)), ("Fake:b", ("B",))]
	assert recording_builder.breaks == [0.2]
	assert recording_builder.submit_count == 1


def test_unavailable_default_and_repeated_missing_voices_recover(recording_builder, rt):
	select, pause = rt.models.SelectVoice, rt.models.Pause
	assert recording_builder.run(
		[
			"skip",
			999,
			pause(1),
			select("missing:y"),
			"skip again",
			select("missing:z"),
			pause(2),
			select("Fake:b"),
			"B",
		],
		default="missing:x",
	)
	assert recording_builder.tasks == [("speech", "Fake:b", ("B",))]
	assert recording_builder.submit_count == 1


def test_valid_indexes_and_breaks_keep_input_order(recording_builder, rt):
	select, pause = rt.models.SelectVoice, rt.models.Pause
	index = object()
	sequence = [index, "A", 11, pause(0.1), "after", select("Fake:b"), 22, "B", pause(0.2)]
	assert recording_builder.run(sequence)
	sequence.clear()
	assert recording_builder.tasks == [
		("speech", "Fake:a", (index, "A", 11)),
		("break", 0.1),
		("speech", "Fake:a", ("after",)),
		("speech", "Fake:b", (22, "B")),
		("break", 0.2),
	]
	assert recording_builder.speech[0][1][0] is index
	assert recording_builder.submit_count == 1


@pytest.fixture
def runtime(monkeypatch, rt, builder):
	scheduler = sys.modules[rt.package.__name__ + ".scheduler"]
	output = RecordingOutput()
	manager = scheduler.TaskManager(output)
	requests = []
	original = manager.new_request

	def new_request():
		request = original()
		requests.append(request)
		return request

	monkeypatch.setattr(manager, "new_request", new_request)
	value = SimpleNamespace(
		manager=manager,
		output=output,
		requests=requests,
		scheduler=scheduler,
		port=FakePlayback(),
	)
	yield value
	manager.shutdown()


@pytest.mark.parametrize("kind", ["empty", "unavailable", "break_only"])
def test_requests_without_speech_do_not_notify_done(builder, runtime, rt, kind):
	sequences = {
		"empty": [],
		"unavailable": ["skip", 999, rt.models.Pause(1)],
		"break_only": [rt.models.Pause(0)],
	}
	resolve = lambda key: None if kind == "unavailable" else runtime.port
	assert builder.queue_speech_sequence(runtime.manager, sequences[kind], "Fake:a", resolve)
	runtime.manager._q.join()
	request = runtime.requests[0]
	assert request.state is runtime.scheduler.RequestState.COMPLETED
	assert tracked_requests(runtime.manager) == {}
	assert runtime.output.done_count == 0
	assert runtime.port.spoken == []


def test_whole_request_waits_for_generator_and_trailing_break(builder, runtime, rt, monkeypatch):
	break_entered, release_break = Event(), Event()
	manager, port = runtime.manager, runtime.port

	def on_speak():
		for command in port.spoken[-1][0]:
			if isinstance(command, int):
				manager.on_event(rt.models.PlaybackEvent(rt.models.EventKind.INDEX, port.source_id, command))
		manager.on_event(rt.models.PlaybackEvent(rt.models.EventKind.DONE, port.source_id))

	port.on_speak = on_speak
	submissions = []
	original_submit = manager.submit_request

	def submit(request):
		submissions.append(request)

		def wait(seconds):
			assert seconds == 0.2
			break_entered.set()
			assert release_break.wait(HOLD_TIMEOUT)

		monkeypatch.setattr(request.token, "wait", wait)
		return original_submit(request)

	monkeypatch.setattr(manager, "submit_request", submit)

	def sequence():
		yield "A"
		yield 11
		yield rt.models.SelectVoice("missing:x")
		assert worker_queue_empty(manager)
		assert port.spoken == []
		yield 999
		yield rt.models.Pause(1)
		yield rt.models.SelectVoice("Fake:b")
		yield 22
		yield "B"
		yield rt.models.Pause(0.2)
		assert submissions == []

	try:
		assert builder.queue_speech_sequence(
			manager,
			sequence(),
			"Fake:a",
			lambda key: None if key == "missing:x" else port,
		)
		assert break_entered.wait(WAIT_TIMEOUT)
		assert runtime.output.indexes == [11, 22]
		assert runtime.output.done_count == 0
		assert port.activated == ["Fake:a", "Fake:b"]
		assert [commands for commands, token in port.spoken] == [("A", 11), (22, "B")]
		assert len(submissions) == 1
		assert not runtime.requests[0].tasks[-1].future.done()
	finally:
		release_break.set()
	assert runtime.output.wait_done() == 1


def test_generator_failure_aborts_unsubmitted_request(builder, runtime, rt):
	error = RuntimeError("generator failed")

	def sequence():
		yield "A"
		yield rt.models.Pause(0.1)
		raise error

	with pytest.raises(RuntimeError) as caught:
		builder.queue_speech_sequence(runtime.manager, sequence(), "Fake:a", lambda key: runtime.port)
	assert caught.value is error
	request = runtime.requests[0]
	assert request.state is runtime.scheduler.RequestState.FAILED
	assert tracked_requests(runtime.manager) == {}
	assert all(task.future.exception() is error for task in request.tasks)
	assert request.tasks
	assert runtime.port.spoken == []
	assert worker_queue_empty(runtime.manager)
	assert runtime.output.done_count == 0


@pytest.mark.parametrize("initial", [False, True])
def test_resolver_failure_aborts_request(builder, runtime, rt, initial):
	error = RuntimeError("resolver failed")

	def resolve(key):
		if initial or key == "broken:x":
			raise error
		return runtime.port

	with pytest.raises(RuntimeError) as caught:
		builder.queue_speech_sequence(
			runtime.manager,
			["A", rt.models.SelectVoice("broken:x"), "B"],
			"Fake:a",
			resolve,
		)
	assert caught.value is error
	request = runtime.requests[0]
	assert request.state is runtime.scheduler.RequestState.FAILED
	assert tracked_requests(runtime.manager) == {}
	assert all(task.future.exception() is error for task in request.tasks)
	assert bool(request.tasks) is not initial
	assert runtime.port.spoken == []
	assert runtime.output.done_count == 0


@pytest.mark.parametrize("stop", ["cancel", "shutdown"])
@pytest.mark.parametrize("next_command", ["speech", "break", "end", "error"])
def test_cancel_during_build_returns_false(builder, runtime, rt, stop, next_command):
	def sequence():
		yield "A"
		yield rt.models.Pause(0)
		getattr(runtime.manager, stop)()
		if next_command == "speech":
			yield "B"
		elif next_command == "break":
			yield rt.models.Pause(1)
		elif next_command == "error":
			raise RuntimeError("late generator failure")

	assert (
		builder.queue_speech_sequence(
			runtime.manager,
			sequence(),
			"Fake:a",
			lambda key: runtime.port,
		)
		is False
	)
	request = runtime.requests[0]
	assert request.state is runtime.scheduler.RequestState.CANCELLED
	assert tracked_requests(runtime.manager) == {}
	assert all(task.future.cancelled() for task in request.tasks)
	assert runtime.port.spoken == []
	assert runtime.output.done_count == 0


def test_cancel_during_build_stops_at_the_next_voice_change(builder, runtime, rt):
	resolved = []

	def resolve(key):
		resolved.append(key)
		return runtime.port

	def sequence():
		yield "A"
		runtime.manager.cancel()
		yield rt.models.SelectVoice("Fake:b")
		yield "B"

	assert builder.queue_speech_sequence(runtime.manager, sequence(), "Fake:a", resolve) is False
	assert resolved == ["Fake:a"]
	assert runtime.port.spoken == []


def test_cancel_during_build_stops_at_the_next_pause(builder, runtime, rt, monkeypatch):
	breaks = []
	append_break = runtime.manager.append_break

	def recording_break(request, seconds):
		breaks.append(seconds)
		return append_break(request, seconds)

	monkeypatch.setattr(runtime.manager, "append_break", recording_break)

	def sequence():
		yield "A"
		runtime.manager.cancel()
		yield rt.models.Pause(0.1)
		yield "B"

	assert (
		builder.queue_speech_sequence(runtime.manager, sequence(), "Fake:a", lambda key: runtime.port)
		is False
	)
	assert breaks == []
	assert runtime.port.spoken == []


def test_shutdown_before_build_returns_false(builder, runtime):
	runtime.manager.shutdown()
	assert (
		builder.queue_speech_sequence(
			runtime.manager,
			["A"],
			"Fake:a",
			lambda key: runtime.port,
		)
		is False
	)
	assert runtime.requests == []


def test_cancellation_between_error_check_and_abort_returns_false(
	builder,
	runtime,
	rt,
	monkeypatch,
):
	original_abort = runtime.manager.abort_request
	error = RuntimeError("generator failed")

	def abort_after_stop(request, caught):
		assert request.state is runtime.scheduler.RequestState.BUILDING
		assert caught is error
		runtime.manager.cancel()
		original_abort(request, caught)

	monkeypatch.setattr(runtime.manager, "abort_request", abort_after_stop)

	def sequence():
		yield "A"
		yield rt.models.Pause(0)
		raise error

	assert (
		builder.queue_speech_sequence(runtime.manager, sequence(), "Fake:a", lambda key: runtime.port)
		is False
	)
	request = runtime.requests[0]
	assert request.state is runtime.scheduler.RequestState.CANCELLED
	assert tracked_requests(runtime.manager) == {}
	assert len(request.tasks) == 2
	assert all(task.future.cancelled() for task in request.tasks)
	assert runtime.port.spoken == []
	assert runtime.output.done_count == 0


@pytest.mark.parametrize("repeat_selection", [False, True])
def test_select_pause_and_end_flush_only_nonempty_segments(recording_builder, rt, repeat_selection):
	select, pause = rt.models.SelectVoice, rt.models.Pause
	selections = [select("Fake:b")] * (2 if repeat_selection else 1)
	assert recording_builder.run(["A", *selections, "B", pause(0.2), "C"])
	assert recording_builder.tasks == [
		("speech", "Fake:a", ("A",)),
		("speech", "Fake:b", ("B",)),
		("break", 0.2),
		("speech", "Fake:b", ("C",)),
	]
	assert recording_builder.submit_count == 1


def test_command_and_index_only_segments_are_preserved(recording_builder, rt):
	command, index = object(), object()
	assert recording_builder.run([command, rt.models.SelectVoice("Fake:b"), index])
	assert recording_builder.tasks == [
		("speech", "Fake:a", (command,)),
		("speech", "Fake:b", (index,)),
	]
	assert recording_builder.submit_count == 1


# Commands that say nothing (2026-12-29-phase62-core-engine-fixes-design.md, 4). An index is a number here.


def silent(command):
	return isinstance(command, int) or (isinstance(command, str) and not command.strip())


@pytest.fixture
def segments(recording_manager, rt):
	"""The segments and pauses of a sequence, written as they are expected: a voice is selected by "a:",
	"b:" or "missing:", a pause is a float."""

	def run(*sequence, default="a:"):
		def command(item):
			if isinstance(item, float):
				return rt.models.Pause(item)
			if item in ("a:", "b:", "missing:"):
				return rt.models.SelectVoice(voice_key(item))
			return item

		recorder = recording_manager()
		assert recorder.run(map(command, sequence), voice_key(default), is_silent=silent)
		return [
			task[1] if task[0] == "break" else (task[1].removeprefix("Fake:") + ":", *task[2])
			for task in recorder.tasks
		]

	def voice_key(name):
		return "Fake:" + name.removesuffix(":")

	return run


PARAMETER = object()


@pytest.mark.parametrize(
	("sequence", "expected"),
	[
		pytest.param(["A", "b:", 7], [("a:", "A", 7)], id="ends the text before it"),
		pytest.param(["A", "b:", " ", 7, " "], [("a:", "A", " ", 7, " ")], id="blank text"),
		pytest.param(["A", "b:", 7, "a:"], [("a:", "A", 7)], id="several voices"),
		pytest.param(["A", "b:", 7, "a:", "B"], [("a:", "A", 7), ("a:", "B")], id="not over two voices"),
		pytest.param(["A", "b:", 7, "B"], [("a:", "A"), ("b:", 7, "B")], id="starts the next text"),
		pytest.param(["b:", 7, "B"], [("b:", 7, "B")], id="starts the first text"),
		pytest.param([7, "b:", 8, "B"], [("b:", 7, 8, "B")], id="held over a voice change"),
	],
)
def test_an_index_goes_with_the_text_beside_it(segments, sequence, expected):
	assert segments(*sequence) == expected


def test_parameters_stay_with_the_text_they_come_with(segments):
	assert segments("A", "b:", 7, PARAMETER, "B", "a:", 8) == [("a:", "A"), ("b:", 7, PARAMETER, "B", 8)]


@pytest.mark.parametrize(
	("sequence", "expected"),
	[
		(["A", 0.5, 7], [("a:", "A"), 0.5, ("a:", 7)]),
		(["A", 0.5, 7, 0.1, "B"], [("a:", "A"), 0.5, ("a:", 7), 0.1, ("a:", "B")]),
		(["A", 0.5, 7, "b:", "B"], [("a:", "A"), 0.5, ("b:", 7, "B")]),
		(["A", 0.5, "b:", 7], [("a:", "A"), 0.5, ("b:", 7)]),
		(["A", "b:", 7, 0.5, "B"], [("a:", "A", 7), 0.5, ("b:", "B")]),
	],
	ids=["at the end", "between pauses", "before a voice", "after a voice", "before the pause"],
)
def test_an_index_stays_on_its_side_of_a_pause(segments, sequence, expected):
	assert segments(*sequence) == expected


@pytest.mark.parametrize(
	("sequence", "expected"),
	[([7], [("a:", 7)]), (["b:", 7], [("b:", 7)]), ([7, "b:"], [("b:", 7)])],
)
def test_a_request_of_only_an_index_has_one_segment(segments, sequence, expected):
	assert segments(*sequence) == expected


def test_an_unknown_command_opens_the_voice(segments):
	assert segments("A", "b:", PARAMETER) == [("a:", "A"), ("b:", PARAMETER)]


@pytest.mark.parametrize(
	("sequence", "expected"),
	[
		(["A", "missing:", 7], [("a:", "A", 7)]),
		([7, "missing:"], [("a:", 7)]),
		([7, "missing:", "X"], [("a:", 7)]),
		([7, "missing:", 0.5], [("a:", 7)]),
		([7, "b:", 8, "missing:", "X"], [("b:", 7, 8)]),
		([7, "missing:", 8, "b:", "B"], [("b:", 7, 8, "B")]),
		# Its text is not spoken, so what follows it has no place.
		([7, "missing:", "X", 8, "X", "b:", "B"], [("a:", 7), ("b:", "B")]),
	],
)
def test_a_voice_without_playback_takes_no_index_from_another_voice(segments, sequence, expected):
	# NVDA waits for every index it has sent.
	assert segments(*sequence) == expected


def test_a_default_voice_without_playback_leaves_the_index_to_the_next_voice(segments):
	assert segments(7, "b:", "B", default="missing:") == [("b:", 7, "B")]


@pytest.mark.parametrize("stop", ["cancel", "shutdown"])
@pytest.mark.parametrize("then", ["end", "voice", "pause", "text"])
def test_cancel_with_only_silent_commands_held_returns_false(builder, runtime, rt, stop, then):
	def sequence():
		yield rt.models.SelectVoice("Fake:b")
		yield 7
		getattr(runtime.manager, stop)()
		if then == "voice":
			yield rt.models.SelectVoice("Fake:a")
		elif then == "pause":
			yield rt.models.Pause(1)
		elif then == "text":
			yield "B"

	resolve = lambda key: runtime.port
	queue = builder.queue_speech_sequence
	assert queue(runtime.manager, sequence(), "Fake:a", resolve, is_silent=silent) is False
	(request,) = runtime.requests
	assert request.state is runtime.scheduler.RequestState.CANCELLED
	assert request.tasks == []
	assert runtime.port.spoken == []


# Every item is different, so that a test can tell them apart. "missing" has no playback.
KINDS = ["text", "blank", "index", "parameter", "pause", "Fake:a", "Fake:b", "missing"]


def items(rt, kinds):
	make = {
		"text": lambda number: f"text {number}",
		"blank": lambda number: " " * (number + 1),
		"index": lambda number: number,
		"parameter": lambda number: object(),
		"pause": lambda number: rt.models.Pause(number / 10),
	}
	return [
		make[kind](number) if kind in make else rt.models.SelectVoice(kind)
		for number, kind in enumerate(kinds)
	]


def with_voices(rt, sequence, default):
	"""Each item but the voice changes, with the voice selected last."""
	voice, result = default, []
	for item in sequence:
		if isinstance(item, rt.models.SelectVoice):
			voice = item.voice_key
		else:
			result.append((voice, item))
	return result


def in_order(part, whole):
	"""Whether part is whole with some items left out."""
	rest = iter(whole)
	return all(any(item is other for other in rest) for item in part)


random_sequences = given(
	kinds=st.lists(st.sampled_from(KINDS), max_size=14),
	default=st.sampled_from(["Fake:a", "missing"]),
)
several_examples = settings(suppress_health_check=[HealthCheck.function_scoped_fixture])


@several_examples
@random_sequences
def test_random_sequences_keep_their_text_order_and_indexes(recording_manager, rt, kinds, default):
	sequence = items(rt, kinds)
	recorder = recording_manager()
	assert recorder.run(sequence, default, is_silent=silent)
	given_items = with_voices(rt, sequence, default)
	playable = [(voice, item) for voice, item in given_items if voice != "missing"]
	pauses = {item.seconds: item for _voice, item in given_items if isinstance(item, rt.models.Pause)}
	segments = [([pauses[task[1]]] if task[0] == "break" else list(task[2])) for task in recorder.tasks]
	spoken = [(task[1], item) for task in recorder.tasks if task[0] == "speech" for item in task[2]]

	# What says something, and every pause, is where a voice that can play was selected.
	assert [entry for entry in spoken if not silent(entry[1])] == [
		(voice, item)
		for voice, item in playable
		if not silent(item) and not isinstance(item, rt.models.Pause)
	]
	assert recorder.breaks == [item.seconds for _voice, item in playable if isinstance(item, rt.models.Pause)]
	# Nothing changes its place, and what a voice would have been given is not lost with another one.
	heard = [item for segment in segments for item in segment]
	assert in_order(heard, [item for _voice, item in given_items])
	assert {id(item) for _voice, item in playable} <= set(map(id, heard))
	# A segment that says nothing has a pause or an end of the request on both sides.
	if "missing" not in (default, *kinds):
		sides = [None, *(task[0] for task in recorder.tasks), None]
		for number, task in enumerate(recorder.tasks):
			if task[0] == "speech" and all(map(silent, task[2])):
				assert "speech" not in (sides[number], sides[number + 2])


@several_examples
@random_sequences
def test_without_is_silent_every_voice_change_ends_a_segment(recording_manager, rt, kinds, default):
	sequence = items(rt, kinds)
	recorder = recording_manager()
	assert recorder.run(sequence, default)
	expected, voice, chunks = [], default, []

	def end():
		if chunks and voice != "missing":
			expected.append(("speech", voice, tuple(chunks)))
		chunks.clear()

	for item in sequence:
		if isinstance(item, rt.models.SelectVoice):
			end()
			voice = item.voice_key
		elif isinstance(item, rt.models.Pause):
			end()
			if voice != "missing":
				expected.append(("break", item.seconds))
		else:
			chunks.append(item)
	end()
	assert recorder.tasks == expected
