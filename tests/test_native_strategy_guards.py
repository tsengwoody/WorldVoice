"""Every engine strategy is a NativeStrategy, and the host never probes for hooks."""

import ast
import re
from pathlib import Path

import pytest
from addon_loader import REF
from engine_source_contract import *
from engine_source_contract import EngineSource, barrier_imports, lease_bypasses
from source_rules import class_constant, own_names

ROOT = Path(__file__).resolve().parents[1] / "addon/synthDrivers/WorldVoice"
# Packages under driver/ that are not engine wrappers.
NON_ENGINE_PACKAGES = {"sonic"}
# Untracked packages that may exist locally; the WorldVoice-engines repository tests them.
UNTRACKED_PACKAGES = {"Neural"}


ALL = {"AUDIO_FED", "ENGINE_DONE", "PLAYED_OUT"}
SOURCES = {
	name: EngineSource(name, ROOT / "driver" / name, barriers, player, name != "Espeak")
	for name, barriers, player in (
		("Espeak", (ALL, None), None),
		("RHVoice", (ALL, None), "_WavePlayer"),
		("SAPI5", (ALL, {"ENGINE_DONE", "AUDIO_FED"}), "_SegmentPlayer"),
		("OneCore", ({"AUDIO_FED", "PLAYED_OUT"}, {"AUDIO_FED"}), "_OneCorePlayer"),
		("VE", (ALL, ALL), "_CallbackPlayer"),
		("Cerence", (ALL, ALL), "_CallbackPlayer"),
	)
}


@pytest.fixture(params=SOURCES.values(), ids=SOURCES)
def engine_source(request):
	return request.param


def _driver_packages():
	return sorted(path.parent.name for path in (ROOT / "driver").glob("*/__init__.py"))


def test_every_driver_package_is_an_engine_or_listed():
	# A new wrapper gets a row in SOURCES, a helper package is named on purpose.
	assert set(SOURCES) <= set(_driver_packages())
	assert set(_driver_packages()) - set(SOURCES) - UNTRACKED_PACKAGES == NON_ENGINE_PACKAGES


def test_espeak_touches_nvda_privates_only_through_its_port():
	tree = ast.parse((ROOT / "driver/Espeak/__init__.py").read_text(encoding="utf-8"))
	port = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "_EspeakPort")
	inside = {id(node) for node in ast.walk(port)}
	outside = [
		node.lineno
		for node in ast.walk(tree)
		if isinstance(node, ast.Attribute)
		and isinstance(node.value, ast.Name)
		and node.value.id == "_espeak"
		and id(node) not in inside
	]
	assert outside == []


NVDA_ESPEAK = REF / "nvda/source/synthDrivers/espeak.py"


def test_espeak_nvda_names_are_listed_and_exist_in_nvda():
	tree = ast.parse((ROOT / "driver/Espeak/__init__.py").read_text(encoding="utf-8"))
	module_names = class_constant(tree, "_EspeakPort", "NVDA_MODULE_NAMES")
	assert module_names == _module_reads(tree, "_espeak")
	assert module_names == {"EE_OK", "_execWhenDone", "espeakDLL", "isSpeaking", "onIndexReached", "player"}
	assert class_constant(tree, "_EspeakPort", "NVDA_PRIVATES") == set()
	nvda = NVDA_ESPEAK.read_text(encoding="utf-8")
	synth = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "SynthDriver")
	overridden = {
		n.name
		for n in synth.body
		if isinstance(n, ast.FunctionDef)
		and n.name.startswith("_")
		and not n.name.startswith("__")
		and f"def {n.name}(" in nvda
	}
	assert overridden == class_constant(tree, "_EspeakPort", "NVDA_OVERRIDES") == {"_onIndexReached"}


NVDA_SAPI5 = REF / "nvda/source/synthDrivers/sapi5.py"


def _sapi5_tree():
	return ast.parse((ROOT / "driver/SAPI5/__init__.py").read_text(encoding="utf-8"))


def _module_reads(tree, alias):
	"""Every attribute the wrapper reads through the NVDA module object called alias.

	SAPI5's _nvdaBase("X") reads sapi5.X by name.
	"""
	return {
		n.attr
		for n in ast.walk(tree)
		if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == alias
	} | {
		n.args[0].value
		for n in ast.walk(tree)
		if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_nvdaBase"
	}


