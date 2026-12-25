"""What tests read from the source of the add-on and of an engine package."""

import ast
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from addon_loader import ADDON

# Rules over many modules take them as {path below addon/: file}, so that a package kept elsewhere can be
# checked under the path it has in the add-on.
Files = dict[str, Path]

SYNTH = "synthDrivers/WorldVoice/"
# Engines that the WorldVoice-engines repository keeps and checks with these rules. Their packages may lie in
# driver/ or not: RHVoice, VE and Cerence ship with the add-on as copies.
ENGINES_KEPT_ELSEWHERE = frozenset({"Cerence", "IBM", "Neural", "RHVoice", "VE"})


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


# The naming rule; test_naming_layers.py says what it asks for.
CORE = tuple(
	SYNTH + path
	for path in (
		"runtime/",
		"unicodeScripts/",
		"text/",
		"languageDetection/",
		"pipeline/",
		"voices/",
		"listeners.py",
		"locales.py",
		"numberLanguage.py",
		"bringup.py",
		"speechCommands.py",
	)
)
HOST = (
	SYNTH + "bridge/",
	SYNTH + "driver/",
	SYNTH + "ui/",
	SYNTH + "__init__.py",
	SYNTH + "confspec.py",
	"globalPlugins/WorldVoice/",
	"installTasks.py",
)
PENDING = (SYNTH + "engineRegistry/", SYNTH + "workspace.py")
EXCLUDED = re.compile(
	r"synthDrivers/WorldVoice/(driver/[^/]+/driver/|driver/sonic/|unicodeScripts/\w+_data\.py$)",
)
SNAKE_CASE = re.compile(r"_*[a-z][a-z0-9_]*")
MIXED_CASE = re.compile(r"_*[a-z][a-zA-Z0-9]*")
# NVDA's method prefixes: scripts, events and auto-property getters and setters are functions.
MIXED_CASE_FUNCTION = re.compile(r"_*(script_|event_|_get_|_set_)?[a-z][a-zA-Z0-9]*")
CAP_WORDS = re.compile(r"_*[A-Z][a-zA-Z0-9]*")
UPPER_CASE = re.compile(r"_*[A-Z][A-Z0-9_]*")


@dataclass(frozen=True)
class Definition:
	path: str
	qualname: str
	name: str
	kind: str  # class, function, parameter, field, variable or local
	line: int


def layer(path: str) -> str | None:
	"""core, host, pending or excluded for a module path relative to addon/; None when unknown."""
	if EXCLUDED.match(path):
		return "excluded"
	for name, prefixes in (("pending", PENDING), ("core", CORE), ("host", HOST)):
		if path.startswith(prefixes):
			return name
	return None


def follows_layer(definition: Definition, module_layer: str) -> bool:
	name = definition.name
	if name.startswith("__") and name.endswith("__") or not name.strip("_"):
		return True
	if definition.kind == "class":
		return bool(CAP_WORDS.fullmatch(name))
	if definition.kind in ("field", "variable") and (UPPER_CASE.fullmatch(name) or CAP_WORDS.fullmatch(name)):
		return True
	if module_layer == "core":
		return bool(SNAKE_CASE.fullmatch(name))
	return bool((MIXED_CASE_FUNCTION if definition.kind == "function" else MIXED_CASE).fullmatch(name))


def _module_name(path: str) -> str:
	parts = path.removesuffix(".py").split("/")
	return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _arguments(arguments: ast.arguments) -> list[ast.arg]:
	extra = [arg for arg in (arguments.vararg, arguments.kwarg) if arg is not None]
	return [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs, *extra]


def _self_fields(node: ast.FunctionDef | ast.AsyncFunctionDef) -> Iterator[ast.Attribute]:
	"""The attributes a method sets on its first parameter (self, or cls in a class method)."""
	arguments = node.args.posonlyargs + node.args.args
	if not arguments or any(getattr(item, "id", None) == "staticmethod" for item in node.decorator_list):
		return
	for target in ast.walk(node):
		if (
			isinstance(target, ast.Attribute)
			and isinstance(target.ctx, ast.Store)
			and isinstance(target.value, ast.Name)
			and target.value.id == arguments[0].arg
		):
			yield target


