"""File Import: unpacking an archive aside, and putting it in place at the next start.

Windows refuses to rename or delete a file in use; here chosen paths are refused by patched os
functions, because Linux has no such locks. The tests run on both. The search over every possible interruption is in
test_archive_import_interruptions.py.
"""

import builtins
import errno
import io
import json
import os
import shutil
import stat
import zipfile
from pathlib import Path

import pytest
from archive_import_harness import (
	Log,
	contents,
	engine_files,
	link_folder,
	load_archive_import,
	make_zip,
	write,
)

INSTALLED = {
	"VE/VE/__init__.py": "old",
	"VE/VE/gone.py": "old",
	"VE/VE/lang/__init__.py": "old",
	"VE/VE/user.dic": "mine",
	"VE/lib/ve.dll": "old",
	"VE/voices/big.dat": "mine",
	"IBM/IBM/__init__.py": "other engine",
}
PACKAGE = {
	"VE/VE/__init__.py": "new",
	"VE/VE/lang.py": "new",
	"VE/lib/ve.dll": "new",
	"VE/common/new.dat": "new",
}
UPDATED = {
	**{
		name: text
		for name, text in INSTALLED.items()
		if name not in ("VE/VE/gone.py", "VE/VE/lang/__init__.py")
	},
	**PACKAGE,
}


@pytest.fixture
def module(monkeypatch):
	return load_archive_import(monkeypatch)


@pytest.fixture
def workspace(tmp_path):
	return write(tmp_path / "WorldVoice-workspace", INSTALLED)


def numbers(workspace):
	return (
		sorted(path.name for path in (workspace / "_import").iterdir())
		if (workspace / "_import").exists()
		else []
	)


def listed(workspace, number):
	return json.loads((workspace / "_import" / str(number) / "files.json").read_text(encoding="utf-8"))


@pytest.fixture
def imported(module, workspace, tmp_path):
	"""Import files as an archive of that name; returns what unpack returns."""

	def run(files, name="VE.zip", **options):
		return module.unpack(make_zip(tmp_path / name, files), workspace, **options)

	return run


# Unpacking


def test_an_import_is_unpacked_aside_and_changes_no_engine(imported, workspace):
	assert imported(PACKAGE) == []

	assert engine_files(workspace) == INSTALLED
	assert contents(workspace / "_import/1/new") == PACKAGE
	assert listed(workspace, 1) == {"archive": "VE.zip", "files": list(PACKAGE)}
	assert sorted(path.name for path in (workspace / "_import/1").iterdir()) == ["files.json", "new"]


def test_a_missing_workspace_is_made(module, tmp_path):
	module.unpack(make_zip(tmp_path / "VE.zip", PACKAGE), str(tmp_path / "config/workspace"))
	assert contents(tmp_path / "config/workspace/_import/1/new") == PACKAGE


def test_only_the_list_is_flushed_and_it_appears_complete(imported, workspace, monkeypatch):
	# Flushing every file would make each import many times slower (decided by the user, 2026-12-26).
	done = []
	replace = os.replace

	def record_replace(source, target):
		done.append(("renamed to", Path(target).name))
		replace(source, target)

	def record_flush(handle):
		flushed = os.fstat(handle)
		files = [path for path in (workspace / "_import").rglob("*") if path.is_file()]
		done.extend(path.name for path in files if os.path.samestat(flushed, path.stat()))
		# Windows is asked to write what the file holds now, not what Python still keeps for it.
		assert json.loads((workspace / "_import/1/files.part").read_text(encoding="utf-8"))["files"]

	monkeypatch.setattr(os, "fsync", record_flush)
	monkeypatch.setattr(os, "replace", record_replace)
	imported(PACKAGE)
	assert done == ["files.part", ("renamed to", "files.json")]


def test_member_names_cannot_leave_the_import(imported, workspace, tmp_path):
	before = {path for path in tmp_path.rglob("*") if workspace not in path.parents}
	imported({"VE/empty/": "", "../../up.txt": "1", "/root/abs.txt": "2", "VE/../VE/VE/dots.py": "3"})
	assert contents(workspace / "_import/1/new") == {
		"up.txt": "1",
		"root/abs.txt": "2",
		"VE/VE/VE/dots.py": "3",
	}
	# A folder is not a file to put in place.
	assert listed(workspace, 1)["files"] == ["up.txt", "root/abs.txt", "VE/VE/VE/dots.py"]
	assert {path for path in tmp_path.rglob("*") if workspace not in path.parents} - before == {
		tmp_path / "VE.zip",
	}


def test_names_that_differ_only_in_case_are_one_file_on_windows(imported, start, workspace, monkeypatch):
	# Listed twice, the second move would not find its file, and no start could finish the import.
	monkeypatch.setattr(os.path, "normcase", lambda path: os.fspath(path).lower())
	imported({"VE/lib/New.dll": "1", "VE/lib/new.dll": "2"})
	assert listed(workspace, 1)["files"] == ["VE/lib/new.dll"]


@pytest.mark.parametrize("folder", ["_import", "_IMPORT"])
def test_an_import_inside_an_archive_is_left_out(imported, workspace, folder):
	# A zip file of somebody's whole workspace.
	imported({f"{folder}/7/files.json": "{}", "VE/VE/__init__.py": "new"})
	assert listed(workspace, 1)["files"] == ["VE/VE/__init__.py"]
	assert contents(workspace / "_import/1/new") == {"VE/VE/__init__.py": "new"}
	assert [path.name for path in (workspace / "_import/1/new").iterdir()] == ["VE"]


