"""Finding the engines, which WorldVoice version they need, and loading the enabled ones."""

import importlib
import json
import sys
import zipfile
from pathlib import Path
from types import ModuleType

import pytest
from addon_loader import alias_package
from archive_import_harness import Log, load_archive_import, make_zip, write
from hypothesis import HealthCheck, given, settings, strategies as st
from source_rules import ENGINES_KEPT_ELSEWHERE

WORLDVOICE = Path(__file__).resolve().parents[1] / "addon" / "synthDrivers" / "WorldVoice"
PACKAGE = "discovery_test_worldvoice"


@pytest.fixture
def discovery(stub_modules, monkeypatch):
	for name in tuple(sys.modules):
		if name.startswith(PACKAGE + "."):
			monkeypatch.delitem(sys.modules, name)
	stub_modules.package(PACKAGE, WORLDVOICE)
	stub_modules.package(PACKAGE + ".engineRegistry", WORLDVOICE / "engineRegistry")
	monkeypatch.setattr(sys, "path", list(sys.path))
	return importlib.import_module(PACKAGE + ".engineRegistry.discovery")


def engine_module(monkeypatch, name, voice):
	module = ModuleType(name)
	if voice is not None:
		module.Voice = voice
	monkeypatch.setitem(sys.modules, name, module)


def spec(discovery, name, module_name, tmp_path, enabled=True):
	return discovery.EngineSpec(name, name, "internal", module_name, str(tmp_path), enabled)


def test_ready_engines_load_in_spec_order_with_timing(discovery, monkeypatch, tmp_path):
	ready = type("Voice", (), {"engine": "B", "ready": classmethod(lambda cls: True)})
	engine_module(monkeypatch, "fake_b", ready)
	engine_module(
		monkeypatch,
		"fake_a",
		type("Voice", (), {"engine": "A", "ready": classmethod(lambda cls: True)}),
	)
	log = Log()
	specs = [
		spec(discovery, "B", "fake_b", tmp_path),
		spec(discovery, "A", "fake_a", tmp_path),
		spec(discovery, "C", "fake_c", tmp_path, enabled=False),
	]
	loaded = discovery.load_enabled_engine_classes(specs, {}, logger=log)
	assert list(loaded) == ["B", "A"] and loaded["B"] is ready
	timings = [message.rsplit(" ", 1)[0] for level, message in log.lines if level == "debug"]
	assert timings[:4] == [
		"WorldVoice init timing: ready check B module import",
		"WorldVoice init timing: ready check B Voice lookup",
		"WorldVoice init timing: ready check B voice.ready",
		"WorldVoice init timing: ready check B total",
	]


def test_failures_are_logged_and_timed(discovery, monkeypatch, tmp_path):
	engine_module(monkeypatch, "fake_missing", None)

	def broken(cls):
		raise RuntimeError("boom")

	engine_module(
		monkeypatch,
		"fake_broken",
		type("Voice", (), {"engine": "Broken", "ready": classmethod(broken)}),
	)
	log = Log()
	specs = [
		spec(discovery, "Missing", "fake_missing", tmp_path),
		spec(discovery, "Broken", "fake_broken", tmp_path),
	]
	assert discovery.load_enabled_engine_classes(specs, {}, logger=log) == {}
	# Each failure gives exactly one record and leaves its engine out.
	assert [entry for entry in log.lines if entry[0] != "debug"] == [
		("warning", "Skipping Missing engine candidate: Voice export missing"),
		("error", "Failed to load ready state for Broken: boom"),
	]
	timings = [message.rsplit(" ", 1)[0] for level, message in log.lines if level == "debug"]
	assert "WorldVoice init timing: ready check Broken voice.ready" in timings
	assert timings[-1] == "WorldVoice init timing: ready check Broken total"


def test_discovery_without_a_logger_reports_through_stdlib_logging(discovery, tmp_path, caplog):
	root = tmp_path / "internal"
	(root / "Broken").mkdir(parents=True)
	(root / "Broken" / "__init__.py").write_text("", encoding="utf-8")
	(root / "Broken" / "manifest.json").write_text("{", encoding="utf-8")
	with caplog.at_level("WARNING", logger=discovery.__name__):
		assert discovery.discover_engine_specs(root, "pkg.driver", tmp_path / "external") == []
	assert [record.name for record in caplog.records] == [discovery.__name__]
	assert "Skipping Broken engine candidate: invalid manifest" in caplog.records[0].getMessage()


def write_engine(package_dir, manifest=None):
	"""A package directory with an __init__.py and, unless manifest is None, a manifest.json."""
	package_dir.mkdir(parents=True)
	(package_dir / "__init__.py").write_text("", encoding="utf-8")
	if manifest is not None:
		(package_dir / "manifest.json").write_text(manifest, encoding="utf-8")


