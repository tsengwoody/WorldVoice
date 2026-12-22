"""The language detection settings: the only reader and writer of their config keys.

They live in config["WorldVoice"]["autoLanguageSwitching"] beside the three
keepMainLocale* flags, which voices/mainLocalePolicy.py owns.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

import config
from logHandler import log

from ..listeners import Listeners
from .scriptLanguages import DETECTION_SCRIPTS, SHARED_CHARACTERS_MODES, SHARED_FOLLOW

# Each script of the table, then the timing and the shared characters mode, which are not scripts.
DETECTION_CONFSPEC = {
	**{row.config_key: f"string(default={row.default_language})" for row in DETECTION_SCRIPTS},
	"detectLanguageTiming": "string(default=after)",
	# One of SHARED_CHARACTERS_MODES; the default is SHARED_FOLLOW.
	"sharedCharactersMode": "string(default=follow)",
}
# The scripts whose assumed language the user chooses, and where each choice is stored.
SCRIPT_CONFIG_KEYS = {row.script: row.config_key for row in DETECTION_SCRIPTS}
_TIMING_KEY = "detectLanguageTiming"
_SHARED_CHARACTERS_KEY = "sharedCharactersMode"


@dataclass(frozen=True)
class DetectionSettings:
	"""One reading of the detection settings."""

	# Read-only; keyed by the script names of SCRIPT_CONFIG_KEYS.
	script_language: Mapping[str, str]
	# "before" or "after" NVDA processes speech commands, as stored.
	timing: str
	# One of SHARED_CHARACTERS_MODES; any other stored value reads as SHARED_FOLLOW.
	shared_characters_mode: str


DetectionListener = Callable[[DetectionSettings, frozenset[str]], None]


class DetectionSettingsService:
	"""Reads and writes the detection settings and tells subscribers what changed.

	Listeners receive the new settings and the names of the fields that changed.
	"""

	def __init__(self, conf_provider: Callable[[], Any]):
		self._conf_provider = conf_provider
		self._listeners = Listeners[[DetectionSettings, frozenset[str]]](
			log,
			"WorldVoice: detection settings listener failed",
		)

	def _section(self) -> Any:
		return self._conf_provider()["WorldVoice"]["autoLanguageSwitching"]

	def get(self) -> DetectionSettings:
		section = self._section()
		return DetectionSettings(
			script_language=MappingProxyType(
				{script: section[key] for script, key in SCRIPT_CONFIG_KEYS.items()},
			),
			timing=section[_TIMING_KEY],
			shared_characters_mode=_shared_characters_mode(section[_SHARED_CHARACTERS_KEY]),
		)

	def update(
		self,
		*,
		script_language: Mapping[str, str] | None = None,
		timing: str | None = None,
		shared_characters_mode: str | None = None,
	) -> DetectionSettings:
		"""Store the given values; None leaves a field alone, script_language may name some scripts.

		An unknown script raises KeyError and an unknown shared characters mode ValueError, before
		anything is written."""
		script_language = dict(script_language or {})
		unknown = set(script_language) - set(SCRIPT_CONFIG_KEYS)
		if unknown:
			raise KeyError(f"Unknown detection scripts: {sorted(unknown)}")
		if shared_characters_mode is not None and shared_characters_mode not in SHARED_CHARACTERS_MODES:
			raise ValueError(f"Unknown shared characters mode: {shared_characters_mode!r}")
		current = self.get()
		writes = {}
		changed = set()
		for script, language in script_language.items():
			if language != current.script_language[script]:
				writes[SCRIPT_CONFIG_KEYS[script]] = language
				changed.add("script_language")
		if timing is not None and timing != current.timing:
			writes[_TIMING_KEY] = timing
			changed.add("timing")
		if shared_characters_mode is not None and shared_characters_mode != current.shared_characters_mode:
			writes[_SHARED_CHARACTERS_KEY] = shared_characters_mode
			changed.add("shared_characters_mode")
		if not writes:
			return current
		section = self._section()
		for key, value in writes.items():
			section[key] = value
		settings = self.get()
		self._listeners.notify(settings, frozenset(changed))
		return settings

	def subscribe(self, listener: DetectionListener) -> None:
		self._listeners.subscribe(listener)

	def unsubscribe(self, listener: DetectionListener) -> None:
		self._listeners.unsubscribe(listener)


def _shared_characters_mode(stored: str) -> str:
	"""The stored mode, or SHARED_FOLLOW for a value this version does not know, such as one
	a newer version stored."""
	return stored if stored in SHARED_CHARACTERS_MODES else SHARED_FOLLOW


detection_settings = DetectionSettingsService(lambda: config.conf)
