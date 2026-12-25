"""What an engine keeps when it speaks through WorldVoice's manager, adapters, bridge and scheduler.

Each repository runs these tests for its own engines: a test module imports them with
``from runtime_drain_contract import *`` and gives the fixtures engine (the name of one engine of the
composition), assemble_engines (it composes the engines, with the options of
runtime_drain_integration_harness.assemble), composition (that, assembled with none of them) and
two_voices (an engine of the composition with two voices, and their ids). WorldVoice-engines does so for
VE and Cerence.
"""

import sys
from concurrent.futures import TimeoutError

import pytest
from addon_loader import WORLDVOICE, load_definitions
from waiting import WAIT_TIMEOUT, eventually, stays_unset


def words_of(text):
	"""The test words a native call received, whatever markup the wrapper added."""
	return [word for word in ("first", "second") if word in str(text)]


def synth_driver_over(manager):
	"""The real SynthDriver._set_voice over manager, without NVDA's base class."""
	namespace = load_definitions(WORLDVOICE / "__init__.py", ["SynthDriver"], {}, members={"_set_voice"})
	synth = namespace["SynthDriver"]()
	synth._voiceManager = manager
	synth._voice = None
	return synth


def test_wrapper_index_precedes_audio_drain_and_request_done(composition, engine):
	c = composition
	request = c.submit(("hello", c.commands.IndexCommand(703)), engine)
	control = c.controls[engine]
	barrier = control.tail()
	assert c.output.indexes == [703]
	assert c.output.drains == []
	assert c.output.dones == []
	assert not request.tasks[0].future.done()
	assert control.player.fed
	barrier.release.set()
	c.wait_done()
	assert request.tasks[0].future.result(timeout=WAIT_TIMEOUT) is True
	assert [kind for kind, _ in c.output.timeline] == ["index", "drain", "done"]


def test_requests_keep_speaking_after_the_index_range_is_used(assemble_engines, engine):
	# Before the fix the fourth request failed: three wire indexes had been used and never came back.
	c = assemble_engines(index_range=(1, 3))
	try:
		control = c.controls[engine]
		requests = []
		for number in range(1, 9):
			requests.append(c.submit(("hello", c.commands.IndexCommand(700 + number)), engine))
			control.tail(number).release.set()
			c.wait_done(number)
		assert c.output.indexes == list(range(701, 709))
		assert all(request.state is c.scheduler.RequestState.COMPLETED for request in requests)
		wires = [
			command.index
			for commands in control.commands
			for command in commands
			if isinstance(command, c.commands.IndexCommand)
		]
		assert wires == [1, 2, 3, 1, 2, 3, 1, 2]
	finally:
		c.close()


def test_next_engine_starts_only_after_segment_drain(composition, engine):
	c = composition
	a = engine
	*_, b = (name for name in c.controls if name != engine)
	request = c.submit(
		(
			"first",
			c.rt.models.Pause(0.001),
			c.rt.models.SelectVoice(c.key(b)),
			"second",
			c.rt.models.SelectVoice(c.key(a)),
			"third",
		),
		a,
	)
	first, second = c.controls[a], c.controls[b]
	barrier = first.tail()
	context = first.contexts[0]
	assert c.output.drains == []
	stays_unset(second.started)
	assert second.calls == []
	assert c.output.dones == []
	assert not request.tasks[0].future.done()
	barrier.release.set()
	second.wait_call()
	assert len(second.calls) == 1
	assert len(c.output.drains) == 1
	event = c.output.drains[0]
	assert event.source_id is context.source_id
	assert event.segment_id == context.segment_id
	assert event.kind is c.rt.models.EventKind.SEGMENT_DRAINED
	assert second.contexts[0].source_id is not context.source_id
	assert second.contexts[0].segment_id != context.segment_id
	barrier = second.tail()
	assert len(first.calls) == 1
	assert c.output.dones == []
	barrier.release.set()
	first.wait_call(2)
	assert len(first.calls) == 2
	first.tail(2).release.set()
	c.wait_done()
	assert request.state is c.scheduler.RequestState.COMPLETED
	assert len(c.output.dones) == 1
	assert len(c.output.drains) == 3


