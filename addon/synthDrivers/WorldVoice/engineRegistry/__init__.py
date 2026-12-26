"""The known engines: found at import, with whether each is enabled, its label and its default.

The engine wrappers themselves live in driver/<Engine>/ (bundled) and in the WorldVoice-workspace
(plugins); discovery.py finds and loads them. Not part of driver/: a plugin's import of
synthDrivers.WorldVoice.driver must not scan the disk or initialize translations.
"""

import os

import addonHandler
from logHandler import log

from ..workspace import workspace_path
from .discovery import (
	EngineSpec,
	archive_engines_too_new,
	discover_engine_specs,
	get_engine_enabled as _get_engine_enabled,
	load_enabled_engine_classes,
	load_engine_class,
)

addonHandler.initTranslation()

PACKAGE_ROOT = os.path.dirname(os.path.dirname(__file__))
WVW_PATH = workspace_path()

INTERNAL_DRIVER_ROOT = os.path.join(PACKAGE_ROOT, "driver")
INTERNAL_DRIVER_PACKAGE = f"{__package__.rsplit('.', 1)[0]}.driver"

WORLDVOICE_VERSION = addonHandler.getCodeAddon().manifest["version"]

ENGINE_SPECS = tuple(
	discover_engine_specs(
		internal_root=INTERNAL_DRIVER_ROOT,
		internal_package=INTERNAL_DRIVER_PACKAGE,
		external_root=WVW_PATH,
		logger=log,
		worldvoice_version=WORLDVOICE_VERSION,
	),
)
ENGINE_SPEC_INDEX = {spec.name: spec for spec in ENGINE_SPECS}


def ready_engine_classes(engine_config) -> dict[str, type]:
	"""Load the enabled, ready Voice classes in discovery order."""
	return load_enabled_engine_classes(list(ENGINE_SPECS), engine_config, logger=log)


def available_engine_specs() -> tuple[EngineSpec, ...]:
	"""The discovered engines whose ready check passes, enabled or not, in discovery order.

	Not cached: each call asks every engine again (each module imports once per process), so an
	engine whose files come back is listed at the next call without restarting NVDA.
	"""
	return tuple(spec for spec in ENGINE_SPECS if load_engine_class(spec, logger=log) is not None)


def engines_too_new(archive_path: str) -> list[tuple[str, str]]:
	"""The label and needed version of each engine in a zip file that needs a newer WorldVoice than this."""
	return archive_engines_too_new(archive_path, WORLDVOICE_VERSION, log)


def get_engine_enabled(engine_name: str, engine_config) -> bool:
	return _get_engine_enabled(engine_config, ENGINE_SPEC_INDEX[engine_name])
