"""What the source of every engine wrapper keeps, tested once for all of them.

A test module imports these tests with ``from engine_source_contract import *`` and gives the fixture
engine_source, an EngineSource. WorldVoice-engines does so for the engines it keeps.
"""

import ast
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from addon_loader import WORLDVOICE as ROOT


@dataclass(frozen=True)
class EngineSource:
	name: str
	# The folder with the modules of the outer layer.
	package: Path
	# The strategy's declared barriers, and its ordinary ones (None: ordinary records take the declared).
	barriers: tuple[set[str], set[str] | None]
	# The wrapper's own LeasedPlayer subclass, or None when it uses LeasedPlayer itself.
	leased_player: str | None
	# Whether the wrapper has a native queue of its own, not NVDA's.
	owns_queue: bool = True

	@cached_property
	def tree(self) -> ast.Module:
		"""The modules of the outer layer as one module, because a strategy may sit beside __init__.py."""
		modules = [ast.parse(path.read_text(encoding="utf-8")) for path in sorted(self.package.glob("*.py"))]
		return ast.Module(body=[node for module in modules for node in module.body], type_ignores=[])


# Barrier names (phase 52, option B'). A barrier of a shared kind is named by its
# runtime/barriers.py constant. No engine has an engine-specific name now: RHVoice's "message"
# was dropped, as AUDIO_FED already implies it and a failed message fails the record. A new
# engine-specific name, needed only when its evidence proves something no shared kind
# describes, must be listed here as {engine: {name}} with its reason.
ENGINE_SPECIFIC_BARRIERS = {}


def _shared_barriers():
	tree = ast.parse((ROOT / "runtime/barriers.py").read_text(encoding="utf-8"))
	return {
		node.targets[0].id: node.value.value
		for node in tree.body
		if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
	}


def _frozenset_elements(call):
	assert isinstance(call, ast.Call) and ast.unparse(call.func) == "frozenset", ast.unparse(call)
	if not call.args:
		return []
	assert isinstance(call.args[0], ast.Set), ast.unparse(call)
	return list(call.args[0].elts)


def _barrier_label(node):
	return node.id if isinstance(node, ast.Name) else node.value


def _declared_barriers(tree):
	strategy = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name.endswith("Strategy"))
	declared = next(
		n.value
		for n in strategy.body
		if isinstance(n, ast.Assign) and [ast.unparse(t) for t in n.targets] == ["barriers"]
	)
	ordinary = next(
		(
			n.value
			for n in tree.body
			if isinstance(n, ast.Assign) and [ast.unparse(t) for t in n.targets] == ["_ORDINARY_BARRIERS"]
		),
		None,
	)
	return _frozenset_elements(declared), None if ordinary is None else _frozenset_elements(ordinary)


def _barrier_expressions(tree):
	"""Every expression the wrapper uses as a barrier name, wherever it declares, reaches, reads or drops one."""
	declared, ordinary = _declared_barriers(tree)
	found = declared + (ordinary or [])
	for node in ast.walk(tree):
		if isinstance(node, ast.Call):
			if isinstance(node.func, ast.Attribute) and node.func.attr == "reach":
				found.append(node.args[1])
			if (
				isinstance(node.func, ast.Attribute)
				and node.func.attr in {"get", "pop"}
				and isinstance(node.func.value, ast.Attribute)
				and node.func.value.attr == "barriers"
			):
				found.append(node.args[0])
			for keyword in node.keywords:
				if keyword.arg == "idle_barrier" and not (
					isinstance(keyword.value, ast.Constant) and keyword.value.value is None
				):
					found.append(keyword.value)
				if keyword.arg == "barriers":
					# Ordinary speech passes its set by name; a literal set would bypass the table.
					assert ast.unparse(keyword.value) == "_ORDINARY_BARRIERS", ast.unparse(node)
		elif isinstance(node, ast.Subscript):
			if isinstance(node.value, ast.Attribute) and node.value.attr == "barriers":
				found.append(node.slice)
		elif isinstance(node, ast.Compare):
			for op, right in zip(node.ops, node.comparators, strict=True):
				if (
					isinstance(op, ast.In | ast.NotIn)
					and isinstance(right, ast.Attribute)
					and right.attr == "barriers"
				):
					found.append(node.left)
	return found