def test_sapi5_nvda_privates_are_listed_and_exist_in_nvda():
	tree = _sapi5_tree()
	privates = class_constant(tree, "_Sapi5HostNames", "NVDA_PRIVATES")
	overrides = class_constant(tree, "_Sapi5HostNames", "NVDA_OVERRIDES")
	assert class_constant(tree, "_Sapi5HostNames", "NVDA_MODULE_NAMES") == _module_reads(tree, "sapi5")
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
	# Attributes set up by our own runtime base classes are not NVDA's.
	host_tree = ast.parse((ROOT / "runtime/segmentHost.py").read_text(encoding="utf-8"))
	leased = next(n for n in host_tree.body if isinstance(n, ast.ClassDef) and n.name == "LeasedPlayer")
	own |= {item.name for item in leased.body if isinstance(item, ast.FunctionDef)}
	own |= {
		n.attr
		for n in ast.walk(leased)
		if isinstance(n, ast.Attribute)
		and isinstance(n.ctx, ast.Store)
		and isinstance(n.value, ast.Name)
		and n.value.id == "self"
	}
	accessed = {
		n.attr
		for n in ast.walk(tree)
		if isinstance(n, ast.Attribute)
		and n.attr.startswith("_")
		and not n.attr.startswith("__")
		and isinstance(n.value, ast.Name)
		and n.value.id in {"self", "driver", "synth"}
	}
	assert accessed - own <= privates
	# Existence on every supported NVDA: tests/test_nvda_release_names.py.
	nvda = NVDA_SAPI5.read_text(encoding="utf-8")
	synth = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "SynthDriver")
	overridden = {
		n.name
		for n in synth.body
		if isinstance(n, ast.FunctionDef)
		and n.name.startswith("_")
		and not n.name.startswith("__")
		and f"def {n.name}(" in nvda
	}
	assert overridden == overrides


NVDA_ONECORE = REF / "nvda/source/synthDrivers/oneCore.py"
INNER_ONECORE = ROOT / "driver/OneCore/driver/__init__.py"


def test_onecore_parent_privates_are_listed_and_exist():
	tree = ast.parse((ROOT / "driver/OneCore/__init__.py").read_text(encoding="utf-8"))
	privates = class_constant(tree, "_OneCoreHostNames", "NVDA_PRIVATES")
	overrides = class_constant(tree, "_OneCoreHostNames", "NVDA_OVERRIDES")
	assert class_constant(tree, "_OneCoreHostNames", "NVDA_MODULE_NAMES") == _module_reads(tree, "oneCore")
	accessed = {
		n.attr
		for n in ast.walk(tree)
		if isinstance(n, ast.Attribute)
		and n.attr.startswith("_")
		and not n.attr.startswith("__")
		and isinstance(n.value, ast.Name)
		and n.value.id in {"self", "driver"}
	}
	assert accessed - own_names(tree) <= privates
	# Existence on every supported NVDA: tests/test_nvda_release_names.py.
	parents = INNER_ONECORE.read_text(encoding="utf-8") + NVDA_ONECORE.read_text(encoding="utf-8")
	synth = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "SynthDriver")
	overridden = {
		n.name
		for n in synth.body
		if isinstance(n, ast.FunctionDef)
		and n.name.startswith("_")
		and not n.name.startswith("__")
		and re.search(rf"def {n.name}\(", parents)
	}
	assert overridden == overrides


NVDA_MODULE_ALIASES = {"Espeak": "_espeak", "SAPI5": "sapi5", "OneCore": "oneCore"}


def _import_time_nodes(node):
	"""The nodes Python evaluates when the module loads: not function or lambda bodies."""
	yield node
	if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
		children = [*node.decorator_list, node.args, *([node.returns] if node.returns else [])]
	elif isinstance(node, ast.Lambda):
		children = [node.args]
	else:
		children = list(ast.iter_child_nodes(node))
	for child in children:
		yield from _import_time_nodes(child)