def test_discovery_reads_internal_then_external_engines_and_their_manifests(discovery, tmp_path):
	internal = tmp_path / "src" / "pkg" / "driver"
	write_engine(internal / "Beta", '{"label": "", "defaultEnabled": "false"}')
	write_engine(internal / "Alpha", '{"label": "Alpha Engine"}')
	write_engine(internal / "NoManifest")
	write_engine(internal / "ListManifest", "[]")
	(internal / "NotPackage").mkdir()
	(internal / "NotPackage/manifest.json").write_text("{}", encoding="utf-8")
	(internal / "notes.txt").write_text("", encoding="utf-8")
	external = tmp_path / "workspace"
	write_engine(external / "Ext" / "Ext", "{}")
	write_engine(external / "On" / "On", '{"label": "Switched on", "defaultEnabled": true}')
	write_engine(external / "Bare" / "Bare")
	write_engine(external / "Broken" / "Broken", "{")
	(external / "Loose").mkdir()
	(external / "readme.txt").write_text("", encoding="utf-8")
	log = Log()

	specs = discovery.discover_engine_specs(internal, "pkg.driver", external, logger=log)

	assert specs == [
		# Bundled engines are subpackages of the running add-on: they need no folder on sys.path.
		discovery.EngineSpec("Alpha", "Alpha Engine", "internal", "pkg.driver.Alpha", None, True),
		# An empty label falls back to the name; a string flag is read as a boolean.
		discovery.EngineSpec("Beta", "Beta", "internal", "pkg.driver.Beta", None, False),
		# External engines import from their own folder and are off unless they say otherwise.
		discovery.EngineSpec("Ext", "Ext", "external", "Ext", str(external / "Ext"), False),
		discovery.EngineSpec("On", "Switched on", "external", "On", str(external / "On"), True),
	]
	assert ("debug", "Skipping NoManifest engine candidate: manifest missing") in log.lines
	assert ("debug", "Skipping Bare engine candidate: manifest missing") in log.lines
	assert ("warning", "Skipping ListManifest engine candidate: manifest must be a JSON object") in log.lines
	assert any(
		level == "warning" and message.startswith("Skipping Broken engine candidate: invalid manifest")
		for level, message in log.lines
	)


def test_a_bundled_engine_loads_without_a_change_to_sys_path(discovery, monkeypatch, tmp_path, imported):
	imported.append("bundled_test.driver.Alpha")
	driver = tmp_path / "bundled_test" / "driver"
	write_engine(driver / "Alpha", "{}")
	(driver / "Alpha" / "__init__.py").write_text(
		"class Voice:\n\t@classmethod\n\tdef ready(cls):\n\t\treturn True\n",
		encoding="utf-8",
	)
	# Imported from a folder that is not on sys.path, as NVDA imports the add-on's synthDrivers package.
	alias_package(monkeypatch, "bundled_test", driver.parent)
	alias_package(monkeypatch, "bundled_test.driver", driver)
	path_before = list(sys.path)

	[alpha] = discovery.discover_engine_specs(driver, "bundled_test.driver", tmp_path / "missing")
	voice = discovery.load_engine_class(alpha)

	assert voice.__module__ == "bundled_test.driver.Alpha"
	assert sys.path == path_before


def test_discovery_without_engine_folders_finds_nothing(discovery, tmp_path):
	assert discovery.discover_engine_specs(tmp_path / "a" / "driver", "a.driver", tmp_path / "missing") == []


@pytest.mark.parametrize(
	("value", "enabled"),
	[(True, True), (False, False), ("True", True), ("false", False), ("0", False), ("", False)],
)
def test_a_configured_engine_flag_overrides_the_manifest_default(discovery, tmp_path, value, enabled):
	engine = spec(discovery, "A", "fake_a", tmp_path, enabled=not enabled)
	assert discovery.get_engine_enabled({"A": value}, engine) is enabled
	assert discovery.get_engine_enabled({}, engine) is (not enabled)


@pytest.fixture
def imported():
	"""Names of modules a test imports for real; they leave sys.modules when it ends."""
	names = []
	yield names
	for name in names:
		sys.modules.pop(name, None)


