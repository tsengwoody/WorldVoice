"""The real driver over a real voice manager and the real detector, and NVDA's real spelling."""

from collections import OrderedDict
from types import SimpleNamespace

from addon_loader import REF, load_definitions
from detector_harness import load_language_detection
from nvda_stubs import normalize_language, worldvoice_conf
from pipeline_harness import (
	auto_properties,
	load_nvda_character_processing,
	load_pipeline_module,
	load_synth,
	punctuation_settings,
)

NVDA = REF / "nvda/source"
SPELLING = ("LANGS_WITH_CONJUNCT_CHARS", "getCurrentLanguage", "_getSpellingSpeechWithoutCharMode")
SPELLING += ("_getSpellingCharAddCapNotification", "getSpellingSpeech", "getSingleCharDescription")
SPELLING += (
	"getSingleCharDescriptionDelayMS",
	"_getTextInfoSpeech_considerSpelling",
	"getCharDescListFromText",
)
# Commands NVDA's spelling and the pipeline share.
COMMANDS = ("BreakCommand", "EndUtteranceCommand", "LangChangeCommand")


def driver_over_manager(composition, monkeypatch, voices, roles=None):
	"""The driver with voices, {name: code}; the first is the main one. roles maps languages to names."""
	composition.engine("ok", voices=voices)
	manager = composition.create()
	conf = composition.config.conf["WorldVoice"]
	conf["autoLanguageSwitching"]["keepMainLocaleEngineConsistent"] = False
	conf["autoLanguageSwitching"]["keepMainLocaleVoiceConsistent"] = False
	conf["role"] = {language: {"voice": f"ok:{name}"} for language, name in (roles or {}).items()}
	main = f"ok:{next(iter(voices))}"
	manager.default_voice_name = main

	synth_class, _settings = load_synth(monkeypatch, worldvoice_conf())
	namespace = synth_class._get_voice.__globals__
	monkeypatch.setitem(namespace, "OrderedDict", OrderedDict)
	language = load_definitions(NVDA / "synthDriverHandler.py", ["SynthDriver._get_language"], {})
	monkeypatch.setattr(synth_class, "_get_language", language["_get_language"], raising=False)
	names = ("voice", "engine", "availableVoices", "availableLanguages", "language")
	auto_properties(monkeypatch, synth_class, *names)
	synth = object.__new__(synth_class)
	synth._voiceManager = manager
	synth._voice = main
	return synth


