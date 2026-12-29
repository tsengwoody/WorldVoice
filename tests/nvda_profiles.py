"""NVDA's own configuration profiles, run from ref/nvda over plain dicts."""

import itertools
import re
from types import SimpleNamespace

import pytest
from addon_loader import REF, load_definitions
from nvda_stubs import CONFSPEC_SOURCE

NVDA_SOURCE = REF / "nvda/source"
NORMAL = "normal configuration"


def _nvda_source(relative):
	path = NVDA_SOURCE / relative
	if not path.is_file():
		pytest.skip("ref/nvda is not checked out")
	return path


class _Validator:
	"""The configobj checks the specs below use: conversion, bounds and default."""

	@staticmethod
	def _parse(spec):
		kind, arguments = re.fullmatch(r"(\w+)\((.*)\)", spec).groups()
		return kind, dict(argument.split("=", 1) for argument in arguments.split(",") if argument)

	def check(self, spec, value):
		kind, arguments = self._parse(spec)
		if kind == "boolean":
			return str(value).lower() == "true"
		if kind == "integer":
			assert int(arguments.get("min", 0)) <= int(value) <= int(arguments.get("max", 100)), (spec, value)
			return int(value)
		return str(value)

	def get_default_value(self, spec):
		default = self._parse(spec)[1]["default"]
		return None if default == "None" else self.check(spec, default)


def _spec():
	"""NVDA's speech section with the settings WorldVoice offers, and WorldVoice's own section."""
	number = "integer(default=50,min=0,max=100)"
	spec = {
		"speech": {
			"synth": "string(default=WorldVoice)",
			"WorldVoice": {
				"voice": "string(default=None)",
				"variant": "string(default=None)",
				"rate": number,
				"pitch": number,
				"volume": number,
				"uwv": "boolean(default=true)",
			},
		},
	}
	# The detection and pipeline keys play no part here; an empty table leaves their defaults to the add-on.
	owners = {
		"DETECTION_CONFSPEC": {},
		"PIPELINE_CONFSPEC": {},
		"LOG_SWITCHES": (),
		"VOICE_CONFSPEC": {"rate": number},
	}
	load_definitions(CONFSPEC_SOURCE, ["installConfspec"], owners)["installConfspec"](
		SimpleNamespace(spec=spec),
	)
	return spec


class ProfiledConf:
	"""A stand-in for NVDA's ConfigManager: the normal configuration and named profiles.

	``conf`` reads and writes like config.conf, through NVDA's AggregatedSection. ``activate``
	switches the profiles, the last one on top; like NVDA, it only replaces the root section and
	leaves telling the synth to the caller. ``dirty`` names the configurations written to.
	"""

	def __init__(self, base, **profiles):
		self.base, self.profiles = base, profiles
		self.dirty = set()
		self.spec = _spec()
		self.validator = _Validator()
		namespace = {
			"itertools": itertools,
			"BACK_COMPAT_TO": (0,),
			"NVDAState": SimpleNamespace(_allowDeprecatedAPI=lambda: False),
		}
		self._section = load_definitions(
			_nvda_source("config/__init__.py"),
			["AggregatedSection"],
			namespace,
		)["AggregatedSection"]
		self.activate()

	def activate(self, *names):
		self._active = names[-1] if names else NORMAL
		self.rootSection = self._section(
			self,
			(),
			self.spec,
			[self.base, *(self.profiles[name] for name in names)],
		)

	def _markWriteProfileDirty(self):
		self.dirty.add(self._active)

	def __getitem__(self, key):
		return self.rootSection[key]

	@property
	def conf(self):
		return self


def nvda_load_settings(change_voice, conf):
	"""NVDA's own SynthDriver.loadSettings, reading conf; change_voice(synth, voice) is its changeVoice."""
	log = SimpleNamespace(warning=lambda *args: None, debug=lambda *args: None)
	return load_definitions(
		_nvda_source("synthDriverHandler.py"),
		["SynthDriver.loadSettings"],
		{"config": SimpleNamespace(conf=conf), "changeVoice": change_voice, "log": log},
	)["loadSettings"]


def nvda_init_settings(change_voice, conf):
	"""NVDA's own SynthDriver.initSettings and the AutoSettings methods it stores the defaults with.

	conf knows the spec of the settings already, so getConfigSpec adds nothing to it.
	"""
	namespace = {
		"config": SimpleNamespace(conf=conf),
		"changeVoice": change_voice,
		"log": SimpleNamespace(debug=lambda message: None),
		"UnsupportedConfigParameterError": NotImplementedError,
		"Any": object,
		"SupportedSettingType": object,
	}
	load_definitions(_nvda_source("synthDriverHandler.py"), ["SynthDriver.initSettings"], namespace)
	load_definitions(
		_nvda_source("autoSettingsUtils/autoSettings.py"),
		["AutoSettings.saveSettings", "AutoSettings._saveSpecificSettings"],
		namespace,
	)
	return {
		**{name: namespace[name] for name in ("initSettings", "saveSettings", "_saveSpecificSettings")},
		"getConfigSpec": lambda self: {},
		"_getConfigSection": classmethod(lambda cls: "speech"),
		"getId": classmethod(lambda cls: "WorldVoice"),
	}
