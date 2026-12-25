"""SegmentLifecycle is internal to SegmentHost; engine wrappers use only the host."""

import ast

from source_rules import SYNTH, addon_files

LIFECYCLE_MODULES = ("_segmentLifecycle", "segmentLifecycle")


def _imported_modules(path):
	tree = ast.parse(path.read_text(encoding="utf-8"))
	for node in ast.walk(tree):
		if isinstance(node, ast.ImportFrom):
			if node.module:
				yield node.module
			yield from (alias.name for alias in node.names)
		elif isinstance(node, ast.Import):
			yield from (alias.name for alias in node.names)


def lifecycle_importers(files):
	"""The modules that import SegmentLifecycle's module."""
	return [
		name
		for name, path in files.items()
		if any(module.split(".")[-1] in LIFECYCLE_MODULES for module in _imported_modules(path))
	]


def test_only_the_segment_host_imports_the_lifecycle():
	assert lifecycle_importers(addon_files()) == [SYNTH + "runtime/segmentHost.py"]