def test_enabled_engines_import_from_their_root_and_must_be_ready_and_named(
	discovery,
	monkeypatch,
	tmp_path,
	imported,
):
	imported.append("wv_discovery_ready_engine")
	package = tmp_path / "root" / "wv_discovery_ready_engine"
	write_engine(package)
	(package / "__init__.py").write_text(
		"class Voice:\n\tengine = 'Ready'\n\n\t@classmethod\n\tdef ready(cls):\n\t\treturn True\n",
		encoding="utf-8",
	)
	engine_module(
		monkeypatch,
		"fake_renamed",
		type("Voice", (), {"engine": "Other", "ready": classmethod(lambda cls: True)}),
	)
	engine_module(
		monkeypatch,
		"fake_unready",
		type("Voice", (), {"engine": "Unready", "ready": classmethod(lambda cls: False)}),
	)
	engine_module(monkeypatch, "fake_off", type("Voice", (), {"ready": classmethod(lambda cls: True)}))
	log = Log()
	root = str(package.parent)
	specs = [
		discovery.EngineSpec("Ready", "Ready", "external", "wv_discovery_ready_engine", root, False),
		spec(discovery, "Renamed", "fake_renamed", tmp_path),
		spec(discovery, "Unready", "fake_unready", tmp_path),
		spec(discovery, "Off", "fake_off", tmp_path),
	]

	loaded = discovery.load_enabled_engine_classes(specs, {"Ready": "True", "Off": False}, logger=log)

	# The external engine is off by default; the config turns it on and its root joins sys.path.
	assert list(loaded) == ["Ready"]
	assert loaded["Ready"].__module__ == "wv_discovery_ready_engine"
	assert root in sys.path
	warnings = [message for level, message in log.lines if level == "warning"]
	assert warnings == ["Skipping Renamed engine candidate: Voice.engine mismatch (Other)"]
	assert any("ready check Unready voice.ready" in message for _, message in log.lines)
	assert not any("ready check Off" in message for _, message in log.lines)


# A workspace engine is a plugin its author updates; a bundled one is fixed in WorldVoice itself.
STALE_PLUGIN = (
	"Skipping Stale engine candidate: plugin uses the pre-rename contract name(s) {}; update the plugin"
)
STALE_BUNDLED = "Skipping Stale engine candidate: bundled engine uses the pre-rename contract name(s) {}; update WorldVoice"


def test_plugin_with_old_contract_names_is_reported(discovery, monkeypatch, tmp_path):
	old, new, member = "extra_capabilities", "extraCapabilities", frozenset({"waitfactor"})
	# A plugin built for the contract before phase 47c would fail when its core is created, or
	# silently lose its drain profile or capabilities: discovery skips it before asking ready().
	asked = []
	voice = type(
		"Voice",
		(),
		{"engine": "Stale", "ready": classmethod(lambda cls: asked.append(cls) or True), old: member},
	)
	engine_module(monkeypatch, "fake_stale", voice)
	log = Log()

	plugin = discovery.EngineSpec("Stale", "Stale", "external", "fake_stale", str(tmp_path), True)

	loaded = discovery.load_enabled_engine_classes([plugin], {}, logger=log)

	assert loaded == {}
	assert asked == []
	assert [message for level, message in log.lines if level == "error"] == [
		STALE_PLUGIN.format(f"{old} (now {new})"),
	]


MAPPED = "Mapping {} engine candidate's pre-rename contract name synth_driver_class onto synthDriverClass for now; {}"


class OldDriver:
	pass


def test_plugin_with_only_the_old_driver_class_name_is_mapped_and_loaded(discovery, monkeypatch, tmp_path):
	# Decided by the user (2026-10-28): the Neural, IBM and AISound plugins in use differ from the
	# new contract only in synth_driver_class, so discovery maps it onto synthDriverClass and warns.
	asked = []
	base = type("BaseVoice", (), {"synthDriverClass": None})
	voice = type(
		"Voice",
		(base,),
		{
			"engine": "Stale",
			"ready": classmethod(lambda cls: asked.append(cls) or True),
			"synth_driver_class": OldDriver,
		},
	)
	engine_module(monkeypatch, "fake_stale", voice)
	log = Log()
	plugin = discovery.EngineSpec("Stale", "Stale", "external", "fake_stale", str(tmp_path), True)

	loaded = discovery.load_enabled_engine_classes([plugin], {}, logger=log)

	assert loaded == {"Stale": voice}
	assert voice.synthDriverClass is OldDriver
	assert base.synthDriverClass is None
	assert asked == [voice]
	assert [message for level, message in log.lines if level in ("warning", "error")] == [
		MAPPED.format("Stale", "update the plugin"),
	]


def test_plugin_with_both_driver_class_names_keeps_the_new_one_quietly(discovery, monkeypatch, tmp_path):
	voice = type(
		"Voice",
		(),
		{
			"engine": "Both",
			"ready": classmethod(lambda cls: True),
			"synthDriverClass": object,
			"synth_driver_class": OldDriver,
		},
	)
	engine_module(monkeypatch, "fake_both", voice)
	log = Log()
	plugin = discovery.EngineSpec("Both", "Both", "external", "fake_both", str(tmp_path), True)

	loaded = discovery.load_enabled_engine_classes([plugin], {}, logger=log)

	assert loaded == {"Both": voice}
	assert voice.synthDriverClass is object
	assert [message for level, message in log.lines if level in ("warning", "error")] == []


