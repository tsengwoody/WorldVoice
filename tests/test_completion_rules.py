"""The completion rule table is the one place that interprets a completion contract."""

import ast

from runtime_harness import RUNTIME

ADDON = RUNTIME.parent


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


# Only code that defines or builds a contract may compare CompletionMode
# members; everything else reads the contract through its completion rule.
ALLOWED = {
	"runtime/completion.py": None,
	"runtime/models.py": {"__post_init__"},
	"bridge/completionPolicies.py": None,
}


def test_completion_mode_is_compared_only_where_contracts_are_built():
	found = []
	for path in sorted(ADDON.rglob("*.py")):
		relative = path.relative_to(ADDON).as_posix()
		allowed = ALLOWED.get(relative, set())
		for line, function in _mode_comparisons(path):
			if allowed is not None and function not in allowed:
				found.append(f"{relative}:{line} in {function}")
	assert found == []
