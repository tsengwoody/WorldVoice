"""Load the speech pipeline, its settings and the synth settings that expose them, against NVDA stubs."""

import ast
import builtins
import importlib
import re
import sys
import types
import unicodedata
from functools import partial
from types import SimpleNamespace

import pytest
from addon_loader import REF, WORLDVOICE, alias_package, load_definitions, load_source
from nvda_stubs import (
	NormalConf,
	StubModules,
	configobj_stub,
	nvda_extension_points,
	pristine_module,
	worldvoice_conf,
)

CHARACTER_PROCESSING = REF / "nvda/source/characterProcessing.py"


def symbol_name(locale, symbol):
	"""The stub of NVDA's characterProcessing.processSpeechSymbol: a letters-only name, unique per locale.

	symbol_name("en", ".") == "full stop en"; symbol_name("zh_TW", "×") == "multiplication sign zh tw".
	"""
	return " ".join([*unicodedata.name(symbol).lower().replace("-", " ").split(), *locale.lower().split("_")])


def read_back_names(text, symbols):
	"""*text* with each name of *symbols* (a name -> symbol dict) in it read back as its symbol.

	Number mode speaks the names inside one item, between the digits (decided by the user, 2026-11-01).
	The longest name wins where two start at the same place.
	"""
	pattern = "|".join(re.escape(name) for name in sorted(symbols, key=len, reverse=True))
	return re.sub(pattern, lambda match: symbols[match.group()], text)


class FakeSpeechSequenceFilter:
	def __init__(self):
		self.registered = []

	def register(self, handler):
		self.registered.append(handler)

	def unregister(self, handler):
		pass

	def moveToEnd(self, handler, last=False):
		pass


def nvda_normalize_language():
	"""NVDA's own languageHandler.normalizeLanguage, run from ref/nvda without the rest of the module."""
	namespace = load_definitions(REF / "nvda/source/languageHandler.py", ["normalizeLanguage"], {})
	return namespace["normalizeLanguage"]


# The pipeline's modules, in the order PipelineModules looks a name up in.
PIPELINE_MODULES = (
	"registry",
	"sequence",
	"breaks",
	"items",
	"numberStages",
	"punctuation",
	"unspaced",
	"languageCommands",
	"context",
	"settings",
	"numbers",
	"symbols",
	"spelling",
	"speechDictionary",
	"originalSpeech",
	"segments",
)


class PipelineModules:
	"""The pipeline's modules read as one namespace by the tests; pipeline/__init__.py is empty.

	module.<name of a module in PIPELINE_MODULES> is that module; any other name comes from the
	first module there that defines or imports it. A patch goes to the module that looks the name
	up, as module.registry for the filter handler's current_context, pipeline_settings, pl, log and
	filter_speechSequence: setting an attribute here raises, so a patch can never silently miss.
	"""

	def __init__(self, test_settings):
		modules = {name: sys.modules[f"synthDrivers.WorldVoice.pipeline.{name}"] for name in PIPELINE_MODULES}
		object.__setattr__(self, "_modules", modules)
		object.__setattr__(self, "_test_settings", test_settings)

	def __getattr__(self, name):
		if name in self._modules:
			return self._modules[name]
		for module in self._modules.values():
			if name in vars(module):
				return vars(module)[name]
		raise AttributeError(name)

	def __setattr__(self, name, value):
		raise AttributeError(f"patch {name} on the pipeline module that looks it up, as module.registry")