def test_a_degraded_index_only_segment_still_drains_and_reports_its_indexes(assemble_engines, engine):
	# Two indexes have no run in 1..1, so the segment degrades and the wrapper gets no command.
	c = assemble_engines(index_range=(1, 1))
	try:
		control = c.controls[engine]
		request = c.submit((c.commands.IndexCommand(701), c.commands.IndexCommand(702)), engine)
		control.wait_contexts(1)
		assert control.commands == [()]
		# An engine may skip the native call for empty speech; its final player idle still drains.
		if "nothing" in control.native_without_text:
			barrier = control.tail(frames=0)
		else:
			barrier = control.wait_idle()
			assert control.calls == []
		assert c.output.indexes == []
		assert not request.tasks[0].future.done()
		barrier.release.set()
		c.wait_done()
		assert request.state is c.scheduler.RequestState.COMPLETED
		assert len(c.output.drains) == 1
		# The harness logs the drain as it enters the ledger, which then replays both indexes.
		nvda = [entry for entry in c.output.timeline if entry[0] != "drain"]
		assert nvda == [("index", 701), ("index", 702), ("done", None)]
	finally:
		c.close()


def test_pause_resume_holds_request_after_actual_idle_returns(composition, engine):
	c = composition
	request = c.submit(("paused",), engine)
	control = c.controls[engine]
	barrier = control.tail()
	c.tasks.pause_current(True)
	barrier.release.set()
	assert barrier.returned.wait(WAIT_TIMEOUT)
	# The engine reports the drain; the scheduler holds the request until resume (phase 54).
	eventually(lambda: len(c.output.drains) == 1)
	with pytest.raises(TimeoutError):
		request.tasks[0].future.result(timeout=0.03)
	assert c.output.dones == []
	c.tasks.pause_current(False)
	c.wait_done()
	assert request.tasks[0].future.result(timeout=WAIT_TIMEOUT) is True
	assert len(c.output.dones) == 1


def test_cancel_and_stale_sink_cannot_release_new_same_source_segment(composition, engine):
	c = composition
	control = c.controls[engine]
	old = c.submit(("old", c.commands.IndexCommand(11)), engine)
	control.wait_call()
	control.feed_release.clear()
	control.complete_native()
	assert control.feed_entered.wait(WAIT_TIMEOUT)
	old_context, old_sink = control.contexts[0], control.sinks[0]
	c.tasks.cancel(c.manager.playback_ports)
	fresh = c.submit(("fresh", c.commands.IndexCommand(22)), engine)
	old_sink(
		c.rt.models.PlaybackEvent(
			c.rt.models.EventKind.SEGMENT_DRAINED,
			old_context.source_id,
			segment_id=old_context.segment_id,
		),
	)
	assert len(control.calls) == 1
	assert not fresh.tasks[0].future.done()
	assert c.output.dones == []
	control.feed_release.set()
	control.wait_call(2)
	assert len(control.calls) == 2
	barrier = control.tail(2, idle_number=1)
	# Old context completion and anonymous NVDA DONE cannot satisfy fresh DRAIN.
	old_sink(
		c.rt.models.PlaybackEvent(
			c.rt.models.EventKind.SEGMENT_DRAINED,
			old_context.source_id,
			segment_id=old_context.segment_id,
		),
	)
	c.bridge._doneEvent.notify(synth=control.core)
	with pytest.raises(TimeoutError):
		fresh.tasks[0].future.result(timeout=0.03)
	assert c.output.indexes == [22]
	assert c.output.dones == []
	barrier.release.set()
	c.wait_done()
	assert old.state is c.scheduler.RequestState.CANCELLED
	assert old.tasks[0].future.cancelled()
	assert fresh.state is c.scheduler.RequestState.COMPLETED
	assert control.contexts[0].source_id is control.contexts[1].source_id
	assert control.contexts[0].segment_id != control.contexts[1].segment_id
	assert len(c.output.dones) == 1


def test_voice_switch_reapplies_native_settings_and_keeps_distinct_drains(composition, two_voices):
	c = composition
	engine, first, second = two_voices
	a, b = f"{engine}:{first}", f"{engine}:{second}"
	c.manager.resolve_playback(b)
	c.store.state(b).update(rate=31)
	request = c.submit(
		(
			"english",
			c.rt.models.SelectVoice(b),
			"french",
			c.rt.models.SelectVoice(a),
			"english again",
		),
		engine,
	)
	control = c.controls[engine]
	for number in (1, 2, 3):
		barrier = control.tail(number)
		assert len(control.calls) == number
		barrier.release.set()
	c.wait_done()
	assert [snapshot.voice_id for snapshot in control.applied] == [first, second, first]
	assert [snapshot.rate for snapshot in control.applied] == [50, 31, 50]
	instances = [control.native_voice(call) for call in control.calls]
	assert instances[0] != instances[1]
	assert instances[0] == instances[2]
	assert len({context.segment_id for context in control.contexts}) == 3
	assert len(c.output.drains) == 3
	assert request.state is c.scheduler.RequestState.COMPLETED