def _class_members(node: ast.ClassDef) -> dict[str, set[str]]:
	"""The method and field names a class defines itself, each with its parameter names (none for a field)."""
	members: dict[str, set[str]] = {}
	pending = list(node.body)
	while pending:
		item = pending.pop()
		if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
			members.setdefault(item.name, set()).update(argument.arg for argument in _arguments(item.args))
			for target in _self_fields(item):
				members.setdefault(target.attr, set())
		elif isinstance(item, ast.Name) and isinstance(item.ctx, ast.Store):
			members.setdefault(item.id, set())
		elif not isinstance(item, ast.ClassDef):
			pending += ast.iter_child_nodes(item)
	return members


class _Module:
	"""One parsed module: what its imported names refer to, and its top-level classes."""

	def __init__(self, path: str, source: str):
		self.path = path
		self.tree = ast.parse(source)
		package = _module_name(path).split(".")
		if not path.endswith("/__init__.py"):
			package = package[:-1]
		# name -> (module, attribute), attribute None for an imported module.
		self.imports: dict[str, tuple[str, str | None]] = {}
		for node in ast.walk(self.tree):
			if isinstance(node, ast.ImportFrom):
				source_module = node.module or ""
				if node.level:
					parent = package[: len(package) - node.level + 1]
					source_module = ".".join([*parent, *filter(None, [node.module])])
				for alias in node.names:
					self.imports[alias.asname or alias.name] = (source_module, alias.name)
			elif isinstance(node, ast.Import):
				for alias in node.names:
					bound = alias.asname or alias.name.partition(".")[0]
					self.imports[bound] = (alias.name if alias.asname else bound, None)
		self.classes = {node.name: node for node in self.tree.body if isinstance(node, ast.ClassDef)}


class Index:
	"""Modules by dotted name, to read the base classes that a checked class names."""

	def __init__(self, sources: dict[str, str]):
		self.modules = {_module_name(path): _Module(path, source) for path, source in sources.items()}
		self._owners = {
			id(node): module for module in self.modules.values() for node in module.classes.values()
		}

	@classmethod
	def of_files(cls, files: Files) -> "Index":
		return cls({name: path.read_text(encoding="utf-8") for name, path in files.items()})

	def _lookup(self, module_name: str, name: str, depth: int = 0) -> ast.ClassDef | None:
		"""The class module_name defines or imports as name, following re-exports."""
		module = self.modules.get(module_name)
		if module is None or depth > 5:
			return None
		if name in module.classes:
			return module.classes[name]
		source, attribute = module.imports.get(name, ("", None))
		return None if attribute is None else self._lookup(source, attribute, depth + 1)

	def _resolve(self, module: _Module, base: ast.expr, line: int) -> ast.ClassDef | None:
		"""The class base names in a class statement at line of module (class X(X) names the import)."""
		if isinstance(base, ast.Subscript):
			base = base.value
		if isinstance(base, ast.Name):
			if base.id in module.classes and module.classes[base.id].lineno < line:
				return module.classes[base.id]
			source, attribute = module.imports.get(base.id, ("", None))
			return None if attribute is None else self._lookup(source, attribute)
		if (
			isinstance(base, ast.Attribute)
			and isinstance(base.value, ast.Name)
			and base.value.id in module.imports
		):
			source, attribute = module.imports[base.value.id]
			return self._lookup(source if attribute is None else f"{source}.{attribute}", base.attr)
		return None

	def inherited(self, module: _Module, node: ast.ClassDef) -> dict[str, set[str]]:
		"""The members of every base class of node that the index can read, transitively, each with
		the parameter names its methods take."""
		names: dict[str, set[str]] = {}
		pending = [(module, base, node.lineno) for base in node.bases]
		seen = set()
		while pending:
			owner, base, line = pending.pop()
			found = self._resolve(owner, base, line)
			if found is None or id(found) in seen:
				continue
			seen.add(id(found))
			for name, parameters in _class_members(found).items():
				names.setdefault(name, set()).update(parameters)
			pending += [(self._owners[id(found)], parent, found.lineno) for parent in found.bases]
		return names


