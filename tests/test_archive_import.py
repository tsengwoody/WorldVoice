"""File Import: unpacking an archive aside, and putting it in place at the next start.

Windows refuses to rename or delete a file in use; here chosen paths are refused by patched os
functions, because Linux has no such locks. The search over every possible interruption is in
test_archive_import_interruptions.py.
"""

import errno
import json
import os
import zipfile
from pathlib import Path

import pytest
from addon_loader import WORLDVOICE, load_source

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


@pytest.fixture(autouse=True)
def no_flushing(monkeypatch):
	# Flushing each small file would take most of the time of these tests.
	monkeypatch.setattr(os, "fsync", lambda handle: None)


@pytest.fixture
def module():
	# Not registered, as in installTasks.py, which loads the file by its path.
	return load_source(
		None,
		"worldvoice_archive_import_test",
		WORLDVOICE / "engineRegistry/archive_import.py",
		register=False,
	)


@pytest.fixture
def workspace(tmp_path):
	return write(tmp_path / "WorldVoice-workspace", INSTALLED)


class Log:
	def __init__(self):
		self.lines = []

	def __getattr__(self, level):
		return lambda message, *args: self.lines.append((level, message % args))

	def text(self, level):
		return "\n".join(line for name, line in self.lines if name == level)


def write(root, files):
	for name, text in files.items():
		path = root / name
		path.parent.mkdir(parents=True, exist_ok=True)
		path.write_text(text, encoding="utf-8")
	return root


def contents(root):
	return {
		path.relative_to(root).as_posix(): path.read_text(encoding="utf-8")
		for path in root.rglob("*")
		if path.is_file()
	}


def engines(workspace):
	"""What discovery and the engines see: everything but the imports."""
	return {name: text for name, text in contents(workspace).items() if not name.startswith("_import/")}


def numbers(workspace):
	return (
		sorted(path.name for path in (workspace / "_import").iterdir())
		if (workspace / "_import").exists()
		else []
	)


def listed(workspace, number):
	return json.loads((workspace / "_import" / str(number) / "files.json").read_text(encoding="utf-8"))


def make_zip(path, files):
	with zipfile.ZipFile(path, "w") as archive:
		for name, text in files.items():
			archive.writestr(name, text)
	return path


@pytest.fixture
def imported(module, workspace, tmp_path):
	"""Import files as an archive of that name; returns what unpack returns."""

	def run(files, name="VE.zip", **options):
		return module.unpack(make_zip(tmp_path / name, files), workspace, **options)

	return run


# Unpacking


def test_an_import_is_unpacked_aside_and_changes_no_engine(imported, workspace):
	assert imported(PACKAGE) == []

	assert engines(workspace) == INSTALLED
	assert contents(workspace / "_import/1/new") == PACKAGE
	assert listed(workspace, 1) == {"archive": "VE.zip", "files": list(PACKAGE)}
	assert sorted(path.name for path in (workspace / "_import/1").iterdir()) == ["files.json", "new"]


def test_a_missing_workspace_is_made(module, tmp_path):
	module.unpack(make_zip(tmp_path / "VE.zip", PACKAGE), str(tmp_path / "config/workspace"))
	assert contents(tmp_path / "config/workspace/_import/1/new") == PACKAGE


def test_every_file_is_on_the_disk_before_the_list_names_it(imported, workspace, monkeypatch):
	flushed = []
	fsync, replace = os.fsync, os.replace

	def record_fsync(handle):
		flushed.append(Path(os.readlink(f"/proc/self/fd/{handle}")).name)
		fsync(handle)

	def record_replace(source, target):
		flushed.append(("renamed to", Path(target).name))
		replace(source, target)

	monkeypatch.setattr(os, "fsync", record_fsync)
	monkeypatch.setattr(os, "replace", record_replace)
	imported(PACKAGE)
	assert flushed == [
		"__init__.py",
		"lang.py",
		"ve.dll",
		"new.dat",
		"files.part",
		("renamed to", "files.json"),
	]


def test_member_names_cannot_leave_the_import(imported, workspace, tmp_path):
	before = {path for path in tmp_path.rglob("*") if workspace not in path.parents}
	imported({"../../up.txt": "1", "/root/abs.txt": "2", "VE/../VE/VE/dots.py": "3", "VE/empty/": ""})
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


@pytest.mark.parametrize("folder", ["_import", "_IMPORT"])
def test_an_import_inside_an_archive_is_left_out(imported, workspace, folder):
	# A zip file of somebody's whole workspace.
	imported({f"{folder}/7/files.json": "{}", "VE/VE/__init__.py": "new"})
	assert listed(workspace, 1)["files"] == ["VE/VE/__init__.py"]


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


@pytest.mark.parametrize("name", ["ve.dll", "files.part"])
def test_a_full_disk_leaves_nothing(imported, workspace, monkeypatch, name):
	fsync = os.fsync

	def full(handle):
		if os.readlink(f"/proc/self/fd/{handle}").endswith(name):
			raise OSError(errno.ENOSPC, "No space left on device")
		fsync(handle)

	monkeypatch.setattr(os, "fsync", full)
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
		({"IBM/IBM/__init__.py": "x"}, PACKAGE, ["1", "2"]),
	],
)
def test_an_earlier_import_goes_when_the_new_one_covers_it(imported, workspace, first, second, left):
	imported(first)
	imported(second)
	assert numbers(workspace) == left


def test_an_earlier_import_that_is_half_in_place_is_never_dropped(imported, workspace):
	imported(PACKAGE)
	(workspace / "_import/1/old").mkdir()
	imported(PACKAGE)
	assert numbers(workspace) == ["1", "2"]


def test_trouble_with_an_earlier_import_does_not_fail_the_new_one(imported, workspace, monkeypatch):
	write(workspace / "_import", {"1/files.json": "no json", "2/files.json": "[]"})
	imported(PACKAGE)
	remove = os.remove

	def refuse(path, **options):
		if Path(path).name == "files.json":
			raise PermissionError(errno.EACCES, "in use", str(path))
		remove(path, **options)

	monkeypatch.setattr(os, "remove", refuse)
	assert imported(PACKAGE) == []
	assert numbers(workspace) == ["1", "2", "3", "4"]
	assert listed(workspace, 3) == listed(workspace, 4)
