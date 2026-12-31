"""Have NVDA look single characters up in the locale spelling uses for them.

Apart from spelling, NVDA describes characters in input method candidates ("我" is "我們的我", to tell it
from others that sound the same) and after the cursor moved to one (delayed descriptions), and its command
to review the current symbol names one. It looks them up in the language of the main voice or of the text,
so with an English main voice a Chinese character has no description. That language still gives what the
locale of spelling lacks: NVDA describes a fullwidth "ａ" in Chinese and Japanese, but not in English.
"""

from collections.abc import Callable

import NVDAObjects.behaviors
import queueHandler
import speech
from logHandler import log
from speech.commands import LangChangeCommand

from .bringup import patch_attribute


def _lookUp(localeFor, character, locale, lookup):
	"""lookup(the locale of localeFor), or lookup(locale), which is NVDA's own, when anything fails."""
	try:
		return lookup(localeFor(character, locale))
	except Exception:  # noqa: BLE001 - the user must hear what NVDA has, whatever fails here
		log.debugWarning("WorldVoice: no locale for the character %r", character, exc_info=True)
		return lookup(locale)


class _CharacterProcessing:
	"""Stands in for the characterProcessing module where NVDA looks a character up."""

	def __init__(self, module, localeFor):
		self._module = module
		self._localeFor = localeFor

	def __getattr__(self, name):
		return getattr(self._module, name)

	def getCharacterDescription(self, locale, character):
		def description(own):
			found = self._module.getCharacterDescription(own, character)
			return (
				found if found or own == locale else self._module.getCharacterDescription(locale, character)
			)

		return _lookUp(self._localeFor, character, locale, description)

	def processSpeechSymbol(self, locale, symbol):
		def name(own):
			given = self._module.processSpeechSymbol(locale, symbol)
			if own == locale:
				return given
			other = self._module.processSpeechSymbol(own, symbol)
			if other == symbol:
				return given
			# NVDA says the name without its language, so it helps only when detection reads it in that
			# one: an English main voice would read the Portuguese name of "!" in Portuguese text.
			readIn = self._localeFor(other, speech.getCurrentLanguage())
			return other if readIn == own else given

		return _lookUp(self._localeFor, symbol, locale, name)


def _delayedDescription(getSingleCharDescription, localeFor):
	"""Stands in for NVDA's getSingleCharDescription, the speech for the description after a cursor move."""

	def describe(text, locale=None):
		def sequence(own):
			commands = list(getSingleCharDescription(text, own))
			if own == locale:
				return commands
			if not any(isinstance(command, str) for command in commands):
				return list(getSingleCharDescription(text, locale))
			# Only the description is looked up elsewhere. The language mark stays that of the text, so
			# detection picks the voice as for the character before it, and NVDA reports no other language.
			return [LangChangeCommand(locale) if isinstance(c, LangChangeCommand) else c for c in commands]

		yield from _lookUp(localeFor, text, locale, sequence)

	return describe


def _replace(owner, name, standIn, localeFor):
	"""Put standIn(what owner has under name, localeFor) there; return the restore.

	What was there stays in use, so another add-on's object is still asked.
	"""
	original = getattr(owner, name, None)
	if original is None:
		log.debugWarning("WorldVoice: this NVDA has no %s.%s to look characters up", owner.__name__, name)
		return lambda: None
	return patch_attribute(owner, name, standIn(original, localeFor))


def patchCharacterLookups(localeFor: Callable[[str, str | None], str | None]) -> Callable[[], None]:
	"""Have NVDA look characters up in localeFor(character, locale); return the restore.

	locale is the one NVDA would use, None for the main language. Every candidate class takes the methods
	that look descriptions up from behaviors.CandidateItem, and nothing else in that module uses its
	characterProcessing. In globalCommands only the command to review a symbol looks one up through it.
	"""
	restores = [
		_replace(NVDAObjects.behaviors, "characterProcessing", _CharacterProcessing, localeFor),
		_replace(speech.speech, "getSingleCharDescription", _delayedDescription, localeFor),
	]
	ended = False

	def replaceInCommands():
		if ended:
			return
		import globalCommands

		restores.append(_replace(globalCommands, "characterProcessing", _CharacterProcessing, localeFor))

	# NVDA starts the synth before the parts globalCommands imports are ready, and loads that module with
	# the first gesture. Its queue runs once NVDA does: at once after a change of synth.
	queueHandler.queueFunction(queueHandler.eventQueue, replaceInCommands)

	def restore():
		nonlocal ended
		ended = True
		for restoreOne in restores:
			restoreOne()

	return restore