def test_a_finished_import_is_never_taken_back(imported, start, workspace, monkeypatch):
	# The old DLL is still held when its replacement is in place, and the archive had more in it.
	imported({**PACKAGE, "_import/1/files.json": "{}"})
	unlink = os.unlink

	def hold_the_dll(path, **options):
		if Path(path).name == "ve.dll":
			raise PermissionError(errno.EACCES, "in use", str(path))
		unlink(path, **options)

	with monkeypatch.context() as held:
		held.setattr(os, "unlink", hold_the_dll)
		for _start in range(2):
			assert start() == ([], set())
			assert engine_files(workspace) == UPDATED
			assert contents(workspace / "_import") == {"1/old/VE/lib/ve.dll": "old"}
	assert start() == ([], set())
	assert contents(workspace) == UPDATED


def corrupt(path):
	make_zip(path, {"VE/a": "good", "VE/VE/__init__.py": "content"})
	path.write_bytes(path.read_bytes().replace(b"content", b"CONTENT"))


def encrypted(path):
	make_zip(path, {"VE/a": "secret"})
	data = bytearray(path.read_bytes())
	data[6] |= 1
	data[data.index(b"PK\x01\x02") + 8] |= 1
	path.write_bytes(data)


@pytest.mark.parametrize(
	("make", "error"),
	[
		(corrupt, zipfile.BadZipFile),
		(encrypted, RuntimeError),
		(lambda path: path.write_text("no archive", encoding="utf-8"), zipfile.BadZipFile),
		(lambda path: None, FileNotFoundError),
	],
	ids=["corrupt", "encrypted", "no zip file", "missing"],
)
def test_an_archive_that_cannot_be_read_leaves_nothing(module, imported, workspace, tmp_path, make, error):
	make(tmp_path / "bad.zip")
	with pytest.raises(error):
		module.unpack(tmp_path / "bad.zip", workspace)
	assert contents(workspace) == INSTALLED
	assert not (workspace / "_import").exists()

	imported(PACKAGE)
	before = contents(workspace)
	with pytest.raises(error):
		module.unpack(tmp_path / "bad.zip", workspace)
	assert contents(workspace) == before
	assert numbers(workspace) == ["1"]


def device(path):
	"""What Windows reports for a file named NUL: its content went into the device."""
	return os.stat_result((stat.S_IFCHR, *[0] * 9))


def gone(path):
	"""A virus scanner has taken the file away."""
	raise FileNotFoundError(errno.ENOENT, "gone", str(path))


@pytest.mark.parametrize(
	("report", "error", "message"),
	[
		(device, zipfile.BadZipFile, "^'X/X/NUL' cannot be stored as a file on Windows$"),
		(gone, FileNotFoundError, "gone"),
	],
)
def test_a_file_that_was_not_stored_fails_the_import(
	imported,
	workspace,
	monkeypatch,
	report,
	error,
	message,
):
	# Listed as unpacked, it could be put in place at no start, and the import would wait for ever.
	lstat = os.lstat

	def windows_lstat(path, **options):
		return report(path) if Path(path).name == "NUL" else lstat(path, **options)

	monkeypatch.setattr(os, "lstat", windows_lstat)
	files = {"X/X/__init__.py": "new", "X/X/NUL": "lost", "X/X/last.py": "new"}
	with pytest.raises(error, match=message):
		imported(files, "X.zip")
	assert contents(workspace) == INSTALLED
	assert not (workspace / "_import").exists()

	imported(PACKAGE)
	before = contents(workspace)
	with pytest.raises(error, match=message):
		imported(files, "X.zip")
	assert contents(workspace) == before
	assert numbers(workspace) == ["1"]


@pytest.mark.skipif(os.name != "nt", reason="NUL is an ordinary file name except on Windows")
def test_windows_stores_no_file_named_nul(imported, workspace):
	for name in ("NUL", "nul", "NUL ", "NUL."):
		with pytest.raises(zipfile.BadZipFile, match="cannot be stored as a file on Windows"):
			imported({"X/X/__init__.py": "new", f"X/X/{name}": "lost"})
		assert contents(workspace) == INSTALLED, name
		assert not (workspace / "_import").exists(), name


def test_names_that_only_look_reserved_are_put_in_place(imported, start, workspace):
	# On Windows as current versions have it; older ones reserve more names.
	files = {"X/X/__init__.py": "new", "X/X/con.py": "1", "X/X/NUL.txt": "2"}
	imported(files)
	assert start() == ([], set())
	assert engine_files(workspace) == {**INSTALLED, **files}


@pytest.mark.parametrize("name", ["ve.dll", "files.part"])
def test_a_full_disk_leaves_nothing(imported, workspace, monkeypatch, name):
	real = io.open

	def full(file, mode="r", *args, **options):
		if "w" in mode and str(file).endswith(name):
			raise OSError(errno.ENOSPC, "No space left on device")
		return real(file, mode, *args, **options)

	# zipfile writes with the first, pathlib with the second.
	monkeypatch.setattr(builtins, "open", full)
	monkeypatch.setattr(io, "open", full)
	with pytest.raises(OSError, match="No space left"):
		imported(PACKAGE)
	assert contents(workspace) == INSTALLED
	assert not (workspace / "_import").exists()


def test_a_refused_import_leaves_nothing(imported, workspace):
	asked = []

	def refusal(root, files):
		asked.append((root, files, contents(root)))
		return [("Vocalizer", "7.3")]

	assert imported(PACKAGE, refusal=refusal) == [("Vocalizer", "7.3")]
	assert asked == [(workspace / "_import/1/new", [Path(name) for name in PACKAGE], PACKAGE)]
	assert contents(workspace) == INSTALLED
	assert not (workspace / "_import").exists()


