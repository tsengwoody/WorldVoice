"""engineRegistry/archive_import.py on real files, and the pieces its tests share."""

import os
import subprocess
import zipfile

from addon_loader import WORLDVOICE, load_source


def load_archive_import(monkeypatch):
	"""The module, without the waits for a file in use and without flushing, which is slow."""
	# Not registered, as in installTasks.py, which loads the file by its path.
	module = load_source(
		None,
		"worldvoice_archive_import_test",
		WORLDVOICE / "engineRegistry/archive_import.py",
		register=False,
	)
	monkeypatch.setattr(module, "WAIT", 0)
	monkeypatch.setattr(os, "fsync", lambda handle: None)
	return module


class Log:
	def __init__(self):
		self.lines = []
		# The messages logged with the traceback of an exception.
		self.traced = []

	def __getattr__(self, level):
		def write(message, *args, exc_info=False):
			self.lines.append((level, message % args))
			if exc_info:
				self.traced.append(message % args)

		return write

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


def engine_files(workspace):
	"""What discovery and the engines see: everything but the imports."""
	return {name: text for name, text in contents(workspace).items() if not name.startswith("_import/")}


def link_folder(link, folder):
	"""Make link lead to folder. Windows lets everybody make a junction, but not a symbolic link."""
	if os.name == "nt":
		command = ["cmd", "/c", "mklink", "/J", str(link), str(folder)]
		subprocess.run(command, check=True, capture_output=True)
	else:
		link.symlink_to(folder, target_is_directory=True)


def make_zip(path, files):
	with zipfile.ZipFile(path, "w") as archive:
		for name, text in files.items():
			archive.writestr(name, text)
	return path
