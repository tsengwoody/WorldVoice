import builtins
import ctypes
import sys
import threading
import types
from functools import partial

from addon_loader import WORLDVOICE, load_source
from nvda_stubs import StubModules
from waiting import eventually


class FakePlayer:
	def __init__(self, **kwargs):
		self.fed = []
		self.stops = 0
		self.idles = 0
		self.pauses = []
		self.closes = 0
		self.isPaused = False

	def feed(self, data):
		self.fed.append(data)

	def stop(self):
		self.stops += 1
		self.isPaused = False

	def idle(self):
		self.idles += 1

	def pause(self, switch):
		self.pauses.append(switch)
		self.isPaused = switch

	def close(self):
		self.closes += 1


def load_real_driver_with_native_stubs(
	monkeypatch,
	engine,
	*,
	rt=None,
	voice_base=object,
	commands=None,
	property_setters=False,
	conf=None,
	load=None,
):
	"""Build the engine on stand-ins for NVDA and the native library.

	load, when given, loads the package from elsewhere and returns its outer and inner modules.
	"""
	root = WORLDVOICE / "driver"
	engine_path = root / engine
	# The folder an installed add-on finds NVDA's configuration in, counted from its inner driver.
	config_path = (engine_path / "driver/__init__.py").parents[7]
	native_name = "ve2" if engine == "VE" else "ttsapi"
	stubs = StubModules(monkeypatch)
	module, package = stubs.module, stubs.package
	# The inner driver imports its own modules by name; one kept from an earlier test would hold
	# that test's stubs, and its import would not run again.
	for name in tuple(sys.modules):
		if name.startswith(f"synthDrivers.WorldVoice.driver.{engine}."):
			monkeypatch.delitem(sys.modules, name)

	class Setting:
		def __init__(self, *args, **kwargs):
			self.id = args[0] if args else ""

	class BaseSynthDriver:
		VoiceSetting = staticmethod(partial(Setting, "voice"))
		VariantSetting = staticmethod(partial(Setting, "variant"))
		RateSetting = staticmethod(partial(Setting, "rate"))
		RateBoostSetting = staticmethod(partial(Setting, "rateBoost"))
		PitchSetting = staticmethod(partial(Setting, "pitch"))
		VolumeSetting = staticmethod(partial(Setting, "volume"))

		# As NVDA's autoSettingsUtils.utils converts them.
		@classmethod
		def _paramToPercent(cls, current, minimum, maximum):
			return round(float(current - minimum) / (maximum - minimum) * 100)

		@classmethod
		def _percentToParam(cls, percent, minimum, maximum):
			return round(float(percent) / 100 * (maximum - minimum) + minimum)

		def __getattr__(self, name):
			for method in ("_get_" + name, "_get" + name[0].upper() + name[1:]):
				getter = getattr(type(self), method, None)
				if getter is not None:
					return getter(self)
			raise AttributeError(name)

		def __setattr__(self, name, value):
			setter = (
				getattr(type(self), "_set_" + name, None)
				if property_setters and not name.startswith("_")
				else None
			)
			if setter is not None:
				setter(self, value)
			else:
				object.__setattr__(self, name, value)

	class LanguageInfo:
		def __init__(self, language):
			self.id = language
			self.displayName = language

	class VoiceInfo:
		def __init__(self, *args):
			self.id = args[0]
			self.displayName = args[1] if len(args) > 1 else self.id
			self.language = args[2] if len(args) > 2 else "en"

	class SpeechCommand:
		pass

	class Notification:
		def notify(self, **kwargs):
			pass

	log = types.SimpleNamespace(
		debug=lambda *args, **kwargs: None,
		warning=lambda *args, **kwargs: None,
		error=lambda *args, **kwargs: None,
		debugWarning=lambda *args, **kwargs: None,
	)
	module("buildVersion", version_year=2024)
	module("config", conf={"audio": {"outputDevice": "fake"}} if conf is None else conf)
	module("globalVars", appArgs=types.SimpleNamespace(configPath=str(config_path)))
	module("nvwave", WavePlayer=FakePlayer)
	module(
		"languageHandler",
		getLanguage=lambda: "en",
		getLanguageDescription=lambda language: language,
	)
	module("addonHandler", initTranslation=lambda: None, getRunningAddons=list)
	package("speech", root, commands=None, CHUNK_SEPARATOR=" ")
	commands = commands or module(
		"speech.commands",
		SpeechCommand=SpeechCommand,
		**{
			name: type(name, (SpeechCommand,), {})
			for name in (
				"IndexCommand",
				"CharacterModeCommand",
				"LangChangeCommand",
				"PitchCommand",
				"BreakCommand",
				"RateCommand",
				"VolumeCommand",
			)
		},
	)
	monkeypatch.setitem(sys.modules, "speech.commands", commands)
	sys.modules["speech"].commands = commands
	module(
		"synthDriverHandler",
		SynthDriver=BaseSynthDriver,
		LanguageInfo=LanguageInfo,
		VoiceInfo=VoiceInfo,
		synthIndexReached=Notification(),
		synthDoneSpeaking=Notification(),
	)
	package("autoSettingsUtils", root)
	module("autoSettingsUtils.driverSetting", DriverSetting=Setting)
	module("autoSettingsUtils.utils", StringParameterInfo=Setting)
	module("logHandler", log=log)
	package("synthDrivers", root.parents[1])
	package("synthDrivers.WorldVoice", root.parent)
	from runtime_harness import load_runtime

	rt = rt or load_runtime(monkeypatch, "synthDrivers.WorldVoice.runtime")
	package(
		"synthDrivers.WorldVoice.driver",
		root,
		Voice=voice_base,
		getVoiceKey=lambda engine, name: f"{engine}:{name}",
	)
	package("synthDrivers.WorldVoice.text", root.parent / "text")
	module("synthDrivers.WorldVoice.text.arabic", break_repeated_runs=lambda text: text)
	# It reads globalVars when asked, so it must be the copy bound to this test's stub.
	load_source(monkeypatch, "synthDrivers.WorldVoice.workspace", root.parent / "workspace.py")
	monkeypatch.setattr(builtins, "_", lambda value: value, raising=False)

	if load is not None:
		wrapped, original = load()
	else:
		# Both files are package __init__ modules, so each loads as a package.
		original = load_source(
			monkeypatch,
			f"synthDrivers.WorldVoice.driver.{engine}.driver",
			engine_path / "driver/__init__.py",
		)
		wrapped = load_source(
			monkeypatch,
			f"synthDrivers.WorldVoice.driver.{engine}",
			engine_path / "__init__.py",
		)

	# The harness stands in for an installed engine; the real functions stay reachable for their tests.
	get_resource_paths = original.getResourcePaths
	monkeypatch.setattr(original, "getResourcePaths", lambda: [str(engine_path)])
	native = getattr(original, native_name)
	native_initialize = native.initialize
	opened = []
	monkeypatch.setattr(native, "initialize", lambda resources: None)
	monkeypatch.setattr(native, "processText2Speech", lambda instance, text: None)
	callback_errors = threading.local()

	def process_native(instance, pointer):
		try:
			data = pointer.contents
			text = ctypes.string_at(data.szInText, data.cntTextLength).decode("utf-8")
			result = native.processText2Speech(instance, text)
			return result if isinstance(result, int) else native.veTypes.NUAN_OK
		except Exception as error:  # noqa: BLE001 - re-raised at the caller's errcheck boundary
			# ctypes Python callbacks cannot raise through C. Re-raise at
			# the caller's errcheck boundary, using thread-local ownership.
			callback_errors.error = error
			return 0xFFFFFFFF

	process_function = ctypes.CFUNCTYPE(
		ctypes.c_uint,
		native.veTypes.VE_HSAFE,
		ctypes.POINTER(native.veTypes.VE_INTEXT),
	)(process_native)
	process_function.__name__ = "ve_ttsProcessText2Speech"

	def check_native_result(result, function, args):
		error = getattr(callback_errors, "error", None)
		if error is not None:
			del callback_errors.error
			raise error
		# Match the supplied binding: accepted statuses are mapped to
		# None by its real checker, rather than returned as integers.
		return native.veCheckForError(result, function, args)

	process_function.errcheck = check_native_result
	monkeypatch.setattr(
		native,
		"veDll",
		types.SimpleNamespace(
			ve_ttsProcessText2Speech=process_function,
			ve_ttsGetErrorString=lambda result: b"native error",
		),
	)
	monkeypatch.setattr(
		native,
		"getLanguageList",
		lambda: [
			types.SimpleNamespace(
				szLanguageTLW=b"en",
				szLanguage=b"English",
			),
		],
	)
	monkeypatch.setattr(native, "getLocaleNameFromTLW", lambda value: "en")
	monkeypatch.setattr(native, "getVoiceList", lambda language: [types.SimpleNamespace(szVoiceName=b"fake")])

	def open_voice(voice, callback):
		instance = native.veTypes.VE_HSAFE()
		instance.pHandleData = len(opened) + 1
		opened.append((voice, instance, callback))
		return instance, voice

	monkeypatch.setattr(native, "open", open_voice)

	def new_core():
		return wrapped.SynthDriver()

	return types.SimpleNamespace(
		engine=engine,
		module=wrapped,
		original_driver=original,
		get_resource_paths=get_resource_paths,
		native_initialize=native_initialize,
		config_path=config_path,
		native=native,
		types=native.veTypes,
		rt=rt,
		opened=opened,
		new_core=new_core,
	)