def test_a_number_is_not_used_again_while_anything_has_it(imported, workspace):
	write(
		workspace / "_import",
		{"2/new/VE/half": "x", "9/old/VE/ve.dll": "in use", "10": "a file", "notes/a": "x", "²/a": "x"},
	)
	imported(PACKAGE)
	assert listed(workspace, 11)["archive"] == "VE.zip"
	assert contents(workspace / "_import/9") == {"old/VE/ve.dll": "in use"}


@pytest.mark.parametrize(
	("first", "second", "left"),
	[
		(PACKAGE, PACKAGE, ["2"]),
		# A newer package without a file the older one had: put in place first, it would only be removed again.
		({**PACKAGE, "VE/VE/extra.py": "x"}, PACKAGE, ["2"]),
		({"VE/VE/__init__.py": "x"}, {"ve/ve/__INIT__.PY": "new"}, ["2"]),
		# Data that the newer archive lacks still has to arrive.
		({**PACKAGE, "VE/voices/new.dat": "x"}, PACKAGE, ["1", "2"]),
		({"VE/voices/new.dat": "x"}, PACKAGE, ["1", "2"]),
		(PACKAGE, {"VE/voices/new.dat": "x"}, ["1", "2"]),
		({"VE/VE/user.dic": "x"}, {"VE/VE/fix.py": "x"}, ["1", "2"]),
		# So do dictionaries and voices inside the package: only its old Python files go with an update.
		({"VE/VE/user.dic": "x"}, PACKAGE, ["1", "2"]),
		({"VE/VE/extra.py": "x", "VE/VE/driver/voice.syn": "x"}, PACKAGE, ["1", "2"]),
		({"IBM/IBM/__init__.py": "x"}, PACKAGE, ["1", "2"]),
		({"VE/VE/a.py": "x"}, {"VE/tools/__init__.py": "x"}, ["1", "2"]),
		# A Python file beside the package is no part of it, so the update would not remove it.
		({"VE/tools/a.py": "x"}, PACKAGE, ["1", "2"]),
	],
)
def test_an_earlier_import_goes_when_the_new_one_covers_it(imported, workspace, first, second, left):
	imported(first)
	imported(second)
	assert numbers(workspace) == left


def test_an_import_that_another_one_waits_behind_is_not_dropped(imported, start, workspace, monkeypatch):
	# Without the first one, the data would come before the package it belongs to.
	imported(PACKAGE)
	imported({"IBM/data.dat": "new"}, name="IBM.zip")
	imported({"VE/lib/more.dll": "new"}, name="data.zip")
	imported(PACKAGE)
	assert numbers(workspace) == ["1", "2", "3", "4"]
	with monkeypatch.context() as locked:
		refuse(locked, workspace / "VE/VE/__init__.py")
		assert start() == ([("VE.zip", []), ("data.zip", []), ("VE.zip", [])], set())
	assert engine_files(workspace) == {**INSTALLED, "IBM/data.dat": "new"}
	assert start() == ([], set())
	assert contents(workspace) == {**UPDATED, "VE/lib/more.dll": "new", "IBM/data.dat": "new"}


def test_a_chain_of_imports_that_are_all_replaced_is_dropped(imported, workspace):
	imported({"VE/lib/ve.dll": "1"})
	(workspace / "_import/3/new").mkdir(parents=True)  # an unfinished unpacking is not in the way
	imported({"VE/VE/__init__.py": "2"})
	imported(PACKAGE)
	assert numbers(workspace) == ["3", "5"]


@pytest.mark.parametrize("operation", ["remove", "listdir"])
def test_an_import_that_is_in_use_keeps_those_before_it(imported, workspace, monkeypatch, operation):
	imported({"VE/VE/__init__.py": "1"})
	imported({"VE/lib/ve.dll": "2"})
	path = workspace / "_import/2" / ("files.json" if operation == "remove" else "new")
	refuse(monkeypatch, path, operation=operation)
	imported(PACKAGE)
	assert numbers(workspace) == ["1", "2", "3"]


def test_an_earlier_import_that_is_half_in_place_is_never_dropped(imported, workspace):
	imported(PACKAGE)
	(workspace / "_import/1/old").mkdir()
	imported(PACKAGE)
	assert numbers(workspace) == ["1", "2"]


def test_trouble_with_an_earlier_import_does_not_fail_the_new_one(imported, workspace, monkeypatch):
	write(workspace / "_import", {"1/new/half": "x", "2/files.json": "no json", "3/files.json": "[]"})
	imported(PACKAGE)
	imported(PACKAGE)
	assert numbers(workspace) == ["1", "2", "3", "5"]  # 4 has been dropped all the same
	remove = os.remove

	def refuse(path, **options):
		if Path(path).name == "files.json":
			raise PermissionError(errno.EACCES, "in use", str(path))
		remove(path, **options)

	monkeypatch.setattr(os, "remove", refuse)
	assert imported(PACKAGE) == []
	assert numbers(workspace) == ["1", "2", "3", "5", "6"]
	assert listed(workspace, 5) == listed(workspace, 6)


# Putting in place


@pytest.fixture
def log():
	return Log()


@pytest.fixture
def start(module, workspace, log):
	"""What engineRegistry does at a start of NVDA."""

	def run(refusal=lambda root, files: [], writable=True):
		return module.place_imports(workspace, refusal, log, writable)

	return run


def refuse(monkeypatch, *paths, operation="replace", times=None, error=errno.EACCES):
	"""Let Windows refuse a file operation on these paths, times times or always."""
	real, left = getattr(os, operation), {Path(path): times for path in paths}

	def run(path, *args, **options):
		if left.get(Path(path), 0) != 0:
			if times:
				left[Path(path)] -= 1
			raise OSError(error, "in use", str(path))
		return real(path, *args, **options)

	monkeypatch.setattr(os, operation, run)


