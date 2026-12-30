"""The language detection settings: the only reader and writer of their config keys.

They live in config["WorldVoice"]["autoLanguageSwitching"] beside the three
keepMainLocale* flags, which voices/mainLocalePolicy.py owns.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

import config

from .scriptLanguages import (
	DETECTION_SCRIPTS,
	DETECTION_TIMINGS,
	SHARED_CHARACTERS_MODES,
	SHARED_FOLLOW,
	TIMING_AFTER,
)

# Each script of the table, then the timing and the shared characters mode, which are not scripts.
DETECTION_CONFSPEC = {
	**{row.config_key: f"string(default={row.default_language})" for row in DETECTION_SCRIPTS},
	# One of DETECTION_TIMINGS; the default is TIMING_AFTER.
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
	# One of DETECTION_TIMINGS; any other stored value reads as TIMING_AFTER.
	timing: str
	# One of SHARED_CHARACTERS_MODES; any other stored value reads as SHARED_FOLLOW.
	shared_characters_mode: str


class DetectionSettingsService:
	"""Reads and writes the detection settings. The driver reads them for each utterance."""

	def __init__(self, conf_provider: Callable[[], Any]):
		self._conf_provider = conf_provider

	def _section(self) -> Any:
		return self._conf_provider()["WorldVoice"]["autoLanguageSwitching"]

	def get(self) -> DetectionSettings:
		section = self._section()
		return DetectionSettings(
			script_language=MappingProxyType(
				{script: section[key] for script, key in SCRIPT_CONFIG_KEYS.items()},
			),
			timing=_known(section[_TIMING_KEY], DETECTION_TIMINGS, TIMING_AFTER),
			shared_characters_mode=_known(
				section[_SHARED_CHARACTERS_KEY],
				SHARED_CHARACTERS_MODES,
				SHARED_FOLLOW,
			),
		)

	def update(
		self,
		*,
		script_language: Mapping[str, str] | None = None,
		timing: str | None = None,
		shared_characters_mode: str | None = None,
	) -> DetectionSettings:
		"""Store the given values; None leaves a field alone, script_language may name some scripts.

		An unknown script raises KeyError and an unknown timing or shared characters mode ValueError,
		before anything is written."""
		script_language = dict(script_language or {})
		unknown = set(script_language) - set(SCRIPT_CONFIG_KEYS)
		if unknown:
			raise KeyError(f"Unknown detection scripts: {sorted(unknown)}")
		if timing is not None and timing not in DETECTION_TIMINGS:
			raise ValueError(f"Unknown detection timing: {timing!r}")
		if shared_characters_mode is not None and shared_characters_mode not in SHARED_CHARACTERS_MODES:
			raise ValueError(f"Unknown shared characters mode: {shared_characters_mode!r}")
		current = self.get()
		writes = {}
		for script, language in script_language.items():
			if language != current.script_language[script]:
				writes[SCRIPT_CONFIG_KEYS[script]] = language
		if timing is not None and timing != current.timing:
			writes[_TIMING_KEY] = timing
		if shared_characters_mode is not None and shared_characters_mode != current.shared_characters_mode:
			writes[_SHARED_CHARACTERS_KEY] = shared_characters_mode
		if not writes:
			return current
		section = self._section()
		for key, value in writes.items():
			section[key] = value
		return self.get()


def _known(stored: str, values: tuple[str, ...], default: str) -> str:
	"""The stored value, or *default* for one that is not in *values*, such as one a newer version
	stored."""
	return stored if stored in values else default


detection_settings = DetectionSettingsService(lambda: config.conf)
