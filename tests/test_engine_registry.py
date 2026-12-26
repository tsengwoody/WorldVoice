"""The engineRegistry package: the specs found at import, and what the driver and panels ask of them.

The package discovers the add-on's own drivers and the engines in the WorldVoice-workspace
when it is imported. Here the workspace lives in a temporary NVDA config directory and
holds one external engine, so the ready check imports that engine for real and no
internal driver is imported.
"""

import importlib
import json
import sys
import zipfile
from dataclasses import replace
from types import SimpleNamespace

import pytest
from addon_loader import WORLDVOICE, alias_package
from archive_import_harness import load_archive_import, make_zip

PACKAGE = "engine_registry_test_worldvoice"
EXTERNAL = "wv_registry_external_engine"
TOO_NEW = {"minimumWorldVoiceVersion": "7.3", "defaultEnabled": True}
VOICE_SOURCE = """
class Voice:
	engine = "{name}"

	@classmethod
	def ready(cls):
		return True
"""


@pytest.fixture
def load(stub_modules, monkeypatch, tmp_path):
	"""Import the package anew, as at a start of NVDA, with the workspace as the test left it."""
	package = tmp_path / "WorldVoice-workspace" / EXTERNAL / EXTERNAL
	package.mkdir(parents=True)
	(package / "__init__.py").write_text(VOICE_SOURCE.format(name=EXTERNAL), encoding="utf-8")
	(package / "manifest.json").write_text('{"label": "External", "defaultEnabled": true}', encoding="utf-8")
	stub_modules.module(
		"addonHandler",
		initTranslation=lambda: None,
		getCodeAddon=lambda: SimpleNamespace(manifest={"version": "7.2-test-1"}),
	)
	stub_modules.module("globalVars", appArgs=SimpleNamespace(configPath=str(tmp_path)))
	monkeypatch.setattr(sys, "path", list(sys.path))
	alias_package(monkeypatch, PACKAGE, WORLDVOICE)

	def run(writable=True):
		for name in tuple(sys.modules):
			if name.startswith(PACKAGE + "."):
				monkeypatch.delitem(sys.modules, name)
		logged = []

		def record(level):
			return lambda *args: logged.append((level, *args))

		levels = ("info", "warning", "error")
		stub_modules.module(
			"logHandler",
			log=SimpleNamespace(debug=lambda *args: None, **{level: record(level) for level in levels}),
		)
		stub_modules.module("NVDAState", shouldWriteToDisk=lambda: writable)
		module = importlib.import_module(PACKAGE + ".engineRegistry")
		return SimpleNamespace(module=module, logged=logged)

	yield run
	sys.modules.pop(EXTERNAL, None)


@pytest.fixture
def engines(load, tmp_path):
	too_new = tmp_path / "WorldVoice-workspace/wv_too_new/wv_too_new"
	too_new.mkdir(parents=True)
	(too_new / "__init__.py").write_text("raise AssertionError('imported')", encoding="utf-8")
	(too_new / "manifest.json").write_text(json.dumps(TOO_NEW), encoding="utf-8")
	return load()


def test_import_discovers_the_bundled_drivers_then_the_workspace_engines(engines):
	specs = engines.module.ENGINE_SPECS
	internal = [spec for spec in specs if spec.source == "internal"]
	own = {
		spec.name: spec.default_enabled for spec in internal if spec.name in ("Espeak", "OneCore", "SAPI5")
	}
	assert own == {"Espeak": True, "OneCore": True, "SAPI5": True}
	assert all(spec.module_name == f"{PACKAGE}.driver.{spec.name}" for spec in internal)
	assert [spec.name for spec in specs if spec.source == "external"] == [EXTERNAL, "wv_too_new"]
	assert engines.module.ENGINE_SPEC_INDEX[EXTERNAL] is specs[-2]


def test_ready_engine_classes_loads_only_the_enabled_ready_engines(engines):
	module = engines.module
	# Every bundled driver off: only the workspace engine, on by its manifest, is loaded.
	config = {spec.name: False for spec in module.ENGINE_SPECS if spec.source == "internal"}
	ready = module.ready_engine_classes(config)
	assert list(ready) == [EXTERNAL]
	assert ready[EXTERNAL].__module__ == EXTERNAL
	assert [level for level, *_message in engines.logged] == ["warning"]  # the engine that is too new
	assert module.ready_engine_classes({**config, EXTERNAL: "False"}) == {}


@pytest.mark.parametrize(
	("name", "config", "enabled"),
	[
		# A discovered engine: the config wins, otherwise its manifest default.
		(EXTERNAL, {}, True),
		(EXTERNAL, {EXTERNAL: "False"}, False),
	],
)
def test_engine_enabled_reads_the_config_then_the_manifest(engines, name, config, enabled):
	assert engines.module.get_engine_enabled(name, config) is enabled