def test_old_driver_class_name_with_another_old_name_is_still_skipped(discovery, monkeypatch, tmp_path):
	voice = type(
		"Voice",
		(),
		{
			"engine": "Stale",
			"ready": classmethod(lambda cls: True),
			"synth_driver_class": OldDriver,
			"drain_profile": None,
		},
	)
	engine_module(monkeypatch, "fake_stale", voice)
	log = Log()
	plugin = discovery.EngineSpec("Stale", "Stale", "external", "fake_stale", str(tmp_path), True)

	loaded = discovery.load_enabled_engine_classes([plugin], {}, logger=log)

	assert loaded == {}
	assert "synthDriverClass" not in vars(voice)
	assert [message for level, message in log.lines if level in ("warning", "error")] == [
		STALE_PLUGIN.format("synth_driver_class (now synthDriverClass), drain_profile (now drainProfile)"),
	]


def test_old_contract_names_are_listed_together_and_inherited_ones_count(discovery, monkeypatch, tmp_path):
	helper = type("Helper", (), {"create_core": classmethod(lambda cls: object())})
	stale = type("Voice", (helper,), {"engine": "Stale", "drain_profile": None})
	fresh = type(
		"Voice",
		(),
		{
			"engine": "Fresh",
			"synthDriverClass": object,
			"createCore": classmethod(lambda cls: object()),
			"ready": classmethod(lambda cls: True),
		},
	)
	engine_module(monkeypatch, "fake_stale", stale)
	engine_module(monkeypatch, "fake_fresh", fresh)
	log = Log()
	specs = [
		spec(discovery, "Stale", "fake_stale", tmp_path),
		spec(discovery, "Fresh", "fake_fresh", tmp_path),
	]

	loaded = discovery.load_enabled_engine_classes(specs, {}, logger=log)

	assert loaded == {"Fresh": fresh}
	assert [message for level, message in log.lines if level == "error"] == [
		STALE_BUNDLED.format("drain_profile (now drainProfile), create_core (now createCore)"),
	]


# The WorldVoice version an engine asks for (2026-12-26-engine-interface-design.md, 3.3)

KEY = "minimumWorldVoiceVersion"


def discover(discovery, tmp_path, version="7.2", log=None):
	return discovery.discover_engine_specs(
		tmp_path / "driver",
		"no_such_package.driver",
		tmp_path / "workspace",
		logger=log or Log(),
		worldvoice_version=version,
	)


@pytest.mark.parametrize(
	("needed", "running", "missing"),
	[
		("7.2", "7.2", False),
		("7.2", "7.2.0", False),
		("7.2.0", "7.2", False),
		("7.2", "7.10", False),
		("7.2", "8.0", False),
		("7.2", "7.1", True),
		("7.2", "7.1.9", True),
		("7.10", "7.9", True),
		# A test build is the version it starts with, and a build named by its date is newer than any.
		("7.2", "7.2-test-round10-1-9999", False),
		("7.2", "6.2-master-bc6c869", True),
		("7.2", "2026.11.5", False),
		# Without a number to compare, no engine is refused.
		("7.2", "dev", False),
		("7.2", "", False),
	],
)
def test_an_engine_is_refused_only_by_an_older_worldvoice(discovery, needed, running, missing):
	log = Log()
	assert discovery.missing_version({KEY: needed}, "VE", running, log) == (needed if missing else None)
	assert log.lines == []


def test_a_version_of_any_length_is_read_without_an_error(discovery):
	# Python refuses to convert a number of more than 4300 digits.
	digits = "9" * 5000
	log = Log()
	assert discovery.missing_version({KEY: digits}, "VE", "7.2", log) is None
	assert [level for level, _message in log.lines] == ["warning"]
	assert discovery.missing_version({KEY: "7.2"}, "VE", digits, log) is None


@pytest.mark.parametrize("value", [7.2, 8, True, "", "v8", "8.0-beta", "8.", ".8", "8 ", "٨.٠", ["8"], {}])
def test_a_value_that_is_no_version_is_reported_and_refuses_nothing(discovery, value):
	log = Log()
	assert discovery.missing_version({KEY: value}, "VE", "7.2", log) is None
	assert log.lines == [
		("warning", f'VE engine candidate: ignoring {KEY} {value!r}, which is not a version such as "7.1"'),
	]


@pytest.mark.parametrize("manifest", [{}, {KEY: None}])
def test_an_engine_that_asks_for_no_version_is_never_refused(discovery, manifest):
	log = Log()
	assert discovery.missing_version(manifest, "VE", "0.1", log) is None
	assert log.lines == []