def load_pipeline_module(monkeypatch, settings):
	stubs = StubModules(monkeypatch)
	for name in [
		"config",
		"globalVars",
		"languageHandler",
		"logHandler",
		"speech",
		"speech.commands",
		"speech.extensions",
		"characterProcessing",
		"speechDictHandler",
		"synthDriverHandler",
		"synthDrivers",
		"synthDrivers.WorldVoice",
		"synthDrivers.WorldVoice.globalSwitches",
		"synthDrivers.WorldVoice.speechCommands",
		"synthDrivers.WorldVoice.numberLanguage",
		"synthDrivers.WorldVoice.unicodeScripts.lookup",
		"synthDrivers.WorldVoice.pipeline",
		"synthDrivers.WorldVoice.pipeline.registry",
		"synthDrivers.WorldVoice.pipeline.sequence",
		"synthDrivers.WorldVoice.pipeline.breaks",
		"synthDrivers.WorldVoice.pipeline.items",
		"synthDrivers.WorldVoice.pipeline.numberStages",
		"synthDrivers.WorldVoice.pipeline.punctuation",
		"synthDrivers.WorldVoice.pipeline.unspaced",
		"synthDrivers.WorldVoice.pipeline.languageCommands",
		"synthDrivers.WorldVoice.pipeline.recorder",
		"synthDrivers.WorldVoice.pipeline.speechDictionary",
		"synthDrivers.WorldVoice.pipeline.originalSpeech",
		"synthDrivers.WorldVoice.pipeline.settings",
		"synthDrivers.WorldVoice.pipeline.context",
		"synthDrivers.WorldVoice.pipeline.scope",
		"synthDrivers.WorldVoice.pipeline.numbers",
		"synthDrivers.WorldVoice.pipeline.symbols",
		"synthDrivers.WorldVoice.pipeline.spelling",
		"synthDrivers.WorldVoice.pipeline.segments",
		"synthDrivers.WorldVoice.text",
		"synthDrivers.WorldVoice.text.chunker",
		"synthDrivers.WorldVoice.unicodeScripts.unspaced_common_data",
	]:
		sys.modules.pop(name, None)

	config = stubs.module("config")
	config.conf = NormalConf(worldvoice_conf(), general={"loggingLevel": "INFO"})
	configobj_stub(stubs)

	globalVars = stubs.module("globalVars")
	globalVars.speechDictionaryProcessing = True
	# NVDA's own locale directory, so the pipeline sees which symbol tables NVDA really has.
	globalVars.appDir = str(REF / "nvda/source")

	stubs.module("languageHandler", normalizeLanguage=nvda_normalize_language())

	logHandler = stubs.module("logHandler")
	logHandler.log = SimpleNamespace(debug=lambda *args, **kwargs: None)

	commands = stubs.module("speech.commands")

	class SpeechCommand:
		"""NVDA's base of every speech command; NVDA's speechXml checks it."""

	class BreakCommand(SpeechCommand):
		def __init__(self, time):
			self.time = time

	class LangChangeCommand(SpeechCommand):
		def __init__(self, lang=None):
			self.lang = lang

	class EndUtteranceCommand(SpeechCommand):
		"""NVDA's speech manager ends an utterance here (speech/manager.py)."""

	class ConfigProfileTriggerCommand(SpeechCommand):
		"""NVDA's speech manager ends an utterance before a profile trigger with a profile."""

		def __init__(self, trigger=None, enter=True):
			self.trigger = trigger
			self.enter = enter

	commands.SpeechCommand = SpeechCommand
	commands.BreakCommand = BreakCommand
	commands.LangChangeCommand = LangChangeCommand
	commands.EndUtteranceCommand = EndUtteranceCommand
	commands.ConfigProfileTriggerCommand = ConfigProfileTriggerCommand

	speech = stubs.module("speech")
	speech.speech = SimpleNamespace(processText=lambda *args, **kwargs: args[1], pre_speech=SimpleNamespace())
	speech.getCurrentLanguage = lambda: "en"

	characterProcessing = stubs.module("characterProcessing")
	characterProcessing.processSpeechSymbol = symbol_name

	extensions = stubs.module("speech.extensions")
	extensions.filter_speechSequence = FakeSpeechSequenceFilter()

	speechDictHandler = stubs.module("speechDictHandler")
	speechDictHandler.processText = lambda text: text

	synthDriverHandler = stubs.module("synthDriverHandler")
	synthDriverHandler.getSynth = lambda: SimpleNamespace(name="notWorldVoice")

	alias_package(monkeypatch, "synthDrivers")
	alias_package(monkeypatch, "synthDrivers.WorldVoice", WORLDVOICE)

	speech_commands = stubs.module("synthDrivers.WorldVoice.speechCommands")

	# Not a LangChangeCommand, as in speechCommands.py: a check for NVDA's class alone misses it.
	class WVLangChangeCommand(SpeechCommand):
		def __init__(self, lang):
			self.lang = lang

	speech_commands.WVLangChangeCommand = WVLangChangeCommand

	recorder = stubs.module("synthDrivers.WorldVoice.pipeline.recorder")

	class PipelineLog:
		"""Keeps what the pipeline passes; it has no write, so a test that logs must replace pl."""

		def __init__(self, *args):
			self.args = args

	recorder.PipelineLog = PipelineLog

	settingsModule = stubs.module("synthDrivers.WorldVoice.pipeline.settings")
	settingsModule.pipeline_settings = SimpleNamespace(effective=lambda supports_roles: settings)
	# The real derivation, so the stages read their log switches under the stored keys.
	settingsModule.stored_key_for = pristine_module("pipeline.settings").stored_key_for

	load_source(monkeypatch, "synthDrivers.WorldVoice.pipeline", WORLDVOICE / "pipeline/__init__.py")
	# The stage table imports every stage module.
	importlib.import_module("synthDrivers.WorldVoice.pipeline.registry")
	# The driver imports this one, not a stage.
	importlib.import_module("synthDrivers.WorldVoice.pipeline.spelling")
	return PipelineModules(settings), BreakCommand


