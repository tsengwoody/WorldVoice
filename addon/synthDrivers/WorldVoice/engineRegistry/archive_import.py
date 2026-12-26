"""File Import in two steps, so that no engine is ever left with old and new files mixed.

Windows refuses to overwrite files an engine is using. An archive is therefore unpacked aside
while NVDA runs, and put in place at the next start, before any engine is loaded:

	WorldVoice-workspace/_import/<number>/
		new/         the unpacked archive
		files.json   the archive's name and its files; without it the folder is no import
		old/         the replaced files, only while the import is being put in place

Only the standard library is used here: installTasks.py loads this file by its path. The first step
runs in a background thread, so it must not touch wx, the configuration or translations.
"""

import json
import os
import shutil
import stat
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, NamedTuple
from zipfile import ZipFile

FOLDER = "_import"
LIST = "files.json"
# Left in a package by its older version, these could be imported in place of new files.
PYTHON_FILES = (".py", ".pyc", ".pyd")
# A virus scanner or a program that is just ending may hold a file for a moment.
ATTEMPTS = 5
WAIT = 0.2

# Gets the folder of the unpacked files and their paths in it; returns the label and the needed
# WorldVoice version of each engine among them that this WorldVoice is too old for.
Refusal = Callable[[Path, list[Path]], list[tuple[str, str]]]


class Waiting(NamedTuple):
	"""An import that is not in place, and the engines in it that need a newer WorldVoice."""

	archive: str
	too_new: list[tuple[str, str]]


def _refuse_nothing(root: Path, files: list[Path]) -> list[tuple[str, str]]:
	return []


def unpack(
	archive_path: str | os.PathLike[str],
	workspace: str | os.PathLike[str],
	refusal: Refusal = _refuse_nothing,
) -> list[tuple[str, str]]:
	"""Unpack a zip file as an import for the next start; return what refusal returned.

	When something is refused, or an error is raised, no import is left behind.
	"""
	root = Path(workspace, FOLDER)
	root.mkdir(parents=True, exist_ok=True)
	earlier = _numbered(root)
	# Leftovers count too: their files must not get into this import.
	here = root / str(int(earlier[-1].name) + 1 if earlier else 1)
	here.mkdir()
	try:
		files = _extract(archive_path, here / "new")
		refused = refusal(here / "new", files)
		if not refused:
			_write_list(here, os.path.basename(archive_path), files)
	except Exception:
		_delete(here)
		_remove_empty(root)
		raise
	if refused:
		_delete(here)
		_remove_empty(root)
	else:
		_drop_covered(earlier, files)
	return refused


def place_imports(
	workspace: str | os.PathLike[str],
	refusal: Refusal,
	logger: Any,
	writable: bool = True,
) -> tuple[list[Waiting], set[str]]:
	"""Put the waiting imports in place; raise nothing.

	Call it before any engine is loaded. Returns the imports that still wait, and the casefolded
	names of the folders that are half in place, whose engines must not be loaded. With writable
	false nothing is changed.
	"""
	workspace = Path(workspace)
	waiting: list[Waiting] = []
	blocked: set[str] = set()
	unfinished: set[str] = set()
	try:
		imports = _numbered(workspace / FOLDER)
	except OSError as error:
		logger.warning("Could not look for imported files: %s", error)
		return waiting, unfinished
	for here in imports:
		if not os.path.isfile(here / LIST):
			if writable:
				logger.info("%s is not a complete import and is deleted.", here)
				_delete(here)
			continue
		archive, folders, too_new = here.name, set(), []
		try:
			folders = _top_folders(here)
			archive, files = _read_list(here)
			if folders & blocked:
				# Put in place now, the earlier one would later overwrite newer files.
				logger.warning("%s waits for an earlier import.", archive)
			elif writable:
				# One already begun is finished; discovery checks the version again.
				too_new = [] if os.path.isdir(here / "old") else refusal(here / "new", files)
				if not too_new:
					_place(here, workspace, files)
					_delete(here)
					logger.info("%s has been put in place.", archive)
					continue
				for label, version in too_new:
					logger.warning(
						"%s is not put in place: %s needs WorldVoice %s or later.",
						archive,
						label,
						version,
					)
		except Exception as error:  # noqa: BLE001 - WorldVoice must load whatever is wrong with an import
			logger.warning("%s could not be put in place: %s: %s", archive, type(error).__name__, error)
		waiting.append(Waiting(archive, too_new))
		blocked |= folders
		if os.path.isdir(here / "old"):
			logger.error("%s is only partly in place; its engines are not loaded.", archive)
			unfinished |= folders
	if writable:
		_remove_empty(workspace / FOLDER)
	return waiting, unfinished


def _numbered(root: Path) -> list[Path]:
	"""Everything below root with a number as its name, lowest first."""
	names = os.listdir(root) if os.path.isdir(root) else []
	return [root / name for name in sorted(filter(str.isdecimal, names), key=int)]


def _extract(archive_path: str | os.PathLike[str], new: Path) -> list[Path]:
	files = {}
	with ZipFile(archive_path) as archive:
		for member in archive.infolist():
			# extract keeps every name inside the folder and returns the name it really used.
			path = Path(archive.extract(member, new))
			name = path.relative_to(new)
			if member.is_dir() or name.parts[0].casefold() == FOLDER:
				continue
			_flush(path)
			files[os.path.normcase(name)] = name
	return list(files.values())


def _flush(path: Path) -> None:
	# Otherwise a power loss could leave a file that has its name and size but not its content.
	with path.open("rb+") as file:
		os.fsync(file.fileno())


