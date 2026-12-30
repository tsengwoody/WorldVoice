"""The three "keep main locale consistent" options, each owning its config flag."""

from collections.abc import Callable
from typing import Any

from ..locales import primary_language
from ..runtime.voiceSettings import PARAMETER_NAMES

# The options are stored beside the detection settings; confspec.py adds these to that section.
CONSISTENCY_CONFSPEC = {
	"keepMainLocaleVoiceConsistent": "boolean(default=true)",
	"keepMainLocaleParameterConsistent": "boolean(default=false)",
	"keepMainLocaleEngineConsistent": "boolean(default=true)",
}


class _Consistency:
	"""One option; ``enabled`` is its flag in the configuration that is active at that moment."""

	_KEY: str

	def __init__(self, conf_provider: Callable[[], Any]):
		self._conf_provider = conf_provider

	def _section(self) -> Any:
		return self._conf_provider()["WorldVoice"]["autoLanguageSwitching"]

	@property
	def enabled(self) -> bool:
		return bool(self._section()[self._KEY])

	@enabled.setter
	def enabled(self, value: bool) -> None:
		self._section()[self._KEY] = value


class EngineConsistency(_Consistency):
	"""keepMainLocaleEngineConsistent: role choices come from the main voice's engine.

	Only the main voice's engine's roles speak (``admits``); other engines' roles stay stored.
	``enabled`` is the saved flag; ``preview`` is a settings panel's unsaved choice,
	which the visible voice list follows until it is cleared.
	"""

	_KEY = "keepMainLocaleEngineConsistent"

	def __init__(self, conf_provider: Callable[[], Any]):
		super().__init__(conf_provider)
		self.preview: bool | None = None

	def visible(self, table, default_engine: str) -> list:
		active = self.enabled if self.preview is None else self.preview
		if active:
			return [voice for voice in table if voice.engine == default_engine]
		return list(table)

	def admits(self, engine: str, default_engine: str) -> bool:
		"""Whether a role voice of engine speaks beside a main voice of default_engine (saved flag)."""
		return not self.enabled or engine == default_engine


class VoiceConsistency(_Consistency):
	"""keepMainLocaleVoiceConsistent: the main locale's role follows the main voice.

	While the user browses voices in the Voice panel the role follows as a preview only, so each voice
	reads its own name but the roles stored stay as they are until the browsing ends.
	"""

	_KEY = "keepMainLocaleVoiceConsistent"

	def __init__(self, conf_provider: Callable[[], Any], roles, language: Callable[[], str]):
		super().__init__(conf_provider)
		self._roles = roles
		self._language = language
		# The name of the main voice the browsing started from; None while nobody browses.
		self._browsed_from: str | None = None

	def main_locale(self, voice) -> str:
		return primary_language(voice.language or self._language())

	def follow(self, voice) -> None:
		if self._browsed_from is not None:
			follows = self.enabled and voice.name != self._browsed_from
			self._roles.preview = {self.main_locale(voice): voice.name} if follows else {}
		elif self.enabled:
			self._roles.assign(self.main_locale(voice), voice.name)

	def begin_browsing(self, voice) -> None:
		"""Store no role for the main voices to come; voice is the one before them."""
		if self._browsed_from is None:
			self._browsed_from = voice.name

	def end_browsing(self, voice) -> None:
		"""Drop the preview, and let the role follow voice if the browsing left another main voice.

		Cancel does so too: the settings ring may have stored another voice in the meantime.
		"""
		browsed_from, self._browsed_from = self._browsed_from, None
		self._roles.preview = {}
		if browsed_from is not None and voice.name != browsed_from:
			self.follow(voice)


class ParameterConsistency(_Consistency):
	"""keepMainLocaleParameterConsistent: every voice speaks with the main voice's parameters."""

	_KEY = "keepMainLocaleParameterConsistent"

	def values_of(self, store, base_name: str) -> dict:
		"""The main voice's parameters every voice follows: all but the variant."""
		base = store.snapshot(base_name)
		return {name: getattr(base, name) for name in PARAMETER_NAMES}

	def inherited(self, store, base_name: str) -> dict:
		"""What a voice takes from the main voice when it loads: nothing unless enabled."""
		return self.values_of(store, base_name) if self.enabled else {}

	def copy_from(self, store, base_name: str) -> None:
		values = self.values_of(store, base_name)
		for key in store.names():
			# One update per voice keeps each copy atomic for a worker activation.
			store.state(key).update(**values)
