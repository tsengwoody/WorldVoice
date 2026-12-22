"""The voice WorldVoice picks for NVDA's interface language: the first main voice, and an engine switch.

The eSpeak voices are read from the files of eSpeak's own voice list, so their real codes and order
decide: Afrikaans comes first, and no English or French voice has a code without a region.
"""

import functools

import pytest
from addon_loader import REF, load_definitions

ESPEAK_LANG = REF / "synthDrivers/espeak-ng-data/lang"
NVDA_LANGUAGE_HANDLER = REF / "nvda/source/languageHandler.py"
NVDA_LOCALE = REF / "nvda/source/locale"

# Common Windows voices, by voice id. OneCore reports a language with "_".
ONECORE = {"david": "en_US", "hanhan": "zh_TW", "huihui": "zh_CN", "hedda": "de_DE"}

# NVDA's interface languages eSpeak has no voice for.
WITHOUT_ESPEAK_VOICE = {"ckb", "gl", "km", "kmr", "mni", "nn_NO", "so"}


@functools.cache
def espeak_voices():
	"""eSpeak's voices as NVDA lists them: file name in lower case -> the first language of the file."""
	voices = {}
	for file in ESPEAK_LANG.rglob("*"):
		if file.is_file():
			lines = file.read_text(encoding="utf-8").splitlines()
			voices[file.name.lower()] = next(
				line.split()[1] for line in lines if line.startswith("language ")
			)
	return voices


@pytest.fixture
def espeak():
	if not ESPEAK_LANG.is_dir():
		pytest.skip("ref/synthDrivers is not available")
	return espeak_voices()


@pytest.fixture
def picks(composition):
	"""The voice picked for an interface and a Windows language: at start-up, and by a switch to each engine."""

	def pick(language, windows, **engines):
		for name, voices in engines.items():
			composition.engine(name, voices=voices)
		manager = composition.create(
			get_language=lambda: language,
			get_windows_language=lambda: windows,
		)
		switches = {name: manager.voice_name_for_engine(name, language) for name in engines}
		return manager.default_voice_name, switches

	return pick


@pytest.mark.parametrize(
	("language", "windows", "expected"),
	[
		# The interface language has no region: Windows adds it when it uses the same language.
		("en", "en_US", "en-us"),
		("en", "en_GB", "en"),
		("fr", "fr_FR", "fr"),
		("fr", "fr_CH", "fr-ch"),
		# eSpeak has no Australian voice, so the first English one is picked: Caribbean English.
		("en", "en_AU", "en-029"),
		# Windows uses another language, or none NVDA knows.
		("en", "zh_TW", "en-029"),
		("fr", "en_US", "fr-be"),
		("en", None, "en-029"),
		("en", "", "en-029"),
		# The interface language already has a region: Windows does not change it.
		("pt_BR", "pt_PT", "pt-br"),
		("pt_PT", "pt_BR", "pt"),
		("es_CO", "es_ES", "es"),
		("de_CH", "de_CH", "de"),
		("nb_NO", "nb_NO", "nb"),
		# A voice without a region still matches when Windows adds one.
		("de", "de_DE", "de"),
		("es", "es_MX", "es"),
		# eSpeak calls its Chinese voices cmn and yue.
		("zh_TW", "zh_TW", "cmn"),
		("zh_CN", "zh_CN", "cmn"),
		("zh_HK", "zh_HK", "cmn"),
		# Other spellings of a code.
		("pt-BR", "pt-BR", "pt-br"),
		("PT_br", "pt_BR", "pt-br"),
		("en", "en-US", "en-us"),
		# No Galician voice: the first voice of the list.
		("gl", "gl_ES", "af"),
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
		("fr", "fr_FR", "Espeak:fr", "fr", "hedda"),
		# A voice of the exact language is preferred to eSpeak's cmn, although eSpeak comes first.
		("zh_TW", "zh_TW", "OneCore:hanhan", "cmn", "hanhan"),
		("zh_CN", "zh_CN", "OneCore:huihui", "cmn", "huihui"),
		# Windows has no Hong Kong voice here, so the first Chinese voice is picked: eSpeak's.
		("zh_HK", "zh_HK", "Espeak:cmn", "cmn", "huihui"),
		# Neither engine has a Galician voice: the first voice of the list, or of the engine.
		("gl", "gl_ES", "Espeak:af", "af", "hedda"),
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
	assert picks(language, windows, Espeak=espeak, OneCore=ONECORE) == (
		start,
		{"Espeak": f"Espeak:{espeak_voice}", "OneCore": f"OneCore:{onecore_voice}"},
	)


def test_every_interface_language_espeak_speaks_gets_a_voice_of_that_language(picks, espeak):
	if not NVDA_LOCALE.is_dir():
		pytest.skip("ref/nvda is not checked out")
	languages = sorted(path.name for path in NVDA_LOCALE.iterdir() if path.is_dir())
	assert len(languages) > 70
	unrelated = set()
	for language in languages:
		# Windows in another language, so only the interface language decides.
		start, _switches = picks(language, "xx_XX", Espeak=espeak)
		spoken = espeak[start.removeprefix("Espeak:")].split("-")[0]
		if {"cmn": "zh"}.get(spoken, spoken) != language.split("_")[0]:
			assert start == "Espeak:af"
			unrelated.add(language)
	assert unrelated == WITHOUT_ESPEAK_VOICE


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
