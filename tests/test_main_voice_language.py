"""The main voice's language as NVDA gets it, and what NVDA and the pipeline do with it.

An engine names its voices' languages in its own way: Neural "fr-FR", eSpeak "pt-br". NVDA writes "pt_BR", and
its spelling and its language commands take the synth's language to be written that way.
"""

from collections import OrderedDict
from types import SimpleNamespace

import pytest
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
SPELLING += ("_getSpellingCharAddCapNotification",)


@pytest.fixture
def synth_of(composition, monkeypatch):
	"""The real driver over a real voice manager: voice a, the main one, and b, with the given codes."""

	def create(code, other="en_US"):
		class Voice(composition.driver.Voice):
			@classmethod
			def voiceInfoToMetadata(cls, voice):
				# The base class names a voice without a language "unknown"; an engine need not.
				return {
					**super().voiceInfoToMetadata(voice),
					"locale": voice.language,
					"language": voice.language,
				}

		composition.engine("ok", voices={"a": code, "b": other}, base=Voice)
		manager = composition.create()
		consistency = composition.config.conf["WorldVoice"]["autoLanguageSwitching"]
		consistency["keepMainLocaleEngineConsistent"] = False
		consistency["keepMainLocaleVoiceConsistent"] = False
		manager.default_voice_name = "ok:a"

		synth_class, _settings = load_synth(monkeypatch, worldvoice_conf())
		namespace = synth_class._get_voice.__globals__
		monkeypatch.setitem(namespace, "OrderedDict", OrderedDict)
		language = load_definitions(NVDA / "synthDriverHandler.py", ["SynthDriver._get_language"], {})
		monkeypatch.setattr(synth_class, "_get_language", language["_get_language"], raising=False)
		names = ("voice", "engine", "availableVoices", "availableLanguages", "language")
		auto_properties(monkeypatch, synth_class, *names)
		synth = object.__new__(synth_class)
		synth._voiceManager = manager
		synth._voice = "ok:a"
		return synth

	return create


@pytest.mark.parametrize(
	("code", "language", "marked"),
	[
		("zh_cn", "zh_CN", {"cmn", "yue", "wuu"}),
		("zh-CN", "zh_CN", {"cmn", "yue", "wuu"}),
		("fr-fr", "fr_FR", set()),
		("x-western", "x-western", set()),
		("", "", set()),
	],
)
def test_nvda_reads_the_language_in_its_own_form(synth_of, code, language, marked):
	synth = synth_of(code)
	assert synth.language == language
	assert synth.availableLanguages == {language, "en_US"} | marked


@pytest.mark.parametrize("code", ["zh_CN", "zh_cn", "zh-CN"])
def test_text_in_the_main_language_stays_with_the_main_voice(composition, synth_of, monkeypatch, code):
	# NVDA puts its own form of the main language before unmarked text.
	synth = synth_of(code, other="zh_TW")
	manager = synth._voiceManager
	composition.config.conf["WorldVoice"]["role"] = {"zh": {"voice": "ok:b"}}
	assert manager.get_voice_name_for_language("zh_CN") == "ok:b"
	module, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))
	monkeypatch.setitem(type(synth)._get_voice.__globals__, "SpeechContext", module.SpeechContext)
	monkeypatch.setitem(type(synth)._get_voice.__globals__, "GENERIC_CONTEXT", None)
	synth._numberLanguage = lambda: "default"
	sequence = [module.LangChangeCommand("zh_CN"), "text"]
	assert list(module.deduplicate_language_command(sequence, synth.speechContext())) == ["text"]


@pytest.mark.parametrize("dialects", [False, True])
@pytest.mark.parametrize(
	("code", "character", "described", "expected"),
	[
		("zh_CN", "，", False, "全角逗号"),
		("zh_cn", "，", False, "全角逗号"),
		("zh-CN", "，", False, "全角逗号"),
		("fr-FR", "!", False, "point d'exclamation"),
		("fr-FR", "r", True, "Roméo"),
		("pt-br", "!", False, "exclamação"),
		("pt-br", "c", True, "Carlos"),
	],
	ids=["zh_CN", "zh_cn", "zh-CN", "fr-symbol", "fr-letter", "pt-symbol", "pt-letter"],
)
# NVDA's symbol loader still calls codecs.open, which Python 3.14 deprecates.
@pytest.mark.filterwarnings("ignore:codecs.open:DeprecationWarning")
def test_nvda_spells_in_the_language_of_the_main_voice(
	synth_of,
	stub_modules,
	monkeypatch,
	tmp_path,
	dialects,
	code,
	character,
	described,
	expected,
):
	synth = synth_of(code)
	detection = load_language_detection(stub_modules, monkeypatch)
	synth._languageDetector = detection.module.LanguageDetector(
		synth._voiceManager.all_languages,
		settings=detection.settings,
		language=lambda: synth.language,
	)
	synth.uwv = True
	speech = {"trustVoiceLanguage": True, "autoDialectSwitching": dialects}
	config = SimpleNamespace(conf={"speech": speech})
	monkeypatch.setitem(type(synth)._get_voice.__globals__, "config", config)
	nvda = load_definitions(
		NVDA / "speech/speech.py",
		SPELLING,
		{
			"Generator": list,
			"SequenceItemT": object,
			"IDEOGRAPHIC_COMMA": "、",
			"characterProcessing": load_nvda_character_processing(monkeypatch, tmp_path),
			"config": config,
			"getSynth": lambda: synth,
			"languageHandler": SimpleNamespace(
				normalizeLanguage=normalize_language,
				getLanguage=lambda: "en",
			),
			"languageHandling": SimpleNamespace(shouldMakeLangChangeCommand=lambda: False),
			"_": lambda text: text,
		},
	)
	spelled = []

	def speakSpelling(text, locale, useCharacterDescriptions, priority):
		options = (useCharacterDescriptions, False, 0, False)
		spelled.extend(
			nvda["_getSpellingSpeechWithoutCharMode"](text, locale, *options, endsUtterance=False),
		)

	synth._realSpellingFunc = speakSpelling
	synth.patchedSpeakSpelling(character, useCharacterDescriptions=described)
	assert spelled == [expected]
