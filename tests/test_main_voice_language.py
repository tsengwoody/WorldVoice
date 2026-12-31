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
		# No voice of the language speaks, and the main voice reads it: the main language, or that of the text.
		(["en_US", "zh_CN"], {}, "我", None, "en_US"),
		(["en_US", "zh_CN"], {}, "我", "zh", "zh"),
		(["en_US", "ru_RU"], {}, "ж", "fr", "fr"),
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
		"no-role-text",
		"no-role-other-text",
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


def test_a_language_without_a_known_voice_stays_with_the_text(monkeypatch):
	module, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))
	parts = module.spelling_parts([("a", "en"), ("ж", "ru")], "en", module.GENERIC_CONTEXT)
	assert list(parts) == [("aж", "en")]


JA = {"a": "ja_JP", "b": "en_US", "c": "el", "d": "ru_RU"}
ZH = {"a": "zh_TW", "b": "en_US", "c": "el", "d": "ru_RU"}


@pytest.fixture
def spelling_of(composition, stub_modules, monkeypatch, tmp_path):
	def create(voices, roles):
		return DetectingDriver(composition, stub_modules, monkeypatch, tmp_path, voices, roles)

	return create


@pytest.mark.parametrize(
	("voices", "character", "described", "main_reads", "own_reads", "language"),
	[
		(JA, "A", True, "ハンカク エー アルファー", "Alfa", "en"),
		(JA, "ａ", True, "エー アルファー", "ａ", "en"),
		(JA, "α", True, "ギリシア アルファ", "Αστήρ", "el"),
		(JA, "α", False, "アルファ", "α", "el"),
		(JA, "ж", True, "ロシア ジェー", "Женя", "ru"),
		(ZH, "α", True, "(希臘字母 Alpha)", "Αστήρ", "el"),
		(ZH, "α", False, "Alpha", "α", "el"),
		# Chinese has no description of it, as in NVDA with any synth.
		(ZH, "ж", True, "ж", "Женя", "ru"),
	],
	ids=["ja-A", "ja-wide-a", "ja-alpha", "ja-alpha-plain", "ja-zhe", "zh-alpha", "zh-alpha-plain", "zh-zhe"],
)
@pytest.mark.filterwarnings("ignore:codecs.open:DeprecationWarning")
def test_a_character_is_spelled_in_the_language_of_the_voice_that_reads_it(
	spelling_of,
	voices,
	character,
	described,
	main_reads,
	own_reads,
	language,
):
	# Detection finds the language with a voice installed; only a role has that voice read it.
	driver = spelling_of(voices, {})
	assert driver.spell(character, described=described) == [main_reads]
	assert driver.voices_for(driver.locales[0]) == ["ok:a", "ok:a"]
	role = next(name for name, code in voices.items() if code[:2] == language)
	driver = spelling_of(voices, {language: role})
	assert driver.spell(character, described=described) == [own_reads]
	assert driver.voices_for(driver.locales[0]) == [f"ok:{role}"] * 2


@pytest.mark.parametrize("described", [False, True])
@pytest.mark.parametrize(
	("voices", "text"),
	[(JA, "aα ж b"), (ZH, "我ж我 α"), ({"a": "hi_IN", "b": "ru_RU"}, "क्षжक्ष")],
	ids=["ja", "zh", "hi"],
)
@pytest.mark.filterwarnings("ignore:codecs.open:DeprecationWarning")
def test_text_the_main_voice_reads_is_spelled_as_one(spelling_of, voices, text, described):
	# NVDA ends an utterance after each part, and describes a part of one character at more length.
	driver = spelling_of(voices, {})
	spelled = driver.spell(text, described=described)
	assert driver.locales == [driver.synth.language]
	driver._spelled = []
	driver.synth._realSpellingFunc(text, None, described, priority=None)
	assert spelled == driver._spelled


CHINESE_MAIN = ({"a": "zh_TW", "b": "en_US", "c": "ja_JP"}, {"en": "b"})
ENGLISH_MAIN = ({"a": "en_US", "b": "zh_TW", "c": "ru_RU"}, {"zh": "b"})


@pytest.mark.parametrize(
	("setup", "text", "spelled", "locales"),
	[
		(CHINESE_MAIN, "中文 A", "中 文 空格 A", ["zh_TW", "zh_TW", "en"]),
		(CHINESE_MAIN, "アプ A", "ア プ 空格 A", ["zh_TW", "zh_TW", "en"]),
		(ENGLISH_MAIN, "a 我", "a space 我", ["en_US", "en_US", "zh_TW"]),
		(ENGLISH_MAIN, "Пр 我", "П р space 我", ["en_US", "en_US", "zh_TW"]),
		(ENGLISH_MAIN, "a\n我", "a line feed 我", ["en_US", "en_US", "zh_TW"]),
		(ENGLISH_MAIN, "a \t我", "a space tab 我", ["en_US", "en_US", "zh_TW"]),
		(ENGLISH_MAIN, "  我 a", "space space 我 space a", ["en_US", "zh_TW", "en_US"]),
		(ENGLISH_MAIN, "我 我", "我 space 我", ["zh_TW", "en_US", "zh_TW"]),
		(ENGLISH_MAIN, "a 我 \n", "a space 我", ["en_US", "en_US", "zh_TW"]),
		(ENGLISH_MAIN, " ", "space", ["en_US"]),
	],
	ids=[
		"zh-en",
		"kana-en",
		"en-zh",
		"cyrillic-zh",
		"line-feed",
		"several",
		"start",
		"between-roles",
		"end",
		"only",
	],
)
@pytest.mark.filterwarnings("ignore:codecs.open:DeprecationWarning")
def test_a_blank_before_another_language_is_spelled(spelling_of, setup, text, spelled, locales):
	driver = spelling_of(*setup)
	assert " ".join(item for item in driver.spell(text) if isinstance(item, str)) == spelled
	assert driver.locales == locales


@pytest.mark.filterwarnings("ignore:codecs.open:DeprecationWarning")
def test_a_blank_after_a_character_leaves_its_description(spelling_of):
	driver = spelling_of(*CHINESE_MAIN)
	alone = driver.spell("我", described=True)
	assert driver.spell("我 a", described=True) == [*alone, "空格", "Alfa"]
	assert driver.synth._characterLocale("我 a", None) is None


@pytest.mark.filterwarnings("ignore:codecs.open:DeprecationWarning")
def test_a_character_without_a_voice_of_its_own_is_spelled_in_the_locale_of_the_text(spelling_of):
	# As when no voice of its language is installed.
	for voices in ({"a": "en_US", "b": "pt_BR", "c": "ru_RU"}, {"a": "en_US", "b": "pt_BR"}):
		driver = spelling_of(voices, {"pt": "b"})
		driver.spell("cж!", "pt")
		assert driver.locales == ["pt_BR"]


@pytest.mark.filterwarnings("ignore:codecs.open:DeprecationWarning")
def test_an_assumed_language_with_a_former_code_is_read_by_the_voice_of_the_usual_one(spelling_of):
	driver = spelling_of({"a": "zh_TW", "b": "nb_NO"}, {"nb": "b"})
	driver.detection.settings.update(script_language={"Latin": "no"})
	driver.spell("a我")
	assert driver.locales == ["no", "zh_TW"]
	assert driver.voices_for("no") == ["ok:b", "ok:b"]
