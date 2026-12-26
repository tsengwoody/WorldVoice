from __future__ import annotations

import importlib
import json
import logging
import ntpath
import os
import re
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from ..bringup import timed

MANIFEST_FILENAME = "manifest.json"
# The oldest WorldVoice a workspace engine works with, as "7.1"; optional.
MINIMUM_VERSION_KEY = "minimumWorldVoiceVersion"
# WorldVoice's own engines. Nothing in the workspace replaces them: they are not distributed as packages, and
# they still speak when every other engine is broken.
OWN_ENGINES = frozenset({"Espeak", "OneCore", "SAPI5"})
_VERSION = re.compile(r"[0-9]{1,9}(?:\.[0-9]{1,9})*")


@dataclass(frozen=True)
class EngineSpec:
	name: str
	label: str
	source: str
	module_name: str
	# The folder a workspace engine is imported from; None for a bundled one, a subpackage of this add-on.
	import_root: str | None
	default_enabled: bool
	# The WorldVoice version its manifest asks for, when this one is older: it is never loaded then.
	needs_worldvoice: str | None = None


# Callers that pass no logger report through stdlib logging, which NVDA routes to its log.
_LOG = logging.getLogger(__name__)

# The snake_case names driver.Voice's contract had in older versions, with the mixedCase names it has
# now (2026-10-27-phase47c-plugin-contract-design.md). A plugin that still has one was built for an
# older WorldVoice: its core cannot be created, or its drain profile or capabilities would be
# silently ignored, so it is skipped. The one exception is synth_driver_class alone, the only name
# the Neural, IBM and AISound plugins use; it is mapped onto synthDriverClass with a warning.
MAPPED_CONTRACT_NAME = "synth_driver_class"
PRE_RENAME_CONTRACT_NAMES = {
	"synth_driver_class": "synthDriverClass",
	"extra_capabilities": "extraCapabilities",
	"drain_profile": "drainProfile",
	"create_core": "createCore",
	"destroy_core": "destroyCore",
	"update_settings": "updateSettings",
}


def coerce_bool(value: Any) -> bool:
	if isinstance(value, str):
		return value.lower() not in {"false", "0", ""}
	return bool(value)


def _version_key(match: re.Match | None) -> tuple[int, ...] | None:
	"""The numbers of a matched version, without the zeros at its end: 7.2.0 is 7.2."""
	if match is None:
		return None
	numbers = [int(number) for number in match.group().split(".")]
	while numbers and not numbers[-1]:
		numbers.pop()
	return tuple(numbers)


def missing_version(
	manifest: dict[str, Any],
	name: str,
	worldvoice_version: str,
	logger: Any,
) -> str | None:
	"""The WorldVoice version the engine asks for, if the running one is older, else None.

	A value that is no version refuses nothing: a typing mistake must not take a voice away. Of the running
	version only the numbers at its start count, so a test build such as 7.2-test-1 is a 7.2.
	"""
	needed = manifest.get(MINIMUM_VERSION_KEY)
	if needed is None:
		return None
	needed_key = _version_key(_VERSION.fullmatch(needed)) if isinstance(needed, str) else None
	if needed_key is None:
		logger.warning(
			'%s engine candidate: ignoring %s %r, which is not a version such as "7.1"',
			name,
			MINIMUM_VERSION_KEY,
			needed,
		)
		return None
	running_key = _version_key(_VERSION.match(worldvoice_version))
	return needed if running_key is not None and running_key < needed_key else None


def _bundled_package(folder: Path) -> Path | None:
	return folder if (folder / "__init__.py").is_file() else None


def _workspace_package(folder: Path) -> Path | None:
	"""The package in folder that has the folder's name, spelled as on disk; None when there is none.

	Windows ignores case in file names, so a package unpacked into an older data folder "ve" is ve/VE.
	Python's import does not, and needs the name of the inner folder.
	"""
	if not folder.is_dir():
		return None
	for entry in folder.iterdir():
		if entry.name.casefold() == folder.name.casefold() and (entry / "__init__.py").is_file():
			return entry
	return None


def _iter_packages(
	root: Path,
	package_in: Callable[[Path], Path | None],
	logger: Any,
) -> Iterator[Path]:
	"""Each package with a manifest that package_in finds in a folder of root, by the folders' names.

	What cannot be read is reported and passed over: discovery runs when WorldVoice is imported, and an
	error would leave it without any engine.
	"""
	try:
		folders = sorted(root.iterdir(), key=lambda item: item.name) if root.is_dir() else []
	except OSError as error:
		logger.warning("Cannot look for engines in %s: %s", root, error)
		return
	for folder in folders:
		try:
			package = package_in(folder)
			has_manifest = package is not None and (package / MANIFEST_FILENAME).is_file()
		except OSError as error:
			logger.warning("Skipping %s engine candidate: %s cannot be read (%s)", folder.name, folder, error)
			continue
		if has_manifest:
			yield package
		elif package is not None:
			logger.debug("Skipping %s engine candidate: manifest missing", package.name)


