"""Speak emoji in the language the user chose, using NVDA's own symbol data.

NVDA already ships CLDR emoji names and looks them up by locale through
characterProcessing.processSpeechSymbol. WorldVoice uses that library instead of keeping a second
emoji dictionary: only the language switch and the cached lookup live here. This filter runs before
NVDA names symbols, so a name chosen in another language cannot be discarded by NVDA's own symbol
processing.
"""

from functools import lru_cache

import characterProcessing
from speech.commands import LangChangeCommand

from ..pipeline.symbols import symbol_locale
from ..speechCommands import WVLangChangeCommand
from .emoji import (
	has_emoji_candidate,
	is_emoji,
	is_emoji_sequence_member,
	is_regional_indicator,
)

# Longest emoji sequence we ask NVDA to name. Skin tones, ZWJ families and flags stay well below it.
_MAX_SEQUENCE = 12
_VARIATION_SELECTOR = ord("\ufe0f")
_KEYCAP = ord("\u20e3")
_ZWJ = ord("\u200d")


@lru_cache(maxsize=4096)
def _name(locale: str, sequence: str) -> str | None:
	"""NVDA's name of one emoji sequence in *locale*, or None when it has none."""
	try:
		name = characterProcessing.processSpeechSymbol(locale, sequence)
	except LookupError:
		return None
	return name if name and name != sequence else None


def _is_flag(text: str, index: int) -> bool:
	return (
		index + 1 < len(text)
		and is_regional_indicator(ord(text[index]))
		and is_regional_indicator(ord(text[index + 1]))
	)


def _is_keycap(text: str, index: int) -> bool:
	return (
		index + 2 < len(text)
		and text[index].isdecimal()
		and ord(text[index + 1]) == _VARIATION_SELECTOR
		and ord(text[index + 2]) == _KEYCAP
	)


def _next_emoji(text: str, start: int) -> int:
	"""Index of the next standalone emoji, flag or keycap at or after *start*, else -1."""
	for index in range(start, len(text)):
		if _is_flag(text, index) or _is_keycap(text, index) or is_emoji(ord(text[index])):
			return index
	return -1


def _unit_end(text: str, start: int) -> int:
	"""End of the first unit of one emoji at *start*."""
	if _is_flag(text, start):
		return start + 2
	if _is_keycap(text, start):
		return start + 3
	return start + 1


def _sequence_end(text: str, start: int) -> int:
	"""End of one emoji sequence at *start*, including modifiers and ZWJ-joined emoji."""
	end = _unit_end(text, start)
	while end < len(text):
		codepoint = ord(text[end])
		if not is_emoji_sequence_member(codepoint):
			break
		end += 1
		if codepoint == _ZWJ and end < len(text):
			if _is_flag(text, end):
				end += 2
			elif is_emoji(ord(text[end])):
				end += 1
	return end


def _named_sequence(locale: str, text: str, start: int) -> tuple[str | None, int]:
	"""The name NVDA gives the emoji at *start*, and the index just after it."""
	sequence_end = min(_sequence_end(text, start), start + _MAX_SEQUENCE)
	for end in range(sequence_end, start, -1):
		name = _name(locale, text[start:end])
		if name:
			return name, end
	# A sequence NVDA does not know still consumes its base, so the next characters can be read.
	return None, _unit_end(text, start)


def add_emoji_names(
	speech_sequence,
	*,
	default_language: str | None,
	emoji_language: str,
	voice_locale_for_language,
):
	"""Name emoji before NVDA's own symbol processing.

	With a chosen *emoji_language*, one locale serves the whole sequence and the name is wrapped in
	language commands so the chosen voice speaks it. With "default", the locale follows the language
	in force at each emoji, but no language command is emitted: the name replaces a symbol NVDA might
	otherwise leave out, without changing the voice. Each locale is resolved once per run and names
	are cached across runs.
	"""
	follow_current = emoji_language == "default"
	locales: dict[str | None, str] = {}

	def locale_for(language: str | None) -> str:
		if language not in locales:
			voice_locale = voice_locale_for_language(language) if language else None
			locales[language] = symbol_locale(language, voice_locale)
		return locales[language]

	current = default_language
	for item in speech_sequence:
		if isinstance(item, (LangChangeCommand, WVLangChangeCommand)):
			current = item.lang or default_language
			yield item
			continue
		if not isinstance(item, str):
			yield item
			continue
		if not has_emoji_candidate(item):
			yield item
			continue
		position = 0
		while position < len(item):
			start = _next_emoji(item, position)
			if start < 0:
				yield item[position:]
				break
			if start > position:
				yield item[position:start]
			locale = locale_for(current if follow_current else emoji_language)
			name, end = _named_sequence(locale, item, start)
			if name:
				if not follow_current:
					yield WVLangChangeCommand(emoji_language)
				yield f" {name} "
				if not follow_current:
					yield WVLangChangeCommand(current)
			else:
				yield item[start:end]
			position = end