def test_a_package_and_data_are_put_in_place(imported, start, workspace, log):
	imported(PACKAGE)
	assert start() == ([], set())
	# Python files of the old package are gone: the folder lang would hide the new lang.py. The rest stays.
	assert contents(workspace) == UPDATED
	assert not (workspace / "_import").exists()
	assert not (workspace / "VE/VE/lang").exists()
	assert log.text("info") == "VE.zip has been put in place."

	assert start() == ([], set())
	assert contents(workspace) == UPDATED
	assert log.text("info") == "VE.zip has been put in place."


def test_an_empty_archive_is_done_at_the_next_start(imported, start, workspace):
	imported({})
	assert start() == ([], set())
	assert contents(workspace) == INSTALLED
	assert not (workspace / "_import").exists()


def test_data_alone_removes_nothing(imported, start, workspace):
	imported({"VE/lib/ve.dll": "new", "VE/voices/more.dat": "new"})
	assert start() == ([], set())
	assert contents(workspace) == {**INSTALLED, "VE/lib/ve.dll": "new", "VE/voices/more.dat": "new"}


def test_part_of_a_package_removes_nothing(imported, start, workspace):
	# The package's own __init__.py is not in it, so there is nothing to compare the old files with.
	files = {"VE/VE/fix.py": "new", "VE/tools/__init__.py": "new", "VE/VE/lang/__init__.py": "new"}
	imported(files)
	start()
	assert contents(workspace) == {**INSTALLED, **files}


def test_only_python_files_of_the_same_package_are_removed(imported, start, workspace):
	kept = {
		"IBM/IBM/driver/ibmtts/enumain.dic": "mine",
		"IBM/IBM/driver/ibmtts/etidev.dll": "mine",
		"IBM/other/tool.py": "mine",
		"IBM/tool.py": "mine",
		"Other/IBM/tool.py": "mine",
	}
	gone = {"IBM/IBM/driver/a.PY": "old", "IBM/IBM/driver/b.pyd": "old", "IBM/IBM/__pycache__/c.pyc": "old"}
	write(workspace, {**kept, **gone})
	imported({"IBM/IBM/__init__.py": "new"})
	start()
	assert contents(workspace) == {**INSTALLED, **kept, "IBM/IBM/__init__.py": "new"}
	assert not (workspace / "IBM/IBM/__pycache__").exists()


def test_a_package_spelled_otherwise_replaces_the_old_one(imported, start, workspace):
	one_folder = (workspace / "ve").exists()
	imported({"ve/VE/__init__.py": "new", "ve/VE/GONE.py": "new"})
	start()
	files = contents(workspace)
	if one_folder:  # Windows
		assert files == {
			**{name: text for name, text in INSTALLED.items() if name[-3:] != ".py" or name[:3] != "VE/"},
			"VE/VE/__init__.py": "new",
			"VE/VE/GONE.py": "new",
		}
		return
	# Linux makes another folder for the archive's spelling.
	assert files["ve/VE/__init__.py"] == "new"
	assert "VE/VE/lang/__init__.py" not in files
	assert files["VE/VE/user.dic"] == "mine"
	# The same file as GONE.py on Windows, so it is not one that the new package lacks.
	assert "VE/VE/gone.py" in files


@pytest.mark.parametrize("name", [*INSTALLED, *(name for name in PACKAGE if name not in INSTALLED)])
def test_a_locked_file_keeps_the_old_engine_until_a_later_start(
	imported,
	start,
	workspace,
	log,
	monkeypatch,
	name,
):
	imported(PACKAGE)
	touched = name in PACKAGE or name not in UPDATED
	with monkeypatch.context() as locked:
		refuse(locked, workspace / name, workspace / "_import/1/new" / name)
		waiting = start()
	if touched:
		assert waiting == ([("VE.zip", [])], set())
		assert engine_files(workspace) == INSTALLED
		assert contents(workspace / "_import/1/new") == PACKAGE
		assert not (workspace / "_import/1/old").exists()
		assert not (workspace / "VE/common").exists()
		assert log.text("warning").startswith("VE.zip could not be put in place: PermissionError: ")
		assert Path(name).name in log.text("warning")
		assert start() == ([], set())
	assert contents(workspace) == UPDATED


@pytest.mark.parametrize(("times", "placed"), [(4, True), (5, False)])
def test_a_short_lock_is_waited_for(module, imported, start, workspace, monkeypatch, times, placed):
	waits = []
	monkeypatch.setattr(module.time, "sleep", waits.append)
	imported(PACKAGE)
	monkeypatch.setattr(module, "WAIT", 0.2)
	refuse(monkeypatch, workspace / "VE/lib/ve.dll", times=times)
	waiting, _unfinished = module.place_imports(workspace, lambda root, files: [], Log())
	assert (not waiting) == placed
	assert engine_files(workspace) == (UPDATED if placed else INSTALLED)
	assert waits == [0.2] * 4


def test_another_error_is_not_tried_again(imported, start, workspace, module, monkeypatch):
	monkeypatch.setattr(module.time, "sleep", lambda seconds: pytest.fail("waited"))
	imported(PACKAGE)
	refuse(monkeypatch, workspace / "VE/lib/ve.dll", error=errno.EIO)
	assert start() == ([("VE.zip", [])], set())
	assert engine_files(workspace) == INSTALLED


def test_the_last_step_can_fail_too(imported, start, workspace, monkeypatch):
	imported(PACKAGE)
	with monkeypatch.context() as locked:
		refuse(locked, workspace / "_import/1/files.json", operation="remove")
		assert start() == ([("VE.zip", [])], set())
	assert engine_files(workspace) == INSTALLED
	assert start() == ([], set())
	assert contents(workspace) == UPDATED