numbers = st.lists(st.integers(0, 99), min_size=1, max_size=4)


@settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
	needed=numbers,
	running=numbers,
	zeros=st.integers(0, 2),
	suffix=st.sampled_from(["", "-test-1-9999", "beta", " (master)"]),
)
def test_versions_compare_as_lists_of_numbers(discovery, needed, running, zeros, suffix):
	def text(parts):
		return ".".join(map(str, parts))

	refused = discovery.missing_version({KEY: text(needed)}, "E", text(running + [0] * zeros) + suffix, Log())
	padded = [(parts + [0] * 4)[:4] for parts in (running, needed)]
	assert (refused is not None) == (padded[0] < padded[1])


@settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(needed=st.text(), running=st.text())
def test_no_version_text_raises(discovery, needed, running):
	discovery.missing_version({KEY: needed}, "E", running, Log())


def test_an_engine_that_needs_a_newer_worldvoice_is_listed_as_such_and_not_imported(discovery, tmp_path):
	# Its module may use names this WorldVoice does not have, so it must not run.
	package = tmp_path / "workspace/New/New"
	write_engine(package, json.dumps({"label": "New engine", KEY: "7.3"}))
	(package / "__init__.py").write_text("raise AssertionError('imported')", encoding="utf-8")
	log = Log()

	(engine,) = discover(discovery, tmp_path, log=log)

	assert (engine.name, engine.label, engine.needs_worldvoice) == ("New", "New engine", "7.3")
	assert log.lines == [
		("warning", "Skipping New engine candidate: it needs WorldVoice 7.3 or later, and this is 7.2"),
	]
	log.lines.clear()
	assert discovery.load_enabled_engine_classes([engine], {"New": True}, logger=log) == {}
	# Discovery has said it; the settings panel asks again each time it opens.
	assert log.lines == []


def test_the_version_a_bundled_engine_asks_for_is_not_compared(discovery, tmp_path):
	# It is part of this WorldVoice, whose version may still be that of the last release.
	write_engine(tmp_path / "driver/VE", json.dumps({KEY: "99.0"}))
	log = Log()
	assert [engine.needs_worldvoice for engine in discover(discovery, tmp_path, log=log)] == [None]
	assert log.lines == []


@pytest.mark.parametrize("needed", ["7.2", "v9"])
def test_a_workspace_engine_with_this_version_or_none_is_not_refused(discovery, tmp_path, needed):
	write_engine(tmp_path / "workspace/VE/VE", json.dumps({KEY: needed}))
	log = Log()
	assert [engine.needs_worldvoice for engine in discover(discovery, tmp_path, log=log)] == [None]
	assert [message.split(" engine candidate")[0] for _level, message in log.lines] == ["VE"] * (
		needed == "v9"
	)


# One listing for each engine name (2026-12-26-engine-interface-design.md, 3.5)

READY = """
class Voice:
	@classmethod
	def ready(cls):
		return {ready}
"""


@pytest.fixture
def bundled(monkeypatch, tmp_path):
	"""A bundled VE that must not be imported, in the package discover() names."""
	package = tmp_path / "driver/VE"
	write_engine(package, '{"label": "Bundled"}')
	(package / "__init__.py").write_text("raise AssertionError('imported')", encoding="utf-8")
	alias_package(monkeypatch, "no_such_package")
	alias_package(monkeypatch, "no_such_package.driver", tmp_path / "driver")


def in_use(tmp_path, folder="VE/VE"):
	return ("info", f"Using the VE engine in {tmp_path / 'workspace' / folder}, not the one in the add-on")


@pytest.mark.parametrize("ready", [True, False])
def test_a_workspace_engine_replaces_the_bundled_one(discovery, bundled, imported, tmp_path, ready):
	# Also when it is not ready: a quiet return to the bundled engine would hide that the user's is broken.
	imported.append("VE")
	package = tmp_path / "workspace/VE/VE"
	write_engine(package, '{"label": "Mine", "defaultEnabled": true}')
	(package / "__init__.py").write_text(READY.format(ready=ready), encoding="utf-8")
	log = Log()

	specs = discover(discovery, tmp_path, log=log)

	assert [(engine.name, engine.label, engine.source) for engine in specs] == [("VE", "Mine", "external")]
	assert log.lines == [in_use(tmp_path)]
	loaded = discovery.load_enabled_engine_classes(specs, {}, logger=log)
	assert [voice.__module__ for voice in loaded.values()] == (["VE"] if ready else [])
	assert [line for line in log.lines if line[0] == "error"] == []


