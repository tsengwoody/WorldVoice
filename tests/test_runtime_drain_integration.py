"""Correlated drains across the real manager, adapters, bridge and wrappers."""

from concurrent.futures import TimeoutError
from functools import partial
from threading import Event, enumerate as threads

import pytest
from runtime_drain_contract import *
from runtime_drain_integration_harness import OneCoreControl, PluginControl, assemble
from runtime_harness import pending_records, segment_host
from waiting import WAIT_TIMEOUT

ENGINES = {"OneCore": OneCoreControl.open, "Plugin": PluginControl.open}


@pytest.fixture(params=ENGINES)
def engine(request):
	return request.param


@pytest.fixture
def two_voices():
	"""An engine of the composition with two voices, and their ids."""
	return "Plugin", "one", "two"


@pytest.fixture
def assemble_engines(monkeypatch):
	return partial(assemble, monkeypatch, ENGINES)


@pytest.fixture
def composition(assemble_engines):
	c = assemble_engines()
	yield c
	c.close()


def test_a_failing_listener_does_not_end_the_plugin_engine(composition, monkeypatch):
	control = composition.controls["Plugin"]
	core, heard, second_heard = control.core, [], Event()

	def notify(synth):
		heard.append(synth)
		if len(heard) == 1:
			raise ValueError("listener")
		second_heard.set()

	monkeypatch.setattr(control.notifier.synthDoneSpeaking, "notify", notify)
	for number in (1, 2):
		core.speak((f"speech {number}",))
		control.tail(number).release.set()
	assert second_heard.wait(WAIT_TIMEOUT)
	core.terminate()
	assert heard == [core, core]
	assert pending_records(segment_host(core)) == ()
	assert [options for _, options in control.env.logs] == [{"exc_info": True}]


@pytest.mark.parametrize("failing", ["begin", "close", "retire"])
def test_a_failing_step_does_not_end_the_plugin_engine(composition, monkeypatch, failing):
	control = composition.controls["Plugin"]
	core, done = control.core, Event()
	host = segment_host(core)
	step = getattr(host, failing)

	def fail(record):
		setattr(host, failing, step)
		raise OSError(failing)

	setattr(host, failing, fail)
	monkeypatch.setattr(control.notifier.synthDoneSpeaking, "notify", lambda synth: done.set())
	core.speak(("speech 1",))
	if failing != "begin":
		control.tail(1).release.set()
	core.speak(("speech 2",))
	control.tail(1 if failing == "begin" else 2).release.set()
	assert done.wait(WAIT_TIMEOUT)


def test_the_plugin_engine_ends_although_its_player_cannot_stop(composition, monkeypatch):
	before = set(threads())
	core = composition.controls["Plugin"].env.outer.SynthDriver()
	(worker,) = [thread for thread in set(threads()) - before if "Plugin" in thread.name]

	def stop():
		raise OSError("stop failed")

	monkeypatch.setattr(core._player._player, "stop", stop)
	core.terminate()
	worker.join(WAIT_TIMEOUT)
	assert not worker.is_alive()


def test_cached_voice_still_has_two_segment_drains(composition):
	c = composition
	request = c.submit(("first", c.rt.models.Pause(0.001), "second"), "OneCore")
	control = c.controls["OneCore"]
	first = control.tail()
	assert len(control.calls) == 1
	first.release.set()
	control.wait_call(2)
	second = control.tail(2)
	assert len(control.applied) == 1
	assert len(control.contexts) == 2
	assert control.contexts[0].segment_id != control.contexts[1].segment_id
	assert c.output.dones == []
	second.release.set()
	c.wait_done()
	assert len(c.output.drains) == 2
	assert len(c.output.dones) == 1
	assert request.state is c.scheduler.RequestState.COMPLETED


def test_old_sink_is_revoked_across_unbind_rebind(composition):
	c = composition
	control = c.controls["OneCore"]
	old = c.submit(("old",), "OneCore")
	barrier = control.tail()
	context = control.contexts[0]
	old_sink = c.bridge.segmentSink(control.core, context)
	c.tasks.cancel(c.manager.playback_ports)
	c.bridge.unbind(control.session.source_id)
	c.bridge.bind(control.core, control.session.source_id, completion=control.session.completion)
	fresh = c.submit(("fresh",), "OneCore")
	control.wait_call(2)
	current = control.contexts[1]
	# Even a sink captured for the current context becomes invalid on rebinding
	# the identical source/context. This makes generation protection observable.
	revoked = c.bridge.segmentSink(control.core, current)
	c.bridge.unbind(control.session.source_id)
	c.bridge.bind(control.core, control.session.source_id, completion=control.session.completion)
	c.ledger.prepare(current, ())
	old_sink(
		c.rt.models.PlaybackEvent(
			c.rt.models.EventKind.SEGMENT_DRAINED,
			context.source_id,
			segment_id=context.segment_id,
		),
	)
	revoked(
		c.rt.models.PlaybackEvent(
			c.rt.models.EventKind.SEGMENT_DRAINED,
			current.source_id,
			segment_id=current.segment_id,
		),
	)
	with pytest.raises(TimeoutError):
		fresh.tasks[0].future.result(timeout=0.03)
	assert c.output.dones == []
	# The wrapper retains the revoked sink too; install a freshly bound sink at
	# the same actual work boundary to let this deliberately rebound job retire.
	live = c.bridge.segmentSink(control.core, current)
	barrier = control.tail(2, idle_number=2)
	assert not fresh.tasks[0].future.done()
	barrier.release.set()
	assert barrier.returned.wait(WAIT_TIMEOUT)
	live(
		c.rt.models.PlaybackEvent(
			c.rt.models.EventKind.SEGMENT_DRAINED,
			current.source_id,
			segment_id=current.segment_id,
		),
	)
	c.wait_done()
	assert fresh.state is c.scheduler.RequestState.COMPLETED
	assert old.state is c.scheduler.RequestState.CANCELLED


def test_setting_revision_reapplies_without_reusing_segment_context(composition):
	c = composition
	request = c.submit(("first", c.rt.models.Pause(0.001), "second"), "OneCore")
	control = c.controls["OneCore"]
	barrier = control.tail()
	c.store.state(c.key("OneCore")).update(rate=72, pitch=61, volume=83)
	barrier.release.set()
	control.wait_call(2)
	barrier = control.tail(2)
	assert len(control.applied) == 2
	assert [(s.rate, s.pitch, s.volume) for s in control.applied] == [(50, 50, 50), (72, 61, 83)]
	assert control.contexts[0].segment_id != control.contexts[1].segment_id
	assert not request.tasks[-1].future.done()
	barrier.release.set()
	c.wait_done()
	assert len(c.output.dones) == 1
