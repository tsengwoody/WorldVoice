"""The eSpeak wrapper exposes NVDA's variants and applies the per-voice variant setting."""

from types import SimpleNamespace

from addon_loader import WORLDVOICE, load_definitions


class _Core:
	def __init__(self, variants):
		self.availableVariants = variants
		self._variant = "max"
		self.variantWrites = []

	@property
	def variant(self):
		return self._variant

	@variant.setter
	def variant(self, value):
		self._variant = value
		self.variantWrites.append(value)


class _BaseVoice:
	def __init__(self, core):
		self._core = core

	@property
	def core(self):
		return self._core


def _variants_dict(*ids):
	return {variant_id: SimpleNamespace(id=variant_id, displayName=variant_id.upper()) for variant_id in ids}


def _load_voice(core, warnings):
	def warning(*args):
		warnings.append(args)

	env = {
		"BaseVoice": _BaseVoice,
		"SynthDriver": object,
		"DrainProfile": object,
		"log": SimpleNamespace(warning=warning),
	}
	path = WORLDVOICE / "driver/Espeak/__init__.py"
	load_definitions(path, ["Voice"], env)
	return env["Voice"](core)


def test_extra_capabilities_include_variant():
	voice = _load_voice(_Core(_variants_dict("none", "max")), [])
	assert "variant" in type(voice).extraCapabilities


def test_variants_lists_available_variants():
	core = _Core(_variants_dict("none", "max", "f3"))
	voice = _load_voice(core, [])
	assert voice.variants == [
		{"id": "none", "name": "NONE"},
		{"id": "max", "name": "MAX"},
		{"id": "f3", "name": "F3"},
	]


def test_variants_empty_without_variants_or_core():
	assert _load_voice(_Core({}), []).variants == []
	assert _load_voice(None, []).variants == []


def test_apply_engine_settings_applies_and_restores_default():
	core = _Core(_variants_dict("none", "max", "f3"))
	voice = _load_voice(core, [])
	voice.applyEngineSettings(core, SimpleNamespace(variant="f3", voice_id="en"))
	assert core.variant == "f3"
	# "default" is NVDA's own starting variant ("max"), never another voice's variant.
	voice.applyEngineSettings(core, SimpleNamespace(variant="default", voice_id="en"))
	assert core.variant == "max"
	voice.applyEngineSettings(core, SimpleNamespace(variant="none", voice_id="en"))
	assert core.variant == "none"


def test_apply_engine_settings_skips_unchanged_variant():
	core = _Core(_variants_dict("none", "max", "f3"))
	voice = _load_voice(core, [])
	snapshot = SimpleNamespace(variant="f3", voice_id="en")
	voice.applyEngineSettings(core, snapshot)
	voice.applyEngineSettings(core, snapshot)
	assert core.variantWrites == ["f3"]


def test_apply_engine_settings_unknown_variant_falls_back_and_warns_once():
	core = _Core(_variants_dict("none", "max", "f3"))
	warnings = []
	voice = _load_voice(core, warnings)
	snapshot = SimpleNamespace(variant="gone", voice_id="en")
	voice.applyEngineSettings(core, snapshot)
	voice.applyEngineSettings(core, snapshot)
	assert core.variant == "max"
	assert len(warnings) == 1
