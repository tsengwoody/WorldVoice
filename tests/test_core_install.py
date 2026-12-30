"""Installing the add-on: archives in its core folder become imports for the next start of NVDA.

onInstall finds the core folder next to installTasks.py and loads archive_import.py and
workspace.py by path from there. These tests copy those two files into a temporary add-on
folder and point the real installTasks module's __file__ into it.
"""

import copy
import json
import shutil
import sys
import zipfile
from types import ModuleType, SimpleNamespace

import pytest
from addon_loader import ADDON, WORLDVOICE, alias_package, load_source
from archive_import_harness import Log, contents, load_archive_import, make_zip
from nvda_profiles import ProfiledConf
from nvda_stubs import NormalConf, StubModules


def active_profiles(base, *profiles):
	"""NVDA's config.conf before WorldVoice has ever run: the base and active profiles, the last on top."""
	names = [f"profile {number}" for number in range(len(profiles))]
	conf = ProfiledConf(base, **dict(zip(names, profiles, strict=True)))
	# WorldVoice adds its section when it is loaded.
	del conf.spec["WorldVoice"]
	conf.activate(*names)
	return conf


@pytest.fixture
def install(monkeypatch, tmp_path):
	"""installTasks placed in a temporary add-on folder, with NVDA's config in tmp_path/config."""
	addon = tmp_path / "addon"
	for relative in (
		"synthDrivers/WorldVoice/engineRegistry/archive_import.py",
		"synthDrivers/WorldVoice/workspace.py",
	):
		(addon / relative).parent.mkdir(parents=True, exist_ok=True)
		shutil.copy(ADDON / relative, addon / relative)
	config_path = tmp_path / "config"
	config_path.mkdir()
	conf = NormalConf(WorldVoice={}, speech={"autoLanguageSwitching": True})
	stubs = StubModules(monkeypatch)
	stubs.module("config", conf=conf)
	stubs.module("globalVars", appArgs=SimpleNamespace(configPath=str(config_path)))
	logged = []

	def record(level):
		return lambda *args: logged.append((level, *args))

	levels = ("info", "warning", "error", "exception")
	stubs.module("logHandler", log=SimpleNamespace(**{level: record(level) for level in levels}))
	module = load_source(monkeypatch, "install_tasks_under_test", ADDON / "installTasks.py")
	monkeypatch.setattr(module, "__file__", str(addon / "installTasks.py"))
	return SimpleNamespace(
		module=module,
		conf=conf,
		core=addon / "core",
		workspace=config_path / "WorldVoice-workspace",
		config_path=config_path,
		logged=logged,
		# What the next start of NVDA does; the version check has its own tests.
		start=lambda: load_archive_import(monkeypatch).place_imports(
			config_path / "WorldVoice-workspace",
			lambda root, files: [],
			Log(),
		),
	)


def test_first_install_turns_nvdas_automatic_language_switching_off(install):
	del install.conf["WorldVoice"]
	install.module.onInstall()
	assert install.conf["speech"]["autoLanguageSwitching"] is False
	assert not install.workspace.exists()


@pytest.mark.parametrize(
	"profiles",
	[[{}], [{"speech": {"autoLanguageSwitching": "True"}}], [{"speech": {}}, {}]],
	ids=["no speech section", "own value", "two profiles"],
)
@pytest.mark.parametrize("base", [{}, {"speech": {"synth": "espeak"}}], ids=["empty base", "base"])
def test_a_first_install_with_a_profile_active_changes_only_the_base(install, base, profiles):
	# The add-on may be opened from a program with a profile of its own, such as the file manager.
	# onInstall writes into these, and the next row gets the same objects: NVDA skips an unchanged value, so
	# a base that has it already would hide a write through NVDA.
	base, profiles = copy.deepcopy((base, profiles))
	before = copy.deepcopy((base, profiles))
	install.module.config.conf = active_profiles(base, *profiles)
	install.module.onInstall()
	assert base == {**before[0], "speech": {**before[0].get("speech", {}), "autoLanguageSwitching": False}}
	assert profiles == before[1]


def test_a_first_install_without_a_profile_survives_nvdas_next_write(install):
	# NVDA has looked for the speech section and remembers that the normal configuration lacks it. Put
	# there behind its back, the section would be replaced at NVDA's next write into it.
	base = {}
	conf = install.module.config.conf = active_profiles(base)
	conf["speech"]["synth"]
	install.module.onInstall()
	conf["speech"]["synth"] = "espeak"
	assert base == {"speech": {"autoLanguageSwitching": False, "synth": "espeak"}}


def test_an_update_keeps_the_users_language_switching(install):
	install.module.onInstall()
	assert install.conf["speech"]["autoLanguageSwitching"] is True


def test_core_archives_become_imports_in_their_order_and_are_removed(install):
	install.core.mkdir()
	make_zip(install.core / "b.zip", {"Engine/shared.txt": "from b"})
	make_zip(install.core / "a.zip", {"Engine/shared.txt": "from a", "Engine/a.txt": "a"})
	(install.core / "readme.txt").write_text("keep", encoding="utf-8")
	install.module.onInstall()
	# The installed WorldVoice still runs and may be using the engines.
	assert not (install.workspace / "Engine").exists()
	assert sorted(path.name for path in install.core.iterdir()) == ["readme.txt"]
	assert not any(entry[0] in ("error", "exception", "warning") for entry in install.logged)

	assert install.start() == ([], set())
	# a.zip comes first, so b.zip's copy of a shared file wins.
	assert contents(install.workspace) == {"Engine/shared.txt": "from b", "Engine/a.txt": "a"}


