"""The private names and the capabilities the outer VE and Cerence layers declare."""

import ast
import re
from pathlib import Path

import pytest
from engine_source_contract import lease_bypasses
from source_rules import class_constant, own_names

ROOT = Path(__file__).resolve().parents[1] / "addon/synthDrivers/WorldVoice"


def _vocalizer_own_names(tree):
	own = own_names(tree)
	for node in tree.body:
		if isinstance(node, ast.ClassDef):
			for item in node.body:
				if isinstance(item, ast.Assign):
					own |= {t.id for t in item.targets if isinstance(t, ast.Name)}
				if isinstance(item, ast.FunctionDef) and item.name == "_installGuard":
					own |= {
						n.attr
						for n in ast.walk(item)
						if isinstance(n, ast.Attribute)
						and isinstance(n.ctx, ast.Store)
						and isinstance(n.value, ast.Name)
						and n.value.id == "self"
					}
	return own


@pytest.mark.parametrize(("engine", "names"), [("VE", "_VEInnerNames"), ("Cerence", "_CerenceInnerNames")])
def test_vocalizer_inner_privates_are_listed_and_exist(engine, names):
	tree = ast.parse((ROOT / "driver" / engine / "__init__.py").read_text(encoding="utf-8"))
	privates = class_constant(tree, names, "INNER_PRIVATES")
	overrides = class_constant(tree, names, "INNER_OVERRIDES")
	accessed = {
		n.attr
		for n in ast.walk(tree)
		if isinstance(n, ast.Attribute)
		and n.attr.startswith("_")
		and not n.attr.startswith("__")
		and isinstance(n.value, ast.Name)
	}
	assert accessed - _vocalizer_own_names(tree) <= privates
	inner = "".join(
		p.read_text(encoding="utf-8") for p in (ROOT / "driver" / engine / "driver").rglob("*.py")
	)
	assert all(re.search(rf"\b{re.escape(name)}\b", inner) for name in privates)
	synth = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "SynthDriver")
	overridden = {
		n.name
		for n in synth.body
		if isinstance(n, ast.FunctionDef)
		and n.name.startswith("_")
		and not n.name.startswith("__")
		and re.search(rf"def {n.name}\(", inner)
	}
	assert overridden == overrides


@pytest.mark.parametrize("engine", ["VE", "Cerence"])
def test_vocalizer_voice_declares_waitfactor_and_variant(engine):
	# The Voice declares exactly waitfactor and variant: like every engine, the core is cancelled
	# through cancel() (its SegmentHost) and takes no request token (fix/ve-drop-cancellation-token).
	source = (ROOT / "driver" / engine / "__init__.py").read_text(encoding="utf-8")
	tree = ast.parse(source)
	voice = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Voice")
	assert class_constant(tree, "Voice", "extraCapabilities") == {"waitfactor", "variant"}, voice.name


@pytest.mark.parametrize("engine", ["VE", "Cerence"])
def test_vocalizer_feeds_and_stops_only_through_the_lease(engine):
	# VE and Cerence keep the raw player in _realPlayer for the inner driver and their idles, but feed
	# and stop it through the lease.
	tree = ast.parse((ROOT / "driver" / engine / "__init__.py").read_text(encoding="utf-8"))
	assert lease_bypasses(tree, ("_realPlayer",)) == []