def test_a_workspace_engine_that_needs_a_newer_worldvoice_still_replaces(discovery, bundled, tmp_path):
	write_engine(tmp_path / "workspace/VE/VE", json.dumps({KEY: "7.3"}))
	log = Log()
	(engine,) = discover(discovery, tmp_path, log=log)
	assert engine.needs_worldvoice == "7.3"
	assert log.lines == [
		in_use(tmp_path),
		("warning", "Skipping VE engine candidate: it needs WorldVoice 7.3 or later, and this is 7.2"),
	]


def test_replacing_one_engine_leaves_the_others(discovery, bundled, tmp_path):
	for name in ("A", "NoManifest", "Z"):
		write_engine(tmp_path / "driver" / name, None if name == "NoManifest" else "{}")
	write_engine(tmp_path / "workspace/B/B", "{}")
	write_engine(tmp_path / "workspace/VE/VE", "{}")
	specs = discover(discovery, tmp_path)
	# The bundled engines come first, each group by name.
	assert [(engine.name, engine.source) for engine in specs] == [
		("A", "internal"),
		("Z", "internal"),
		("B", "external"),
		("VE", "external"),
	]


def test_a_workspace_engine_with_a_broken_manifest_still_replaces(discovery, bundled, tmp_path):
	write_engine(tmp_path / "workspace/VE/VE", "{")
	log = Log()
	assert discover(discovery, tmp_path, log=log) == []
	assert log.lines[0] == in_use(tmp_path)
	assert log.lines[1][1].startswith("Skipping VE engine candidate: invalid manifest")


def test_the_data_of_a_bundled_engine_does_not_replace_it(discovery, bundled, tmp_path):
	# Every VE user has common and lib here. A package without a manifest is no engine either.
	workspace = tmp_path / "workspace"
	(workspace / "VE/common").mkdir(parents=True)
	(workspace / "VE/lib").mkdir()
	assert [engine.source for engine in discover(discovery, tmp_path)] == ["internal"]
	# Not even a package, when it has another name than its folder.
	write_engine(workspace / "VE/tools", "{}")
	assert [engine.source for engine in discover(discovery, tmp_path)] == ["internal"]
	(workspace / "VE/VE").mkdir()
	(workspace / "VE/VE/manifest.json").write_text("{}", encoding="utf-8")
	assert [engine.source for engine in discover(discovery, tmp_path)] == ["internal"]
	(workspace / "VE/VE/manifest.json").unlink()
	(workspace / "VE/VE/__init__.py").write_text("", encoding="utf-8")
	log = Log()
	assert [engine.source for engine in discover(discovery, tmp_path, log=log)] == ["internal"]
	assert log.lines == [("debug", "Skipping VE engine candidate: manifest missing")]


def test_a_folder_that_differs_in_case_has_the_name_of_the_package(discovery, bundled, tmp_path):
	# Windows unpacks VE/VE/ into an older data folder ve, and Python imports VE only as VE.
	write_engine(tmp_path / "workspace/ve/VE", "{}")
	log = Log()
	(engine,) = discover(discovery, tmp_path, log=log)
	assert (engine.name, engine.module_name, engine.source) == ("VE", "VE", "external")
	assert engine.import_root == str(tmp_path / "workspace/ve")
	assert log.lines == [in_use(tmp_path, "ve/VE")]


def test_a_package_whose_own_name_differs_in_case_replaces_too(discovery, bundled, tmp_path):
	# Two engines that Windows cannot tell apart would share one import; the name check then reports it.
	write_engine(tmp_path / "workspace/VE/ve", "{}")
	assert [(engine.name, engine.source) for engine in discover(discovery, tmp_path)] == [("ve", "external")]


@pytest.mark.parametrize("name", ["Espeak", "espeak", "OneCore", "SAPI5"])
def test_no_workspace_folder_replaces_an_engine_of_worldvoices_own(discovery, tmp_path, name):
	write_engine(tmp_path / "driver/Espeak", "{}")
	package = tmp_path / "workspace" / name / name
	write_engine(package, "{}")
	log = Log()
	specs = discover(discovery, tmp_path, log=log)
	assert [(engine.name, engine.source) for engine in specs] == [("Espeak", "internal")]
	assert log.lines == [
		("warning", f"Ignoring {package}: {name} is one of WorldVoice's own engines"),
	]


def test_own_engines_are_those_that_are_not_kept_elsewhere(discovery):
	bundled = {path.parent.name for path in (WORLDVOICE / "driver").glob("*/manifest.json")}
	assert bundled - ENGINES_KEPT_ELSEWHERE == discovery.OWN_ENGINES