def place_under(env, monkeypatch, config):
	"""Make config NVDA's configuration folder; return the engine's workspace folder in it.

	A driver may ask globalVars for the folder or count it from where its own files are installed.
	"""
	inner = config / "addons/WorldVoice/synthDrivers/WorldVoice/driver" / env.engine / "driver"
	native_name = env.native.__name__.rpartition(".")[2]
	monkeypatch.setattr(sys.modules["globalVars"].appArgs, "configPath", str(config))
	monkeypatch.setattr(env.original_driver, "__file__", str(inner / "__init__.py"))
	monkeypatch.setattr(env.native, "__file__", str(inner / native_name / "__init__.py"))
	return config / "WorldVoice-workspace" / env.engine


def fake_parameters(env, monkeypatch):
	"""Keep the engine's parameters in values, and every write to them in writes, in order.

	An unset parameter reads as 100, "default", or "en" for the language.
	"""
	parameters = types.SimpleNamespace(values={}, writes=[])

	def get_params(instance, *pairs):
		return [
			parameters.values.get(
				(instance.pHandleData, id),
				"en" if id == env.types.VE_PARAM_LANGUAGE else "default" if kind is str else 100,
			)
			for id, kind in pairs
		]

	def set_params(instance, *pairs):
		for id, value in pairs:
			parameters.values[(instance.pHandleData, id)] = value
			parameters.writes.append((instance.pHandleData, id, value))

	monkeypatch.setattr(env.native, "getParamList", get_params)
	monkeypatch.setattr(env.native, "setParamList", set_params)
	return parameters


