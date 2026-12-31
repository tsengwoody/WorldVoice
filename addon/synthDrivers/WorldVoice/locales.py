"""Locale string helpers shared by the voice roles and the language detector.

This module imports nothing, so either side can use it without loading the other or any NVDA
module.
"""


def primary_language(locale: str) -> str:
	"""Return the lower-case primary language subtag of a locale like en_US or en-US.

	An empty locale (or None) is returned as it is.
	"""
	if not locale:
		return locale
	return locale.replace("-", "_").split("_", maxsplit=1)[0].lower()


# Codes documents mark their text with, and the code NVDA and most voices have for that language. They are for
# text only: an engine whose voices have such codes maps them itself.
USUAL_LANGUAGES = {
	"cmn": "zh",
	"yue": "zh",
	"wuu": "zh",
	"arb": "ar",
	"bh": "bho",
	"hyw": "hy",
	"ltg": "lv",
	"no": "nb",
}


def usual_language(locale: str | None) -> str | None:
	"""The usual code of the language text marked locale is in, or None when locale has no other one."""
	return USUAL_LANGUAGES.get(primary_language(locale))


def with_region(language: str, windows_language: str | None) -> str:
	"""language, or windows_language when that is the same language and language has no region.

	en is en_US on an American Windows and stays en on a German one. A windows_language that is
	unknown (None or empty) changes nothing.
	"""
	if language and language.lower() == primary_language(windows_language):
		return windows_language
	return language