def deny(monkeypatch, method, denied):
	"""Path.method raises for the path denied. Windows has more reasons than a missing permission."""
	real = getattr(Path, method)

	def call(path, *args, **kwargs):
		if path == denied:
			raise OSError("denied")
		return real(path, *args, **kwargs)

	monkeypatch.setattr(Path, method, call)


@pytest.mark.parametrize(
	("method", "denied", "found", "warning"),
	[
		("iterdir", "workspace", ["A", "VE"], "Cannot look for engines in {}: denied"),
		("is_dir", "workspace", ["A", "VE"], "Cannot look for engines in {}: denied"),
		(
			"iterdir",
			"workspace/VE",
			["A", "VE", "Z"],
			"Skipping VE engine candidate: {} cannot be read (denied)",
		),
		(
			"is_dir",
			"workspace/VE",
			["A", "VE", "Z"],
			"Skipping VE engine candidate: {} cannot be read (denied)",
		),
		(
			"is_file",
			"workspace/VE/VE/manifest.json",
			["A", "VE", "Z"],
			"Skipping VE engine candidate: {} cannot be read (denied)",
		),
		("iterdir", "driver", ["VE", "Z"], "Cannot look for engines in {}: denied"),
		(
			"is_file",
			"driver/A/__init__.py",
			["VE", "Z"],
			"Skipping A engine candidate: {} cannot be read (denied)",
		),
		(
			"is_file",
			"driver/A/manifest.json",
			["VE", "Z"],
			"Skipping A engine candidate: {} cannot be read (denied)",
		),
	],
)
def test_what_cannot_be_read_is_reported_and_the_other_engines_are_found(
	discovery,
	bundled,
	monkeypatch,
	tmp_path,
	method,
	denied,
	found,
	warning,
):
	# An error here would come out of the import of WorldVoice and leave it without any engine.
	write_engine(tmp_path / "driver/A", "{}")
	write_engine(tmp_path / "workspace/VE/VE", "{}")
	write_engine(tmp_path / "workspace/Z/Z", "{}")
	deny(monkeypatch, method, tmp_path / denied)
	log = Log()

	assert [engine.name for engine in discover(discovery, tmp_path, log=log)] == found

	top = Path(*Path(denied).parts[:2])
	assert ("warning", warning.format(tmp_path / top)) in log.lines
	assert len([line for line in log.lines if line[0] == "warning"]) == 1


def test_a_plain_file_in_the_workspace_is_passed_over_without_a_word(discovery, tmp_path):
	(tmp_path / "workspace").mkdir()
	(tmp_path / "workspace/readme.txt").write_text("", encoding="utf-8")
	log = Log()
	assert discover(discovery, tmp_path, log=log) == []
	assert log.lines == []


# The engines in an unpacked archive (2026-12-26-import-files-in-use-design.md, 4.2)


TOO_NEW = json.dumps({"label": "VE engine", KEY: "7.3"})


@pytest.mark.parametrize(
	("members", "found"),
	[
		({"VE/VE/manifest.json": TOO_NEW}, [("VE engine", "7.3")]),
		({"VE/VE/manifest.json": json.dumps({KEY: "7.3"})}, [("VE", "7.3")]),
		({"ve/VE/Manifest.json": TOO_NEW}, [("VE engine", "7.3")]),
		# Unpacking drops roots and dots from the path, so these replace VE/VE too.
		*(
			({f"{prefix}VE/VE/manifest.json": json.dumps({KEY: "7.3"})}, [("VE", "7.3")])
			for prefix in ("./", "/", "../", "//", "/../../")
		),
		({"VE/./VE//manifest.json": TOO_NEW}, [("VE engine", "7.3")]),
		(
			{"IBM/IBM/manifest.json": "{}", "VE/VE/manifest.json": TOO_NEW, "X/X/manifest.json": TOO_NEW},
			[("VE engine", "7.3"), ("VE engine", "7.3")],
		),
		({"VE/VE/manifest.json": json.dumps({KEY: "7.2"})}, []),
		({"VE/VE/manifest.json": "{}"}, []),
		# Voice data, and manifests that are not an engine's.
		({"VE/common/voice.dat": "x", "VE/lib/": ""}, []),
		({"manifest.json": TOO_NEW, "VE/manifest.json": TOO_NEW, "VE/other/manifest.json": TOO_NEW}, []),
		({"VE/VE/driver/manifest.json": TOO_NEW}, []),
		# Discovery reports these once they are in place, as for files copied by hand.
		({"VE/VE/manifest.json": "{"}, []),
		({"VE/VE/manifest.json": b"\xff"}, []),
		({"VE/VE/manifest.json": "[]"}, []),
	],
)
def test_an_unpacked_archive_names_the_engines_that_need_a_newer_worldvoice(
	discovery,
	monkeypatch,
	tmp_path,
	members,
	found,
):
	def refusal(root, files):
		return discovery.unpacked_engines_too_new(root, files, "7.2", Log())

	archive = make_zip(tmp_path / "engine.zip", members)
	assert load_archive_import(monkeypatch).unpack(archive, tmp_path / "workspace", refusal) == found


