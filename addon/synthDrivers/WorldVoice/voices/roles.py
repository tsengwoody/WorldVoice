"""Locale to voice assignments ("speech roles") stored in the WorldVoice config."""

from collections.abc import Callable, Mapping
from typing import Any

from ..locales import primary_language


def _is_section(value: Any) -> bool:
	return isinstance(value, Mapping) or (hasattr(value, "items") and hasattr(value, "get"))


def _is_full_locale(locale: str) -> bool:
	return "_" in locale or "-" in locale


class ConfigRoleRepository:
	"""The only reader and writer of config["WorldVoice"]["role"].

	Roles are written under primary languages (zh, en) only. Versions before 2026-07-28 also
	wrote the main voice's full locale (zh_TW, pt-br); the lookup prefers such a key, so it
	would speak instead of the speech role panel's role, which cannot show or remove it.
	Every save empties them in the configuration it writes to.

	``preview`` holds roles, by primary language, that speak instead of the stored ones but are not
	stored: those of a main voice the user only tries in the Voice panel.
	"""

	def __init__(self, conf_provider: Callable[[], Any]):
		self._conf_provider = conf_provider
		self.preview: dict[str, str] = {}

	def _section(self) -> Any:
		return self._conf_provider()["WorldVoice"]["role"]

	def voice_for(self, language: str, usable: Callable[[str], bool] | None = None) -> str | None:
		"""The stored voice of language's full locale, else of its primary language.

		A locale whose voice usable rejects counts as unassigned, so the next locale is tried.
		A preview of the primary language replaces both.
		"""
		previewed = self.preview.get(primary_language(language))
		if previewed is not None:
			return previewed if usable is None or usable(previewed) else None
		section = self._section()
		for locale in (language, primary_language(language)):
			value = section.get(locale) if hasattr(section, "get") else None
			if _is_section(value):
				voice = value.get("voice")
				if voice and (usable is None or usable(voice)):
					return voice
		return None

	def assignments(self) -> dict[str, str]:
		"""The roles that speak now: the stored ones, with the preview over them."""
		return {**self._stored(), **self.preview}

	def _stored(self) -> dict[str, str]:
		result = {}
		for locale, value in self._section().items():
			if _is_section(value):
				voice = value.get("voice")
				if voice:
					result[locale] = voice
		return result

	def save(self, assignments: Mapping[str, str]) -> None:
		"""Make assignments the stored roles: a role not in it, or under a full locale, is removed.

		Only a locale whose role changed is written. NVDA writes to the active configuration profile,
		and a copy of an unchanged role there would hide later changes in the normal configuration.
		A removed role is stored as an empty voice: NVDA merges the profile over the normal
		configuration, whose role would show through a missing one. A value that is not a section stays.
		"""
		section = self._section()
		stored = self._stored()
		wanted = {locale: voice for locale, voice in assignments.items() if not _is_full_locale(locale)}
		for locale in {**stored, **wanted}:
			voice = wanted.get(locale, "")
			current = section.get(locale)
			if voice != stored.get(locale, "") and (current is None or _is_section(current)):
				section[locale] = {"voice": voice}

	def assign(self, locale: str, voice: str) -> None:
		self.save({**self._stored(), locale: voice})
