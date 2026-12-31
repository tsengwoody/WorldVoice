"""The locale NVDA spells and describes characters in, for a language detection or a document gives."""

from collections.abc import Iterable, Iterator
from itertools import groupby
from operator import itemgetter

from ..locales import primary_language, usual_language
from .context import SpeechContext
from .symbols import has_symbol_table, voice_table_locale


def _speaks(voice_locale: str | None, language: str) -> bool:
	"""Whether a voice of voice_locale is one for language, under its own code or the usual one."""
	codes = (primary_language(language), usual_language(language))
	return bool(voice_locale) and primary_language(voice_locale) in codes


def spelling_locale(language: str, given: str, ctx: SpeechContext) -> str:
	"""The locale to give NVDA for characters detection finds in *language*, in text of *given*.

	*given* is the language NVDA would use: that of the text, or the main one. Detection asks only which
	voices are installed. When none of *language* speaks, the main voice reads it, for example Greek
	letters with a Chinese main voice, and a Greek name would be of no use there. The characters then
	stay in *given*, as when no voice of *language* is installed.

	Detection and many documents name a language without a country. NVDA has the data of some languages
	only with one (zh_CN, pt_BR, nb_NO) and would use English for "zh", so such a language takes the
	locale of the voice that speaks it. NVDA also marks what it spells with the locale, so the language
	stays when the voice that speaks would change, as with a role stored for "zh_TW" beside that for
	"zh". It also stays when it is that of the text and no voice speaks it.
	"""
	if language and not _speaks(ctx.voice_locale_for_language(language), language):
		language = given
	if not language or "_" in language or "-" in language or has_symbol_table(language):
		return language
	voice_locale = ctx.voice_locale_for_language(language)
	if primary_language(voice_locale) != primary_language(language):
		return language
	locale = voice_table_locale(voice_locale)
	if locale is None:
		return language
	voices = {ctx.voice_name_for_language(language), ctx.voice_name_for_language(locale)}
	if ctx.language in (language, locale):
		# Text in the main language stays with the main voice, whatever voice has the role.
		voices.add(ctx.default_voice_name)
	return locale if len(voices) == 1 else language


def spelling_parts(
	detected: Iterable[tuple[str, str]],
	given: str,
	ctx: SpeechContext,
) -> Iterator[tuple[str, str]]:
	"""The (text, language) parts detection gives, as (text, locale) parts for NVDA to spell.

	Neighbours in one locale become one part: NVDA ends an utterance after each part, and gives a part
	of a single character its longer description. It also drops the blanks at the end of a part, so
	those are a part of their own, which it names. The caller drops those at the end of the whole text.
	"""
	located = ((text, spelling_locale(language, given, ctx)) for text, language in detected)
	for locale, parts in groupby(located, key=itemgetter(1)):
		part = "".join(text for text, _locale in parts)
		body = part.rstrip() or part
		yield body, locale
		if body != part:
			yield part[len(body) :], locale
