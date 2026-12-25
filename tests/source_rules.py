"""What tests read from the source of the add-on and of an engine package."""

import ast
import re
from collections.abc import Iterable
from pathlib import Path

from addon_loader import ADDON

# Rules over many modules take them as {path below addon/: file}, so that a package kept elsewhere can be
# checked under the path it has in the add-on.
Files = dict[str, Path]

SYNTH = "synthDrivers/WorldVoice/"
# Packages that may lie in driver/ of a local checkout; WorldVoice-engines tests them.
UNTRACKED_ENGINES = frozenset({"Neural"})


def addon_files() -> Files:
	"""Every module of the add-on."""
	return {path.relative_to(ADDON).as_posix(): path for path in sorted(ADDON.rglob("*.py"))}


def without_vendored(files: Files) -> Files:
	"""files without NVDA's sonic and the engines' inner drivers, which WorldVoice did not write."""
	return {
		name: path
		for name, path in files.items()
		if not name.startswith(SYNTH + "driver/sonic/") and not re.match(SYNTH + "driver/[^/]+/driver/", name)
	}


def without_engines(files: Files, engines: Iterable[str]) -> Files:
	"""files without the packages of engines."""
	left_out = tuple(f"{SYNTH}driver/{engine}/" for engine in engines)
	return {name: path for name, path in files.items() if not name.startswith(left_out)}


def class_constant(tree, class_name, constant):
	node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name)
	assign = next(
		n
		for n in node.body
		if isinstance(n, ast.Assign) and any(getattr(t, "id", None) == constant for t in n.targets)
	)
	return set(ast.literal_eval(assign.value.args[0])) if assign.value.args else set()


def own_names(tree):
	own = set()
	for node in tree.body:
		if isinstance(node, ast.ClassDef):
			for item in node.body:
				if isinstance(item, ast.FunctionDef):
					own.add(item.name)
					if item.name == "__init__":
						own |= {
							n.attr
							for n in ast.walk(item)
							if isinstance(n, ast.Attribute)
							and isinstance(n.ctx, ast.Store)
							and isinstance(n.value, ast.Name)
							and n.value.id == "self"
						}
	return own