@pytest.mark.parametrize("name", ["VE/lib/ve.dll", "VE/common"])
def test_a_folder_or_file_in_the_way_is_never_touched(imported, start, workspace, log, name):
	(workspace / "VE/lib/ve.dll").unlink()
	in_the_way = {"VE/lib/ve.dll/mine.txt": "mine"} if name.endswith("dll") else {"VE/common": "mine"}
	write(workspace, in_the_way)
	before = engine_files(workspace)
	imported(PACKAGE)
	assert start() == ([("VE.zip", [])], set())
	assert engine_files(workspace) == before
	# The text of an OSError has the path as Python writes a string.
	assert str(workspace / name) in log.text("warning").replace(r"\\", "\\")


class PowerLoss(BaseException):
	pass


def interrupt_after(monkeypatch, name):
	"""Lose the power right after the new file with that name is in its place."""
	replace = os.replace

	def run(source, target):
		replace(source, target)
		if "new" in Path(source).parts and Path(target).as_posix().endswith(name):
			raise PowerLoss

	monkeypatch.setattr(os, "replace", run)


def test_an_interrupted_import_is_finished_at_the_next_start(imported, start, workspace, monkeypatch):
	imported(PACKAGE)
	with monkeypatch.context() as interrupted:
		interrupt_after(interrupted, "VE/lib/ve.dll")
		with pytest.raises(PowerLoss):
			start()
	assert engine_files(workspace) not in (INSTALLED, UPDATED)
	assert start() == ([], set())
	assert contents(workspace) == UPDATED


def test_an_interrupted_import_that_meets_a_lock_is_undone_completely(
	imported,
	start,
	workspace,
	monkeypatch,
):
	files = {
		"VE/VE/__init__.py": "new",
		"VE/common/deep/new.dat": "new",  # replaces nothing
		"VE/extra/one.dat": "new",
		"VE/lib/ve.dll": "new",
	}
	imported(files)
	with monkeypatch.context() as interrupted:
		interrupt_after(interrupted, "VE/extra/one.dat")
		with pytest.raises(PowerLoss):
			start()
	assert (workspace / "VE/common/deep/new.dat").exists()
	# Between the two starts the user puts a file of their own into a folder that the import made.
	write(workspace, {"VE/extra/mine.txt": "mine"})
	with monkeypatch.context() as locked:
		refuse(locked, workspace / "VE/lib/ve.dll")
		assert start() == ([("VE.zip", [])], set())

	assert engine_files(workspace) == {**INSTALLED, "VE/extra/mine.txt": "mine"}
	assert contents(workspace / "_import/1/new") == files
	assert not (workspace / "VE/common").exists()
	assert start() == ([], set())
	assert engine_files(workspace)["VE/extra/mine.txt"] == "mine"
	assert engine_files(workspace)["VE/common/deep/new.dat"] == "new"


def test_a_new_file_that_vanished_does_not_stop_the_undoing(imported, start, workspace, monkeypatch):
	imported({"VE/VE/__init__.py": "new", "VE/common/new.dat": "new", "VE/lib/ve.dll": "new"})
	with monkeypatch.context() as interrupted:
		interrupt_after(interrupted, "VE/common/new.dat")
		with pytest.raises(PowerLoss):
			start()
	(workspace / "VE/common/new.dat").unlink()
	with monkeypatch.context() as locked:
		refuse(locked, workspace / "VE/lib/ve.dll")
		assert start() == ([("VE.zip", [])], set())
	assert engine_files(workspace) == INSTALLED


def test_undoing_leaves_a_link_to_an_empty_folder(imported, start, workspace, tmp_path, monkeypatch):
	(tmp_path / "elsewhere").mkdir()
	link_folder(workspace / "VE/common", tmp_path / "elsewhere")
	# Windows would remove the link; lstat tells it from a folder there, and Linux has to pretend.
	lstat, removed = os.lstat, []
	rmdir = os.rmdir

	def windows_lstat(path, **options):
		result = lstat(path, **options)
		attributes = 0x400 if Path(path) == workspace / "VE/common" else 0
		return type("Stat", (), {"st_mode": result.st_mode, "st_file_attributes": attributes})()

	imported(PACKAGE)
	refuse(monkeypatch, workspace / "VE/VE/gone.py")
	refuse(monkeypatch, workspace / "_import/1/files.json", operation="remove")
	if os.name != "nt":
		monkeypatch.setattr(os, "lstat", windows_lstat)
	monkeypatch.setattr(
		os,
		"rmdir",
		lambda path, **options: (removed.append(Path(path)), rmdir(path, **options)),
	)
	assert start() == ([("VE.zip", [])], set())
	assert workspace / "VE/common" not in removed
	assert (workspace / "VE/common").resolve() == (tmp_path / "elsewhere").resolve()


def test_an_engine_that_cannot_be_restored_is_reported(imported, start, workspace, log, monkeypatch):
	imported(PACKAGE)
	with monkeypatch.context() as broken:
		refuse(broken, workspace / "VE/lib/ve.dll")
		refuse(broken, workspace / "_import/1/old/VE/VE/__init__.py")
		assert start() == ([("VE.zip", [])], {"ve"})
		# Asked again, for instance on a secure screen, which changes nothing.
		before = contents(workspace)
		assert start(writable=False) == ([("VE.zip", [])], {"ve"})
		assert contents(workspace) == before
	assert log.lines[-1] == ("error", "VE.zip is only partly in place; its engines are not loaded.")
	assert start() == ([], set())
	assert contents(workspace) == UPDATED


