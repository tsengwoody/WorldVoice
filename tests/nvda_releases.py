"""Read NVDA releases from ref/nvda, run their synth drivers, and check host names on their source
(phase 51 §4.2, §5).

The engine harnesses (onecore_drain_harness.py, espeak_drain_harness.py, sapi5_drain_harness.py) run
the drivers of one release behind stand-ins for Windows and the rest of NVDA. A test names the
release; the others use the ref/nvda working tree, or the release in WORLDVOICE_NVDA_RELEASE. The
normal suite runs small checks on each release (test_engines_on_nvda_releases.py). When
ref/nvda gets a new release, run every test file that uses the harnesses on it, once:

	WORLDVOICE_NVDA_RELEASE=2025.3 python3 -m pytest -q tests/test_engine_segment_contract.py \
	  tests/test_espeak_segment_drain.py tests/test_espeak_variants.py tests/test_onecore_segment_drain.py \
	  tests/test_sapi5_segment_drain.py tests/test_nvda_ready.py tests/test_runtime_completion_policies.py \
	  tests/test_runtime_drain_integration.py tests/test_sapi5_old_nvda.py tests/test_set_voice_in_flight.py \
	  tests/test_wrapper_init_cleanup.py

The runtime check (runtime/hostNames.py) looks at the live NVDA module and class. The check here needs
no stand-ins, as static_missing builds the same view from a release's compiled source: a module name
exists when the module body stores it at top level (STORE_NAME, or STORE_GLOBAL for a name some
function declares `global`); a class name exists when the class body stores it or the code nested in
the body stores it as an attribute. It sees one class and one file, where
the live check sees the whole MRO, so the static view is the stricter one, with two exceptions:

- a module name bound only inside `if` or `try` (a platform check, `except ImportError`) counts
  here even when that branch does not run on the user's machine, where the live check misses it;
- the live check reads functions only one level below a class attribute (hostNames.py), so a
  method under a decorator that keeps no __wrapped__, under two wrapping decorators, or under
  staticmethod, classmethod or property over a wrapping decorator hides its stores from the live check, not
  from the compiled source.

The phase 51 review checked every release in RELEASES by hand: no name the wrappers list is bound
either way. A name added to a list later is not checked for this automatically.
"""

import ast
import dis
import functools
import importlib.util
import os
import subprocess
import sys
import warnings
from collections.abc import Iterable
from dataclasses import dataclass
from types import CodeType, ModuleType

import pytest
from addon_loader import REF, WORLDVOICE, load_source

NVDA = REF / "nvda"
# One tag per NVDA feature release in the supported range, then the newest tag. Point releases
# never change the synth driver files (phase 51 spec §5). Add each new release here when ref/nvda
# is updated; a test fails while the newest feature release in ref/nvda's tags is not here.
RELEASES = (
	"2024.2",
	"2024.3",
	"2024.4",
	"2025.1",
	"2025.2",
	"2025.3",
	"2026.1",
	"2026.2",
	"2026.3beta6",
)
WORKING_TREE = "working-tree"
# The version whose drivers the engine harnesses run when a test names none.
DEFAULT_RELEASE = os.environ.get("WORLDVOICE_NVDA_RELEASE") or WORKING_TREE
# The first NVDA release with every name the engine lists (phase 51 spec §1.1). SAPI5's wrapper is
# built on the request-queue worker NVDA 2025.3 introduced: on older NVDA, Voice.ready() uses
# NVDA's own SAPI5 driver instead (tests/test_sapi5_old_nvda.py).
FIRST_COMPLETE = {"Espeak": "2024.2", "SAPI5": "2025.3", "OneCore": "2024.2"}

host_names = load_source(None, "hostNames_for_releases", WORLDVOICE / "runtime/hostNames.py", register=False)


@functools.cache
def nvda_file(version: str, path: str) -> str | None:
	"""source/<path> of NVDA release <version>, or of the ref/nvda working tree; None without one."""
	if version == WORKING_TREE:
		file = NVDA / "source" / path
		return file.read_text(encoding="utf-8") if file.is_file() else None
	result = subprocess.run(
		["git", "-C", str(NVDA), "show", f"release-{version}:source/{path}"],
		capture_output=True,
		text=True,
		encoding="utf-8",
		check=False,
	)
	return result.stdout if result.returncode == 0 else None


def release_source(version: str, file: str) -> str:
	"""synthDrivers/<file> of NVDA release <version>, or of the ref/nvda working tree."""
	source = nvda_file(version, f"synthDrivers/{file}")
	if source is None:
		pytest.fail(
			f"ref/nvda has no release-{version} (or no {file} in it). The NVDA-name "
			"check covers every supported NVDA release; fetch NVDA's release tags with "
			"`git -C ref/nvda fetch --tags` or use a full clone.",
		)
	return source


def wrapper_releases(engine: str) -> tuple[str, ...]:
	"""The releases on which WorldVoice's wrapper of *engine* runs."""
	return RELEASES[RELEASES.index(FIRST_COMPLETE[engine]) :]