def test_every_unpacked_manifest_is_read(discovery, tmp_path):
	members = {
		"readme.txt": "",
		"A/A/manifest.json": "{",
		"B/B/manifest.json": "[]",
		"C/C/manifest.json": json.dumps({KEY: "v9"}),
		"VE/VE/manifest.json": TOO_NEW,
	}
	write(tmp_path, members)
	log = Log()
	files = [Path(name) for name in members]
	assert discovery.unpacked_engines_too_new(tmp_path, files, "7.2", log) == [("VE engine", "7.3")]
	((_level, message),) = log.lines
	assert message.startswith("C engine candidate: ignoring")


def test_a_manifest_that_cannot_be_opened_is_an_error(discovery, tmp_path):
	# Its needed version is unknown, so the import must not go on.
	with pytest.raises(OSError):
		discovery.unpacked_engines_too_new(tmp_path, [Path("VE/VE/manifest.json")], "7.2", Log())


# Reading an archive before it is imported (2026-12-26-engine-interface-design.md, 3.4)


def archive_of(tmp_path, members):
	path = tmp_path / "engine.zip"
	with zipfile.ZipFile(path, "w") as archive:
		for name, content in members.items():
			archive.writestr(name, content)
	return path


@pytest.mark.parametrize(
	("members", "found"),
	[
		({"VE/VE/manifest.json": TOO_NEW}, [("VE engine", "7.3")]),
		({"VE/VE/manifest.json": json.dumps({KEY: "7.3"})}, [("VE", "7.3")]),
		({"ve/VE/Manifest.json": TOO_NEW}, [("VE engine", "7.3")]),
		# The import drops drives, shares, roots and dots from the path, so these replace VE/VE too.
		*(
			({f"{prefix}VE/VE/manifest.json": json.dumps({KEY: "7.3"})}, [("VE", "7.3")])
			for prefix in ("./", "/", "../", "C:/", "C:", "//server/share/", "\\", "/../../")
		),
		({"VE\\VE\\manifest.json": TOO_NEW}, [("VE engine", "7.3")]),
		({"VE/./VE//manifest.json": TOO_NEW}, [("VE engine", "7.3")]),
		({"VE /VE./manifest.json": json.dumps({KEY: "7.3"})}, [("VE", "7.3")]),
		(
			{"IBM/IBM/manifest.json": "{}", "VE/VE/manifest.json": TOO_NEW, "X/X/manifest.json": TOO_NEW},
			[("VE engine", "7.3"), ("VE engine", "7.3")],
		),
		({"VE/VE/manifest.json": json.dumps({KEY: "7.2"})}, []),
		({"VE/VE/manifest.json": "{}"}, []),
		# Voice data, and manifests that are not an engine's.
		({"VE/common/voice.dat": "x", "VE/lib/": ""}, []),
		({"manifest.json": TOO_NEW, "VE/manifest.json": TOO_NEW, "VE/other/manifest.json": TOO_NEW}, []),
		({"VE/VE/driver/manifest.json": TOO_NEW}, []),
		# Discovery reports these after the import, as for files copied by hand.
		({"VE/VE/manifest.json": "{"}, []),
		({"VE/VE/manifest.json": b"\xff"}, []),
		({"VE/VE/manifest.json": "[]"}, []),
	],
)
def test_an_archive_names_the_engines_that_need_a_newer_worldvoice(discovery, tmp_path, members, found):
	archive = archive_of(tmp_path, members)
	assert discovery.archive_engines_too_new(archive, "7.2", Log()) == found


def test_an_archive_is_read_to_its_end(discovery, tmp_path):
	archive = archive_of(
		tmp_path,
		{
			"readme.txt": "",
			"A/A/manifest.json": "{",
			"B/B/manifest.json": "[]",
			"C/C/manifest.json": json.dumps({KEY: "v9"}),
			"VE/VE/manifest.json": TOO_NEW,
		},
	)
	log = Log()
	assert discovery.archive_engines_too_new(archive, "7.2", log) == [("VE engine", "7.3")]
	((_level, message),) = log.lines
	assert message.startswith("C engine candidate: ignoring")


def test_an_archive_that_is_none_raises_as_its_import_does(discovery, tmp_path):
	(tmp_path / "broken.zip").write_text("no archive", encoding="utf-8")
	with pytest.raises(zipfile.BadZipFile):
		discovery.archive_engines_too_new(tmp_path / "broken.zip", "7.2", Log())
