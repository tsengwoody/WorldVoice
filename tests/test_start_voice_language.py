"""The locales of eSpeak's voices, and the voice WorldVoice picks for NVDA's interface language: the first
main voice, and an engine switch.

The eSpeak voices are read from the files eSpeak itself reads and go through the add-on's eSpeak wrapper, so
their real codes decide: no English or French voice has a code without a region. They are in the order of
these codes.
"""

import functools
from types import SimpleNamespace

import pytest
from addon_loader import REF, load_definitions
from detector_harness import load_language_detection
from espeak_drain_harness import finish, load_espeak
from nvda_stubs import normalize_language

ESPEAK_LANG = REF / "nvda/include/espeak/espeak-ng-data/lang"
NVDA_LANGUAGE_HANDLER = REF / "nvda/source/languageHandler.py"
NVDA_LOCALE = REF / "nvda/source/locale"

# Common Windows voices, by voice id. OneCore reports a language with "_".
ONECORE = {"david": "en_US", "hanhan": "zh_TW", "huihui": "zh_CN", "hedda": "de_DE"}

# The locales of the eSpeak voices that have another one than eSpeak's code in NVDA's form, by voice id.
ESPEAK_LOCALES = {
	"cmn": "zh_CN",
	"cmn-latn-pinyin": "zh_CN",
	"yue": "zh_HK",
	"yue-latn-jyutping": "zh_HK",
	"hyw": "hy_HYW",
	"ltg": "lv_LTG",
}

# NVDA's interface languages eSpeak has no voice for.
WITHOUT_ESPEAK_VOICE = {"ckb", "gl", "km", "kmr", "mni", "nn_NO", "so"}


@functools.cache
def espeak_voices():
	"""eSpeak's voices by language code: file name in lower case -> the first language of the file."""
	voices = {}
	for file in ESPEAK_LANG.rglob("*"):
		if file.is_file():
			lines = file.read_text(encoding="utf-8").splitlines()
			voices[file.name.lower()] = next(
				line.split()[1] for line in lines if line.startswith("language ")
			)
	return dict(sorted(voices.items(), key=lambda voice: (voice[1], voice[0])))


@pytest.fixture
def espeak():
	if not ESPEAK_LANG.is_dir():
		pytest.skip("ref/nvda has no eSpeak source: check out its submodules")
	return espeak_voices()


@pytest.fixture
def espeak_wrapper(composition, monkeypatch, tmp_path):
	"""The add-on's eSpeak Voice class, over the composition's base class."""
	env = load_espeak(monkeypatch, tmp_path, voice_base=composition.driver.Voice)
	yield env.outer.Voice
	finish(env)


@pytest.fixture
def picks(composition, espeak_wrapper):
	"""The voice picked for an interface and a Windows language: at start-up, and by a switch to each engine."""

	def pick(language, windows, **engines):
		for name, voices in engines.items():
			base = espeak_wrapper if name == "Espeak" else composition.driver.Voice
			composition.engine(name, voices=voices, base=base)
		manager = composition.create(
			get_language=lambda: language,
			get_windows_language=lambda: windows,
		)
		switches = {name: manager.voice_name_for_engine(name, language) for name in engines}
		return manager.default_voice_name, switches

	return pick


def test_only_the_locale_of_a_voice_differs_from_what_espeak_reports(composition, espeak, espeak_wrapper):
	# The description above all: NVDA names a voice's dictionary file after it.
	plain = type("Plain", (composition.driver.Voice,), {"engine": "Espeak"})
	assert set(ESPEAK_LOCALES) <= set(espeak)
	for voice_id, language in espeak.items():
		voice = SimpleNamespace(id=voice_id, language=language, displayName=f"Name of {voice_id}")
		locale = ESPEAK_LOCALES.get(voice_id, normalize_language(language))
		expected = {**plain.voiceInfoToMetadata(voice), "locale": locale, "language": locale}
		assert espeak_wrapper.voiceInfoToMetadata(voice) == expected
		# NVDA's own driver reads its current language from the same object.
		assert voice.language == language


