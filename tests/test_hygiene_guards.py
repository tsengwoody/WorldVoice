"""Hygiene rules that ruff alone does not express."""

import ast
import shutil
import subprocess
import tomllib
import warnings
from pathlib import Path

import pytest
from source_rules import (
	UNTRACKED_ENGINES,
	addon_files,
	blind_excepts_without_reason,
	engine_stops,
	marked_handlers,
	voice_stops,
	without_engines,
	without_vendored,
)

ROOT = Path(__file__).resolve().parents[1]


def _sources():
	return without_vendored(addon_files())


def test_every_blind_except_says_where_the_error_goes():
	tests = {f"tests/{path.name}": path for path in (ROOT / "tests").glob("*.py")}
	assert blind_excepts_without_reason({**_sources(), **tests}) == []


def _prek_hooks():
	config = tomllib.loads((ROOT / "prek.toml").read_text(encoding="utf-8"))
	return [(repo, hook) for repo in config["repos"] for hook in repo["hooks"]]


def test_ruff_version_matches_the_pre_commit_hook():
	pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
	required = pyproject["tool"]["ruff"]["required-version"]
	revs = {repo["rev"] for repo, hook in _prek_hooks() if repo["repo"].endswith("/ruff-pre-commit")}
	assert required.startswith("==")
	assert revs == {"v" + required.removeprefix("==")}
	assert "ruff" + required in pyproject["dependency-groups"]["lint"]


@pytest.mark.skipif(shutil.which("ruff") is None, reason="ruff is not installed")
def test_ruff_reports_nothing():
	# Every rule, as pyproject.toml configures it. No CLI --select or --exclude: either would
	# replace the pyproject lists, and --exclude would bring script_data.py back in.
	# pyproject has no `select`, so the rules are ruff's defaults minus the ignores; its
	# required-version makes any other ruff fail here instead of checking other rules.
	result = subprocess.run(
		["ruff", "check", "addon", "tests", "--output-format", "concise"],
		cwd=ROOT,
		capture_output=True,
		text=True,
		check=False,
	)
	assert result.returncode == 0, result.stdout + result.stderr


def test_deprecation_warnings_fail_the_suite():
	# pyproject.toml turns them into errors, so a deprecated call fails the test that makes it.
	with pytest.raises(DeprecationWarning, match="probe"):
		warnings.warn("probe", DeprecationWarning, stacklevel=1)


# The spec's reason table: the first entry whose calls all appear in a handler's
# own body names where its error goes. Combined entries come first, so a handler
# that both latches and keeps its error says both.
_REASONS = (
	(("_failSegmentControl", "error = exc"), "latched, and kept to raise after the remaining cleanup"),
	(("record_error",), "recorded on the record; the segment fails"),
	(("_failSegmentControl",), "latched: the player or engine state is unknown"),
	(("_latch_fault",), "latched as a lifecycle fault"),
	(("_terminationError",), "kept and raised once termination finishes"),
	(("firstError",), "collected; the first is raised after every step ran"),
	(("error = exc",), "kept and raised after the remaining cleanup"),
	(("return unsupported",), "any failure means drain is unsupported"),
	(("return error",), "returned as the admission error"),
)


def test_blind_except_reasons_match_their_handlers():
	reasons = dict(_REASONS)
	wrong = [
		f"{where}: {reason!r} != {reasons[keys]!r}"
		for where, reason, keys in marked_handlers(_sources(), _REASONS)
		if keys is not None and reason != reasons[keys]
	]
	assert wrong == []


def test_every_reason_entry_still_checks_a_handler():
	# An entry no marked handler selects checks nothing: a renamed call it names silently ends
	# the check of its handlers.
	used = {keys for _where, _reason, keys in marked_handlers(_sources(), _REASONS)}
	assert [keys for keys, _reason in _REASONS if keys not in used] == []


@pytest.fixture(scope="module")
def test_sources():
	# Both scans below walk every test file: parse them once, and let the trees go with this module.
	return tuple(
		(path, ast.parse(path.read_text(encoding="utf-8"))) for path in (ROOT / "tests").glob("*.py")
	)


def test_only_the_addon_loader_loads_modules_from_files(test_sources):
	# Tests load add-on files through tests/addon_loader.py, so the loading steps have one copy.
	loaders = []
	for path, tree in test_sources:
		if path.name == "addon_loader.py":
			continue
		for node in ast.walk(tree):
			name = getattr(node, "attr", None) or (node.name if isinstance(node, ast.alias) else None)
			if name == "spec_from_file_location":
				loaders.append(f"{path.name}:{node.lineno}")
	assert loaders == []


def test_no_test_module_imports_another(test_sources):
	# Shared helpers live in harness modules and fixtures in conftest.py; pytest collects test
	# modules, so a helper kept in one is hard to find and is loaded under two names.
	imports = []
	for path, tree in test_sources:
		for node in ast.walk(tree):
			if isinstance(node, ast.ImportFrom):
				names = [node.module or ""]
			elif isinstance(node, ast.Import):
				names = [alias.name for alias in node.names]
			else:
				continue
			imports.extend(
				f"{path.name}:{node.lineno}" for name in names if name.split(".")[0].startswith("test_")
			)
	assert imports == []


# An engine is stopped only through the scheduler: TaskManager cancels the request token and
# then stops each playback port, EngineSession.cancel forwards to its adapter and
# VoiceClassAdapter.cancel to the engine core. In segment (drain) mode a stop that skips the
# scheduler silences the segment in flight without failing it, so the request waits for a
# drain that never comes; SynthDriver._set_voice once did that through a VoiceFacade.stop.
_ENGINE_CANCEL_HOPS = {
	("synthDrivers/WorldVoice/runtime/scheduler.py", "TaskManager._stop_playback"),
	("synthDrivers/WorldVoice/runtime/session.py", "EngineSession.cancel"),
	("synthDrivers/WorldVoice/bridge/engineAdapter.py", "VoiceClassAdapter.cancel"),
}


def test_engines_are_stopped_only_through_the_scheduler():
	stray = [
		f"{name}:{line} {scope}: {call}"
		for name, scope, line, call in engine_stops(without_engines(_sources(), UNTRACKED_ENGINES))
		if (name, scope) not in _ENGINE_CANCEL_HOPS
	]
	assert stray == []


def test_every_engine_cancel_hop_is_still_in_place():
	# A hop no call matches checks nothing: a rename would let a new direct stop through.
	found = {
		(name, scope)
		for name, scope, _line, _call in engine_stops(without_engines(_sources(), UNTRACKED_ENGINES))
	}
	assert sorted(_ENGINE_CANCEL_HOPS - found) == []


def test_voices_offer_no_stop_or_cancel():
	# Voice objects are what callers outside the runtime hold; a stop there bypasses the scheduler.
	assert voice_stops(_sources()) == []