def _write_list(here: Path, archive: str, files: list[Path]) -> None:
	part = here / "files.part"
	part.write_text(
		json.dumps({"archive": archive, "files": [path.as_posix() for path in files]}),
		encoding="utf-8",
	)
	_flush(part)
	os.replace(part, here / LIST)


def _read_list(here: Path) -> tuple[str, list[Path]]:
	data = json.loads((here / LIST).read_text(encoding="utf-8"))
	return str(data["archive"]), [Path(name) for name in data["files"]]


def _drop_covered(earlier: list[Path], files: list[Path]) -> None:
	"""Delete the waiting imports that the new one replaces completely."""
	names = {os.path.normcase(path) for path in files}
	packages = _packages(files)
	for here in earlier:
		# One with old files is half in place and must be finished first.
		if os.path.isdir(here / "old") or not os.path.isfile(here / LIST):
			continue
		try:
			_archive, waiting = _read_list(here)
			if all(os.path.normcase(path) in names or _in_package(path, packages) for path in waiting):
				os.remove(here / LIST)
				_delete(here)
		except (OSError, ValueError, LookupError, TypeError):
			# Unreadable or in use. The new import is complete, and the start puts it over this one.
			continue


def _packages(files: Iterable[Path]) -> set[str]:
	"""The engines, casefolded, whose package <Engine>/<Engine>/ is among files."""
	names = [[part.casefold() for part in path.parts] for path in files]
	return {
		parts[0] for parts in names if len(parts) == 3 and parts[0] == parts[1] and parts[2] == "__init__.py"
	}


def _in_package(path: Path, packages: set[str]) -> bool:
	outer, inner = [part.casefold() for part in (*path.parts, "", "")[:2]]
	return outer == inner and outer in packages


def _top_folders(here: Path) -> set[str]:
	parts = [here / name for name in ("new", "old") if os.path.isdir(here / name)]
	return {name.casefold() for part in parts for name in os.listdir(part)}


def _place(here: Path, workspace: Path, files: list[Path]) -> None:
	"""Put an import in place, or go on with one that was interrupted; on an error undo it all."""
	new, old = here / "new", here / "old"
	begun = os.path.isdir(old)
	if not begun:
		for path in files:
			os.stat(new / path)
		old.mkdir()
	try:
		for path in _outdated_python(workspace, files):
			_set_aside(workspace, old, path)
		for path in files:
			# One no longer in new was moved before the interruption.
			if not begun or _present(new / path):
				_set_aside(workspace, old, path)
				_move(new / path, workspace / path)
		_remove_empty_folders(workspace, _files_in(old))
		# From here on the import is complete, and what is left of it can be deleted at any time.
		_retry(os.remove, here / LIST)
	except Exception:
		_undo(new, old, workspace, files)
		raise


def _undo(new: Path, old: Path, workspace: Path, files: list[Path]) -> None:
	for path in files:
		if not _present(new / path) and _present(workspace / path):
			_move(workspace / path, new / path)
	for path in _files_in(old):
		_move(old / path, workspace / path)
	_remove_empty_folders(workspace, files)
	# Only empty folders are left in old; rmdir could not delete a file that was overlooked.
	for folder, _folders, _names in os.walk(old, topdown=False):
		_retry(os.rmdir, folder)


def _outdated_python(workspace: Path, files: list[Path]) -> list[Path]:
	"""The Python files in the installed packages of the engines in files that the new ones lack."""
	names = {str(path).casefold() for path in files}
	packages = _packages(files)
	installed = [
		path
		for outer in os.listdir(workspace)
		if outer.casefold() in packages and os.path.isdir(workspace / outer)
		for inner in os.listdir(workspace / outer)
		if inner.casefold() == outer.casefold()
		for path in _files_in(workspace, os.path.join(outer, inner))
	]
	return [
		path
		for path in installed
		if path.suffix.casefold() in PYTHON_FILES and str(path).casefold() not in names
	]


def _files_in(root: Path, folder: str = "") -> list[Path]:
	"""The files below root/folder, relative to root. Raises when a folder cannot be read."""

	def fail(error: OSError) -> None:
		raise error

	return [
		Path(parent, name).relative_to(root)
		for parent, _folders, names in os.walk(root / folder, onerror=fail)
		for name in names
	]


def _set_aside(workspace: Path, old: Path, path: Path) -> None:
	if os.path.isdir(workspace / path):
		raise IsADirectoryError(f"A folder is in the way: {workspace / path}")
	if _present(workspace / path):
		_move(workspace / path, old / path)


def _present(path: Path) -> bool:
	# Unlike exists(), this raises when Windows does not let us look.
	try:
		os.lstat(path)
	except (FileNotFoundError, NotADirectoryError):
		return False
	return True


def _move(source: Path, target: Path) -> None:
	target.parent.mkdir(parents=True, exist_ok=True)
	_retry(os.replace, source, target)


def _retry(operation: Callable[..., None], *paths: str | Path) -> None:
	for _attempt in range(ATTEMPTS - 1):
		try:
			return operation(*paths)
		except PermissionError:
			time.sleep(WAIT)
	return operation(*paths)


def _delete(here: Path) -> None:
	"""Delete an import; what Windows still holds is deleted at a later start."""
	shutil.rmtree(here, ignore_errors=True)


def _remove_empty_folders(workspace: Path, files: list[Path]) -> None:
	"""Remove the folders of files that are empty now."""
	folders = {folder for path in files for folder in path.parents if folder.parts}
	for folder in sorted(folders, key=lambda folder: len(folder.parts), reverse=True):
		_remove_empty(workspace / folder)


def _remove_empty(folder: Path) -> None:
	try:
		# On Windows, rmdir removes a link to a folder whatever the folder contains.
		if not getattr(os.lstat(folder), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
			os.rmdir(folder)
	except OSError:
		pass
