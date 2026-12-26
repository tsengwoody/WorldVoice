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
from collections.abc import Callable, Iterable
from pathlib import Path
from zipfile import ZipFile

FOLDER = "_import"
LIST = "files.json"

# Gets the folder of the unpacked files and their paths in it; returns the label and the needed
# WorldVoice version of each engine among them that this WorldVoice is too old for.
Refusal = Callable[[Path, list[Path]], list[tuple[str, str]]]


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
		raise
	if refused:
		_delete(here)
	else:
		_drop_covered(earlier, files)
	return refused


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


def _delete(here: Path) -> None:
	"""Delete an import; what Windows still holds is deleted at a later start."""
	shutil.rmtree(here, ignore_errors=True)
	_remove_empty(here.parent)


def _remove_empty(folder: Path) -> None:
	try:
		# On Windows, rmdir removes a link to a folder whatever the folder contains.
		if not getattr(os.lstat(folder), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
			os.rmdir(folder)
	except OSError:
		pass
