"""Finding the engines, which WorldVoice version they need, and loading the enabled ones."""

import importlib
import json
import os
import sys
from pathlib import Path
from types import ModuleType

import pytest
from addon_loader import alias_package
from archive_import_harness import Log, load_archive_import, make_zip, write
from hypothesis import HealthCheck, given, settings, strategies as st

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


def failing_voice(monkeypatch, name, module_name):
	"""An engine whose ready() raises the error set as its attribute error, from elsewhere with deep set."""

	def fail(error):
		raise error

	def ready(cls):
		if cls.deep:
			fail(cls.error)
		raise cls.error

	voice = type("Voice", (), {"engine": name, "ready": classmethod(ready), "deep": False})
	engine_module(monkeypatch, module_name, voice)
	return voice


def test_a_load_failure_has_its_traceback_once(discovery, monkeypatch, tmp_path):
	# The engine panel loads every engine again each time it opens.
	voice = failing_voice(monkeypatch, "Broken", "fake_broken")
	engine = spec(discovery, "Broken", "fake_broken", tmp_path)
	log = Log()

	def load(error, deep=False):
		"""What is logged about it, and whether that has a traceback."""
		voice.error, voice.deep = error, deep
		log.traced.clear()
		assert discovery.load_engine_class(engine, log) is None
		return log.lines[-2], len(log.traced)

	def line(message):
		return ("error", f"Failed to load ready state for Broken: {message}")

	assert load(RuntimeError("no handle 0x10")) == (line("no handle 0x10"), 1)
	# The same failure, although its message is never the same twice.
	assert load(RuntimeError("no handle 0x20")) == (line("no handle 0x20"), 0)
	# Another kind of error, and the same kind from another place.
	assert load(OSError("no handle 0x30")) == (line("no handle 0x30"), 1)
	assert load(RuntimeError("no handle 0x40"), deep=True) == (line("no handle 0x40"), 1)
	assert load(RuntimeError("no handle 0x50")) == (line("no handle 0x50"), 0)


def test_the_same_failure_of_two_engines_has_a_traceback_for_each(discovery, monkeypatch, tmp_path):
	log = Log()
	for name in ("A", "B"):
		failing_voice(monkeypatch, name, f"fake_{name}").error = RuntimeError("boom")
		discovery.load_engine_class(spec(discovery, name, f"fake_{name}", tmp_path), log)
	assert log.traced == [f"Failed to load ready state for {name}: boom" for name in ("A", "B")]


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
		# Bundled engines are subpackages of the running add-on: they are imported by their name.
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

	path_before = list(sys.path)

	loaded = discovery.load_enabled_engine_classes(specs, {"Ready": "True", "Off": False}, logger=log)

	# The external engine is off by default; the config turns it on.
	assert list(loaded) == ["Ready"]
	assert loaded["Ready"].__module__ == "wv_discovery_ready_engine"
	# The user's own files lie in its root. NVDA and other add-ons must not find them.
	assert sys.path == path_before
	warnings = [message for level, message in log.lines if level == "warning"]
	assert warnings == ["Skipping Renamed engine candidate: Voice.engine mismatch (Other)"]
	assert any("ready check Unready voice.ready" in message for _, message in log.lines)
	assert not any("ready check Off" in message for _, message in log.lines)


# Importing a package from the workspace (2026-12-29-phase62-core-engine-fixes-design.md, 5.3)

ENGINE = "wv_discovery_package"
VOICE = "\nclass Voice:\n\tready = classmethod(lambda cls: True)\n"


@pytest.fixture
def load_package(discovery, tmp_path):
	"""Write the files of the engine ENGINE below its outer folder and load it; gives its module or None."""
	outer, log = tmp_path / "workspace" / ENGINE, Log()

	def load(files):
		write(outer, files)
		# Python tells an old .pyc from its source by the time and the size, and both may be the same here.
		for cached in outer.rglob("*.pyc"):
			cached.unlink()
		engine = discovery.EngineSpec(ENGINE, ENGINE, "external", ENGINE, str(outer), True)
		voice = discovery.load_engine_class(engine, log)
		return voice and sys.modules[voice.__module__]

	load.log = log
	yield load
	for name in imported_modules():
		del sys.modules[name]


def imported_modules():
	return [name for name in sys.modules if name.partition(".")[0] == ENGINE]


def test_a_workspace_engine_imports_its_own_modules(load_package):
	source = f"from . import one\nimport {ENGINE}.two\nfrom {ENGINE}.sub.three import value\n" + VOICE
	module = load_package(
		{
			f"{ENGINE}/__init__.py": source,
			f"{ENGINE}/one.py": "",
			f"{ENGINE}/two.py": "from . import one",
			f"{ENGINE}/sub/__init__.py": "",
			f"{ENGINE}/sub/three.py": "value = 3",
		},
	)
	assert load_package.log.traced == []
	assert (module.value, module.two.one) == (3, module.one)
	# As import leaves it: resources and later imports are found through these.
	assert module.__spec__.name == module.__package__ == ENGINE
	assert importlib.import_module(ENGINE) is module
	# A second look, as when the engine panel opens, does not run the package again.
	assert load_package({}) is module