def registered_pipeline(monkeypatch, module, stages=None):
	"""One of NVDA's own filters with the pipeline of *module* registered in it as the add-on does it.

	With *stages*, they are the stage table from now on.
	"""
	speech_filter = nvda_extension_points(monkeypatch, StubModules(monkeypatch)).Filter()
	monkeypatch.setattr(module.registry, "filter_speechSequence", speech_filter)
	if stages is not None:
		monkeypatch.setattr(module.registry, "STAGES", tuple(stages))
	module.register_stages()
	return speech_filter


def stage_settings(**given):
	"""What the stages read: every setting but the factors at its default, every pause 0, except what is given.

	A pause is given by its method's name and its length: scaled_number_wait=10. Tests change the
	result; the real PipelineSettings is frozen.
	"""
	real = pristine_module("pipeline.settings")
	waits = {name: 0 for name in vars(real.PipelineSettings) if name.startswith("scaled_")}
	# A stage reads a pause, never the factor it is made of, so there is no factor here to read.
	plain = {
		key: value for key, value in real.DEFAULT_PIPELINE_SETTINGS.items() if not key.endswith("_factor")
	}
	unknown = given.keys() - waits.keys() - plain.keys()
	assert not unknown, f"no setting or pause of the pipeline: {unknown}"
	values = {**plain, **waits, **given}
	return SimpleNamespace(
		**{name: partial(int, value) if name in waits else value for name, value in values.items()},
	)


def punctuation_settings(wait_factor, remove_characters=False):
	return stage_settings(
		punctuation_pause_characters=".,",
		remove_punctuation_characters=remove_characters,
		scaled_punctuation_wait=wait_factor,
	)


# The log key of each stage in STAGES, in order: the thousands step logs as "number_mode", and so does
# the number stage, which the "numberLanguage" switch also logs.
ORDER = [
	"apply_speech_dictionaries",
	"number_mode",
	"number_mode",
	"unspaced_script_space_wait_factor",
	"item_wait_factor",
	"punctuation_wait_factor",
	"number_wait_factor",
	"segment_wait_factor",
	"speech_viewer",
]
# One log switch per label, in the order of the stage that owns it.
LOG_SWITCH_ORDER = [
	"applySpeechDictionaries",
	"numberLanguage",
	"numberMode",
	"unspacedScriptSpaceWaitFactor",
	"itemWaitFactor",
	"punctuationWaitFactor",
	"numberWaitFactor",
	"segmentWaitFactor",
	"speechViewer",
]


def load_settings_module(monkeypatch, conf, errors=None, warnings=None):
	"""pipeline/settings.py over stub NVDA modules.

	errors and warnings collect the arguments of log.error and log.debugWarning.
	"""
	stubs = StubModules(monkeypatch)
	config = stubs.module("config")
	config.conf = conf
	addon_handler = stubs.module("addonHandler")
	addon_handler.initTranslation = lambda: None
	log_handler = stubs.module("logHandler")
	log_handler.log = SimpleNamespace(
		error=lambda *args, **kwargs: (errors if errors is not None else []).append(args),
		debugWarning=lambda *args, **kwargs: (warnings if warnings is not None else []).append(args),
	)
	configobj_stub(stubs)
	synth_driver_handler = stubs.module("synthDriverHandler")
	synth_driver_handler.getSynth = lambda: None
	stubs.translation()
	# Inside an alias package, so the settings' relative imports of the number-language values and
	# the listener list resolve.
	alias_package(monkeypatch, "pipeline_settings_under_test")
	alias_package(monkeypatch, "pipeline_settings_under_test.pipeline")
	load_source(monkeypatch, "pipeline_settings_under_test.numberLanguage", WORLDVOICE / "numberLanguage.py")
	load_source(monkeypatch, "pipeline_settings_under_test.listeners", WORLDVOICE / "listeners.py")
	return load_source(
		monkeypatch,
		"pipeline_settings_under_test.pipeline.settings",
		WORLDVOICE / "pipeline/settings.py",
	)


SYNTH = WORLDVOICE / "__init__.py"


class Setting:
	def __init__(self, kind, id, label=None, **options):
		self.kind, self.id, self.label, self.options = kind, id, label, options

	@property
	def availableInSettingsRing(self):
		# NVDA's DriverSetting default (autoSettingsUtils/driverSetting.py).
		return self.options.get("availableInSettingsRing", False)


def setting_factory(kind):
	return lambda id, label=None, **options: Setting(kind, id, label, **options)


