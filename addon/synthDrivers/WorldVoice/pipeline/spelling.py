"""The locale NVDA spells and describes characters in, for a language detection or a document gives."""

from ..locales import primary_language
from .context import SpeechContext
from .symbols import has_symbol_table, voice_table_locale


def spelling_locale(language: str, ctx: SpeechContext) -> str:
	"""The locale to give NVDA for characters it spells or describes in *language*.

	Detection and many documents name a language without a country. NVDA has the data of some languages
	only with one (zh_CN, pt_BR, nb_NO) and would use English for "zh", so such a language takes the
	locale of the voice that speaks it. NVDA also marks what it spells with the locale, so *language*
	stays when the voice that speaks would change, as with a role stored for "zh_TW" beside that for
	"zh". It also stays when no voice speaks it and the main voice reads it instead.
	"""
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