class _Walker:
	"""Each name one module binds, with whether a base class of its class defines it (rule 2)."""

	def __init__(self, index: Index, module: _Module):
		self.index = index
		self.module = module
		self.found: list[tuple[Definition, bool]] = []
		self.body(module.tree.body, "", "variable", frozenset(), frozenset())

	def add(self, scope: str, name: str, kind: str, line: int, overrides: bool = False) -> None:
		self.found.append((Definition(self.module.path, scope + name, name, kind, line), overrides))

	def body(self, nodes, scope, kind, inherited, declared_global):
		for node in nodes:
			self.visit(node, scope, kind, inherited, declared_global)

	def visit(self, node, scope, kind, inherited, declared_global):
		if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
			self.function(node, scope, kind == "field", inherited)
			return
		if isinstance(node, ast.ClassDef):
			self.add(scope, node.name, "class", node.lineno)
			self.body(
				node.body,
				f"{scope}{node.name}.",
				"field",
				self.index.inherited(self.module, node),
				frozenset(),
			)
			return
		if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
			if node.id in declared_global:
				self.add("", node.id, "variable", node.lineno)
			else:
				self.add(scope, node.id, kind, node.lineno, node.id in inherited)
		elif isinstance(node, (ast.ExceptHandler, ast.MatchAs, ast.MatchStar)) and node.name:
			self.add(scope, node.name, kind, node.lineno)
		elif isinstance(node, ast.MatchMapping) and node.rest:
			self.add(scope, node.rest, kind, node.lineno)
		elif isinstance(node, ast.Lambda):
			for argument in _arguments(node.args):
				self.add(scope, argument.arg, "parameter", argument.lineno)
		for child in ast.iter_child_nodes(node):
			self.visit(child, scope, kind, inherited, declared_global)

	def function(self, node, scope, is_method, inherited):
		overrides = is_method and node.name in inherited
		self.add(scope, node.name, "function", node.lineno, overrides)
		inner = f"{scope}{node.name}.<locals>."
		for argument in _arguments(node.args):
			mirrored = overrides and argument.arg in inherited[node.name]
			self.add(inner, argument.arg, "parameter", argument.lineno, mirrored)
		declared = frozenset(
			name for child in ast.walk(node) if isinstance(child, ast.Global) for name in child.names
		)
		self.body(node.body, inner, "local", frozenset(), declared)
		if is_method:
			for target in _self_fields(node):
				self.add(scope, target.attr, "field", target.lineno, target.attr in inherited)


def violations(index: Index) -> dict[tuple[str, str], Definition]:
	"""The definitions in checked modules that break their layer's style and override nothing."""
	found = {}
	for module in index.modules.values():
		module_layer = layer(module.path)
		if module_layer not in ("core", "host"):
			continue
		for definition, overrides in _Walker(index, module).found:
			if not overrides and not follows_layer(definition, module_layer):
				found.setdefault((definition.path, definition.qualname), definition)
	return found


def blind_excepts_without_reason(files):
	return [
		f"{name}:{number}"
		for name, path in files.items()
		for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
		if "noqa: BLE001" in line and not re.search(r"noqa: BLE001 - \S", line)
	]


def _own_body(handler):
	"""The handler's statements, without the bodies of handlers nested inside it."""
	import copy

	body = copy.deepcopy(handler.body)
	for statement in body:
		for nested in ast.walk(statement):
			if isinstance(nested, ast.ExceptHandler):
				nested.body = [ast.Pass()]
	return "\n".join(ast.unparse(statement) for statement in body)


def marked_handlers(files, reasons):
	"""(location, reason, the first matching keys of reasons) for every handler with a BLE001 reason.

	reasons is a sequence of (keys, reason); keys match a handler whose own body holds all of them.
	"""
	for name, path in files.items():
		source = path.read_text(encoding="utf-8")
		lines = source.splitlines()
		for node in ast.walk(ast.parse(source)):
			if not isinstance(node, ast.ExceptHandler):
				continue
			match = re.search(r"noqa: BLE001 - (.+)$", lines[node.lineno - 1])
			if match is None:
				continue
			body = _own_body(node)
			keys = next((keys for keys, _reason in reasons if all(key in body for key in keys)), None)
			yield f"{name}:{node.lineno}", match.group(1), keys


# The last word of a receiver's name that marks it as a voice or an engine playback endpoint:
# default_voice_instance, get_voice_instance(...), session, playback, port, _adapter, _core,
# and the usual aliases for a wrapper's SynthDriver core: driver, engine, synth.
_ENGINE_ENDPOINTS = frozenset(
	{
		"voice",
		"instance",
		"facade",
		"session",
		"playback",
		"port",
		"adapter",
		"core",
		"driver",
		"engine",
		"synth",
	},
)


def _last_word(node):
	"""The last word of the name an expression ends in: ``self._voiceManager`` -> ``manager``."""
	while isinstance(node, ast.Call | ast.Subscript):
		node = node.func if isinstance(node, ast.Call) else node.value
	name = node.attr if isinstance(node, ast.Attribute) else getattr(node, "id", "")
	words = re.findall(r"[a-z]+", re.sub(r"([a-z])([A-Z])", r"\1_\2", name).lower())
	return words[-1] if words else ""