def load_release_driver(monkeypatch, name: str, version: str) -> ModuleType:
	"""Run synthDrivers/<name>.py of NVDA <version> as the module synthDrivers.<name>."""
	module_name = f"synthDrivers.{name}"
	if version == WORKING_TREE:
		return load_source(monkeypatch, module_name, NVDA / f"source/synthDrivers/{name}.py")
	code = _compiled(release_source(version, f"{name}.py"), f"release-{version}/synthDrivers/{name}.py")
	# The spec gives the module its package, for relative imports; the source has no file of its own.
	module = importlib.util.module_from_spec(importlib.util.spec_from_loader(module_name, None))
	monkeypatch.setitem(sys.modules, module_name, module)
	exec(code, module.__dict__)  # noqa: S102 - NVDA's own source
	return module


def _stored_names(code: CodeType, opnames=frozenset({"STORE_NAME"})) -> set[str]:
	return {instruction.argval for instruction in dis.get_instructions(code) if instruction.opname in opnames}


def _compiled(source: str, label: str) -> CodeType:
	with warnings.catch_warnings():
		# Old sources may hold escapes a newer Python warns about.
		warnings.simplefilter("ignore", SyntaxWarning)
		return compile(source, label, "exec")


def _module_bound(code: CodeType) -> set[str]:
	"""The names the module's body binds."""
	# A name a function declares `global` is stored with STORE_GLOBAL at module level too (NVDA's
	# _espeak.py: player, isSpeaking and others); a module-level `global` statement does the same.
	return _stored_names(code, frozenset({"STORE_NAME", "STORE_GLOBAL"}))


def has_import(version: str, module: str, name: str | None) -> bool:
	"""Whether NVDA <version> has the module and, unless it is None, the name in it: one its body
	binds (static view) or a module of the package. NVDA's `import *` lines are not followed."""

	def source_of(dotted: str) -> str | None:
		path = dotted.replace(".", "/")
		package = nvda_file(version, f"{path}/__init__.py")
		return package if package is not None else nvda_file(version, f"{path}.py")

	source = source_of(module)
	if source is None or name is None:
		return source is not None
	return name in _module_bound(_compiled(source, module)) or source_of(f"{module}.{name}") is not None


def static_missing(
	source: str,
	module_label: str,
	class_name: str,
	class_label: str,
	*,
	module_names: Iterable[str],
	class_names: Iterable[str],
) -> tuple[str, ...]:
	"""The listed names source lacks, in missing_host_names' format."""
	module_code = _compiled(source, module_label)
	module_bound = _module_bound(module_code)
	class_bound = set()
	for const in module_code.co_consts:
		if isinstance(const, CodeType) and const.co_name == class_name:
			class_bound |= _stored_names(const) | host_names.stored_attribute_names(const)
	missing = [f"{module_label}.{name}" for name in module_names if name not in module_bound]
	missing += [f"{class_label}.{name}" for name in class_names if name not in class_bound]
	return tuple(sorted(missing))


@dataclass(frozen=True)
class EngineNames:
	"""Where one wrapper's NVDA names live: its port, NVDA's module and NVDA's synth class."""

	port: str
	module_file: str
	module_label: str
	class_file: str
	class_name: str
	class_label: str


ENGINES = {
	"Espeak": EngineNames(
		"_EspeakPort",
		"_espeak.py",
		"synthDrivers._espeak",
		"espeak.py",
		"SynthDriver",
		"synthDrivers.espeak.SynthDriver",
	),
	"SAPI5": EngineNames(
		"_Sapi5HostNames",
		"sapi5.py",
		"synthDrivers.sapi5",
		"sapi5.py",
		"SynthDriver",
		"synthDrivers.sapi5.SynthDriver",
	),
	"OneCore": EngineNames(
		"_OneCoreHostNames",
		"oneCore.py",
		"synthDrivers.oneCore",
		"oneCore.py",
		"OneCoreSynthDriver",
		"synthDrivers.oneCore.OneCoreSynthDriver",
	),
}


@functools.cache
def port_names(engine: str) -> tuple[frozenset[str], frozenset[str]]:
	"""(module names, class names) the wrapper's port lists, read from its source."""
	tree = ast.parse((WORLDVOICE / "driver" / engine / "__init__.py").read_text(encoding="utf-8"))
	port = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == ENGINES[engine].port)
	constants = {}
	for node in port.body:
		if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
			args = node.value.args
			constants[node.targets[0].id] = frozenset(ast.literal_eval(args[0]) if args else ())
	return (
		constants["NVDA_MODULE_NAMES"],
		constants["NVDA_PRIVATES"] | constants["NVDA_OVERRIDES"],
	)


def release_missing(engine: str, version: str) -> tuple[str, ...]:
	"""The engine's listed names that NVDA <version> lacks (static view)."""
	names = ENGINES[engine]
	module_names, class_names = port_names(engine)
	missing = static_missing(
		release_source(version, names.module_file),
		names.module_label,
		"",
		"",
		module_names=module_names,
		class_names=(),
	)
	missing += static_missing(
		release_source(version, names.class_file),
		"",
		names.class_name,
		names.class_label,
		module_names=(),
		class_names=class_names,
	)
	return tuple(sorted(missing))
