"""An import interrupted at any step, any number of times, never leaves an engine that is mixed.

What a start of NVDA does depends only on the files on the disk. So the search takes each state of
the disk that an interrupted start can leave, and interrupts a start there at each of its steps,
until no new state turns up. In each state it also damages the lists of the imports.

The test suite searches with a small package and two kinds of trouble, in some seconds. With the
environment variable ARCHIVE_IMPORT_SEARCH=full there are two more kinds, and a second search with a
larger package, data and two imports (about a minute).
"""

import errno
import os
import shutil

import pytest
from archive_import_harness import Log, engine_files, load_archive_import, make_zip, write

SMALL = (
	{"VE/VE/__init__.py": "old", "VE/VE/a/__init__.py": "old", "VE/VE/user.dic": "mine"},
	[{"VE/VE/__init__.py": "new", "VE/VE/a.py": "new"}],
)
FULL = (
	{
		"VE/VE/__init__.py": "old",
		"VE/VE/gone.py": "old",
		"VE/VE/lang/__init__.py": "old",
		"VE/VE/user.dic": "mine",
		"VE/lib/ve.dll": "old",
		"VE/voices/big.dat": "mine",
		"IBM/ECI.INI": "mine",
	},
	[
		{
			"VE/VE/__init__.py": "new",
			"VE/VE/lang.py": "new",
			"VE/lib/ve.dll": "new",
			"VE/common/new.dat": "new",
		},
		{"VE/lib/ve.dll": "newest", "VE/voices/more.dat": "newest"},
	],
)
# Every change on the disk that the module makes, by itself or through shutil.rmtree and pathlib.
OPERATIONS = ("replace", "remove", "unlink", "rmdir", "mkdir")


class PowerLoss(BaseException):
	pass


# (what goes wrong, whether everything after it goes wrong too)
TROUBLES = {
	"power loss": (PowerLoss(), False),
	"in use from now on": (PermissionError(errno.EACCES, "in use"), True),
}
SEARCHES = [SMALL]
if os.environ.get("ARCHIVE_IMPORT_SEARCH") == "full":
	SEARCHES.append(FULL)
	TROUBLES["one error"] = (OSError(errno.EIO, "error"), False)
	TROUBLES["errors from now on"] = (OSError(errno.EIO, "error"), True)


class Interrupted:
	"""Patches os so that the change with the given number, from 1, goes wrong."""

	def __init__(self, monkeypatch, number, trouble):
		self.patch, self.number, (self.error, self.lasting) = monkeypatch, number, TROUBLES[trouble]
		self.changes = 0

	def __enter__(self):
		self.context = self.patch.context()
		patch = self.context.__enter__()
		for name in OPERATIONS:
			patch.setattr(os, name, self.wrap(getattr(os, name)))
		return self

	def __exit__(self, *error):
		return self.context.__exit__(*error)

	def wrap(self, operation):
		def run(*args, **options):
			self.changes += 1
			if self.changes == self.number or (self.lasting and self.changes > self.number):
				raise self.error
			return operation(*args, **options)

		return run


def snapshot(root):
	"""The files with their content, and the folders."""
	return frozenset(
		(path.relative_to(root).as_posix(), path.read_text(encoding="utf-8") if path.is_file() else None)
		for path in root.rglob("*")
	)


def restore(root, state):
	shutil.rmtree(root, ignore_errors=True)
	root.mkdir()
	for name, text in sorted(state, key=lambda entry: entry[0]):
		if text is None:
			(root / name).mkdir()
		else:
			(root / name).write_text(text, encoding="utf-8")


def updated(files, archive):
	"""files after the import of archive has been put in place."""
	package = "VE/VE/__init__.py" in archive
	kept = {
		name: text
		for name, text in files.items()
		if not (package and name.startswith("VE/VE/") and name.endswith(".py"))
	}
	return {**kept, **archive}


@pytest.fixture
def module(monkeypatch):
	module = load_archive_import(monkeypatch)
	monkeypatch.setattr(module, "ATTEMPTS", 2)
	return module