@pytest.mark.parametrize("content", ["blank", "index", "break"])
def test_blank_index_only_and_break_only_finish_via_drain(composition, engine, content):
	c = composition
	sequence = {
		"blank": ("   ",),
		"index": (c.commands.IndexCommand(809),),
		"break": (c.commands.BreakCommand(8),),
	}[content]
	request = c.submit(sequence, engine)
	control = c.controls[engine]
	# An engine can omit native submission for blank speech, but its real final
	# player idle still owns completion of this scheduler segment.
	if content not in control.native_without_text:
		barrier = control.wait_idle()
		assert control.calls == []
	else:
		barrier = control.tail(frames=0 if content in ("blank", "index") else 8)
	assert c.output.dones == []
	assert not request.tasks[0].future.done()
	assert c.output.indexes == ([809] if content == "index" else [])
	barrier.release.set()
	c.wait_done()
	assert len(c.output.drains) == 1
	assert request.tasks[0].future.result(timeout=WAIT_TIMEOUT) is True


def test_unsupported_profile_uses_legacy_from_first_segment(assemble_engines, engine):
	c = assemble_engines(supported=False)
	try:
		control = c.controls[engine]
		assert control.session.completion.mode is c.rt.models.CompletionMode.LEGACY_DONE
		request = c.submit(("legacy first", c.rt.models.Pause(0.001), "legacy second"), engine)
		first = control.wait_call()
		assert first.context is None
		assert control.contexts == []
		# Native still enters through the real legacy outer wrapper; the policy
		# did not wait for failure before switching the completion contract.
		barrier = control.tail()
		assert len(control.calls) == 1
		barrier.release.set()
		idles = control.idles_per_ordinary_request
		if idles == 2:
			control.wait_idle(2).release.set()
		second = control.wait_call(2)
		assert second.context is None
		assert control.contexts == []
		control.tail(2, idle_number=idles + 1).release.set()
		if idles == 2:
			control.wait_idle(4).release.set()
		c.wait_done()
		assert c.output.drains == []
		assert request.state is c.scheduler.RequestState.COMPLETED
		assert len(c.output.dones) == 1
	finally:
		c.close()


# keepMainLocaleVoiceConsistent is on by default: the voice setter then also reassigns the
# main locale's role, which must not touch the engine either.
@pytest.mark.parametrize("follow_main_locale", [True, False])
@pytest.mark.parametrize("when", ["during_native", "during_playback"])
def test_choosing_another_voice_mid_segment_lets_the_request_finish(
	assemble_engines,
	engine,
	when,
	follow_main_locale,
):
	c = assemble_engines()
	try:
		control = c.controls[engine]
		switching = sys.modules["config"].conf["WorldVoice"]["autoLanguageSwitching"]
		switching["keepMainLocaleVoiceConsistent"] = follow_main_locale
		c.manager.default_voice_name = c.key(engine)
		other = next(spec for spec in c.manager.table if spec.engine != engine)
		synth = synth_driver_over(c.manager)
		IndexCommand = c.commands.IndexCommand
		request = c.submit(
			("first", IndexCommand(701), c.rt.models.Pause(0.001), "second", IndexCommand(702)),
			engine,
		)
		if when == "during_native":
			control.wait_call(1)
			synth._set_voice(other.name)
			barrier = control.tail(1)
		else:
			# Native synthesis is done and the audio fed; the player is still playing it.
			barrier = control.tail(1)
			synth._set_voice(other.name)
		assert c.manager.default_voice_name == other.name
		main_locale = c.manager.voice_consistency.main_locale(c.manager.default_voice_instance)
		assert (c.manager.roles.voice_for(main_locale) == other.name) is follow_main_locale
		assert c.output.dones == []
		barrier.release.set()
		# The second segment keeps the voice it was queued with.
		control.tail(2).release.set()
		c.wait_done()
		assert [task.future.result(timeout=WAIT_TIMEOUT) for task in request.tasks] == [True, None, True]
		assert request.state is c.scheduler.RequestState.COMPLETED
		assert [words_of(call.text) for call in control.calls] == [["first"], ["second"]]
		assert c.controls[other.engine].calls == []
		assert c.output.indexes == [701, 702]
		assert len(c.output.dones) == 1
		assert [kind for kind, _ in c.output.timeline] == ["index", "drain", "index", "drain", "done"]
	finally:
		c.close()