def test_espeak_alone_speaks_chinese_text(
	composition,
	espeak,
	espeak_wrapper,
	stub_modules,
	monkeypatch,
):
	composition.engine("Espeak", voices=espeak, base=espeak_wrapper)
	manager = composition.create()
	# What the speech role panel offers for zh. Not Hakka, which reads no Chinese characters.
	assert manager.locale_to_voices_map["zh"] == [
		f"Espeak:{voice_id}" for voice_id in ("cmn", "cmn-latn-pinyin", "yue", "yue-latn-jyutping")
	]
	detection = load_language_detection(stub_modules, monkeypatch)
	detector = detection.module.LanguageDetector(
		manager.all_languages,
		settings=detection.settings,
		language=lambda: "en",
	)
	command, text = detector.add_detected_language_commands(["漢字"])
	# Not ja, which eSpeak speaks too: the harness assumes zh for Chinese characters.
	assert (command.lang, text) == ("zh", "漢字")


@pytest.mark.parametrize(
	("language", "windows", "expected"),
	[
		# The interface language has no region: Windows adds it when it uses the same language.
		("en", "en_US", "en-us"),
		# eSpeak has no Australian voice, so the first English one is picked: Caribbean English.
		("en", "en_AU", "en-029"),
		# Windows uses another language, or none NVDA knows.
		("en", "zh_TW", "en-029"),
		# The interface language already has a region: Windows does not change it.
		("pt_BR", "pt_PT", "pt-br"),
		# Mandarin, but Cantonese for Hong Kong; never the voice that reads Latin letters as pinyin.
		("zh_TW", "zh_TW", "cmn"),
		("zh_CN", "zh_CN", "cmn"),
		("zh_HK", "zh_HK", "yue"),
	],
)
def test_espeak_alone(picks, espeak, language, windows, expected):
	start, switches = picks(language, windows, Espeak=espeak)
	assert start == f"Espeak:{expected}"
	assert switches == {"Espeak": f"Espeak:{expected}"}


@pytest.mark.parametrize(
	("language", "windows", "start", "espeak_voice", "onecore_voice"),
	[
		("en", "en_US", "Espeak:en-us", "en-us", "david"),
		# A voice of the exact language is preferred to eSpeak's Mandarin, although eSpeak comes first.
		("zh_TW", "zh_TW", "OneCore:hanhan", "cmn", "hanhan"),
		# eSpeak's Cantonese is the only Hong Kong voice here.
		("zh_HK", "zh_HK", "Espeak:yue", "yue", "huihui"),
		# Neither engine has a Galician voice: the first voice of the list, or of the engine.
		("gl", "gl_ES", "Espeak:{first}", "{first}", "hedda"),
	],
)
def test_espeak_with_windows_voices(
	picks,
	espeak,
	language,
	windows,
	start,
	espeak_voice,
	onecore_voice,
):
	first = next(iter(espeak))
	assert picks(language, windows, Espeak=espeak, OneCore=ONECORE) == (
		start.format(first=first),
		{"Espeak": f"Espeak:{espeak_voice.format(first=first)}", "OneCore": f"OneCore:{onecore_voice}"},
	)


def test_every_interface_language_espeak_speaks_gets_a_voice_of_that_language(picks, espeak, espeak_wrapper):
	if not NVDA_LOCALE.is_dir():
		pytest.skip("ref/nvda is not checked out")
	languages = sorted(path.name for path in NVDA_LOCALE.iterdir() if path.is_dir())
	assert len(languages) > 70
	unrelated = set()
	for language in languages:
		# Windows in another language, so only the interface language decides.
		start, _switches = picks(language, "xx_XX", Espeak=espeak)
		voice_id = start.removeprefix("Espeak:")
		voice = SimpleNamespace(id=voice_id, language=espeak[voice_id], displayName=voice_id)
		spoken = espeak_wrapper.voiceInfoToMetadata(voice)["language"]
		if spoken.replace("-", "_").split("_")[0] != language.split("_")[0]:
			assert start == f"Espeak:{next(iter(espeak))}"
			unrelated.add(language)
	assert unrelated == WITHOUT_ESPEAK_VOICE


@pytest.fixture
def dialect_picks(composition):
	"""The voices picked for an interface language, as picks gives them.

	An engine is given as {voice id: locale}; the ids in dialects are those of its marked voices.
	"""

	def pick(language, dialects=(), **engines):
		class Marking(composition.driver.Voice):
			@classmethod
			def voiceInfoToMetadata(cls, voice):
				metadata = super().voiceInfoToMetadata(voice)
				return {**metadata, "dialect": True} if voice.id in dialects else metadata

		for name, voices in engines.items():
			composition.engine(name, voices=voices, base=Marking)
		manager = composition.create(get_language=lambda: language, get_windows_language=lambda: language)
		# The lists show every voice where its locale and its name put it.
		assert [spec.id for spec in manager.table] == [
			voice_id
			for name in sorted(engines)
			for voice_id, _locale in sorted(engines[name].items(), key=lambda voice: voice[::-1])
		]
		switches = {name: manager.voice_name_for_engine(name, language) for name in engines}
		return manager.default_voice_name, switches

	return pick