def test_every_engine_that_cannot_be_restored_is_reported(imported, start, workspace, log, monkeypatch):
	imported({"VE/lib/ve.dll": "new", "VE/lib/z.dll": "new"})
	imported({"IBM/IBM/__init__.py": "new", "IBM/IBM/z.py": "new"}, name="IBM.zip")
	imported({"VE/common/c": "new"}, name="voice.zip")
	with monkeypatch.context() as broken:
		refuse(broken, workspace / "_import/1/new/VE/lib/z.dll", workspace / "_import/1/old/VE/lib/ve.dll")
		refuse(
			broken,
			workspace / "_import/2/new/IBM/IBM/z.py",
			workspace / "_import/2/old/IBM/IBM/__init__.py",
		)
		assert start() == ([("VE.zip", []), ("IBM.zip", []), ("voice.zip", [])], {"ve", "ibm"})
	assert start() == ([], set())
	assert not (workspace / "_import").exists()


def test_a_package_that_cannot_be_read_waits(imported, start, workspace, monkeypatch):
	# Otherwise old Python files in it could stay unnoticed.
	imported(PACKAGE)
	scandir = os.scandir

	def refuse_lang(path):
		if Path(path).name == "lang":
			raise PermissionError(errno.EACCES, "denied", str(path))
		return scandir(path)

	with monkeypatch.context() as denied:
		denied.setattr(os, "scandir", refuse_lang)
		assert start() == ([("VE.zip", [])], set())
	assert engine_files(workspace) == INSTALLED


def test_old_files_that_cannot_be_listed_are_never_deleted(imported, start, workspace, module, monkeypatch):
	imported(PACKAGE)
	scandir = os.scandir

	def refuse_old(path):
		if "old" in Path(path).parts and Path(path).name == "lib":
			raise PermissionError(errno.EACCES, "in use", str(path))
		return scandir(path)

	with monkeypatch.context() as broken:
		refuse(broken, workspace / "_import/1/new/VE/common/new.dat")
		broken.setattr(os, "scandir", refuse_old)
		assert start() == ([("VE.zip", [])], {"ve"})
	assert "old" in contents(workspace / "_import/1").values()
	assert start() == ([], set())
	assert contents(workspace) == UPDATED


def test_imports_are_put_in_place_in_their_order(imported, start, workspace):
	imported(PACKAGE)
	for number in range(2, 11):
		imported({"VE/voices/new.dat": str(number), f"VE/voices/{number}.dat": "new"}, name=f"{number}.zip")
	assert start() == ([], set())
	assert contents(workspace)["VE/voices/new.dat"] == "10"
	assert not (workspace / "_import").exists()


def test_an_import_waits_for_an_earlier_one_of_the_same_folder_only(
	imported,
	start,
	workspace,
	log,
	monkeypatch,
):
	imported(PACKAGE)
	imported({"ve/voices/new.dat": "new"}, name="voice.zip")
	imported({"IBM/IBM/__init__.py": "new"}, name="IBM.zip")
	with monkeypatch.context() as locked:
		refuse(locked, workspace / "VE/lib/ve.dll")
		assert start() == ([("VE.zip", []), ("voice.zip", [])], set())
	assert engine_files(workspace) == {**INSTALLED, "IBM/IBM/__init__.py": "new"}
	assert log.lines[1] == ("warning", "voice.zip waits for an earlier import.")

	assert start() == ([], set())
	assert (workspace / "ve/voices/new.dat").read_text(encoding="utf-8") == "new"


def test_an_engine_that_is_too_new_waits_and_the_log_says_so(imported, start, workspace, log):
	def refusal(root, files):
		assert contents(root) == PACKAGE and files == [Path(name) for name in PACKAGE]
		return [("Vocalizer", "7.3")]

	imported(PACKAGE)
	for _start in range(2):
		log.lines.clear()
		assert start(refusal) == ([("VE.zip", [("Vocalizer", "7.3")])], set())
		assert log.lines == [
			("warning", "VE.zip is not put in place: Vocalizer needs WorldVoice 7.3 or later."),
		]
	assert engine_files(workspace) == INSTALLED
	assert start() == ([], set())


def test_an_import_already_begun_is_finished_whatever_version_it_needs(
	imported,
	start,
	workspace,
	monkeypatch,
):
	# WorldVoice was downgraded in between. Discovery refuses the finished engine and says why.
	imported(PACKAGE)
	with monkeypatch.context() as interrupted:
		interrupt_after(interrupted, "VE/lib/ve.dll")
		with pytest.raises(PowerLoss):
			start()
	assert start(lambda root, files: pytest.fail("asked")) == ([], set())
	assert contents(workspace) == UPDATED


def test_nothing_is_changed_when_nvda_may_not_write(imported, start, workspace):
	imported(PACKAGE)
	write(workspace, {"_import/5/new/VE/half": "x"})
	before = contents(workspace)
	assert start(writable=False) == ([("VE.zip", [])], set())
	assert contents(workspace) == before


def test_leftovers_are_deleted_and_never_put_in_place(imported, start, workspace, log):
	write(
		workspace,
		{
			"_import/1/new/VE/VE/__init__.py": "unfinished",
			"_import/2/old/VE/lib/ve.dll": "x",
			"_import/a/b": "x",
		},
	)
	assert start() == ([], set())
	assert contents(workspace) == {**INSTALLED, "_import/a/b": "x"}
	assert log.lines == [
		("info", f"{workspace / '_import' / number} is not a complete import and is deleted.")
		for number in "12"
	]


