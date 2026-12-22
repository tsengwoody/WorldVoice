import importlib
import importlib.util
import sys
import threading
import types
from pathlib import Path

import pytest
from addon_loader import alias_package
from waiting import HOLD_TIMEOUT, WAIT_TIMEOUT


class EventStub:
	def __init__(self, on_notify=None):
		self.handlers = []
		self.on_notify = on_notify

	def register(self, handler):
		self.handlers.append(handler)

	def unregister(self, handler):
		self.handlers.remove(handler)

	def notify(self, **kwargs):
		if self.on_notify:
			self.on_notify(**kwargs)
		for handler in tuple(self.handlers):
			handler(**kwargs)


class Buses:
	def __init__(self):
		self.owner = object()
		self.current = self.owner
		self.outer_done = []
		self.outer_indexes = []
		self.done_seen = threading.Event()
		self.index_seen = threading.Event()
		self.before_get_synth = None
		self.done = EventStub(self._record_done)
		self.index = EventStub(self._record_index)

	def get_synth(self):
		if self.before_get_synth:
			self.before_get_synth()
		return self.current

	def _record_done(self, synth):
		if synth is self.owner:
			self.outer_done.append(synth)
			self.done_seen.set()

	def _record_index(self, synth, index):
		if synth is self.owner:
			self.outer_indexes.append(index)
			self.index_seen.set()

	def wait_for_outer_done(self):
		assert self.done_seen.wait(WAIT_TIMEOUT)
		return self.outer_done


@pytest.fixture
def buses():
	return Buses()


@pytest.fixture
def task_module(monkeypatch, buses):
	package_name = "worldvoice_task_manager_under_test"
	root = Path(__file__).resolve().parents[1] / "addon/synthDrivers/WorldVoice"
	for name in tuple(sys.modules):
		if name.startswith(package_name + "."):
			monkeypatch.delitem(sys.modules, name)
	alias_package(monkeypatch, package_name, root)
	module = importlib.import_module(package_name + ".runtime.scheduler")
	bridge_module = importlib.import_module(package_name + ".bridge.nvdaEvents")
	module.test_bridge_class = bridge_module.NvdaEventBridge
	return module


def make_manager(task_module, buses):
	bridge = task_module.test_bridge_class(
		buses.owner,
		doneEvent=buses.done,
		indexEvent=buses.index,
		getSynth=buses.get_synth,
	)
	instance = task_module.TaskManager(output=bridge)
	bridge.start(instance.on_event, batchHandler=instance.on_events)
	# Test composition owns the event subscriptions and test port registry.
	instance.test_bridge = bridge
	instance.test_ports = {}
	instance.owner = buses.owner
	return instance


@pytest.fixture
def manager(task_module, buses):
	instance = make_manager(task_module, buses)
	yield instance
	instance.shutdown()
	instance.test_bridge.close()


def port_for(manager, voice):
	"""Bind a test playback boundary; production scheduler never sees Voice/core."""
	identity = id(voice.core)
	entry = manager.test_ports.get(identity)
	if entry is None:
		source_id = object()
		manager.test_bridge.bind(voice.core, source_id)
		manager.test_ports[identity] = source_id
	else:
		source_id = entry

	class Port:
		def activate(self, key):
			return voice.active()

		def speak(self, commands, token, *, context=None):
			commands[0]()

		def finish_segment(self, context):
			pass

		def cancel(self):
			voice.core.cancel()

		def pause(self, switch):
			(voice.pause if switch else voice.resume)()

	port = Port()
	port.source_id = source_id
	models = importlib.import_module(manager.__class__.__module__.rsplit(".", 1)[0] + ".models")
	port.completion = models.CompletionContract()
	return port


def append_speech(manager, request, voice, run):
	return manager.append_speech(request, port_for(manager, voice), "Fake:a", (run,))


def append_break(manager, request, voice, seconds):
	return manager.append_break(request, seconds)


def cancel(manager, voices=()):
	return manager.cancel([port_for(manager, voice) for voice in voices])


@pytest.fixture
def voice():
	class Core:
		def __init__(self):
			self.spoken = []
			self.cancel_count = 0

		def speak(self, text):
			self.spoken.append(text)

		def cancel(self):
			self.cancel_count += 1

	class Voice:
		def __init__(self):
			self.core = Core()

		def active(self):
			pass

	return Voice()


@pytest.fixture
def two_voices():
	class Voice:
		def __init__(self):
			self.core = types.SimpleNamespace(cancel=lambda: None)
			self.entered = threading.Event()

		def active(self):
			pass

		def speak_and_notify(self, event):
			event.notify(synth=self.core)

		def start_async(self):
			self.entered.set()

		def finish_and_notify_twice(self, event):
			event.notify(synth=self.core)
			event.notify(synth=self.core)

	return Voice(), Voice()


def test_cancel_during_first_active_rejects_stale_ve_events_before_neural_and_ve(manager, buses):
	active_entered = threading.Event()
	release_active = threading.Event()
	neural_entered = threading.Event()
	ve_entered = threading.Event()
	raw_events = []

	class Core:
		def __init__(self):
			self.spoken = []
			self.spoken_after_cancel = []
			self.cancelled = False

		def speak(self, text):
			(self.spoken_after_cancel if self.cancelled else self.spoken).append(text)

		def cancel(self):
			self.cancelled = True

	stale_ve_core = Core()
	neural_core = Core()
	new_ve_core = Core()
	old_voice = types.SimpleNamespace(
		core=stale_ve_core,
		active=lambda: (active_entered.set(), release_active.wait(HOLD_TIMEOUT)),
	)
	neural_voice = types.SimpleNamespace(core=neural_core, active=lambda: None)
	new_ve_voice = types.SimpleNamespace(core=new_ve_core, active=lambda: None)
	old_request = manager.new_request()
	append_speech(manager, old_request, old_voice, lambda: stale_ve_core.speak("old VE"))
	assert manager.submit_request(old_request)
	assert active_entered.wait(WAIT_TIMEOUT)
	cancel(manager, [old_voice])
	assert old_request.token.is_cancelled()
	release_active.set()
	new_request = manager.new_request()
	append_speech(manager, new_request, neural_voice, neural_entered.set)
	append_speech(manager, new_request, new_ve_voice, ve_entered.set)
	assert manager.submit_request(new_request)
	assert neural_entered.wait(WAIT_TIMEOUT)
	with manager._state_cond:
		neural_done_event = manager._current_done_event
	assert neural_done_event is not None
	for kind, value in (("index", 9), ("done", None)):
		raw_events.append((kind, stale_ve_core, value))
		if kind == "index":
			buses.index.notify(synth=stale_ve_core, index=value)
		else:
			buses.done.notify(synth=stale_ve_core)
	# Core notifications dispatch synchronously; a wrongly accepted stale done sets this event.
	assert not neural_done_event.is_set()
	assert not ve_entered.is_set()
	assert not new_request.tasks[0].future.done()
	assert buses.outer_indexes == []
	assert buses.outer_done == []
	buses.index.notify(synth=neural_core, index=12)
	buses.done.notify(synth=neural_core)
	assert ve_entered.wait(WAIT_TIMEOUT)
	buses.index.notify(synth=new_ve_core, index=13)
	buses.done.notify(synth=new_ve_core)
	assert buses.wait_for_outer_done() == [manager.owner]
	assert raw_events == [("index", stale_ve_core, 9), ("done", stale_ve_core, None)]
	assert stale_ve_core.spoken_after_cancel == []
	assert stale_ve_core.spoken == []
	assert buses.outer_indexes == [12, 13]
	assert buses.outer_done.count(manager.owner) == 1
