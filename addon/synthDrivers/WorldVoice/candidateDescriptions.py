"""Describe input method candidates in the language detection gives their characters.

NVDA adds a description to a candidate ("我" is "我們的我") to tell it from others that sound the same. It
looks each character up in the language of the main voice, so an English main voice gets no
description of a Chinese character.
"""

from collections.abc import Callable

import NVDAObjects.behaviors
from logHandler import log

from .bringup import patch_attribute


class _DescriptionLookup:
	"""Stands in for the characterProcessing module where NVDA describes candidates."""

	def __init__(self, module, localeFor: Callable[[str, str], str]):
		self._module = module
		self._localeFor = localeFor

	def __getattr__(self, name):
		return getattr(self._module, name)

	def getCharacterDescription(self, locale, character):
		try:
			description = self._module.getCharacterDescription(self._localeFor(character, locale), character)
		except Exception:  # noqa: BLE001 - the user must hear the candidate, whatever fails here
			log.debugWarning(
				"WorldVoice: no language for the candidate character %r",
				character,
				exc_info=True,
			)
			description = self._module.getCharacterDescription(locale, character)
		return description


def patchCandidateDescriptions(localeFor: Callable[[str, str], str]) -> Callable[[], None]:
	"""Have NVDA describe each candidate character in localeFor(character, locale); return the restore.

	locale is the one NVDA would use. Every candidate class takes the two methods that look descriptions
	up from behaviors.CandidateItem, and nothing else in that module uses the replaced name. Another
	add-on's object under it stays in use, as the one asked.
	"""
	behaviors = NVDAObjects.behaviors
	module = getattr(behaviors, "characterProcessing", None)
	if module is None:
		log.debugWarning("WorldVoice: this NVDA describes input method candidates in another way")
		return lambda: None
	return patch_attribute(behaviors, "characterProcessing", _DescriptionLookup(module, localeFor))
