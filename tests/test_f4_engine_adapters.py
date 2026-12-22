import types
from dataclasses import replace

import pytest
from worldvoice_cancel_wrapper_harness import load_real_driver_with_native_stubs


@pytest.mark.parametrize("engine", ["VE", "Cerence"])
def test_wrapper_settings_are_pending_until_activation(monkeypatch, engine, snap):
	harness = load_real_driver_with_native_stubs(monkeypatch, engine)
	adapter = object.__new__(harness.module.Voice)
	writes = []
	# VE queues inner settings on its BgThread; this fake runs them at once.
	core = types.SimpleNamespace(waitfactor=0, _bgQueue=types.SimpleNamespace(put=lambda task: task()))
	core.getVoiceInstance = lambda voice_id: f"native:{voice_id}"
	core.getParameter = lambda instance, parameter, type_: "plain"
	core.availableVariants = {"plain": object(), "bright": object()}
	adapter.core = core  # the harness Voice base is a plain object
	monkeypatch.setattr(
		harness.module,
		"TtsSetParamList",
		lambda instance, pair: lambda: writes.append((instance, pair[1])),
	)
	adapter.id = "a"
	adapter.variant = "bright"
	adapter.waitfactor = 4
	assert writes == []
	assert core.waitfactor == 0

	adapter.applyEngineSettings(core, replace(snap("a", 1), variant="bright", waitfactor=4))
	assert writes == [("native:a", "bright")]
	assert core.waitfactor == 4
	adapter.applyEngineSettings(core, replace(snap("a", 2), variant="default", waitfactor=2))
	assert writes[-1] == ("native:a", "plain")
	assert core.waitfactor == 2
	adapter.applyEngineSettings(core, replace(snap("a", 3), variant="missing", waitfactor=6))
	assert writes[-1] == ("native:a", "plain")
	assert core.waitfactor == 6


@pytest.mark.parametrize("engine", ["VE", "Cerence"])
@pytest.mark.parametrize("stored", ["", "missing"])
def test_unavailable_variant_falls_back_to_the_engine_default(monkeypatch, engine, stored, snap):
	# WorldVoice 3.x stored "" as the default variant; such voices must still speak.
	harness = load_real_driver_with_native_stubs(monkeypatch, engine)
	adapter = object.__new__(harness.module.Voice)
	writes = []
	warnings = []
	core = types.SimpleNamespace(waitfactor=0, _bgQueue=types.SimpleNamespace(put=lambda task: task()))
	core.getVoiceInstance = lambda voice_id: f"native:{voice_id}"
	core.getParameter = lambda instance, parameter, type_: "plain"
	core.availableVariants = {"plain": object(), "bright": object()}
	monkeypatch.setattr(
		harness.module,
		"TtsSetParamList",
		lambda instance, pair: lambda: writes.append((instance, pair[1])),
	)
	monkeypatch.setattr(
		harness.module,
		"log",
		types.SimpleNamespace(warning=lambda *args, **kwargs: warnings.append(args)),
	)

	adapter.applyEngineSettings(core, replace(snap("a", 1), variant="bright", waitfactor=1))
	for waitfactor in (3, 5):
		adapter.applyEngineSettings(core, replace(snap("a", 2), variant=stored, waitfactor=waitfactor))
		assert writes[-1] == ("native:a", "plain")
		assert core.waitfactor == waitfactor
	assert len(warnings) == 1
	assert repr(stored) in warnings[0][0] % warnings[0][1:]
	adapter.applyEngineSettings(core, replace(snap("a", 3), variant="other", waitfactor=2))
	assert writes == [("native:a", "bright")] + [("native:a", "plain")] * 3
	assert len(warnings) == 2
	# Another voice of the same engine warns for its own stored value.
	other = object.__new__(harness.module.Voice)
	other.applyEngineSettings(core, replace(snap("b", 1), variant=stored))
	assert writes[-1] == ("native:b", "plain")
	assert len(warnings) == 3


@pytest.mark.parametrize("engine", ["VE", "Cerence"])
def test_variant_default_is_recaptured_for_rebuilt_core(monkeypatch, engine, snap):
	harness = load_real_driver_with_native_stubs(monkeypatch, engine)
	adapter = object.__new__(harness.module.Voice)
	writes = []
	monkeypatch.setattr(
		harness.module,
		"TtsSetParamList",
		lambda instance, pair: lambda: writes.append((instance, pair[1])),
	)
	for native_default in ("plain", "warm"):
		core = types.SimpleNamespace(
			waitfactor=0,
			availableVariants={"plain": object(), "warm": object()},
			_bgQueue=types.SimpleNamespace(put=lambda task: task()),
			getVoiceInstance=lambda voice_id: f"native:{voice_id}",
			getParameter=lambda instance, parameter, type_, default=native_default: default,
		)
		adapter.applyEngineSettings(core, snap("a", 0))
	assert writes == [("native:a", "plain"), ("native:a", "warm")]