CHINESE = ("zh_CN", "zh_TW", "zh_HK")


@pytest.mark.parametrize("language", CHINESE)
def test_a_switch_to_cerence_picks_mandarin_before_sichuanese(dialect_picks, language):
	voices = {"Fangfang": "zh_CN", "Tingting": "zh_CN"}
	expected = "Cerence:Tingting"
	assert dialect_picks(language, {"Fangfang"}, Cerence=voices) == (expected, {"Cerence": expected})


@pytest.mark.parametrize("language", CHINESE)
def test_a_package_that_marks_nothing_is_picked_by_locale_and_name(dialect_picks, language):
	voices = {"Fangfang": "zh_CN", "Tingting": "zh_CN"}
	expected = "Cerence:Fangfang"
	assert dialect_picks(language, Cerence=voices) == (expected, {"Cerence": expected})


@pytest.mark.parametrize(
	("language", "expected"),
	[("zh_CN", "Fangfang"), ("zh_TW", "Fangfang"), ("ar", "Laila"), ("fr", "Laila")],
)
def test_an_engine_with_only_dialect_voices_gives_the_one_of_the_language(dialect_picks, language, expected):
	voices = {"Laila": "ar_AFB", "Fangfang": "zh_CN"}
	expected = f"Cerence:{expected}"
	assert dialect_picks(language, set(voices), Cerence=voices) == (expected, {"Cerence": expected})


@pytest.mark.parametrize(
	("language", "start"),
	[
		("zh_CN", "OneCore:huihui"),
		# Any Mandarin voice comes before the Sichuanese one of the first engine.
		("zh_TW", "OneCore:huihui"),
		("zh_HK", "OneCore:huihui"),
		# No voice speaks it, so the first ordinary one of the list is picked.
		("fr", "Cerence:Anna"),
	],
)
def test_the_first_voice_of_all_engines_is_an_ordinary_one(dialect_picks, language, start):
	cerence = {"Laila": "ar_AFB", "Fangfang": "zh_CN", "Anna": "de_DE"}
	picked, switches = dialect_picks(
		language,
		{"Laila", "Fangfang"},
		Cerence=cerence,
		OneCore={"huihui": "zh_CN", "hedda": "de_DE"},
	)
	assert picked == start
	assert switches["Cerence"] == ("Cerence:Anna" if language == "fr" else "Cerence:Fangfang")


def test_a_switch_looks_up_the_role_by_the_interface_language_alone(composition):
	# A role stored under en_US by an old version stays hidden from an en interface, as in the
	# speech role panel; the region Windows adds only helps to compare voice languages.
	composition.engine("x", voices={"old": "en_US", "panel": "en_GB", "us": "en_US"})
	manager = composition.create(get_language=lambda: "en", get_windows_language=lambda: "en_US")
	roles = composition.config.conf["WorldVoice"]["role"] = {"en_US": {"voice": "x:us"}}
	assert manager.voice_name_for_engine("x", "en") == "x:old"
	roles["en"] = {"voice": "x:panel"}
	assert manager.voice_name_for_engine("x", "en") == "x:panel"


def test_nvda_reports_the_windows_language_as_a_locale_or_en():
	# What get_windows_language can return: NVDA's normalized code, or en when Windows' is unknown.
	if not NVDA_LANGUAGE_HANDLER.is_file():
		pytest.skip("ref/nvda is not checked out")

	class Kernel32:
		@staticmethod
		def GetUserDefaultUILanguage():
			return 1

	class Bindings:
		kernel32 = Kernel32

	names = {"winBindings": Bindings}
	nvda = load_definitions(NVDA_LANGUAGE_HANDLER, ["getWindowsLanguage", "normalizeLanguage"], names)
	for reported, expected in (("zh-TW", "zh_TW"), ("en_US", "en_US"), (None, "en")):
		names["windowsLCIDToLocaleName"] = lambda lcid, name=reported: name
		assert nvda["getWindowsLanguage"]() == expected