def _workspace_engines(external_root: Path, logger: Any) -> list[Path]:
	"""The packages in the workspace that count as engines."""
	own = {name.casefold() for name in OWN_ENGINES}
	engines = []
	for package in _iter_packages(external_root, _workspace_package, logger):
		if package.name.casefold() in own:
			logger.warning("Ignoring %s: %s is one of WorldVoice's own engines", package, package.name)
		else:
			engines.append(package)
	return engines


def _load_manifest(path: Path, logger: Any = None) -> dict[str, Any] | None:
	logger = logger or _LOG
	try:
		data = json.loads(path.read_text(encoding="utf-8"))
	except Exception as error:  # noqa: BLE001 - a broken manifest skips that engine with a warning
		logger.warning(
			"Skipping %s engine candidate: invalid manifest (%s)",
			path.parent.name,
			error,
		)
		return None
	if not isinstance(data, dict):
		logger.warning(
			"Skipping %s engine candidate: manifest must be a JSON object",
			path.parent.name,
		)
		return None
	return data


def _build_engine_spec(
	name: str,
	source: str,
	module_name: str,
	import_root: str | None,
	manifest: dict[str, Any],
	needs_worldvoice: str | None = None,
):
	label = manifest.get("label", name)
	default_enabled = manifest.get("defaultEnabled")
	if default_enabled is None:
		default_enabled = source == "internal"
	return EngineSpec(
		name=name,
		label=str(label) if label else name,
		source=source,
		module_name=module_name,
		import_root=import_root,
		default_enabled=coerce_bool(default_enabled),
		needs_worldvoice=needs_worldvoice,
	)


def _load_module(module_name: str, import_root: str | None):
	if import_root is not None and import_root not in sys.path:
		sys.path.insert(0, import_root)
	return importlib.import_module(module_name)


def discover_engine_specs(
	internal_root: str | os.PathLike[str],
	internal_package: str,
	external_root: str | os.PathLike[str],
	logger: Any = None,
	worldvoice_version: str = "",
) -> list[EngineSpec]:
	"""One spec for each engine name; an engine in the workspace takes the place of the bundled one.

	It does so whatever its state: a quiet return to the bundled engine would hide that the user's is broken.
	"""
	logger = logger or _LOG
	specs: list[EngineSpec] = []
	workspace_engines = _workspace_engines(Path(external_root), logger)
	replacements = {package.name.casefold(): package for package in workspace_engines}

	for package in _iter_packages(Path(internal_root), _bundled_package, logger):
		name = package.name
		replacement = replacements.get(name.casefold())
		if replacement is not None:
			logger.info("Using the %s engine in %s, not the one in the add-on", name, replacement)
			continue
		manifest = _load_manifest(package / MANIFEST_FILENAME, logger=logger)
		if manifest is None:
			continue
		specs.append(_build_engine_spec(name, "internal", f"{internal_package}.{name}", None, manifest))

	for package in workspace_engines:
		name = package.name
		manifest = _load_manifest(package / MANIFEST_FILENAME, logger=logger)
		if manifest is None:
			continue
		needed = missing_version(manifest, name, worldvoice_version, logger)
		if needed:
			logger.warning(
				"Skipping %s engine candidate: it needs WorldVoice %s or later, and this is %s",
				name,
				needed,
				worldvoice_version,
			)
		specs.append(
			_build_engine_spec(name, "external", name, str(package.parent), manifest, needed),
		)

	return specs


def unpacked_engines_too_new(
	root: Path,
	files: list[Path],
	worldvoice_version: str,
	logger: Any,
) -> list[tuple[str, str]]:
	"""The label and the WorldVoice version of each engine among files below root that needs a newer one.

	A broken manifest is passed over: discovery reports it once the files are in place.
	"""
	engines = []
	for path in files:
		names = [part.casefold() for part in path.parts]
		if len(names) != 3 or names[0] != names[1] or names[2] != MANIFEST_FILENAME:
			continue
		try:
			manifest = json.loads((root / path).read_text(encoding="utf-8"))
		except ValueError:
			continue
		if not isinstance(manifest, dict):
			continue
		name = path.parts[1]
		needed = missing_version(manifest, name, worldvoice_version, logger)
		if needed:
			engines.append((str(manifest.get("label") or name), needed))
	return engines


