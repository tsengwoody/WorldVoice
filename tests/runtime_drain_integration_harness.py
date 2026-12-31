"""Real runtime composition and wrappers over controllable native/audio ports."""

import importlib
import sys
from threading import Condition, Event
from types import ModuleType, SimpleNamespace

from addon_loader import alias_package, load_source
from nvda_stubs import normalize_language
from onecore_drain_harness import ROOT, in_thread, load_onecore
from runtime_harness import MemoryRepository, load_runtime, load_scheduler
from waiting import HOLD_TIMEOUT, WAIT_TIMEOUT
from worldvoice_harness import EventStub

PACKAGE = "synthDrivers.WorldVoice"


class NativeCall:
	def __init__(self, instance, text, context, commands):
		self.instance, self.text = instance, text
		self.context, self.commands = context, commands
		self.release = Event()
		self.callback = None


class AudioBarrier:
	"""One actual player idle/sync invocation, released independently."""

	def __init__(self):
		self.release = Event()
		self.returned = Event()


class EngineControl:
	"""One engine of a composition: its core, its player, and its native calls as tests release them."""

	# What a request without a word can hold and still reach the native engine: "nothing" (no command
	# at all), "blank", "index" or "break". The rest ends with the player's idle alone.
	native_without_text = frozenset()
	# How often the player idles for one ordinary request.
	idles_per_ordinary_request = 1

	def __init__(self, engine, env, outer, notifier, core, player, monkeypatch):
		self.engine, self.env, self.outer, self.notifier = engine, env, outer, notifier
		self.core, self.player = core, player
		self.condition = Condition()
		self.started = Event()
		self.calls, self.contexts, self.commands, self.sinks, self.applied = [], [], [], [], []
		self.idles, self.callbacks = [], []
		self.feed_entered, self.feed_release = Event(), Event()
		self.feed_release.set()
		self.closing = False
		original_feed = self.player.feed

		def feed(*args, **kwargs):
			self.feed_entered.set()
			assert self.feed_release.wait(HOLD_TIMEOUT), "Audio feed was never released"
			return original_feed(*args, **kwargs)

		def idle():
			barrier = AudioBarrier()
			with self.condition:
				self.idles.append(barrier)
				if self.closing:
					barrier.release.set()
				self.condition.notify_all()
			assert barrier.release.wait(HOLD_TIMEOUT), "Audio idle was never released"
			barrier.returned.set()

		original_stop = self.player.stop

		def stop():
			original_stop()
			for barrier in tuple(self.idles):
				barrier.release.set()

		monkeypatch.setattr(self.player, "feed", feed)
		monkeypatch.setattr(self.player, "idle", idle)
		if hasattr(self.player, "sync"):
			monkeypatch.setattr(self.player, "sync", idle)
		monkeypatch.setattr(self.player, "stop", stop)
		original_segment = self.core.speak_segment

		def speak_segment(commands, token, *, context, on_event):
			with self.condition:
				self.contexts.append(context)
				self.commands.append(tuple(commands))
				self.sinks.append(on_event)
				self.condition.notify_all()
			return original_segment(commands, token, context=context, on_event=on_event)

		monkeypatch.setattr(self.core, "speak_segment", speak_segment)
		self._hold_native(monkeypatch)

	def _hold_native(self, monkeypatch):
		"""Make each native call start through _start and end when the test completes it."""
		raise NotImplementedError

	def indexes(self, call):
		"""The indexes among the commands of a native call."""
		return [
			command.index for command in call.commands if isinstance(command, self.env.commands.IndexCommand)
		]

	def _start(self, instance, text):
		call = NativeCall(
			instance,
			text,
			self.contexts[-1] if self.contexts else None,
			self.commands[-1] if self.commands else (),
		)
		with self.condition:
			self.calls.append(call)
			if self.closing:
				call.release.set()
			self.started.set()
			self.condition.notify_all()
		return call

	def wait_call(self, number=1):
		with self.condition:
			assert self.condition.wait_for(lambda: len(self.calls) >= number, WAIT_TIMEOUT), (
				f"{self.engine} native call {number} did not start"
			)
			return self.calls[number - 1]

	def wait_idle(self, number=1):
		with self.condition:
			assert self.condition.wait_for(lambda: len(self.idles) >= number, WAIT_TIMEOUT), (
				f"{self.engine} player idle {number} did not start"
			)
			return self.idles[number - 1]

	def complete_native(self, number=1, *, frames=8):
		"""Release a native result, preserving real callback/feed ownership."""
		call = self.wait_call(number)
		self._release(call, frames)
		return call

	def _release(self, call, frames):
		call.release.set()

	def native_voice(self, call):
		"""Which voice the engine was told to speak call with."""
		return call.instance

	def tail(self, number=1, *, frames=8, idle_number=None):
		"""Native completes and all tail is fed, while actual audio stays busy."""
		self.complete_native(number, frames=frames)
		return self.wait_idle(number if idle_number is None else idle_number)

	def wait_contexts(self, count):
		with self.condition:
			assert self.condition.wait_for(lambda: len(self.contexts) >= count, WAIT_TIMEOUT)

	def release_all(self):
		self.closing = True
		self.feed_release.set()
		for call in tuple(self.calls):
			call.release.set()
		for barrier in tuple(self.idles):
			barrier.release.set()

	def settle(self):
		"""Answer what the native engine still owes before the composition shuts down."""


