"""Where VE and Cerence look for voice data, and in which order.

They offer their WorldVoice-workspace folder as a resource path only when it exists. Decided by the user
(2026-10-28), an approved change to the inner drivers: without the folder, the resource list can come out
empty, so the inner constructor's "no resources available" check can apply.
"""

import os
import sys
from types import SimpleNamespace

import pytest
from worldvoice_cancel_wrapper_harness import load_real_driver_with_native_stubs, place_under


@pytest.fixture(params=["VE", "Cerence"])
def inner(request, monkeypatch):
	monkeypatch.delenv("PROGRAMDATA", raising=False)
	harness = load_real_driver_with_native_stubs(monkeypatch, request.param)
	return request.param, harness


def _workspace(engine):
	return os.path.join("WorldVoice-workspace", engine)


def test_a_missing_workspace_folder_is_not_offered(inner, monkeypatch):
	_, harness = inner
	monkeypatch.setattr(harness.original_driver.os.path, "isdir", lambda path: False)
	assert harness.get_resource_paths() == []


def test_an_existing_workspace_folder_is_offered(inner, monkeypatch):
	engine, harness = inner
	monkeypatch.setattr(
		harness.original_driver.os.path,
		"isdir",
		lambda path: path.endswith(_workspace(engine)),
	)
	(path,) = harness.get_resource_paths()
	assert path.endswith(_workspace(engine))


VOICE_ADD_ONS = {"VE": "vocalizer-expressive2-voice-ava", "Cerence": "CerenceTTS-voice-ava"}


def _installed(tmp_path, harness, monkeypatch):
	"""Voice data in every place the engines look, and beside it; return the paths in order."""
	config = tmp_path / "使用者 設定"
	workspace = place_under(harness, monkeypatch, config)
	workspace.mkdir(parents=True)
	# The add-ons of both engines, and the original drivers, which hold no voice data.
	names = ("vocalizer-expressive2", "CerenceTTS", "vocalizer_voice", *VOICE_ADD_ONS.values())
	add_ons = [SimpleNamespace(name=name, path=str(config / "addons" / name)) for name in names]
	monkeypatch.setattr(sys.modules["addonHandler"], "getRunningAddons", lambda: add_ons)
	program_data = tmp_path / "Program Data"
	shared = [
		program_data / "Freedom Scientific" / "VocalizerExpressive" / version / "languages"
		for version in ("2.2", "21")
	]
	for path in shared:
		(path / "enu").mkdir(parents=True)
	monkeypatch.setenv("PROGRAMDATA", str(program_data))
	add_on = config / "addons" / VOICE_ADD_ONS[harness.engine]
	return SimpleNamespace(workspace=workspace, paths=[str(path) for path in (add_on, workspace, *shared)])


def test_voice_data_is_offered_in_order(inner, monkeypatch, tmp_path):
	_, harness = inner
	installed = _installed(tmp_path, harness, monkeypatch)
	assert harness.get_resource_paths() == installed.paths


def test_a_workspace_that_is_no_folder_is_not_offered(inner, monkeypatch, tmp_path):
	_, harness = inner
	installed = _installed(tmp_path, harness, monkeypatch)
	installed.workspace.rmdir()
	installed.workspace.write_text("", encoding="utf-8")
	assert harness.get_resource_paths() == [
		path for path in installed.paths if path != str(installed.workspace)
	]
