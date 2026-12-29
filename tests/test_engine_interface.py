"""The public interface for engines is what tests/engine_interface.py and docs/engine-interface.md say.

The engines are kept elsewhere, and users have installed copies of any age: nothing else here would notice
that one of them no longer works.
"""

import ast
import dataclasses
import importlib
import inspect
import re
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

import pytest
from addon_loader import ROOT, WORLDVOICE, alias_package
from engine_interface import (
	ATTRIBUTE,
	FIELD,
	INTERFACE,
	PROPERTY,
	RECEIVED,
	SINCE,
	PublicClass,
	listed_names,
	since,
)
from mutation_support import running_under_mutmut

PACKAGE = "engine_interface_worldvoice"
RULES = (
	"Installed engines use this name. Only an addition may change the table: a new name, a member engines "
	"need not define, or an optional argument of something engines call. Anything else has to keep the old "
	"form working; see docs/engine-interface.md."
)
LISTED = [
	pytest.param(module, name, public, id=f"{module}.{name}")
	for table in (INTERFACE, RECEIVED)
	for module, names in table.items()
	for name, public in names.items()
]


@pytest.fixture
def load(stub_modules, monkeypatch):
	stub_modules.module("languageHandler", getLanguageDescription=lambda language: language)
	stub_modules.module("globalVars", appArgs=SimpleNamespace(configPath="config"))
	stub_modules.module("logHandler", log=None)
	stub_modules.package("speech", "speech")
	stub_modules.module("speech.commands", IndexCommand=None)
	stub_modules.module("synthDriverHandler", synthDoneSpeaking=None, synthIndexReached=None)
	alias_package(monkeypatch, PACKAGE, WORLDVOICE)
	return lambda module: importlib.import_module(f"{PACKAGE}.{module}")


def signature(function):
	"""The signature without its annotations, which no caller depends on."""
	full = inspect.signature(function)
	parameters = [
		parameter.replace(annotation=inspect.Parameter.empty) for parameter in full.parameters.values()
	]
	return str(full.replace(parameters=parameters, return_annotation=inspect.Signature.empty))


def kind(owner, name):
	"""How the member name of the class owner is written in the table; None when there is none."""
	if dataclasses.is_dataclass(owner):
		if name in {field.name for field in dataclasses.fields(owner)}:
			return FIELD
		if not hasattr(owner, name):
			return None
	try:
		member = inspect.getattr_static(owner, name)
	except AttributeError:
		init = owner.__init__
		assignment = rf"self\.{name}\b(:[^=\n]+)? = "
		is_set = inspect.isfunction(init) and re.search(assignment, inspect.getsource(init))
		return FIELD if is_set else None
	if isinstance(member, property):
		return PROPERTY
	if isinstance(member, classmethod | staticmethod):
		member = member.__func__
	return signature(member) if inspect.isfunction(member) else ATTRIBUTE


@pytest.mark.parametrize(("module", "name", "public"), LISTED)
def test_the_public_interface_is_unchanged(load, module, name, public):
	value = getattr(load(module), name, None)
	assert value is not None, f"{module}.{name} is gone. {RULES}"
	if not isinstance(public, PublicClass):
		assert (signature(value) if inspect.isfunction(value) else ATTRIBUTE) == public, RULES
		return
	if public.signature is not None:
		assert signature(value) == public.signature, RULES
	assert {member: kind(value, member) for member in public.members} == public.members, RULES
	assert getattr(value, "__abstractmethods__", frozenset()) == public.required, RULES


def test_every_later_name_records_its_version():
	names = list(listed_names())
	assert sorted(SINCE.keys() - set(names)) == []
	# The number of a released version never changes. A member without a version of its own counts as old
	# as its class, so only these numbers show that a version is missing.
	assert Counter(map(since, names)) == {"7.1": 102, "7.2": 10}, "A new name needs its version in SINCE."


def test_segments_go_to_the_host_the_core_keeps_in_its_public_attribute(load):
	# The engines set it, so no signature shows its name.
	spoken = []

	class Core(load("runtime.segmentHost").SegmentHostSpeaker):
		def get_segment_drain_support(self, *, nvda_version, audio_mode):
			raise NotImplementedError

		def __init__(self):
			self._segmentHost = SimpleNamespace(
				speak_segment=lambda *args, **kwargs: spoken.append((args, kwargs)),
			)

	Core().speak_segment("commands", "token", context="context", on_event="sink")
	assert spoken == [(("commands", "token"), {"context": "context", "on_event": "sink"})], RULES


def test_the_plugin_engine_imports_only_public_names():
	# It stands for the engines in the tests of the runtime, so it must not lean on anything they may not use.
	tree = ast.parse((Path(__file__).parent / "plugin_engine.py").read_text(encoding="utf-8"))
	prefix = "synthDrivers.WorldVoice."
	taken = [
		(node.module.removeprefix(prefix), alias.name)
		for node in ast.walk(tree)
		if isinstance(node, ast.ImportFrom) and node.module.startswith(prefix)
		for alias in node.names
	]
	assert taken
	assert [name for name in taken if name[1] not in INTERFACE.get(name[0], ())] == []


@pytest.mark.skipif(running_under_mutmut(), reason="mutmut copies no docs/")
def test_the_document_names_the_whole_interface():
	text = (ROOT / "docs/engine-interface.md").read_text(encoding="utf-8")
	text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
	words = set(re.findall(r"\w+", " ".join(re.findall(r"`([^`]+)`", text))))
	names = {name for module in INTERFACE.values() for name in module}
	listed = [row.values[2] for row in LISTED]
	members = {member for public in listed if isinstance(public, PublicClass) for member in public.members}
	assert sorted((names | members) - words) == []
	assert [module for module in INTERFACE if f"`{module}`" not in text] == []