def test_leftovers_that_cannot_be_deleted_do_no_harm(imported, start, workspace, log, monkeypatch):
	def held_by_a_program(path, **options):
		raise PermissionError(errno.EACCES, "in use", str(path))

	with monkeypatch.context() as held:
		# shutil.rmtree deletes files with it.
		held.setattr(os, "unlink", held_by_a_program)
		imported(PACKAGE)
		assert start() == ([], set())
		assert numbers(workspace) == ["1"]
		imported({"VE/lib/ve.dll": "newer"})
		assert numbers(workspace) == ["1", "2"]
		assert start() == ([], set())
		assert start() == ([], set())
		assert engine_files(workspace) == {**UPDATED, "VE/lib/ve.dll": "newer"}
	start()
	assert not (workspace / "_import").exists()


# An import that can never be put in place: its list is damaged, or an unpacked file is gone


DAMAGED_LISTS = [
	"",
	"\0" * 40,
	'{"archive": "VE.zip", "fi',
	"[]",
	"{}",
	'{"archive": "VE.zip"}',
	'{"archive": "VE.zip", "files": [1]}',
	'{"archive": "VE.zip", "files": "VE/VE/__init__.py"}',
]


@pytest.mark.parametrize("text", DAMAGED_LISTS)
def test_an_import_with_a_damaged_list_waits_until_the_file_is_imported_again(
	imported,
	start,
	workspace,
	log,
	text,
):
	# The newer archive does not contain everything that the older one did.
	imported({**PACKAGE, "VE/voices/extra.dat": "new"})
	(workspace / "_import/1/files.json").write_text(text, encoding="utf-8")
	for _start in range(2):
		log.lines.clear()
		assert start() == ([("VE", [])], set())  # its own name is lost with the list
		assert engine_files(workspace) == INSTALLED
		((level, message),) = log.lines
		assert level == "warning"
		assert message.startswith("VE has to be imported again: files.json is missing or damaged: ")

	imported(PACKAGE)
	assert start() == ([], set())
	assert contents(workspace) == UPDATED


def test_a_list_that_is_no_text_is_damaged_too(imported, start, workspace, log):
	# Python has another error for bytes that are no UTF-8 than for text that is no JSON.
	imported(PACKAGE)
	(workspace / "_import/1/files.json").write_bytes(b"\xff\xfe")
	assert start() == ([("VE", [])], set())
	((level, message),) = log.lines
	assert level == "warning"
	assert message.startswith("VE has to be imported again: files.json is missing or damaged: ")

	imported(PACKAGE)
	assert start() == ([], set())
	assert contents(workspace) == UPDATED


def test_a_list_that_is_only_in_use_keeps_its_import(imported, start, workspace, monkeypatch):
	imported(PACKAGE)
	imported({"VE/lib/ve.dll": "newer"})
	real = io.open

	def in_use(file, *args, **options):
		if Path(str(file)) == workspace / "_import/1/files.json":
			raise PermissionError(errno.EACCES, "in use", str(file))
		return real(file, *args, **options)

	with monkeypatch.context() as held:
		held.setattr(io, "open", in_use)
		waiting, unfinished = start()
		assert (len(waiting), unfinished) == (2, set())
	assert engine_files(workspace) == INSTALLED
	assert start() == ([], set())
	assert contents(workspace) == {**UPDATED, "VE/lib/ve.dll": "newer"}


@pytest.mark.parametrize("lost", ["file", "folder"])
def test_a_lost_unpacked_file_never_blocks_a_later_import(imported, start, workspace, log, lost):
	imported({**PACKAGE, "VE/voices/extra.dat": "new"})
	imported({"IBM/IBM/__init__.py": "new"}, name="IBM.zip")
	if lost == "file":
		(workspace / "_import/1/new/VE/common/new.dat").unlink()
	else:
		shutil.rmtree(workspace / "_import/1/new/VE/common")
	assert start() == ([("VE.zip", [])], set())
	assert engine_files(workspace) == {**INSTALLED, "IBM/IBM/__init__.py": "new"}
	assert not (workspace / "_import/1/old").exists()
	assert "VE.zip has to be imported again: " in log.text("warning")
	assert "new.dat" in log.text("warning")

	# Importing something else does not hide that VE.zip is missing.
	imported({"IBM/IBM/__init__.py": "newer"}, name="IBM.zip")
	assert start() == ([("VE.zip", [])], set())

	imported(PACKAGE)
	assert start() == ([], set())
	assert contents(workspace) == {**UPDATED, "IBM/IBM/__init__.py": "newer"}


def test_what_waits_behind_a_damaged_import_stays_there(imported, start, workspace):
	# The data belongs to the new package. Over the old one it would make the mixture again.
	imported(PACKAGE)
	imported({"VE/lib/ve.dll": "newer"}, name="data.zip")
	(workspace / "_import/1/files.json").write_text("", encoding="utf-8")
	assert start() == ([("VE", []), ("data.zip", [])], set())
	imported({"VE/lib/ve.dll": "newest"}, name="data.zip")
	assert start() == ([("VE", []), ("data.zip", [])], set())
	assert engine_files(workspace) == INSTALLED

	imported(PACKAGE)
	assert start() == ([], set())
	assert contents(workspace) == UPDATED


def test_damaged_data_is_only_replaced_by_the_same_data(imported, start, workspace):
	imported({"VE/lib/ve.dll": "new", "VE/lib/b.dll": "new"}, name="data.zip")
	(workspace / "_import/1/files.json").write_text("", encoding="utf-8")
	imported({"VE/VE/__init__.py": "new"})
	assert numbers(workspace) == ["1", "2"]
	imported({"VE/lib/ve.dll": "new", "VE/lib/b.dll": "new"}, name="data.zip")
	assert numbers(workspace) == ["2", "3"]


def test_a_package_replaces_no_damaged_import_with_another_engine_in_it(imported, start, workspace):
	imported({**PACKAGE, "IBM/IBM/__init__.py": "new"})
	(workspace / "_import/1/files.json").write_text("", encoding="utf-8")
	imported(PACKAGE)
	assert numbers(workspace) == ["1", "2"]
	assert start() == ([("IBM, VE", []), ("VE.zip", [])], set())