class Base:
	# NVDA's standard settings are all in the settings ring (synthDriverHandler.py:129-211).
	@classmethod
	def VoiceSetting(cls):
		return Setting("voice", "voice", availableInSettingsRing=True)

	@classmethod
	def VariantSetting(cls):
		return Setting("variant", "variant", availableInSettingsRing=True)

	@classmethod
	def RateSetting(cls):
		return Setting("rate", "rate", availableInSettingsRing=True)

	@classmethod
	def RateBoostSetting(cls):
		return Setting("rateBoost", "rateBoost", availableInSettingsRing=True)

	@classmethod
	def PitchSetting(cls):
		return Setting("pitch", "pitch", availableInSettingsRing=True)

	@classmethod
	def InflectionSetting(cls):
		return Setting("inflection", "inflection", availableInSettingsRing=True)

	@classmethod
	def VolumeSetting(cls):
		return Setting("volume", "volume", availableInSettingsRing=True)

	def loadSettings(self, *args, **kwargs):
		self.loaded = True


def load_synth(monkeypatch, conf):
	"""The real SynthDriver with its pipeline settings, over Base, and the settings module it reads."""
	settings_module = load_settings_module(monkeypatch, conf)
	tree = ast.parse(SYNTH.read_text(encoding="utf-8"))
	wanted = [
		node
		for node in tree.body
		if isinstance(node, ast.ClassDef)
		and node.name in {"_PipelineSetting", "SynthDriver"}
		or isinstance(node, ast.For)
		and ast.unparse(node.iter) == "PIPELINE_SETTINGS"
	]
	locales = load_source(None, "locales_for_synth", WORLDVOICE / "locales.py", register=False)
	environment = {
		"BaseSynthDriver": Base,
		"USUAL_LANGUAGES": locales.USUAL_LANGUAGES,
		"primary_language": locales.primary_language,
		"PIPELINE_SETTINGS": settings_module.PIPELINE_SETTINGS,
		"NUMBER_MODE_CHOICES": settings_module.NUMBER_MODE_CHOICES,
		"NUMBER_LANGUAGE_CHOICES": settings_module.NUMBER_LANGUAGE_CHOICES,
		"FOLLOW": settings_module.FOLLOW,
		"MAIN": settings_module.MAIN,
		"pipeline_settings": settings_module.pipeline_settings,
		"originalSpeech": types.SimpleNamespace(follow=lambda given, changed: None),
		"BooleanDriverSetting": setting_factory("bool"),
		"NumericDriverSetting": setting_factory("int"),
		"DriverSetting": setting_factory("str"),
		"_": lambda text: text,
		"config": types.SimpleNamespace(conf=conf),
		"languageHandler": types.SimpleNamespace(getLanguage=lambda: "en"),
		**{
			name: type(name, (), {})
			for name in (
				"IndexCommand",
				"CharacterModeCommand",
				"LangChangeCommand",
				"BreakCommand",
				"PitchCommand",
				"RateCommand",
				"VolumeCommand",
			)
		},
		"synthIndexReached": object(),
		"synthDoneSpeaking": object(),
	}
	# Not load_definitions: the module-level loop that adds the pipeline settings to SynthDriver
	# is a statement with no name, so the selection is by hand.
	exec(compile(ast.Module(body=wanted, type_ignores=[]), str(SYNTH), "exec"), environment)
	return environment["SynthDriver"], settings_module


def auto_properties(monkeypatch, cls, *names):
	"""Map each name to _get_<name> and _set_<name> on cls, as NVDA's AutoPropertyType does.

	load_synth runs the class over Base, which has no such metaclass.
	"""
	for name in names:
		getter = getattr(cls, f"_get_{name}")
		setter = getattr(cls, f"_set_{name}", None)
		monkeypatch.setattr(cls, name, property(getter, setter), raising=False)


def load_nvda_character_processing(monkeypatch, tmp_path):
	"""NVDA's real characterProcessing over ref/nvda's symbol tables, with its built-in dictionaries."""
	if not CHARACTER_PROCESSING.is_file():
		pytest.skip("ref/nvda is not checked out")
	stubs = StubModules(monkeypatch)
	stubs.translation()
	monkeypatch.setattr(builtins, "pgettext", lambda context, text: text, raising=False)
	stubs.module(
		"NVDAState",
		shouldWriteToDisk=lambda: False,
		WritePaths=SimpleNamespace(
			getSymbolsConfigFile=lambda locale: str(tmp_path / f"symbols-{locale}.dic"),
		),
	)
	ignore = lambda *args, **kwargs: None
	stubs.module(
		"logHandler",
		log=SimpleNamespace(
			debug=ignore,
			debugWarning=ignore,
			warning=ignore,
			error=ignore,
			exception=ignore,
		),
	)
	stubs.module("globalVars", appDir=str(REF / "nvda/source"))
	stubs.module("config", conf={"speech": {"symbolDictionaries": ["cldr"]}})
	stubs.module("addonHandler", getRunningAddons=list)
	character_processing = load_source(monkeypatch, "characterProcessing", CHARACTER_PROCESSING)
	character_processing._addSymbolDefinitions()
	return character_processing