def test_voices_and_their_engine_in_two_core_archives_both_arrive(install):
	install.core.mkdir()
	make_zip(install.core / "IBM-voices.zip", {"IBM/IBM/driver/enu.syn": "voice"})
	make_zip(install.core / "IBM.zip", {"IBM/IBM/__init__.py": "engine"})
	install.module.onInstall()
	assert list(install.core.iterdir()) == []
	assert install.start() == ([], set())
	assert contents(install.workspace) == {
		"IBM/IBM/driver/enu.syn": "voice",
		"IBM/IBM/__init__.py": "engine",
	}


def test_an_engine_that_is_too_new_does_not_stop_the_installation(install):
	# This WorldVoice is not running yet, so no version is compared here. The next start does it and
	# reports the engine (test_engine_registry.py).
	manifest = json.dumps({"minimumWorldVoiceVersion": "99"})
	install.core.mkdir()
	make_zip(install.core / "a.zip", {"New/New/__init__.py": "", "New/New/manifest.json": manifest})
	install.module.onInstall()
	assert list(install.core.iterdir()) == []
	listed = json.loads((install.workspace / "_import/1/files.json").read_text(encoding="utf-8"))
	assert listed["archive"] == "a.zip"
	assert not any(entry[0] in ("error", "exception", "warning") for entry in install.logged)


def test_installing_puts_the_engines_of_the_add_on_into_the_workspace(install, monkeypatch):
	shutil.copytree(ADDON / "core", install.core)
	voice = install.workspace / "VE/common/voice.dat"
	voice.parent.mkdir(parents=True)
	voice.write_text("mine", encoding="utf-8")
	install.module.onInstall()
	assert list(install.core.iterdir()) == []
	assert install.start() == ([], set())
	assert voice.read_text(encoding="utf-8") == "mine"

	alias_package(monkeypatch, "core_install", WORLDVOICE)
	alias_package(monkeypatch, "core_install.engineRegistry", WORLDVOICE / "engineRegistry")
	path = WORLDVOICE / "engineRegistry/discovery.py"
	discovery = load_source(monkeypatch, "core_install.engineRegistry.discovery", path)
	log = Log()
	specs = discovery.discover_engine_specs(install.core, "none", install.workspace, log, "7.2")
	assert [(spec.name, spec.default_enabled, spec.needs_worldvoice) for spec in specs] == [
		("Cerence", True, None),
		("RHVoice", False, None),
		("VE", True, None),
	]
	assert log.lines == []


def test_the_engines_of_the_add_on_bring_no_library_but_rhvoices():
	# The libraries and voices of VE and Cerence are the users' own.
	names = {
		name
		for path in (ADDON / "core").iterdir()
		for name in zipfile.ZipFile(path).namelist()
		if not name.endswith((".py", "/manifest.json"))
	}
	assert names == {
		"RHVoice/RHVoice/driver/gpl-3.0.txt",
		"RHVoice/RHVoice/driver/lib/x64/RHVoice.dll",
		"RHVoice/RHVoice/driver/lib/x86/RHVoice.dll",
	}


def test_an_empty_core_folder_needs_no_workspace(install):
	install.core.mkdir()
	(install.core / "readme.txt").write_text("keep", encoding="utf-8")
	install.module.onInstall()
	assert not install.workspace.exists()


def test_a_workspace_that_cannot_be_created_keeps_the_archives(install):
	install.core.mkdir()
	make_zip(install.core / "a.zip", {"a.txt": "a"})
	# A file where the workspace folder should be.
	install.workspace.write_text("", encoding="utf-8")
	install.module.onInstall()
	assert (install.core / "a.zip").exists()
	assert install.logged[-1][0] == "exception"
	assert "preparing" in install.logged[-1][1]


def test_an_unexpected_failure_is_logged_and_the_next_archive_still_installs(install):
	install.core.mkdir()
	# A folder named like an archive: opening it fails, and so does removing it.
	(install.core / "a.zip").mkdir()
	make_zip(install.core / "b.zip", {"b.txt": "b"})
	install.module.onInstall()
	levels = [entry[0] for entry in install.logged]
	assert "exception" in levels
	assert any(
		entry[0] == "warning" and entry[1].startswith("Could not remove source archive 'a.zip'")
		for entry in install.logged
	)
	assert (install.core / "a.zip").is_dir()
	assert install.start() == ([], set())
	assert contents(install.workspace) == {"b.txt": "b"}
	assert not (install.core / "b.zip").exists()


def test_an_update_does_not_use_the_module_of_the_running_version(install, monkeypatch):
	used = []
	old = ModuleType("synthDrivers.WorldVoice.engineRegistry.archive_import")
	old.unpack = lambda *args: used.append(args)
	monkeypatch.setitem(sys.modules, old.__name__, old)
	install.core.mkdir()
	make_zip(install.core / "a.zip", {"a.txt": "a"})
	install.module.onInstall()
	assert used == []
	assert install.start() == ([], set())
	assert contents(install.workspace) == {"a.txt": "a"}


def test_a_corrupt_archive_is_logged_and_removed(install):
	install.core.mkdir()
	(install.core / "a.zip").write_bytes(b"not a zip")
	install.module.onInstall()
	assert list(install.core.iterdir()) == []
	assert contents(install.workspace) == {}
	((_level, message),) = [entry for entry in install.logged if entry[0] == "error"]
	assert message.startswith("Cannot import corrupted archive 'a.zip'")