def test_an_engine_that_failed_loads_after_its_files_are_repaired(load_package):
	source = "from .part import value\n" + VOICE
	assert load_package({f"{ENGINE}/__init__.py": source, f"{ENGINE}/part.py": "other = 1"}) is None
	assert imported_modules() == []
	assert load_package({f"{ENGINE}/__init__.py": "from . import part\n1 / 0"}) is None
	# Half a package left here would be used by the next try.
	assert imported_modules() == []

	module = load_package({f"{ENGINE}/__init__.py": source, f"{ENGINE}/part.py": "value = 2"})

	assert module.value == 2


def test_a_failure_with_an_error_of_the_package_itself_has_its_traceback_once(load_package):
	# Each try imports the package anew, so its error is another class each time.
	files = {f"{ENGINE}/__init__.py": "class Refused(Exception):\n\tpass\nraise Refused('no license')"}
	for _ in range(2):
		assert load_package(files) is None
	assert load_package.log.traced == [f"Failed to load ready state for {ENGINE}: no license"]


def test_the_same_error_from_another_line_has_a_traceback_of_its_own(load_package):
	for line in ("raise OSError('gone')", "\nraise OSError('gone')"):
		assert load_package({f"{ENGINE}/__init__.py": line}) is None
	assert load_package.log.traced == [f"Failed to load ready state for {ENGINE}: gone"] * 2


def test_a_module_beside_the_package_is_not_found(load_package):
	source = "import json\ntry:\n\timport wv_beside\nexcept ImportError:\n\twv_beside = None\n" + VOICE
	module = load_package(
		{f"{ENGINE}/__init__.py": source, "json.py": "raise AssertionError", "wv_beside.py": ""},
	)
	assert module.json is json
	assert module.wv_beside is None


def test_a_package_without_its_init_file_is_an_error_that_names_the_engine(load_package):
	assert load_package({f"{ENGINE}/part.py": ""}) is None
	((level, message),) = [line for line in load_package.log.lines if line[0] != "debug"]
	assert level == "error"
	assert message.startswith(f"Failed to load ready state for {ENGINE}: ")
	assert "__init__.py" in message
	assert imported_modules() == []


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
		("7.2", "7.1", True),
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


# A number in place of text, an empty value that is not None, and each way a text misses the form.
@pytest.mark.parametrize("value", [7.2, 8, "", "v8", "8.0-beta", "8.", ".8", "8 ", "٨.٠", {}])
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


# The packages in the workspace (2026-12-26-engine-interface-design.md, 3.5)


def test_a_workspace_engine_with_a_broken_manifest_is_reported(discovery, tmp_path):
	write_engine(tmp_path / "workspace/VE/VE", "{")
	log = Log()
	assert discover(discovery, tmp_path, log=log) == []
	assert [level for level, _message in log.lines] == ["warning"]
	assert log.lines[0][1].startswith("Skipping VE engine candidate: invalid manifest")


def test_the_data_of_an_engine_is_no_package(discovery, tmp_path):
	# What is left of VE after an update has common and lib here. A package without a manifest is no engine either.
	workspace = tmp_path / "workspace"
	(workspace / "VE/common").mkdir(parents=True)
	(workspace / "VE/lib").mkdir()
	assert discover(discovery, tmp_path) == []
	# Not even a package, when it has another name than its folder.
	write_engine(workspace / "VE/tools", "{}")
	assert discover(discovery, tmp_path) == []
	(workspace / "VE/VE").mkdir()
	(workspace / "VE/VE/manifest.json").write_text("{}", encoding="utf-8")
	assert discover(discovery, tmp_path) == []
	(workspace / "VE/VE/manifest.json").unlink()
	(workspace / "VE/VE/__init__.py").write_text("", encoding="utf-8")
	log = Log()
	assert discover(discovery, tmp_path, log=log) == []
	assert log.lines == [("debug", "Skipping VE engine candidate: manifest missing")]


def test_a_folder_that_differs_in_case_has_the_name_of_the_package(discovery, tmp_path):
	# Windows unpacks VE/VE/ into an older data folder ve, and Python imports VE only as VE.
	write_engine(tmp_path / "workspace/ve/VE", "{}")
	log = Log()
	(engine,) = discover(discovery, tmp_path, log=log)
	assert (engine.name, engine.module_name, engine.source) == ("VE", "VE", "external")
	assert engine.import_root == str(tmp_path / "workspace/ve")
	assert log.lines == []


# OneCore has no folder in driver/ here: the names are WorldVoice's list, not what it finds.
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


def test_the_add_on_has_only_its_own_engines(discovery):
	# Every other engine is a package for the workspace. A copy here would be listed and loaded beside it.
	bundled = {path.parent.name for path in (WORLDVOICE / "driver").glob("*/manifest.json")}
	assert bundled == discovery.OWN_ENGINES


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
		("iterdir", "workspace", ["A"], "Cannot look for engines in {}: denied"),
		("is_dir", "workspace", ["A"], "Cannot look for engines in {}: denied"),
		(
			"iterdir",
			"workspace/VE",
			["A", "Z"],
			"Skipping VE engine candidate: {} cannot be read (denied)",
		),
		(
			"is_dir",
			"workspace/VE",
			["A", "Z"],
			"Skipping VE engine candidate: {} cannot be read (denied)",
		),
		(
			"is_file",
			"workspace/VE/VE/manifest.json",
			["A", "Z"],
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
			for prefix in ("/", "../")
		),
		# Windows takes //VE/VE for a network drive and drops it, so the file lands beside the engines.
		({"//VE/VE/manifest.json": TOO_NEW}, [] if os.name == "nt" else [("VE engine", "7.3")]),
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
