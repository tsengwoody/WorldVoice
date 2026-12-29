"""The switches that are the same in every configuration profile: the speech engines, the pipeline log and
the completion of speech.

config.conf reads a setting from the profile activated last that has it, and writes it to the one
activated last. A switch kept that way would depend on the profile that happens to be active when the
engines load, or when the user changes it. So these switches live in the normal configuration alone,
which is the first of NVDA's config.conf.profiles; no other module reads or writes their sections.
"""

from collections.abc import Callable, Mapping
from typing import Any

import config
from configobj.validate import ValidateError, is_boolean
from logHandler import log


class GlobalSwitches:
	"""The switches of one section of [WorldVoice].

	Nothing is kept here: each call starts at the configuration NVDA has loaded now, so a reset or a
	profile switch needs no notice.
	"""

	def __init__(self, section: str, conf_provider: Callable[[], Any] = lambda: config.conf, logger=log):
		self.section = section
		self._conf_provider = conf_provider
		self._logger = logger
		# (key, message) of each refused value already reported, as the switches are read for every utterance.
		self._reported: set[tuple[str, str]] = set()

	def _stored(self) -> Mapping[str, Any]:
		return self._conf_provider().profiles[0].get("WorldVoice", {}).get(self.section, {})

	def stored(self) -> dict[str, Any]:
		"""A copy of the stored switches as they are in the file, so a value may be the text "True"."""
		return dict(self._stored())

	def is_on(self, key: str) -> bool:
		"""Whether a switch is on; one that is not stored, or that NVDA would refuse, is off."""
		try:
			return is_boolean(self._stored().get(key, False))
		except ValidateError as error:
			message = str(error)
			if (key, message) not in self._reported:
				self._reported.add((key, message))
				self._logger.debugWarning(
					f"WorldVoice: stored switch {key!r} is invalid ({message}); it is taken as off",
				)
			return False

	def store(self, values: Mapping[str, bool]) -> None:
		"""Write the switches named in values to the normal configuration and leave the others alone.

		There are two ways, because each of them loses or misplaces the values in the other case:

		- While only the normal configuration is active, the values go through config.conf. NVDA
		  remembers which sections a configuration lacks. Had one been added behind its back, NVDA's
		  next write into it would replace it with an empty one.
		- While a profile is active, config.conf would write to that profile. The values then go
		  straight into the normal configuration. NVDA writes nothing there until the profile ends, and
		  then it looks at the sections again.

		NVDA saves the normal configuration every time, so neither way has to mark anything as changed.
		"""
		conf = self._conf_provider()
		if len(conf.profiles) == 1:
			section = conf["WorldVoice"][self.section]
		else:
			section = conf.profiles[0].setdefault("WorldVoice", {}).setdefault(self.section, {})
		for key, value in values.items():
			section[key] = value


engine_switches = GlobalSwitches("engine")
log_switches = GlobalSwitches("log")
# In no panel: docs/engine-interface.md says what legacyDone is for and how to set it.
completion_switches = GlobalSwitches("completion")


def report_profile_switches(conf_provider: Callable[[], Any] = lambda: config.conf, logger=log) -> None:
	"""Name in NVDA's log the active profiles in which switches are stored that have no effect.

	They stay in the profile's file: WorldVoice before 7.2 stored them there and would use them again.
	"""
	names = [
		str(profile.name)
		for profile in conf_provider().profiles[1:]
		if any(
			profile.get("WorldVoice", {}).get(switches.section)
			for switches in (engine_switches, log_switches)
		)
	]
	if names:
		logger.info(
			"WorldVoice: the speech engine and pipeline log switches stored in these configuration profiles "
			f"are not used, only those of the normal configuration are: {', '.join(names)}",
		)
