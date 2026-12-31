"""The main voice's language as NVDA gets it, and what NVDA and the pipeline do with it.

A core names its voices' languages in its own way: Neural "fr-FR", eSpeak "pt-br". NVDA writes "pt_BR", and its
spelling and its language commands take the synth's language to be written that way.
"""

import pytest
from pipeline_harness import load_pipeline_module, punctuation_settings
from spelling_harness import DetectingDriver, driver_over_manager


@pytest.fixture
def synth_of(composition, monkeypatch):
	"""The driver over voice a, the main one, and b, with the given codes."""
	return lambda code, other="en_US": driver_over_manager(composition, monkeypatch, {"a": code, "b": other})


@pytest.mark.parametrize(
	("code", "language", "marked"),
	[
		("zh-CN", "zh_CN", {"cmn", "yue", "wuu"}),
		("fr-fr", "fr_FR", set()),
		("x-western", "x-western", set()),
		(None, "unknown", set()),
	],
)
def test_nvda_reads_the_language_in_its_own_form(synth_of, code, language, marked):
	synth = synth_of(code)
	assert synth.language == language
	assert synth.availableLanguages == {language, "en_US"} | marked


@pytest.mark.parametrize("code", ["zh_CN", "zh-CN"])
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
		("zh-CN", "，", False, "全角逗号"),
		("fr-FR", "!", False, "point d'exclamation"),
		("fr-FR", "r", True, "Roméo"),
		("pt-br", "!", False, "exclamação"),
		("pt-br", "c", True, "Carlos"),
	],
	ids=["zh_CN", "zh-CN", "fr-symbol", "fr-letter", "pt-symbol", "pt-letter"],
)
# NVDA's symbol loader still calls codecs.open, which Python 3.14 deprecates.
@pytest.mark.filterwarnings("ignore:codecs.open:DeprecationWarning")
def test_nvda_spells_in_the_language_of_the_main_voice(
	composition,
	stub_modules,
	monkeypatch,
	tmp_path,
	dialects,
	code,
	character,
	described,
	expected,
):
	voices = {"a": code, "b": "en_US"}
	driver = DetectingDriver(composition, stub_modules, monkeypatch, tmp_path, voices)
	driver.speech["autoDialectSwitching"] = dialects
	assert driver.spell(character, described=described) == [expected]


# What NVDA's data has only with a country is "zh" to detection and to documents, as for "pt" and "nb".
@pytest.mark.parametrize(
	("voice", "text", "locale", "described", "expected"),
	[
		("zh_CN", "我", None, True, "(我们的我)"),
		("zh-TW", "我", None, True, "我們"),
		("zh_CN", "中，", None, False, "全角逗号"),
		("zh_TW", "中，", None, False, "逗號"),
		("pt-br", "c", "pt", True, "Carlos"),
		("pt_PT", "!", "pt", False, "exclamação"),
		("nb_NO", "!", "nb", False, "utropstegn"),
	],
	ids=["zh_CN", "zh-TW", "zh_CN-symbol", "zh_TW-symbol", "pt-br", "pt_PT", "nb_NO"],
)
@pytest.mark.filterwarnings("ignore:codecs.open:DeprecationWarning")
def test_nvda_spells_another_language_in_the_locale_of_its_voice(
	composition,
	stub_modules,
	monkeypatch,
	tmp_path,
	voice,
	text,
	locale,
	described,
	expected,
):
	roles = {voice[:2]: "b"}
	voices = {"a": "en_US", "b": voice}
	driver = DetectingDriver(composition, stub_modules, monkeypatch, tmp_path, voices, roles)
	assert driver.spell(text, locale, described)[-1].split("、")[0] == expected
	assert driver.voices_for(driver.locales[-1]) == driver.voices_for(voice[:2]) == ["ok:b", "ok:b"]


@pytest.mark.parametrize(
	("voices", "roles", "text", "locale", "asked"),
	[
		# The locale would not reach the voice of the language: a role stored for the locale itself, and a
		# main voice, whose own language never goes to a role.
		(["en_US", "zh_CN", "zh_CN"], {"zh": "b", "zh_CN": "c"}, "我", None, "zh"),
		(["zh_CN", "zh_CN"], {"zh": "b"}, "我", "zh", "zh"),
		(["zh_CN", "zh_CN"], {"zh": "a"}, "我", "zh", "zh_CN"),
		# No voice of the language speaks: the main voice reads it.
		(["en_US", "zh_CN"], {}, "我", None, "zh"),
		# NVDA has no data for the voice's locale.
		(["en_US", "zh_SG"], {"zh": "b"}, "我", None, "zh"),
		# NVDA has data for the language, or the locale has its country already.
		(["zh_CN", "en_GB"], {"en": "b"}, "a", None, "en"),
		(["en_US", "de_CH"], {"de": "b"}, "a", "de", "de"),
		(["en_US", "zh_CN"], {"zh": "b"}, "我", "zh_HK", "zh_HK"),
		(["en_US", "zh_CN"], {"zh": "b"}, "我", "zh_SG", "zh_SG"),
		(["zh_TW", "en_US"], {}, "我", None, "zh_TW"),
		# Text the document marks with another code of the voice's language.
		(["en_US", "zh_HK"], {"zh": "b"}, "我", "yue", "yue"),
	],
	ids=[
		"role-of-the-locale",
		"main-of-the-locale",
		"main-is-the-role",
		"no-role",
		"zh_SG",
		"en",
		"de",
		"zh_HK",
		"zh_SG-text",
		"main",
		"yue",
	],
)
@pytest.mark.filterwarnings("ignore:codecs.open:DeprecationWarning")
def test_nvda_gets_another_locale_only_for_the_same_voice_and_data_it_lacks(
	composition,
	stub_modules,
	monkeypatch,
	tmp_path,
	voices,
	roles,
	text,
	locale,
	asked,
):
	voices = dict(zip("abc", voices, strict=False))
	driver = DetectingDriver(composition, stub_modules, monkeypatch, tmp_path, voices, roles)
	driver.speech["autoDialectSwitching"] = True
	driver.spell(text, locale)
	assert driver.locales == [asked]
	((_part, detected),) = driver.synth._languageDetector.process_for_spelling(text, locale)
	assert driver.voices_for(asked) == driver.voices_for(detected)