class OneCoreControl(EngineControl):
	native_without_text = frozenset({"nothing", "blank", "index", "break"})
	idles_per_ordinary_request = 2

	@classmethod
	def open(cls, monkeypatch, shared):
		env = load_onecore(monkeypatch, **shared)
		return cls("OneCore", env, env.outer, env.outer, env.driver, env.player, monkeypatch)

	def _hold_native(self, monkeypatch):
		native = self.env.native.ocSpeech_speak
		original_native = native.function

		def speak(token, text):
			original_native(token, text)
			self._start(token, text)

		monkeypatch.setattr(native, "function", speak)

	def _release(self, call, frames):
		markers = "|".join(f"{index}:{20000 if frames else 0}" for index in self.indexes(call))
		call.callback = in_thread(lambda: self.env.native.respond(frames=frames, markers=markers))
		self.callbacks.append(call.callback)

	def release_all(self):
		super().release_all()
		self.env.player.sync_release.set()

	def settle(self):
		# Consume outstanding fixed OneCore responses before native shutdown.
		if self.core._segmentNative is not None:
			self.env.native.respond(failure=True)


class PluginPlayer:
	def __init__(self):
		self.fed = []

	def feed(self, data, size=None, onDone=None):
		self.fed.append(data)

	def idle(self):
		pass

	def stop(self):
		pass

	def close(self):
		pass

	def pause(self, switch):
		pass


class PluginControl(EngineControl):
	"""plugin_engine.py, whose native call blocks until the test completes it."""

	@classmethod
	def open(cls, monkeypatch, shared):
		players = []

		def open_player(**kwargs):
			players.append(PluginPlayer())
			return players[-1]

		monkeypatch.setattr(sys.modules["nvwave"], "WavePlayer", open_player)
		outer = load_source(monkeypatch, "plugin_engine", ROOT / "tests/plugin_engine.py")
		env = SimpleNamespace(outer=outer, commands=shared["commands"])
		core = outer.SynthDriver()
		# The worker sends NVDA's notifications for the engine.
		notifier = sys.modules[PACKAGE + ".driver.speechWorker"]
		return cls("Plugin", env, outer, notifier, core, players[0], monkeypatch)

	def _hold_native(self, monkeypatch):
		def speak(voice, text):
			call = self._start(voice, text)
			assert call.release.wait(HOLD_TIMEOUT), "the plugin's native call was never released"

		monkeypatch.setattr(self.env.outer.native, "speak", speak)


