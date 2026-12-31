"""The candidate languages of each Unicode script, the scripts whose assumed language the user picks,
what shared characters do after a switch, and when languages are detected.

Standard library only, so the tables load without NVDA: the settings, the settings panel and the
detector all read them from here.
"""

from dataclasses import dataclass

# Which languages a script lists. A language missing here counts as one that cannot read the script, so its
# voice loses the text to another one.
# - A language belongs here when a speech engine has a voice for it, under the code the engine's wrapper gives,
#   and ISO 639-3 has it and does not class it as constructed (Esperanto, Quenya). A code with a usual one in
#   locales.USUAL_LANGUAGES (yue, hyw) needs no entry: the detector looks the usual one up too. A language
#   already here stays without an engine for it.
# - It belongs under every script CLDR gives it as primary: <languageData> in supplementalData.xml, the entries
#   without alt="secondary". What counts is how the language is written, not what one engine can read.
# - An entry that differs from CLDR's primary scripts has a note with its source.
# - A new language goes at the end of its lists: the last step of the detector's lookup takes the first language
#   with an installed voice.
BASIC_LATIN = (
	"en",
	"ha",
	"so",
	"id",
	"la",
	"sw",
	"eu",
	"nr",
	"zu",
	"xh",
	"ss",
	"st",
	"tn",
	"ts",
)
EXTENDED_LATIN = (
	"cs",
	"af",
	"pl",
	"hr",
	"ro",
	"sk",
	"sl",
	"tr",
	"hu",
	"az",
	"et",
	"sq",
	"ca",
	"es",
	"gl",
	"fr",
	"de",
	"nl",
	"it",
	"da",
	"is",
	"nb",
	"sv",
	"fi",
	"lv",
	"pt",
	"ve",
	"lt",
	# CLDR's languageData has it as fil; its likelySubtags have tl_Latn.
	"tl",
	"cy",
	"vi",
	"no",
	"uz",
	"an",
	"bs",
	# Written in Latin letters too, with the alphabet adopted in 1992 (Wikipedia); CLDR has Cyrillic only.
	"crh",
	"fil",
	"fo",
	"ga",
	"gd",
	"gn",
	# Pha̍k-fa-sṳ, the orthography of the 1924 New Testament (Wikipedia); CLDR has Chinese characters only.
	"hak",
	"haw",
	"ht",
	"iu",
	"jv",
	"kaa",
	"kl",
	"kok",
	"ku",
	"lb",
	"lij",
	"mi",
	"ms",
	"mt",
	# Not in CLDR's languageData; its likelySubtags have mto_Latn.
	"mto",
	# Not in CLDR's languageData; its likelySubtags have nci_Latn.
	"nci",
	"om",
	"pap",
	"qu",
	"quc",
	"rup",
	"smj",
	"sr",
	"su",
	"tk",
	# Not ky, although CLDR has Latin for it: that is the Kyrgyz of Türkiye, 0.0014 % of the people there.
	# Kyrgyzstan writes Cyrillic, and the Kyrgyz voice would get the English words in its texts.
)
ALL_LATIN = BASIC_LATIN + EXTENDED_LATIN

CYRILLIC = (
	"ru",
	"uk",
	"be",
	"kk",
	"tt",
	"uz",
	"mn",
	"sr",
	"mk",
	"bg",
	"ky",
	"ab",
	"ba",
	"bs",
	"crh",
	"cv",
	"kaa",
	"nog",
	"tk",
	"ug",
)
ARABIC = ("ar", "fa", "ps", "ur", "ha", "kk", "ky", "ms", "sd", "tk", "ug", "uz")
DEVANAGARI = (
	"hi",
	# CLDR has every script of Sanskrit as secondary; its likelySubtags have sa_Deva.
	"sa",
	"mr",
	"ne",
	"bho",
	"kok",
	"sd",
)
CJK = ("zh", "ja", "ko", "hak")

SCRIPT_LANGUAGES = {
	"Latin": ALL_LATIN,
	"Cyrillic": CYRILLIC,
	"Arabic": ARABIC,
	"Devanagari": DEVANAGARI,
	"Han": CJK,
	"Hiragana": ("ja",),
	"Katakana": ("ja",),
	"Hangul": ("ko",),
	# Secondary in CLDR; its likelySubtags have Bopomofo text as Chinese.
	"Bopomofo": ("zh",),
	"Armenian": ("hy",),
	"Hebrew": ("he",),
	"Bengali": ("bn", "as", "bpy"),
	"Gurmukhi": ("pa",),
	"Greek": ("el", "grc"),
	"Gujarati": ("gu",),
	"Oriya": ("or",),
	"Tamil": ("ta",),
	"Telugu": ("te",),
	"Kannada": ("kn",),
	"Malayalam": ("ml",),
	"Sinhala": ("si",),
	"Thai": ("th",),
	"Lao": ("lo",),
	"Tibetan": ("bo",),
	"Myanmar": ("my", "shn"),
	"Georgian": ("ka",),
	# Secondary in CLDR, for the Mongolian of China: an official script there (CLDR's languagePopulation).
	"Mongolian": ("mn",),
	"Khmer": ("km",),
	"Ethiopic": ("am", "ti"),
	"Cherokee": ("chr",),
	"Canadian_Aboriginal": ("iu",),
}


@dataclass(frozen=True)
class DetectionScript:
	"""A script whose assumed language the user chooses."""

	# The Unicode script name, as unicodeScripts.lookup.get_script returns it; a key of SCRIPT_LANGUAGES.
	script: str
	# Where config["WorldVoice"]["autoLanguageSwitching"] stores the choice.
	config_key: str
	# The language assumed until the user chooses one.
	default_language: str


# The one list of these scripts, in the Unicode Detection panel's order: the config keys, their
# defaults and the panel's choices are all derived from it.
DETECTION_SCRIPTS: tuple[DetectionScript, ...] = (
	DetectionScript("Latin", "latinCharactersLanguage", "en"),
	DetectionScript("Han", "cjkCharactersLanguage", "ja"),
	DetectionScript("Arabic", "arabicCharactersLanguage", "ar"),
	# The first candidates of their scripts, so the default agrees with the candidate order.
	DetectionScript("Cyrillic", "cyrillicCharactersLanguage", "ru"),
	DetectionScript("Devanagari", "devanagariCharactersLanguage", "hi"),
)

# The order in which a character of a script several languages share tries its languages: the current
# language first (follow, the default), or, when detection switched the current language away from
# the main language, the main language, then the language assumed for the script, then the current
# one (main). In the Unicode Detection panel's order.
SHARED_FOLLOW = "follow"
SHARED_MAIN = "main"
SHARED_CHARACTERS_MODES = (SHARED_FOLLOW, SHARED_MAIN)

# When languages are detected: before or after (the default) NVDA processes speech commands. In the
# Unicode Detection panel's order.
TIMING_BEFORE = "before"
TIMING_AFTER = "after"
DETECTION_TIMINGS = (TIMING_BEFORE, TIMING_AFTER)