# (level, module) of the shared barriers, relative to driver/<Engine>/ and by their full name, which
# also works for a package loaded from the workspace.
BARRIER_MODULES = {(3, "runtime.barriers"), (0, "synthDrivers.WorldVoice.runtime.barriers")}


def barrier_imports(tree):
	return {
		alias.name
		for node in tree.body
		if isinstance(node, ast.ImportFrom) and (node.level, node.module) in BARRIER_MODULES
		for alias in node.names
	}


def test_strategy_barriers_use_shared_or_listed_names(engine_source):
	engine, tree = engine_source.name, engine_source.tree
	shared, imported = _shared_barriers(), barrier_imports(tree)
	specific = ENGINE_SPECIFIC_BARRIERS.get(engine, set())
	assert imported <= set(shared), (engine, imported)
	for node in _barrier_expressions(tree):
		if isinstance(node, ast.Name):
			assert node.id in imported, (engine, node.id, node.lineno)
		else:
			assert isinstance(node, ast.Constant), (engine, ast.unparse(node), node.lineno)
			assert node.value in specific, (engine, node.value, node.lineno)
	declared, ordinary = _declared_barriers(tree)
	expected_declared, expected_ordinary = engine_source.barriers
	assert {_barrier_label(node) for node in declared} == expected_declared
	assert len(declared) == len(expected_declared)
	assert (None if ordinary is None else {_barrier_label(node) for node in ordinary}) == expected_ordinary


def test_every_strategy_feeds_and_plays_out_its_audio(engine_source):
	# SegmentHost enforces PLAYED_OUT; AUDIO_FED is what every current engine also proves.
	tree = engine_source.tree
	declared, _ = _declared_barriers(tree)
	assert {"AUDIO_FED", "PLAYED_OUT"} <= {_barrier_label(node) for node in declared}
	assert {"AUDIO_FED", "PLAYED_OUT"} <= barrier_imports(tree)


# The latch rule lives in runtime/engineControl.py. Wrappers with their own native queue latch
# only through one ControlFaultPolicy, their own or that of a SpeechWorker; eSpeak, whose queue is NVDA's, only through
# LeasedPlayer's default stop hook.
def test_no_wrapper_calls_latch_control_error(engine_source):
	offenders = [
		node.lineno
		for node in ast.walk(engine_source.tree)
		if isinstance(node, ast.Attribute) and node.attr == "latch_control_error"
	]
	assert offenders == []


def test_a_queue_owning_wrapper_builds_one_control_fault_policy(engine_source):
	count = sum(
		isinstance(node, ast.Call) and ast.unparse(node.func) in ("ControlFaultPolicy", "SpeechWorker")
		for node in ast.walk(engine_source.tree)
	)
	assert count == int(engine_source.owns_queue)


def test_engine_players_are_leased(engine_source):
	leased = [
		node.name
		for node in engine_source.tree.body
		if isinstance(node, ast.ClassDef) and [ast.unparse(base) for base in node.bases] == ["LeasedPlayer"]
	]
	assert leased == ([engine_source.leased_player] if engine_source.leased_player else [])


def lease_bypasses(tree, raw_players):
	"""The feeds and stops that reach a player as one of raw_players, not through its lease."""
	return [
		f"{node.lineno} {ast.unparse(node.func)}"
		for node in ast.walk(tree)
		if isinstance(node, ast.Call)
		and isinstance(node.func, ast.Attribute)
		and node.func.attr in {"feed", "stop"}
		and ast.unparse(node.func.value).endswith(raw_players)
	]