def give_voices(env, monkeypatch, voices):
	"""Let the engine list these voices, by locale, instead of the one English voice."""
	monkeypatch.setattr(
		env.native,
		"getLanguageList",
		lambda: [
			types.SimpleNamespace(szLanguageTLW=locale.encode(), szLanguage=locale.encode())
			for locale in voices
		],
	)
	monkeypatch.setattr(env.native, "getLocaleNameFromTLW", lambda locale: locale)
	monkeypatch.setattr(
		env.native,
		"getVoiceList",
		lambda language: [
			types.SimpleNamespace(szVoiceName=name.encode()) for name in voices[language.decode()]
		],
	)


def through_sonic(data):
	"""What a FakeSonic makes of data, so audio that passed it can be told from the engine's own."""
	return bytes(255 - byte for byte in data)


class FakeSonic:
	"""A Sonic stream that turns every byte over and keeps the end back until it is flushed."""

	KEPT = 6

	def __init__(self, sample_rate, channels):
		self.format = (sample_rate, channels)
		self.speed = 1.0
		# The speed each write was made at.
		self.speeds = []
		self._audio = b""
		self._kept = self.KEPT

	def writeShort(self, data, samples):
		self.speeds.append(self.speed)
		self._audio += through_sonic(ctypes.string_at(data, samples * 2))

	def readShort(self):
		end = max(0, len(self._audio) - self._kept)
		ready, self._audio = self._audio[:end], self._audio[end:]
		return (ctypes.c_short * (len(ready) // 2)).from_buffer_copy(ready)

	def flush(self):
		self._kept = 0


# Where the engines find Sonic: NVDA has its own since 2025.1, and the add-on brings one for older NVDA.
NVDA_SONIC = "synthDrivers._sonic"
ADDON_SONIC = "synthDrivers.WorldVoice.driver.sonic._sonic"


def install_sonic(monkeypatch, name=ADDON_SONIC):
	"""Put a fake Sonic under name; return the list of the streams made from it.

	Like the real one, it makes no stream before initialize() has loaded its library.
	"""
	streams, loaded = [], []

	def make(sample_rate, channels):
		if not loaded:
			raise RuntimeError("Sonic is not initialized")
		streams.append(FakeSonic(sample_rate, channels))
		return streams[-1]

	StubModules(monkeypatch).module(name, SonicStream=make, initialize=lambda: loaded.append(True))
	return streams


def native_message(types, message_type, out_data):
	message = types.VE_CALLBACKMSG()
	message.eMessage = message_type
	message.pParam = ctypes.cast(ctypes.pointer(out_data), ctypes.c_void_p)
	return ctypes.pointer(message)


class Token:
	def __init__(self):
		self._cancelled = False
		self._callbacks = []

	def cancel(self):
		if self._cancelled:
			return
		self._cancelled = True
		callbacks, self._callbacks = self._callbacks, []
		for callback in callbacks:
			callback()

	def is_cancelled(self):
		return self._cancelled

	def add_callback(self, callback):
		if self._cancelled:
			callback()
			return lambda: None
		self._callbacks.append(callback)
		return lambda: callback in self._callbacks and self._callbacks.remove(callback)


_NO_BOOKMARK = object()


def emit(env, instance, *, payload=b"pcm", index=_NO_BOOKMARK, end=True):
	callback, types = env.core._veCallbackHandler, env.types
	data = types.VE_OUTDATA()
	results = [callback(instance, None, native_message(types, types.VE_MSG_OUTBUFREQ, data))]
	if results[0] != types.NUAN_OK:
		return results
	ctypes.memmove(data.pOutPcmBuf, payload, len(payload))
	data.cntPcmBufLen = len(payload)
	data.cntMrkListLen = 0 if index is _NO_BOOKMARK else 1
	if index is not _NO_BOOKMARK:
		data.pMrkList[0].eMrkType = types.VE_MRK_BOOKMARK
		if env.engine == "VE":
			data.pMrkList[0].ulMrkId = index
		else:
			data.pMrkList[0].szValue = str(index).encode("ascii") if isinstance(index, int) else index
	results.append(callback(instance, None, native_message(types, types.VE_MSG_OUTBUFDONE, data)))
	if end:
		results.append(callback(instance, None, native_message(types, types.VE_MSG_ENDPROCESS, data)))
	return results


def end_process(env, instance):
	"""Deliver the VE_MSG_ENDPROCESS the SDK sends last on every successful native call.

	A Windows probe of VE SDK 2.2.0 and Cerence SDK 21.6.0, on both the 32-bit (lib\\x86 /
	lib\\x32) and the 64-bit (lib\\AMD64 / lib\\x64) libraries, saw exactly one, as the last
	message, on every successful call, including calls that produce no audio; a stub that
	stands in for such a call delivers it too.
	"""
	callback, types = env.core._veCallbackHandler, env.types
	return callback(instance, None, native_message(types, types.VE_MSG_ENDPROCESS, types.VE_OUTDATA()))


def load_usable_engine(monkeypatch, engine, **options):
	"""An engine whose settings are set as NVDA sets them and whose fake library speaks and closes.

	Each text the library speaks is added to ``spoken`` and gives the blocks of ``audio``.
	``logged`` holds (level, args, kwargs) of every log call; ``closed`` what the library closed.
	"""
	# A copy kept from an earlier test would use that test's runtime models.
	for name in ("_segmentLifecycle", "segmentHost"):
		monkeypatch.delitem(sys.modules, f"synthDrivers.WorldVoice.runtime.{name}", raising=False)
	env = load_real_driver_with_native_stubs(monkeypatch, engine, property_setters=True, **options)
	env.parameters = fake_parameters(env, monkeypatch)
	env.spoken, env.audio, env.logged, env.closed = [], [], [], []
	for level in ("debug", "debugWarning", "warning", "error"):
		monkeypatch.setattr(
			sys.modules["logHandler"].log,
			level,
			lambda *args, level=level, **kwargs: env.logged.append((level, args, kwargs)),
		)
	monkeypatch.setattr(env.native, "close", lambda instance: env.closed.append(instance.pHandleData))
	monkeypatch.setattr(env.native, "terminate", lambda: env.closed.append("library"))

	def process(instance, text):
		env.spoken.append(text)
		for block in env.audio:
			emit(env, instance, payload=block, end=False)
		end_process(env, instance)

	monkeypatch.setattr(env.native, "processText2Speech", process)
	return env


def set_and_wait(core, setting, value):
	"""Set a setting and wait until the engine has it: a read before that may still find the old value."""
	setattr(core, setting, value)
	eventually(lambda: background_idle(core))


def speak_and_wait(core, *sequence):
	"""Speak like NVDA without segments, and wait until the engine has played it."""
	core.speak(sequence)
	eventually(lambda: background_idle(core))


# Named views of VE/Cerence wrapper and inner driver state that tests check but no public
# API exposes; each private name is read here only. They read without a lock, as the tests
# did, except where they replaced a check made under the wrapper's lock.


def real_player(core):
	"""The fake WavePlayer behind the wrapper's player stand-in."""
	return core._realPlayer


def callback_handler(core):
	"""The inner driver's native callback handler (VECallback)."""
	return core._veCallbackHandler


def native_callback(core):
	"""The ctypes callback the inner driver hands to every voice it opens."""
	return core._veCallback


def inner_stop_flag(owner):
	"""The inner driver's stop Event on the core or its callback handler (the guard never uses it)."""
	return owner._isSilence


def player_of(owner):
	"""The player the core or its callback handler holds."""
	return owner._player


def stand_in_real_player(player):
	"""The real player behind the wrapper's player stand-in."""
	return player._player


def buffered_audio(handler):
	"""The PCM the callback handler holds before it feeds the player."""
	return handler._feedBuf.getvalue()


def sonic_state(handler):
	"""The callback handler's Sonic settings: whether init was tried, is enabled, and the speed."""
	return types.SimpleNamespace(
		init_tried=handler._sonicInitTried,
		enabled=handler._sonicEnabled,
		speed=handler._sonicSpeed,
	)


def has_segment_host(core):
	"""Whether the wrapper speaks through a SegmentHost (VE does, the legacy path does not)."""
	return hasattr(core, "_segmentHost")


def unfinished_background_tasks(core):
	"""How many tasks queued for the inner BgThread have not finished."""
	return core._bgQueue.unfinished_tasks


def background_idle(core):
	"""Whether the inner BgThread has run every queued task (or has stopped)."""
	return unfinished_background_tasks(core) == 0 or not core._bgThread.is_alive()


def queued_begins(core):
	"""The wrapper's begin tasks still queued for the inner BgThread, in order."""
	begin = sys.modules[type(core).__module__]._Begin
	return [task for task in tuple(core._bgQueue.queue) if isinstance(task, begin)]


def termination_done(core):
	"""The event the wrapper sets once terminate() has finished."""
	return core._terminationDone


def stop_gate_clear(core):
	"""Whether no cancel or stop holds the wrapper's stop gate."""
	with core._speechStateLock:
		return core._stopGate.clear


def native_call(core):
	"""The native call the wrapper has in flight, or None."""
	return getattr(core, "_nativeCall", None)