def test_available_engine_specs_keeps_ready_engines_in_order_enabled_or_not(engines, monkeypatch):
	module = engines.module
	external = module.ENGINE_SPEC_INDEX[EXTERNAL]
	error = RuntimeError("boom")

	def broken(cls):
		raise error

	voices = {
		"Off": type("Voice", (), {"engine": "Off", "ready": classmethod(lambda cls: True)}),
		"Unready": type("Voice", (), {"engine": "Unready", "ready": classmethod(lambda cls: False)}),
		"Broken": type("Voice", (), {"engine": "Broken", "ready": classmethod(broken)}),
	}
	specs = {}
	for name, voice in voices.items():
		module_name = f"wv_registry_{name.lower()}"
		monkeypatch.setitem(sys.modules, module_name, SimpleNamespace(Voice=voice))
		specs[name] = replace(external, name=name, module_name=module_name, default_enabled=name != "Off")
	monkeypatch.setattr(
		module,
		"ENGINE_SPECS",
		(specs["Off"], specs["Unready"], specs["Broken"], external),
	)

	engines.logged.clear()

	# Not cached: each call asks again, and the enabled flag plays no part.
	assert module.available_engine_specs() == (specs["Off"], external)
	assert engines.logged == [("error", "Failed to load ready state for %s: %s", "Broken", error)]


def test_engines_are_compared_with_the_version_in_the_add_ons_manifest(engines, tmp_path):
	module = engines.module
	assert module.WORLDVOICE_VERSION == "7.2-test-1"
	assert {spec.name: spec.needs_worldvoice for spec in module.ENGINE_SPECS if spec.needs_worldvoice} == {
		"wv_too_new": "7.3",
	}
	assert "wv_too_new" not in [spec.name for spec in module.available_engine_specs()]
	with zipfile.ZipFile(tmp_path / "engine.zip", "w") as archive:
		archive.writestr("New/New/manifest.json", json.dumps(TOO_NEW))
	assert module.engines_too_new(str(tmp_path / "engine.zip")) == [("New", "7.3")]


# Imported files (2026-12-26-import-files-in-use-design.md)


def package_of(name, **manifest):
	return {f"{name}/{name}/__init__.py": "new", f"{name}/{name}/manifest.json": json.dumps(manifest)}


def test_an_import_is_in_place_before_the_engines_are_looked_for(load, tmp_path):
	workspace = tmp_path / "WorldVoice-workspace"
	module = load().module
	assert module.WAITING_IMPORTS == []
	archive = make_zip(tmp_path / "engine.zip", package_of(EXTERNAL, label="Newer"))
	assert module.import_archive(str(archive)) == []
	assert module.ENGINE_SPEC_INDEX[EXTERNAL].label == "External"
	assert "Newer" not in (workspace / EXTERNAL / EXTERNAL / "manifest.json").read_text(encoding="utf-8")

	module = load().module
	assert module.ENGINE_SPEC_INDEX[EXTERNAL].label == "Newer"
	assert module.WAITING_IMPORTS == []


def test_an_archive_with_an_engine_that_is_too_new_is_refused(load, tmp_path):
	archive = make_zip(tmp_path / "engine.zip", package_of("New", **TOO_NEW))
	assert load().module.import_archive(str(archive)) == [("New", "7.3")]
	assert not (tmp_path / "WorldVoice-workspace/_import").exists()


def test_an_import_that_became_too_new_waits(load, tmp_path, monkeypatch):
	# As after a downgrade, or for an archive in the add-on's core folder, which nobody compares.
	archive = make_zip(tmp_path / "engine.zip", package_of(EXTERNAL, **TOO_NEW))
	load_archive_import(monkeypatch).unpack(archive, tmp_path / "WorldVoice-workspace")
	engines = load()
	assert engines.module.WAITING_IMPORTS == [("engine.zip", [(EXTERNAL, "7.3")])]
	assert engines.module.ENGINE_SPEC_INDEX[EXTERNAL].needs_worldvoice is None
	assert [level for level, *_message in engines.logged] == ["warning"]


def test_nothing_is_put_in_place_when_nvda_may_not_write(load, tmp_path):
	archive = make_zip(tmp_path / "engine.zip", package_of(EXTERNAL, label="Newer"))
	load().module.import_archive(str(archive))
	module = load(writable=False).module
	assert module.ENGINE_SPEC_INDEX[EXTERNAL].label == "External"
	assert module.WAITING_IMPORTS == [("engine.zip", [])]


def test_engines_that_are_half_in_place_are_left_out_but_never_worldvoices_own(load, tmp_path):
	workspace = tmp_path / "WorldVoice-workspace"
	module = load().module
	before = [spec.name for spec in module.ENGINE_SPECS]
	names = ("ve", EXTERNAL.upper(), "OneCore", "Espeak", "SAPI5")
	files = {f"{name}/lib/a.dll": "new" for name in names}
	module.import_archive(str(make_zip(tmp_path / "engine.zip", files)))
	(workspace / "_import/1/old").mkdir()

	module = load(writable=False).module
	assert "VE" in before
	assert [spec.name for spec in module.ENGINE_SPECS] == [
		name for name in before if name not in ("VE", EXTERNAL)
	]
	assert set(module.ENGINE_SPEC_INDEX) == {spec.name for spec in module.ENGINE_SPECS}


def test_a_broken_import_never_keeps_worldvoice_from_loading(load, tmp_path):
	here = tmp_path / "WorldVoice-workspace/_import/1"
	here.mkdir(parents=True)
	(here / "files.json").write_text("no json", encoding="utf-8")
	engines = load()
	assert EXTERNAL in engines.module.ENGINE_SPEC_INDEX
	assert engines.module.WAITING_IMPORTS == [("1", [])]
	assert [level for level, *_message in engines.logged] == ["warning"]