def engine_stops(files):
	"""(file, enclosing qualified name, line, call) for every stop()/cancel() on a voice or engine endpoint."""
	for name, path in files.items():
		found = []

		def visit(node, scope, found=found):
			for child in ast.iter_child_nodes(node):
				inner = scope
				if isinstance(child, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
					inner = (*scope, child.name)
				elif (
					isinstance(child, ast.Call)
					and isinstance(child.func, ast.Attribute)
					and child.func.attr in ("stop", "cancel")
					and _last_word(child.func.value) in _ENGINE_ENDPOINTS
				):
					found.append((".".join(scope), child.lineno, ast.unparse(child)))
				visit(child, inner)

		visit(ast.parse(path.read_text(encoding="utf-8")), ())
		for scope, line, call in found:
			yield name, scope, line, call


def voice_stops(files):
	"""Each stop or cancel method of a voice class."""
	return [
		f"{name}:{item.lineno} {node.name}.{item.name}"
		for name, path in files.items()
		for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
		if isinstance(node, ast.ClassDef) and node.name in ("Voice", "VoiceFacade")
		for item in node.body
		if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef) and item.name in ("stop", "cancel")
	]


GETTEXT_CALL = re.compile(r"\b(_|pgettext|ngettext|npgettext)\(")
# NVDA's multi-line form places the comment inside the call's parentheses.
GETTEXT_OPEN = re.compile(r"\b(_|pgettext|ngettext|npgettext)\($")


def _misplaced_lines(lines):
	"""Return 1-based line numbers of translator comments not followed by a gettext call."""
	misplaced = []
	for number, line in enumerate(lines):
		if not line.lstrip().startswith("# Translators:"):
			continue
		if number > 0 and GETTEXT_OPEN.search(lines[number - 1].rstrip()):
			continue
		following = number + 1
		while following < len(lines) and lines[following].lstrip().startswith("#"):
			following += 1
		if following == len(lines) or not GETTEXT_CALL.search(lines[following]):
			misplaced.append(number + 1)
	return misplaced


def misplaced_translator_comments(files):
	return [
		f"{name}:{number}"
		for name, path in files.items()
		for number in _misplaced_lines(path.read_text(encoding="utf-8").splitlines())
	]


def _mode_comparisons(path):
	"""(line, enclosing function) of each comparison against a CompletionMode member."""
	tree = ast.parse(path.read_text(encoding="utf-8"))
	functions = [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]

	def is_member(node):
		if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
			return any(is_member(element) for element in node.elts)
		return (
			isinstance(node, ast.Attribute)
			and isinstance(node.value, ast.Name)
			and node.value.id == "CompletionMode"
		)

	def enclosing(line):
		owners = [f for f in functions if f.lineno <= line <= f.end_lineno]
		return max(owners, key=lambda f: f.lineno).name if owners else None

	return sorted(
		(node.lineno, enclosing(node.lineno))
		for node in ast.walk(tree)
		if isinstance(node, ast.Compare) and any(is_member(o) for o in (node.left, *node.comparators))
	)


def stray_mode_comparisons(files, allowed):
	"""The comparisons against a CompletionMode member that allowed does not name.

	allowed is {path: the functions that may compare, or None for every function of the module}.
	"""
	return [
		f"{name}:{line} in {function}"
		for name, path in files.items()
		for line, function in _mode_comparisons(path)
		if allowed.get(name, ()) is not None and function not in allowed.get(name, ())
	]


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


_TARGETS = r"(?:cls|Voice|voice_class|_voice_class|voiceClass|_voiceClass|voiceInstance|type\([^)]*\))"
_STATE = r"(?:core|session|_runtime_binding)"
CLASS_STATE = re.compile(
	rf"\b{_TARGETS}\.{_STATE}\s*=[^=]"
	rf"|\bsetattr\(\s*{_TARGETS}\s*,\s*[\"']{_STATE}[\"']",
)


def class_state_findings(files):
	"""Each line that keeps a core, a session or a binding on a voice class."""
	return [
		f"{name}:{number}: {line.strip()}"
		for name, path in files.items()
		for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
		if CLASS_STATE.search(line)
	]


_TOKEN_NAMES = frozenset({"cancellationToken", "supportsCancellationToken"})


def token_names(tree):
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


def token_uses(files):
	return [
		f"{name}:{line}"
		for name, path in files.items()
		for line in token_names(ast.parse(path.read_text(encoding="utf-8")))
	]