@pytest.mark.usefixtures("half_in_place")
def test_old_files_that_cannot_be_listed_hold_back_a_later_import(imported, start, workspace, monkeypatch):
	# Put in place now, the later import would be overwritten by them.
	(workspace / "_import/1/files.json").unlink()
	imported(PACKAGE)
	scandir = os.scandir

	def refuse_old(path):
		if "old" in Path(path).parts:
			raise PermissionError(errno.EACCES, "in use", str(path))
		return scandir(path)

	with monkeypatch.context() as broken:
		broken.setattr(os, "scandir", refuse_old)
		assert start() == ([("VE", []), ("VE.zip", [])], {"ve"})
	assert "old" in contents(workspace / "_import/1/old").values()
	assert start() == ([("VE", []), ("VE.zip", [])], set())
	imported(PACKAGE)
	assert start() == ([], set())
	assert contents(workspace) == UPDATED


@pytest.mark.usefixtures("half_in_place")
def test_the_old_engine_comes_back_without_the_folder_of_the_new_one(start, workspace, monkeypatch):
	(workspace / "_import/1/files.json").write_text("", encoding="utf-8")
	shutil.rmtree(workspace / "_import/1/new")
	with monkeypatch.context() as locked:
		refuse(locked, workspace / "_import/1/old/VE/lib/ve.dll")
		assert start() == ([("VE", [])], {"ve"})
	assert start() == ([("VE", [])], set())
	assert engine_files(workspace) == {**INSTALLED, "VE/VE/lang.py": "new"}


def test_an_import_without_any_files_is_a_leftover(imported, start, workspace):
	imported(PACKAGE)
	shutil.rmtree(workspace / "_import/1/new")
	assert start() == ([], set())
	assert not (workspace / "_import").exists()


@pytest.fixture
def half_in_place(imported, start, workspace, monkeypatch):
	"""An import that lost the power half way: ve.dll and the package are new, new.dat still waits."""
	imported({name: PACKAGE[name] for name in sorted(PACKAGE, key=lambda name: "new.dat" in name)})
	with monkeypatch.context() as interrupted:
		interrupt_after(interrupted, "VE/lib/ve.dll")
		with pytest.raises(PowerLoss):
			start()
	assert "mine" not in contents(workspace / "_import/1/old").values()
	assert contents(workspace / "_import/1/new") == {"VE/common/new.dat": "new"}


# None: the list is gone altogether.
@pytest.mark.parametrize("text", [None, "", "[]"])
@pytest.mark.usefixtures("half_in_place")
def test_the_old_engine_comes_back_when_the_list_of_a_half_placed_import_is_damaged(
	imported,
	start,
	workspace,
	log,
	monkeypatch,
	text,
):
	path = workspace / "_import/1/files.json"
	path.unlink()
	if text is not None:
		path.write_text(text, encoding="utf-8")
	# On a secure screen nothing may be written, so the engine cannot be used.
	assert start(writable=False) == ([("VE", [])], {"ve"})
	# As long as an old file is held, too. A later import waits, because the old files would follow it.
	imported({"VE/voices/more.dat": "new"}, name="voice.zip")
	with monkeypatch.context() as locked:
		refuse(locked, workspace / "_import/1/old/VE/lib/ve.dll")
		assert start() == ([("VE", []), ("voice.zip", [])], {"ve"})
	assert "old" in contents(workspace / "_import/1/old").values()

	for _start in range(2):
		assert start() == ([("VE", []), ("voice.zip", [])], set())
	# lang.py replaced nothing, so nothing tells that it is new. The old folder lang goes before it.
	assert engine_files(workspace) == {**INSTALLED, "VE/VE/lang.py": "new"}
	assert not (workspace / "_import/1/old").exists()
	assert contents(workspace / "_import/1/new") == {
		name: text for name, text in PACKAGE.items() if name != "VE/VE/lang.py"
	}

	imported(PACKAGE)
	assert start() == ([], set())
	assert contents(workspace) == {**UPDATED, "VE/voices/more.dat": "new"}


@pytest.mark.parametrize("function", ["listdir", "scandir"])
def test_an_unreadable_folder_raises_nothing(imported, start, workspace, log, monkeypatch, function):
	"""scandir fails late, when only a later start can go on; listdir before the first move."""
	imported(PACKAGE)
	real = getattr(os, function)

	def run(path="."):
		if "_import" in Path(path).parts:
			raise PermissionError(errno.EACCES, "denied", str(path))
		return real(path)

	monkeypatch.setattr(os, function, run)
	_waiting, unfinished = start()
	assert unfinished == ({"ve"} if function == "scandir" else set())
	if function == "listdir":
		assert log.text("warning").startswith("Could not look for imported files: [Errno 13] denied: ")
	assert unfinished or engine_files(workspace) == INSTALLED
	monkeypatch.undo()
	start()
	assert contents(workspace) == UPDATED


def test_an_import_whose_list_cannot_be_looked_at_is_not_taken_for_a_leftover(
	imported,
	start,
	workspace,
	monkeypatch,
):
	imported(PACKAGE)
	before = contents(workspace)
	with monkeypatch.context() as denied:
		for operation in ("stat", "lstat"):
			refuse(denied, workspace / "_import/1/files.json", operation=operation)
		waiting, _unfinished = start()
	assert len(waiting) == 1
	assert contents(workspace) == before
	assert start() == ([], set())


def test_no_workspace_is_no_import(module, tmp_path, log):
	assert module.place_imports(tmp_path / "missing", lambda root, files: [], log) == ([], set())
	assert log.lines == []