def _extracted_parts(member: str) -> list[str]:
	"""The parts of the path that ZipFile.extract gives member on Windows, relative to the target.

	It drops a drive or share, a root and dots, so /VE/VE/x and C:/VE/VE/x overwrite VE/VE/x as well.
	"""
	path = ntpath.splitdrive(member.replace("/", "\\"))[1]
	return [part for part in (part.rstrip(" .") for part in path.split("\\")) if part]


def archive_engines_too_new(
	archive_path: str | os.PathLike[str],
	worldvoice_version: str,
	logger: Any,
) -> list[tuple[str, str]]:
	"""The label and the WorldVoice version of each engine in a zip file that needs a newer WorldVoice.

	A broken manifest is passed over: discovery reports it once the file is imported. Raises BadZipFile when
	the file is no archive.
	"""
	engines = []
	with ZipFile(archive_path) as archive:
		for member in archive.namelist():
			parts = _extracted_parts(member)
			names = [part.casefold() for part in parts]
			if len(names) != 3 or names[0] != names[1] or names[2] != MANIFEST_FILENAME:
				continue
			try:
				manifest = json.loads(archive.read(member).decode("utf-8"))
			except ValueError:
				continue
			if not isinstance(manifest, dict):
				continue
			name = parts[1]
			needed = missing_version(manifest, name, worldvoice_version, logger)
			if needed:
				engines.append((str(manifest.get("label") or name), needed))
	return engines


def _pre_rename_contract_names(voice: Any) -> list[str]:
	"""The pre-rename contract names voice defines or inherits, in the table's order."""
	return [name for name in PRE_RENAME_CONTRACT_NAMES if hasattr(voice, name)]


def load_engine_class(spec: EngineSpec, logger: Any = None) -> type | None:
	"""The spec's Voice class if it imports, matches the spec and is ready, else None.

	The enabled flag is not read here. Never raises: a failure is logged and gives None.
	"""
	logger = logger or _LOG
	if spec.needs_worldvoice:
		# Discovery has logged it, and its module may not even import here.
		return None
	with timed(logger, f"ready check {spec.name} total"):
		try:
			with timed(logger, f"ready check {spec.name} module import"):
				module = _load_module(spec.module_name, spec.import_root)
			with timed(logger, f"ready check {spec.name} Voice lookup"):
				voice = getattr(module, "Voice", None)
			if voice is None:
				logger.warning("Skipping %s engine candidate: Voice export missing", spec.name)
				return None
			voice_engine = getattr(voice, "engine", None)
			if voice_engine is not None and voice_engine != spec.name:
				logger.warning(
					"Skipping %s engine candidate: Voice.engine mismatch (%s)",
					spec.name,
					voice_engine,
				)
				return None
			stale = _pre_rename_contract_names(voice)
			# A workspace engine is a plugin its author updates; a bundled one is WorldVoice's own.
			owner, remedy = (
				("plugin", "update the plugin")
				if spec.source == "external"
				else ("bundled engine", "update WorldVoice")
			)
			if stale == [MAPPED_CONTRACT_NAME]:
				new_name = PRE_RENAME_CONTRACT_NAMES[MAPPED_CONTRACT_NAME]
				# A plugin that also sets the new name supports both contracts; the new one wins.
				if not getattr(voice, new_name, None):
					setattr(voice, new_name, getattr(voice, MAPPED_CONTRACT_NAME))
					logger.warning(
						"Mapping %s engine candidate's pre-rename contract name %s onto %s for now; %s",
						spec.name,
						MAPPED_CONTRACT_NAME,
						new_name,
						remedy,
					)
				stale = []
			if stale:
				logger.error(
					"Skipping %s engine candidate: %s uses the pre-rename contract name(s) %s; %s",
					spec.name,
					owner,
					", ".join(f"{name} (now {PRE_RENAME_CONTRACT_NAMES[name]})" for name in stale),
					remedy,
				)
				return None
			with timed(logger, f"ready check {spec.name} voice.ready"):
				is_ready = voice.ready()
			if not is_ready:
				return None
			return voice
		except Exception as error:  # noqa: BLE001 - one engine failing to load is logged and skipped
			logger.error("Failed to load ready state for %s: %s", spec.name, error)
			return None


def load_enabled_engine_classes(
	engine_specs: list[EngineSpec],
	engine_config: dict[str, Any],
	logger: Any = None,
) -> dict[str, type]:
	logger = logger or _LOG
	ready: dict[str, type] = {}
	for spec in engine_specs:
		if not get_engine_enabled(engine_config, spec):
			continue
		voice = load_engine_class(spec, logger=logger)
		if voice is not None:
			ready[spec.name] = voice
	return ready


def get_engine_enabled(engine_config: dict[str, Any], engine_spec: EngineSpec) -> bool:
	if engine_spec.name not in engine_config:
		return engine_spec.default_enabled
	value = engine_config[engine_spec.name]
	return coerce_bool(value)