def test_wrappers_read_no_nvda_module_attribute_at_import():
	# Voice.ready() can only report a missing NVDA name if the wrapper module imports first.
	found = []
	for engine, alias in NVDA_MODULE_ALIASES.items():
		tree = ast.parse((ROOT / "driver" / engine / "__init__.py").read_text(encoding="utf-8"))
		found += [
			f"{engine}:{n.lineno} {alias}.{n.attr}"
			for n in _import_time_nodes(tree)
			if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == alias
		]
		# from synthDrivers.sapi5 import X reads sapi5.X at import too; only the synth class itself,
		# which every NVDA release has, may be imported that way.
		found += [
			f"{engine}:{n.lineno} from {n.module} import {name.name}"
			for n in _import_time_nodes(tree)
			if isinstance(n, ast.ImportFrom)
			and n.level == 0
			and (n.module or "").startswith("synthDrivers.")
			and not n.module.startswith("synthDrivers.WorldVoice")
			for name in n.names
			if name.name != "SynthDriver"
		]
	assert found == []
	tree = _sapi5_tree()
	bases = {
		n.name: [ast.unparse(base) for base in n.bases]
		for n in tree.body
		if isinstance(n, ast.ClassDef) and n.name in {"_SegmentAudioStream", "_SegmentSapiSink"}
	}
	assert bases == {
		"_SegmentAudioStream": ["_nvdaBase('SynthDriverAudioStream')"],
		"_SegmentSapiSink": ["_nvdaBase('SapiSink')"],
	}


@pytest.mark.parametrize(
	("module", "shared"),
	[
		("...runtime.barriers", True),
		("synthDrivers.WorldVoice.runtime.barriers", True),
		(".runtime.barriers", False),
		("runtime.barriers", False),
		("other.runtime.barriers", False),
	],
)
def test_barriers_count_only_from_worldvoices_runtime(module, shared):
	tree = ast.parse(f"from {module} import AUDIO_FED, PLAYED_OUT")
	assert barrier_imports(tree) == ({"AUDIO_FED", "PLAYED_OUT"} if shared else set())


_TOKEN_NAMES = frozenset({"cancellationToken", "supportsCancellationToken"})


def _token_names(tree):
	"""Where code names the old token keyword or trait: parameters, keyword arguments, attributes,
	plain names and string constants (so "cancellationToken" in extraCapabilities counts).
	A string constant counts only when it equals a token name; comments and docstrings (even one
	that is exactly a token name) are not code and do not count."""
	docstrings = {
		id(node.body[0].value)
		for node in ast.walk(tree)
		if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef)
		and node.body
		and isinstance(node.body[0], ast.Expr)
		and isinstance(node.body[0].value, ast.Constant)
	}
	for node in ast.walk(tree):
		if isinstance(node, ast.arg | ast.keyword):
			name = node.arg
		elif isinstance(node, ast.Attribute):
			name = node.attr
		elif isinstance(node, ast.Name):
			name = node.id
		elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
			name = node.value
		else:
			continue
		if name in _TOKEN_NAMES:
			yield node.lineno


def test_token_name_detection():
	source = (
		'"""cancellationToken"""\n'
		"# cancellationToken in a comment\n"
		"def speak(commands, cancellationToken=None): pass\n"
		"core.speak(commands, cancellationToken=token)\n"
		"core.supportsCancellationToken\n"
		'extra = frozenset({"cancellationToken"})\n'
		"cancellationToken = None\n"
	)
	assert sorted(_token_names(ast.parse(source))) == [3, 4, 5, 6, 7]


def test_no_add_on_code_names_the_request_token():
	# Every core is stopped through cancel(); plain speak passes no token and no Voice declares
	# one (fix/ve-drop-cancellation-token). This keeps the keyword and the trait from coming back
	# in any add-on source, vendored inner drivers included. The VE and Cerence Voice capabilities
	# are also pinned by test_vocalizer_voice_declares_waitfactor_and_variant.
	found = sorted(
		f"{path.relative_to(ROOT)}:{line}"
		for path in ROOT.rglob("*.py")
		if not set(path.relative_to(ROOT).parts[:2]) & UNTRACKED_PACKAGES
		for line in _token_names(ast.parse(path.read_text(encoding="utf-8")))
	)
	assert found == []


def test_onecore_feeds_and_stops_only_through_the_lease():
	# OneCore holds only leased players, by its _player property.
	tree = SOURCES["OneCore"].tree
	assert lease_bypasses(tree, ("_player._player", "_leasedPlayer._player")) == []
	# Every player NVDA or the wrapper assigns is wrapped by the _player setter.
	synth = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "SynthDriver")
	decorators = {
		ast.unparse(decorator)
		for n in synth.body
		if isinstance(n, ast.FunctionDef) and n.name == "_player"
		for decorator in n.decorator_list
	}
	assert decorators == {"property", "_player.setter"}