@pytest.mark.parametrize("engine", ["VE", "Cerence"])
def test_back_to_the_default_variant_uses_the_engines_own(monkeypatch, engine, snap):
	harness = load_real_driver_with_native_stubs(monkeypatch, engine)
	adapter = object.__new__(harness.module.Voice)
	now = {"variant": "plain"}
	monkeypatch.setattr(
		harness.module,
		"TtsSetParamList",
		lambda instance, pair: lambda: now.update(variant=pair[1]),
	)
	core = types.SimpleNamespace(
		waitfactor=0,
		availableVariants={"plain": object(), "bright": object()},
		_bgQueue=types.SimpleNamespace(put=lambda task: task()),
		getVoiceInstance=lambda voice_id: f"native:{voice_id}",
		getParameter=lambda instance, parameter, type_: now["variant"],
	)
	seen = []
	for revision, variant in enumerate(("bright", "default")):
		adapter.applyEngineSettings(core, replace(snap("a", revision), variant=variant))
		seen.append(now["variant"])
	assert seen == ["bright", "plain"]


@pytest.mark.parametrize("engine", ["VE", "Cerence"])
def test_variant_metadata_read_preserves_playback_state(monkeypatch, engine):
	harness = load_real_driver_with_native_stubs(monkeypatch, engine)
	adapter = object.__new__(harness.module.Voice)
	core = types.SimpleNamespace(voice="a", rate=71, pitch=63, waitfactor=2)
	core.getVoiceInstance = lambda voice_id: f"native:{voice_id}"
	core.getParameter = lambda instance, parameter, type_: "en"
	adapter.core = core  # the harness Voice base is a plain object
	monkeypatch.setattr(
		harness.module.ve2 if engine == "VE" else harness.module.ttsapi,
		"getSpeechDBList",
		lambda language, voice_id: ["plain", "bright"],
	)
	adapter.id = "b"
	assert list(adapter.variants) == [
		{"id": "plain", "name": "plain"},
		{"id": "bright", "name": "bright"},
	]
	assert (core.voice, core.rate, core.pitch, core.waitfactor) == ("a", 71, 63, 2)


@pytest.mark.parametrize("engine", ["VE", "Cerence"])
def test_voice_metadata_keeps_vocalizer_quirks(monkeypatch, engine):
	harness = load_real_driver_with_native_stubs(monkeypatch, engine)
	voice_class = harness.module.Voice
	monkeypatch.setattr(voice_class, "ready", classmethod(lambda cls: True), raising=False)
	# The metadata names the declaring Voice's engine, whatever it is called.
	monkeypatch.setattr(voice_class, "engine", "Renamed")
	language = types.SimpleNamespace(getLanguageDescription=lambda locale: "")
	monkeypatch.setattr(harness.module, "languageHandler", language, raising=False)
	metadata = voice_class.voiceInfoToMetadata(
		types.SimpleNamespace(id="x", language="en", displayName="Display - b'English'"),
	)
	assert metadata["engine"] == "Renamed"
	assert metadata["langDescription"] == "English"
	assert metadata["description"] == "x - English [Renamed]"
	assert metadata["name"] == "Renamed:x"


@pytest.mark.parametrize("engine", ["VE", "Cerence"])
def test_metadata_without_a_language_description_uses_the_locale(monkeypatch, engine):
	harness = load_real_driver_with_native_stubs(monkeypatch, engine)
	voice_class = harness.module.Voice
	language = types.SimpleNamespace(getLanguageDescription=lambda locale: "")
	monkeypatch.setattr(harness.module, "languageHandler", language, raising=False)
	metadata = voice_class.voiceInfoToMetadata(
		types.SimpleNamespace(id="x", language="xx_YY", displayName="Plain"),
	)
	assert metadata["langDescription"] == "xx_YY"
	assert metadata["description"] == f"x - xx_YY [{voice_class.engine}]"


def test_cerence_variants_are_empty_without_speech_databases(monkeypatch):
	harness = load_real_driver_with_native_stubs(monkeypatch, "Cerence")
	voice = object.__new__(harness.module.Voice)
	voice.id = "x"
	voice.core = types.SimpleNamespace(
		getVoiceInstance=lambda voice_id: f"native:{voice_id}",
		getParameter=lambda instance, parameter, type_: "enu",
	)

	def no_databases(language, voice_id):
		raise OSError("no speech databases")

	monkeypatch.setattr(harness.module.ttsapi, "getSpeechDBList", no_databases)
	# The voice settings panel lists no variant instead of failing to open.
	assert voice.variants == []


@pytest.mark.parametrize("engine", ["VE", "Cerence"])
@pytest.mark.parametrize(
	"raw,expected",
	[
		("b'bengali'", "bengali"),
		("b'b'", "b"),
		("plain", "plain"),
		("b'", "b'"),
	],
)
def test_bytes_repr_loses_only_its_wrapper(monkeypatch, engine, raw, expected):
	harness = load_real_driver_with_native_stubs(monkeypatch, engine)
	assert harness.module._stripBytesRepr(raw) == expected
