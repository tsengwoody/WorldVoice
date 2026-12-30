"""External engine plugins subclass driver.Voice the way ref/Neural does; that must keep working."""

import ast
import inspect
from types import SimpleNamespace

import pytest
from addon_loader import REF

# The class attributes the base Voice offers plugins.
PLUGIN_VOICE_ATTRIBUTES = {"core", "engine", "synthDriverClass", "extraCapabilities", "drainProfile"}


class FakeCore:
	supportedSettings = tuple(SimpleNamespace(id=name) for name in ("rate", "pitch", "volume"))

	def __init__(self):
		self.availableVoices = {
			"v1": SimpleNamespace(id="v1", displayName="Neural One - English", language="en"),
		}
		self.terminated = False

	def speak(self, commands):
		pass

	def cancel(self):
		pass

	def pause(self, switch):
		pass

	def terminate(self):
		self.terminated = True


def neural_voice(base):
	class Voice(base):
		core = None
		engine = "Neural"
		synthDriverClass = FakeCore

	return Voice


def test_neural_style_plugin_runs_through_the_manager(composition):
	Voice = neural_voice(composition.driver.Voice)
	manager = composition.create(engine_classes={"Neural": Voice})
	assert [spec.name for spec in manager.table] == ["Neural:v1"]
	voice = manager.get_voice_instance("Neural:v1")
	assert voice.core is None  # the plugin's class attribute shadows the facade property
	voice.updateSettings(rate=61, pitch=42, volume=73)
	session = manager.resolve_playback("Neural:v1")
	assert session.activate("Neural:v1") is True
	core = manager._resources["Neural"].adapter.core
	assert (core.voice, core.rate, core.pitch, core.volume) == ("v1", 61, 42, 73)
	assert manager.get_voice_variants("Neural:v1") == ()
	manager.terminate(commit=False)
	assert core.terminated


def test_a_variant_without_an_id_is_not_offered(composition):
	# VE reports "" for a voice with a single model: the model "default" already stands for.
	class Voice(neural_voice(composition.driver.Voice)):
		variants = ({"id": "", "name": ""}, {"id": "bright", "name": "Bright"})

	manager = composition.create(engine_classes={"Neural": Voice})
	assert manager.get_voice_variants("Neural:v1") == ({"id": "bright", "name": "Bright"},)
	manager.terminate(commit=False)


def test_a_plugin_voice_gives_the_opened_core(composition):
	class Voice(composition.driver.Voice):
		engine = "Neural"
		synthDriverClass = FakeCore

	manager = composition.create(engine_classes={"Neural": Voice})
	core = manager._resources["Neural"].adapter.core
	assert isinstance(core, FakeCore)
	assert manager.get_voice_instance("Neural:v1").core is core
	manager.terminate(commit=False)


def test_a_plugin_is_listed_under_its_engine(composition):
	composition.engine("ok")
	Voice = neural_voice(composition.driver.Voice)
	manager = composition.create(engine_classes={"ok": composition.engines["ok"], "Neural": Voice})
	assert "Neural" in manager.engines
	infos = manager.voice_infos_for_engine("Neural")
	assert list(infos) == ["Neural:v1"]
	assert infos["Neural:v1"] is manager.voice_infos["Neural:v1"]
	assert infos["Neural:v1"].description.endswith(" [Neural]")
	assert "Neural:v1" not in manager.voice_infos_for_engine("ok")
	manager.terminate(commit=False)


def test_plugin_attributes_exist_on_the_base_voice(composition):
	base = composition.driver.Voice
	for name in PLUGIN_VOICE_ATTRIBUTES - {"core"}:
		assert hasattr(base, name), name
	assert isinstance(inspect.getattr_static(base, "core"), property)


def test_reference_neural_plugin_uses_only_plugin_attributes():
	path = REF / "Neural/Neural/__init__.py"
	if not path.is_file():
		pytest.skip("ref/Neural is not checked out")
	tree = ast.parse(path.read_text(encoding="utf-8"))
	aliases = {
		alias.asname or alias.name
		for node in tree.body
		if isinstance(node, ast.ImportFrom) and node.module == "synthDrivers.WorldVoice.driver"
		for alias in node.names
		if alias.name == "Voice"
	}
	(voice,) = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "Voice"]
	bases = {base.id for base in voice.bases}
	assert bases and bases <= aliases
	assigned = set()
	for statement in voice.body:
		assert isinstance(statement, ast.Assign), ast.dump(statement)
		assigned |= {target.id for target in statement.targets}
	assert assigned <= PLUGIN_VOICE_ATTRIBUTES


def test_base_voice_lists_the_core_voices(composition, monkeypatch):
	Voice = neural_voice(composition.driver.Voice)
	logged = []
	log = SimpleNamespace(warning=lambda *args, **options: logged.append((args, options)))
	monkeypatch.setattr(composition.driver, "log", log)
	assert Voice.voices(None) == []
	assert logged == []
	# A core that cannot name its voices: the engine has none, and the log says why.
	assert Voice.voices(SimpleNamespace()) == []
	assert logged == [(("%s: reading the voices failed", "Neural"), {"exc_info": True})]
	assert [(meta["name"], meta["language"]) for meta in Voice.voices(FakeCore())] == [("Neural:v1", "en")]


def test_listing_voices_trusts_the_ready_check_discovery_made(composition):
	class Voice(neural_voice(composition.driver.Voice)):
		@classmethod
		def ready(cls):
			raise AssertionError("discovery already asked")

	assert [meta["name"] for meta in Voice.voices(FakeCore())] == ["Neural:v1"]
