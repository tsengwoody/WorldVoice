"""VE and Cerence in the drain composition: the shared contract, and what only they have to keep."""

from functools import partial
from threading import Event

import pytest
from drain_controls import OPENERS
from runtime_drain_contract import *
from runtime_drain_integration_harness import OneCoreControl, assemble
from waiting import HOLD_TIMEOUT, WAIT_TIMEOUT, eventually, stays_unset
from worldvoice_cancel_wrapper_harness import queued_begins

ENGINES = {"OneCore": OneCoreControl.open, **OPENERS}


@pytest.fixture(params=OPENERS)
def engine(request):
	return request.param


@pytest.fixture
def two_voices():
	"""An engine of the composition with two voices, and their ids."""
	return "VE", "fake", "fake2"


@pytest.fixture
def assemble_engines(monkeypatch):
	return partial(assemble, monkeypatch, ENGINES)


@pytest.fixture
def composition(assemble_engines):
	c = assemble_engines()
	yield c
	c.close()


@pytest.mark.parametrize("engine", ["VE", "Cerence"])
def test_language_change_active_native_call_cannot_escape_cancel(composition, monkeypatch, engine):
	c = composition
	control = c.controls[engine]
	monkeypatch.setattr(control.core, "getVoiceNameForLanguage", lambda language: "fr", raising=False)
	old = c.submit(("hello", c.commands.LangChangeCommand("fr"), "bonjour"), engine)
	first = control.wait_call()
	control.complete_native()
	second = control.wait_call(2)
	first_id = first.instance.pHandleData
	second_id = second.instance.pHandleData
	assert first_id != second_id
	assert len(control.contexts) == 1
	assert c.output.drains == []
	c.tasks.cancel(c.manager.playback_ports)
	second.release.set()
	fresh = c.submit(("new default voice",), engine)
	control.wait_call(3)
	assert len(control.calls) == 3
	assert control.calls[2].instance.pHandleData == first_id
	fed_before = list(control.player.fed)
	from worldvoice_cancel_wrapper_harness import emit

	assert emit(control.env, second.instance, payload=b"stale", index=9999) == [
		control.env.types.NUAN_E_TTS_USERSTOP,
	]
	assert control.player.fed == fed_before
	assert c.output.indexes == []
	assert not fresh.tasks[0].future.done()
	barrier = control.tail(3, idle_number=1)
	assert not fresh.tasks[0].future.done()
	barrier.release.set()
	c.wait_done()
	assert old.state is c.scheduler.RequestState.CANCELLED
	assert fresh.state is c.scheduler.RequestState.COMPLETED
	assert len(c.output.dones) == 1


def hold_first_retire(monkeypatch, core):
	"""Hold the first record's _Retire on the inner BgThread until the returned Event is set."""
	retire, entered, release = core._retireRecord, Event(), Event()

	def held(record):
		if not entered.is_set():
			entered.set()
			assert release.wait(HOLD_TIMEOUT), "Vocalizer retire was never released"
		return retire(record)

	monkeypatch.setattr(core, "_retireRecord", held)
	return entered, release


@pytest.mark.parametrize("cancelled", ["mid-native-call", "queued-behind-a-retire"])
@pytest.mark.parametrize("engine", ["VE", "Cerence"])
def test_cancelled_vocalizer_done_cannot_start_the_next_engine_early(
	assemble_engines,
	monkeypatch,
	caplog,
	engine,
	cancelled,
):
	# LEGACY_DONE DONEs carry no request identity. cancel() keeps a cancelled request's
	# DoneSpeaking (like the add-on's own cancel), and it runs after the scheduler has started
	# the next request on the same core. Its DONE must stay silent: it would end that request's
	# task on this core, and the request's next engine would start while this core still has
	# the request to speak.
	c = assemble_engines(supported=False)
	try:
		control = c.controls[engine]
		other = c.controls["Cerence" if engine == "VE" else "VE"]
		earlier = 0
		if cancelled == "queued-behind-a-retire":
			# An earlier request published its DONE; its _Retire still holds the BgThread, so
			# the old request is queued and never begins.
			retiring, release_retire = hold_first_retire(monkeypatch, control.core)
			c.submit(("earlier",), engine)
			control.tail(1).release.set()
			c.wait_done(1)
			assert retiring.wait(WAIT_TIMEOUT)
			earlier = 1
		old = c.submit(("old",), engine)
		if cancelled == "mid-native-call":
			held = control.wait_call(1)
		else:
			eventually(lambda: queued_begins(control.core))
		c.tasks.cancel(c.manager.playback_ports)
		fresh = c.submit(("fresh", c.rt.models.SelectVoice(c.key(other.engine)), "other"), engine)
		# The fresh request's first task waits on this core, queued behind the old request's
		# kept DoneSpeaking.
		eventually(lambda: queued_begins(control.core))
		if cancelled == "mid-native-call":
			held.release.set()
		else:
			release_retire.set()
		# Either the old or the earlier request made the first native call.
		spoken = control.wait_call(2)
		assert "fresh" in str(spoken.text)
		# The old request's DONE stayed silent: nothing ended the fresh request's first task.
		assert not fresh.tasks[0].end_seen
		stays_unset(other.started)
		assert other.calls == []
		control.tail(2, idle_number=earlier + 1).release.set()
		other.tail(1).release.set()
		c.wait_done(earlier + 1)
		assert old.state is c.scheduler.RequestState.CANCELLED
		assert fresh.state is c.scheduler.RequestState.COMPLETED
		assert [len(control.calls), len(other.calls)] == [2, 1]
		assert len(c.output.dones) == earlier + 1
		assert not [record for record in caplog.records if "retired without its" in record.getMessage()]
	finally:
		c.close()