def assemble(monkeypatch, engines, *, supported=True, index_range=(1, 9999)):
	"""Compose the engines, each opened by engines[name](monkeypatch, shared) as its EngineControl."""
	# Clear cached Python boundaries so every test uses one models/commands graph.
	for name in tuple(sys.modules):
		if name.startswith(PACKAGE + "."):
			monkeypatch.delitem(sys.modules, name)
	alias_package(monkeypatch, "synthDrivers", ROOT / "addon/synthDrivers")
	alias_package(monkeypatch, PACKAGE, ROOT / "addon/synthDrivers/WorldVoice")
	language = ModuleType("languageHandler")
	language.getLanguageDescription = lambda value: value
	monkeypatch.setitem(sys.modules, "languageHandler", language)
	# For the base class; each engine's loader brings a log of its own.
	monkeypatch.setitem(sys.modules, "logHandler", SimpleNamespace(log=SimpleNamespace()))
	rt = load_runtime(monkeypatch, PACKAGE + ".runtime")
	scheduler = load_scheduler(monkeypatch, rt)
	voice_base = importlib.import_module(PACKAGE + ".driver").Voice
	commands = ModuleType("speech.commands")

	class SpeechCommand:
		pass

	class IndexCommand(SpeechCommand):
		def __init__(self, index):
			self.index = index

		def __repr__(self):
			return f"IndexCommand({self.index})"

	class BreakCommand(SpeechCommand):
		def __init__(self, time):
			self.time = time

	class LangChangeCommand(SpeechCommand):
		def __init__(self, lang):
			self.lang = lang

	commands.SpeechCommand = commands.SynthCommand = SpeechCommand
	commands.SynthParamCommand = type("SynthParamCommand", (SpeechCommand,), {})
	commands.IndexCommand, commands.BreakCommand = IndexCommand, BreakCommand
	commands.LangChangeCommand = LangChangeCommand
	for name in ("CharacterModeCommand", "PitchCommand", "RateCommand", "VolumeCommand", "PhonemeCommand"):
		setattr(commands, name, type(name, (SpeechCommand,), {}))
	shared = {"rt": rt, "scheduler": scheduler, "voice_base": voice_base, "commands": commands}
	controls = {name: open_engine(monkeypatch, shared) for name, open_engine in engines.items()}
	# Mocked NVDA setting descriptors and VoiceInfo supply realistic metadata.
	for control in controls.values():
		outer = control.outer
		monkeypatch.setattr(
			outer.SynthDriver,
			"supportedSettings",
			[SimpleNamespace(id=name) for name in ("voice", "rate", "rateBoost", "pitch", "volume")],
			raising=False,
		)
		monkeypatch.setattr(outer.Voice, "createCore", classmethod(lambda cls, core=control.core: core))

	handler = sys.modules["synthDriverHandler"]
	monkeypatch.setattr(
		handler,
		"VoiceInfo",
		lambda id, description, language: SimpleNamespace(id=id, description=description, language=language),
	)
	# The engine's loader has put its own languageHandler there.
	language = sys.modules["languageHandler"]
	monkeypatch.setattr(language, "getLanguage", lambda: "en", raising=False)
	monkeypatch.setattr(language, "normalizeLanguage", normalize_language, raising=False)
	config = sys.modules["config"]
	config.conf["WorldVoice"] = {
		"autoLanguageSwitching": {
			"keepMainLocaleEngineConsistent": False,
			"keepMainLocaleParameterConsistent": False,
		},
		"engine": {},
		"role": {},
	}
	engine_classes = {name: control.outer.Voice for name, control in controls.items()}
	manager_module = importlib.import_module(PACKAGE + ".voices.manager")
	ledger = importlib.import_module(PACKAGE + ".bridge.indexLedger").IndexLedger()
	bridge_type = importlib.import_module(PACKAGE + ".bridge.nvdaEvents").NvdaEventBridge
	output = SimpleNamespace(indexes=[], dones=[], drains=[], timeline=[], condition=Condition())
	owner = object()

	def index_seen(synth, index):
		if synth is owner:
			with output.condition:
				output.indexes.append(index)
				output.timeline.append(("index", index))
				output.condition.notify_all()

	def done_seen(synth):
		if synth is owner:
			with output.condition:
				output.dones.append(synth)
				output.timeline.append(("done", None))
				output.condition.notify_all()

	done, index = EventStub(done_seen), EventStub(index_seen)
	# The loaded wrappers retain different NVDA Notification objects; reconnect
	# each hardware notification to the same production event bridge.
	for control in controls.values():
		monkeypatch.setattr(control.notifier.synthIndexReached, "notify", index.notify)
		monkeypatch.setattr(control.notifier.synthDoneSpeaking, "notify", done.notify)
	bridge = bridge_type(
		owner,
		doneEvent=done,
		indexEvent=index,
		getSynth=lambda: owner,
		indexLedger=ledger,
	)
	tasks = scheduler.TaskManager(bridge)
	bridge.start(tasks.on_event, batchHandler=tasks.on_events)
	original_sink = bridge.segmentSink

	def segment_sink(source, context):
		sink = original_sink(source, context)

		def receive(event):
			output.drains.append(event)
			output.timeline.append(("drain", event.segment_id))
			sink(event)

		return receive

	monkeypatch.setattr(bridge, "segmentSink", segment_sink)
	repo = MemoryRepository()
	store = rt.voice_settings.VoiceSettingsStore(repo)

	# What the hidden setting legacyDone does.
	switched_off = importlib.import_module(PACKAGE + ".bridge.completionPolicies").CompletionPolicy(
		nvdaVersion="2026.1",
		logger=SimpleNamespace(warning=lambda *args: None),
		forceUnverifiedDrain=False,
	)

	def completion_for(cls, core):
		if not supported or cls.drainProfile is None:
			return switched_off.select(cls, core)
		# Explicit fake-native callback exclusion evidence, not certification
		# of any installed SDK or physical Windows playback profile.
		return rt.models.CompletionContract(
			rt.models.CompletionMode.DRAIN,
			rt.models.IndexRange(*index_range),
		)

	manager = manager_module.VoiceManager(
		tasks,
		store,
		bridge,
		index_ledger=ledger,
		completion_for=completion_for,
		engine_classes=engine_classes,
		conf_provider=lambda: config.conf,
		get_language=lambda: "en",
		get_windows_language=lambda: "en_US",
	)
	builder = importlib.import_module(PACKAGE + ".runtime.requestBuilder")
	for name, control in controls.items():
		session = manager.resolve_playback(next(spec.name for spec in manager.table if spec.engine == name))
		control.session = session
		original_apply = session._adapter.apply

		def apply(spec, snapshot, control=control, original=original_apply):
			control.applied.append(snapshot)
			return original(spec, snapshot)

		monkeypatch.setattr(session._adapter, "apply", apply)
	return DrainComposition(
		rt,
		scheduler,
		commands,
		controls,
		manager,
		tasks,
		output,
		bridge,
		ledger,
		builder,
		store,
	)


