"""VE, Cerence and RHVoice load, speak and end when WorldVoice-workspace holds them.

A plugin in the workspace is a top-level package, <configuration>/WorldVoice-workspace/<E>/<E>/,
outside any add-on: a relative import of WorldVoice's modules, a folder counted from the package's own
files, or a call that needs its add-on, such as addonHandler.initTranslation, works only inside this
add-on. The engine registry loads the packages here, as it loads a plugin.
"""

import shutil
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from addon_loader import WORLDVOICE, alias_package, load_source
from rhvoice_drain_harness import finish as finish_rhvoice, load_rhvoice, speak as speak_rhvoice
from waiting import eventually
from worldvoice_cancel_wrapper_harness import load_real_driver_with_native_stubs

ENGINES = ("VE", "Cerence", "RHVoice")
# What each engine is not ready without, under its own workspace folder; a folder ends with /.
NEEDED = {
	"VE": [f"lib/AMD64/{name}" for name in ("msvcr110.dll", "ve.dll", "vplatform.dll")],
	"Cerence": [f"lib/x64/{name}" for name in ("ve.dll", "vplatform.dll")],
	"RHVoice": ["voice/RHVoice-voice-English-Alan/data/"],
}
# The part of it the engine names when it is missing.
NAMED = {"VE": NEEDED["VE"], "Cerence": NEEDED["Cerence"], "RHVoice": ["voice"]}


def _discovery(monkeypatch):
	alias_package(monkeypatch, "workspace_layout", WORLDVOICE)
	alias_package(monkeypatch, "workspace_layout.engineRegistry", WORLDVOICE / "engineRegistry")
	return load_source(
		monkeypatch,
		"workspace_layout.engineRegistry.discovery",
		WORLDVOICE / "engineRegistry/discovery.py",
	)


@pytest.fixture(params=ENGINES)
def plugin(request, monkeypatch, tmp_path):
	name = request.param
	# Not a folder of an installed add-on: counting parents from the package leads elsewhere.
	config = tmp_path / "使用者 設定"
	package = config / "WorldVoice-workspace" / name / name
	shutil.copytree(WORLDVOICE / "driver" / name, package, ignore=shutil.ignore_patterns("__pycache__"))
	# A runtime module an earlier test imported would hold that test's event kinds.
	for module in [key for key in sys.modules if key.startswith("synthDrivers.WorldVoice.")]:
		monkeypatch.delitem(sys.modules, module)
	monkeypatch.setattr(sys, "path", list(sys.path))
	monkeypatch.setattr(sys, "dont_write_bytecode", True)
	monkeypatch.setenv("PROCESSOR_ARCHITECTURE", "AMD64")
	discovery = _discovery(monkeypatch)
	(spec,) = discovery.discover_engine_specs(tmp_path / "none", "none", config / "WorldVoice-workspace")
	assert (spec.name, spec.source) == (name, "external")
	logged, errors = [], []
	registry_log = SimpleNamespace(
		debug=lambda *args: None,
		warning=lambda message, *args: errors.append(message % args),
		error=lambda message, *args: errors.append(message % args),
	)

	def ready():
		return discovery.load_engine_class(spec, logger=registry_log)

	def init_translation():
		raise RuntimeError("no add-on holds this package")

	def load():
		monkeypatch.setattr(sys.modules["globalVars"].appArgs, "configPath", str(config))
		monkeypatch.setattr(sys.modules["addonHandler"], "initTranslation", init_translation, raising=False)
		log = sys.modules["logHandler"].log
		monkeypatch.setattr(log, "info", lambda message, *args: logged.append(message % args), raising=False)
		first = ready()
		assert errors == []
		assert first is None
		return sys.modules[name], sys.modules[name + ".driver"]

	yield SimpleNamespace(
		name=name,
		folder=config / "WorldVoice-workspace" / name,
		package=package,
		load=load,
		ready=ready,
		logged=logged,
		errors=errors,
	)
	for module in [key for key in sys.modules if key.partition(".")[0] == name]:
		del sys.modules[module]


def _build(plugin, monkeypatch, tmp_path):
	"""Load the copy; return its outer module, and what speaks "hello" to its end and then ends it."""
	if plugin.name == "RHVoice":
		env = load_rhvoice(monkeypatch, tmp_path, plugin.load)

		def run():
			env.native.scripts.append({"auto_return": True})
			_, _, events = speak_rhvoice(env)
			event = events.wait_one()
			finish_rhvoice(env)
			assert event.kind is env.rt.models.EventKind.SEGMENT_DRAINED, event.error
			return [call.text for call in env.native.calls]

		return env.outer, run
	env = load_real_driver_with_native_stubs(monkeypatch, plugin.name, load=plugin.load)

	def run():
		texts = []
		monkeypatch.setattr(env.native, "processText2Speech", lambda instance, text: texts.append(text))
		monkeypatch.setattr(env.native, "close", lambda instance: None)
		monkeypatch.setattr(env.native, "terminate", lambda: None)
		core = env.new_core()
		core.speak(("hello",))
		eventually(lambda: texts)
		core.terminate()
		return texts

	return env.module, run


def test_a_workspace_copy_is_ready_with_its_files_and_names_the_missing_ones(plugin, monkeypatch, tmp_path):
	outer, run = _build(plugin, monkeypatch, tmp_path)
	run()
	assert Path(outer.__file__) == plugin.package / "__init__.py"
	# The first ready check, made while loading, found nothing.
	(message,) = [line for line in plugin.logged if "is unavailable" in line]
	for name in NAMED[plugin.name]:
		assert str(plugin.folder / name) in message
	for name in NEEDED[plugin.name]:
		path = plugin.folder / name
		path.parent.mkdir(parents=True, exist_ok=True)
		if name.endswith("/"):
			path.mkdir()
		else:
			path.touch()
	assert plugin.ready() is outer.Voice
	assert plugin.errors == []


def test_a_workspace_copy_speaks_and_ends(plugin, monkeypatch, tmp_path):
	before = set(threading.enumerate())
	_, run = _build(plugin, monkeypatch, tmp_path)
	texts = run()
	assert len(texts) == 1
	assert "hello" in str(texts[0])
	eventually(lambda: set(threading.enumerate()) <= before)