class DetectingDriver:
	"""driver_over_manager with detection on, and the NVDA it runs in.

	speech is NVDA's configuration section of that name, detection the detector with its settings,
	characterProcessing NVDA's own, over its own data, and nvda its speech.speech with the spelling in it.
	"""

	def __init__(self, composition, stub_modules, monkeypatch, tmp_path, voices, roles=None):
		self.synth = synth = driver_over_manager(composition, monkeypatch, voices, roles)
		self.pipeline, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))
		self.detection = load_language_detection(stub_modules, monkeypatch)
		self.speech = {
			"trustVoiceLanguage": True,
			"autoDialectSwitching": False,
			"autoLanguageSwitching": False,
			"reportLanguage": False,
			"delayedCharacterDescriptions": True,
			"unicodeNormalization": False,
			"reportNormalizedForCharacterNavigation": False,
			"WorldVoice": {"capPitchChange": 0, "sayCapForCapitals": False, "beepForCapitals": False},
		}
		self.config = SimpleNamespace(conf={"speech": self.speech})
		namespace = type(synth)._get_voice.__globals__
		for name in ("SpeechContext", "GENERIC_CONTEXT", "spelling_parts"):
			monkeypatch.setitem(namespace, name, getattr(self.pipeline, name))
		monkeypatch.setitem(namespace, "config", self.config)
		synth.uwv = True
		synth._terminated = False
		synth._numberLanguage = lambda: "default"
		synth._languageDetector = self.detection.module.LanguageDetector(
			synth._voiceManager.all_languages,
			settings=self.detection.settings,
			language=lambda: synth.language,
		)
		self.characterProcessing = load_nvda_character_processing(monkeypatch, tmp_path)
		commands = {
			name: type(name, (), {"__init__": lambda self, *args: None})
			for name in ("CharacterModeCommand", "PitchCommand", "SuppressUnicodeNormalizationCommand")
		}
		self.nvda = stub_modules.module(
			"speech.speech",
			IDEOGRAPHIC_COMMA="、",
			OutputReason=SimpleNamespace(CARET="caret"),
			characterProcessing=self.characterProcessing,
			config=self.config,
			getSynth=lambda: synth,
			languageHandler=SimpleNamespace(normalizeLanguage=normalize_language, getLanguage=lambda: "en"),
			languageHandling=SimpleNamespace(shouldMakeLangChangeCommand=self._marks_languages),
			logBadSequenceTypes=lambda sequence: None,
			textInfos=SimpleNamespace(UNIT_CHARACTER="character"),
			_=lambda text: text,
			**{name: getattr(self.pipeline, name) for name in COMMANDS},
			**commands,
		)
		load_definitions(NVDA / "speech/speech.py", SPELLING, vars(self.nvda))
		self.locales = []
		synth._realSpellingFunc = self._speakSpelling

	def _marks_languages(self):
		return self.speech["autoLanguageSwitching"] or self.speech["reportLanguage"]

	def _speakSpelling(self, text, locale, useCharacterDescriptions, priority):
		self.locales.append(locale)
		options = (useCharacterDescriptions, False, 0, False)
		self._spelled.extend(
			self.nvda._getSpellingSpeechWithoutCharMode(text, locale, *options, endsUtterance=False),
		)

	def spell(self, text, locale=None, described=False):
		"""What NVDA speaks for text; locales gets the locale it was asked to spell each part in."""
		self._spelled = []
		self.locales.clear()
		self.synth.patchedSpeakSpelling(text, locale, useCharacterDescriptions=described)
		return self._spelled

	def voices_for(self, language):
		"""The voices that speak text marked language: at the start, and after another language."""
		module, ctx = self.pipeline, self.synth.speechContext()
		command = module.LangChangeCommand
		result = []
		for sequence in ([command(language), "text"], [command("xx"), "x", command(language), "text"]):
			kept = module.deduplicate_language_command(sequence, ctx)
			voice = ctx.default_voice_name
			for item in module.lang_cmd_to_voice(kept, ctx):
				voice = item.voice_key if isinstance(item, module.SelectVoice) else voice
			result.append(voice)
		return result

	def _detect(self, sequence):
		"""The detector's commands are its own harness's classes, so the language commands change classes."""
		ours, detectors = self.pipeline, self.detection
		theirs = detectors.module.LangChangeCommand
		given = [theirs(item.lang) if isinstance(item, ours.LangChangeCommand) else item for item in sequence]
		for item in self.synth._languageDetector.add_detected_language_commands(given):
			if isinstance(item, detectors.WV):
				yield ours.WVLangChangeCommand(item.lang)
			else:
				yield ours.LangChangeCommand(item.lang) if isinstance(item, theirs) else item

	def move_to(self, character, language=None, timing="before"):
		"""What NVDA says when the cursor moves to character in text marked language: (voice, text) for the
		character and for its delayed description, which may be missing, and the marks NVDA gave them.

		NVDA takes the language of the text only while it marks languages (getTextInfoSpeech).
		Detection runs before or after NVDA leaves its language marks out, as the setting timing says.
		"""
		module, ctx = self.pipeline, self.synth.speechContext()
		spoken, marks = [], []
		nvda = self.nvda
		for sequence in nvda._getTextInfoSpeech_considerSpelling(
			nvda.textInfos.UNIT_CHARACTER,
			False,
			[character],
			nvda.OutputReason.CARET,
			[],
			language if self._marks_languages() else None,
		):
			marks += [item.lang for item in sequence if isinstance(item, module.LangChangeCommand)]
			if timing == "before":
				sequence = list(self._detect(sequence))
			if not self._marks_languages():
				sequence = [item for item in sequence if not isinstance(item, module.LangChangeCommand)]
			if timing == "after":
				sequence = list(self._detect(sequence))
			voice = ctx.default_voice_name
			for item in module.lang_cmd_to_voice(module.deduplicate_language_command(sequence, ctx), ctx):
				if isinstance(item, module.SelectVoice):
					voice = item.voice_key
				elif isinstance(item, str):
					spoken.append((voice, item))
		return spoken, marks