@pytest.fixture(params=SEARCHES)
def search(request, module, tmp_path):
	installed, archives = request.param
	workspace = tmp_path / "workspace"
	write(workspace, installed)
	zips = [make_zip(tmp_path / f"{number}.zip", files) for number, files in enumerate(archives)]
	complete = [dict(installed)]
	for archive in archives:
		complete.append(updated(complete[-1], archive))
	return module, workspace, zips, complete


def test_putting_in_place_can_be_interrupted_anywhere(search, monkeypatch):
	module, workspace, zips, complete = search
	mine = sum(text == "mine" for text in complete[0].values())
	for path in zips:
		module.unpack(path, workspace)

	def start(writable=True):
		return module.place_imports(workspace, lambda root, files: [], Log(), writable)

	def check(unfinished, where):
		state = snapshot(workspace)
		assert engine_files(workspace) in complete or unfinished == {"ve"}, where
		assert sum(text == "mine" for _name, text in state) == mine, where
		return state

	known = {snapshot(workspace)}
	todo = list(known)
	starts = 0
	while todo:
		state = todo.pop()
		restore(workspace, state)
		# A secure screen changes nothing and must know as well what not to load.
		_waiting, unfinished = start(writable=False)
		assert check(unfinished, "not writable") == state
		# Whatever happened before, a start without trouble finishes everything.
		assert start() == ([], set())
		assert engine_files(workspace) == complete[-1]
		assert not (workspace / "_import").exists()
		check_damaged_lists(module, workspace, zips, complete, state)
		for trouble in TROUBLES:
			number, reached = 0, None
			while True:
				number += 1
				if reached != state:
					restore(workspace, state)
				with Interrupted(monkeypatch, number, trouble) as interrupted:
					try:
						_waiting, unfinished = start()
					except PowerLoss:
						unfinished = {"ve"}  # nothing is loaded after it; the next start is what counts
				starts += 1
				reached = check(unfinished, (trouble, number, sorted(state, key=str)))
				if reached not in known:
					known.add(reached)
					todo.append(reached)
				if interrupted.changes < number:
					break
	assert len(known) > 10
	print(f"{len(known)} states, {starts} starts")


def check_damaged_lists(module, workspace, zips, complete, state):
	"""In this state of the disk, whichever list gets damaged or lost: importing again repairs all."""
	mine = {item for item in complete[0].items() if item[1] == "mine"}
	for name in [name for name, _text in state if name.endswith("/files.json")]:
		for text in ("", None):
			restore(workspace, state)
			(workspace / name).unlink()
			if text is not None:
				(workspace / name).write_text(text, encoding="utf-8")
			_waiting, unfinished = module.place_imports(workspace, lambda root, files: [], Log())
			files = engine_files(workspace).items()
			assert unfinished == set(), (name, text)
			old = name.replace("files.json", "old/")
			if text is not None or any(path.startswith(old) and content for path, content in state):
				# Every file of one version is there, perhaps with new files that replaced nothing.
				assert any(version.items() <= files for version in complete), (name, text, files)
			# else it looks like an unpacking that was interrupted, so it never was an import.
			assert mine <= files
			for path in zips:
				module.unpack(path, workspace)
			assert module.place_imports(workspace, lambda root, files: [], Log()) == ([], set())
			assert engine_files(workspace) == complete[-1], (name, text)


def test_unpacking_can_be_interrupted_anywhere(search, monkeypatch):
	module, workspace, zips, complete = search
	module.unpack(zips[0], workspace)
	before = snapshot(workspace)
	for trouble in TROUBLES:
		number = 0
		while True:
			number += 1
			restore(workspace, before)
			failed = None
			with Interrupted(monkeypatch, number, trouble) as interrupted:
				try:
					module.unpack(zips[-1], workspace)
				except (PowerLoss, OSError) as error:
					failed = error
			assert engine_files(workspace) == complete[0]
			if isinstance(failed, OSError) and not interrupted.lasting:
				assert snapshot(workspace) == before
			assert module.place_imports(workspace, lambda root, files: [], Log()) == ([], set())
			# An import that failed is not there; the earlier one always is.
			files = engine_files(workspace)
			assert files == complete[-1] or (failed is not None and files == complete[1])
			assert not (workspace / "_import").exists()
			if interrupted.changes < number:
				break