class DrainComposition:
	def __init__(
		self,
		rt,
		scheduler,
		commands,
		controls,
		manager,
		tasks,
		output,
		bridge,
		ledger,
		builder,
		store,
	):
		self.rt, self.scheduler, self.commands = rt, scheduler, commands
		self.controls, self.manager, self.tasks = controls, manager, tasks
		self.output, self.bridge, self.ledger = output, bridge, ledger
		self.builder, self.store = builder, store

	def key(self, engine):
		return next(spec.name for spec in self.manager.table if spec.engine == engine)

	def submit(self, sequence, engine):
		requests = []
		original = self.tasks.new_request

		def new_request():
			request = original()
			requests.append(request)
			return request

		self.tasks.new_request = new_request
		try:
			assert self.builder.queue_speech_sequence(
				self.tasks,
				sequence,
				self.key(engine),
				self.manager.resolve_playback,
			)
		finally:
			self.tasks.new_request = original
		assert len(requests) == 1
		return requests[0]

	def wait_done(self, count=1):
		with self.output.condition:
			assert self.output.condition.wait_for(lambda: len(self.output.dones) >= count, WAIT_TIMEOUT)

	def close(self):
		for control in self.controls.values():
			control.release_all()
		for control in self.controls.values():
			control.settle()
		self.tasks.shutdown(self.manager.playback_ports)
		self.bridge.close()
		self.manager.terminate(commit=False)
		self.ledger.close()
		for control in self.controls.values():
			for callback in control.callbacks:
				assert callback.done.wait(WAIT_TIMEOUT)
				assert callback.errors == []
