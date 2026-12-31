"""The voice picked for NVDA's interface language: the first main voice, and the one of an engine switch.

The order an engine switch follows is in 2026-10-30-voice-engine-filter-design.md.
"""

from collections.abc import Iterable, Sequence

from ..locales import primary_language
from ..runtime.models import VoiceSpec


def _folded(locale: str) -> str:
	"""A locale with "-" read as "_" and case ignored: zh-TW, ZH_tw and zh_TW are one locale."""
	return locale.replace("-", "_").lower()


def pick_voice(specs: Sequence[VoiceSpec], language: str) -> VoiceSpec:
	"""The voice for language, in the order of specs, which has at least one voice.

	The first voice whose language is language, ignoring case and "-" or "_"; else the first whose
	primary language is language's; else the first voice. A voice without a language is matched only
	as that last fallback.

	A voice its engine marks as a dialect gives way to the ordinary ones: the first two steps take it
	only when no ordinary voice speaks the language, and the last one only when there is no ordinary
	voice at all. The locale does not tell them apart, as Sichuanese has that of Mandarin.
	"""
	ordinary = [spec for spec in specs if not spec.dialect]
	for voices in (ordinary, specs):
		for key in (_folded, primary_language):
			wanted = key(language)
			for spec in voices:
				if spec.language and key(spec.language) == wanted:
					return spec
	return (ordinary or specs)[0]


def pick_engine_voice(
	specs: Iterable[VoiceSpec],
	engine: str,
	language: str,
	role_voice: str | None,
) -> str:
	"""The voice of engine for language: the role voice when it is a voice of engine, else by pick_voice.

	Raises LookupError when engine has no voice.
	"""
	own = [spec for spec in specs if spec.engine == engine]
	if not own:
		raise LookupError(engine)
	if any(spec.name == role_voice for spec in own):
		return role_voice
	return pick_voice(own, language).name
