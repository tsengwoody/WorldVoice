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
def engines(stub_modules, monkeypatch, tmp_path):
	for name in tuple(sys.modules):
		if name.startswith(PACKAGE + "."):
			monkeypatch.delitem(sys.modules, name)
	package = tmp_path / "WorldVoice-workspace" / EXTERNAL / EXTERNAL
	package.mkdir(parents=True)
	(package / "__init__.py").write_text(VOICE_SOURCE.format(name=EXTERNAL), encoding="utf-8")
	(package / "manifest.json").write_text('{"label": "External", "defaultEnabled": true}', encoding="utf-8")
	too_new = package.parents[1] / "wv_too_new/wv_too_new"
	too_new.mkdir(parents=True)
	(too_new / "__init__.py").write_text("raise AssertionError('imported')", encoding="utf-8")
	(too_new / "manifest.json").write_text(json.dumps(TOO_NEW), encoding="utf-8")
	logged = []
	stub_modules.module(
		"addonHandler",
		initTranslation=lambda: None,
		getCodeAddon=lambda: SimpleNamespace(manifest={"version": "7.2-test-1"}),
	)
	stub_modules.module(
		"logHandler",
		log=SimpleNamespace(
			debug=lambda *args: None,
			warning=lambda *args: logged.append(("warning", *args)),
			error=lambda *args: logged.append(("error", *args)),
		),
	)
	stub_modules.module("globalVars", appArgs=SimpleNamespace(configPath=str(tmp_path)))
	monkeypatch.setattr(sys, "path", list(sys.path))
	alias_package(monkeypatch, PACKAGE, WORLDVOICE)
	module = importlib.import_module(PACKAGE + ".engineRegistry")
	yield SimpleNamespace(module=module, logged=logged)
	sys.modules.pop(EXTERNAL, None)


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
