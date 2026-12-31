"""The eSpeak wrapper offers NVDA's variants and gives each voice its own, on NVDA's real driver."""

import importlib
import sys
from types import SimpleNamespace

import pytest
from addon_loader import WORLDVOICE, alias_package
from espeak_drain_harness import finish, load_espeak
from nvda_releases import wrapper_releases
from runtime_harness import MemoryRepository, load_runtime
from waiting import eventually

PACKAGE = "synthDrivers.WorldVoice"


class _Voices:
	"""Voices of the eSpeak wrapper behind the add-on's own engine session."""

	def __init__(self, monkeypatch, tmp_path, release):
		for name in tuple(sys.modules):
			if name.startswith(f"{PACKAGE}."):
				monkeypatch.delitem(sys.modules, name)
		alias_package(monkeypatch, "synthDrivers", WORLDVOICE.parent)
		alias_package(monkeypatch, PACKAGE, WORLDVOICE)
		monkeypatch.setitem(sys.modules, "languageHandler", SimpleNamespace())
		monkeypatch.setitem(sys.modules, "logHandler", SimpleNamespace(log=None))
		rt = load_runtime(monkeypatch, f"{PACKAGE}.runtime")
		base = importlib.import_module(f"{PACKAGE}.driver").Voice
		engine_adapter = importlib.import_module(f"{PACKAGE}.bridge.engineAdapter")
		voice_facade = importlib.import_module(f"{PACKAGE}.bridge.voiceFacade")
		self.env = load_espeak(monkeypatch, tmp_path, release=release, rt=rt, voice_base=base)
		voice_class = self.env.outer.Voice
		monkeypatch.setattr(voice_class, "createCore", lambda: self.env.driver)
		store = rt.voice_settings.VoiceSettingsStore(MemoryRepository())
		adapter = engine_adapter.VoiceClassAdapter(voice_class, lambda key: self.voices[key])
		self._session = rt.session.EngineSession(adapter, store)
		self._session.open()
		binding = voice_facade.VoiceBinding(store, self._session, self.env.driver)
		self.voices = {
			name: voice_class(rt.models.VoiceSpec(name, name, name, name, "Espeak", name), binding)
			for name in ("en-gb", "fr-fr")
		}

	def __getitem__(self, name):
		return self.voices[name]

	def activate(self, name):
		"""Make the voice current as before a segment; return the names eSpeak was given for it."""
		self._wait_for_espeak()
		self.env.native.voice_names.clear()
		self._session.activate(name)
		self._wait_for_espeak()
		return list(self.env.native.voice_names)

	def _wait_for_espeak(self):
		eventually(lambda: self.env.inner.bgQueue.unfinished_tasks == 0)


@pytest.fixture
def load_voices(monkeypatch, tmp_path):
	loaded = []

	def load(release=None):
		loaded.append(_Voices(monkeypatch, tmp_path, release))
		return loaded[0]

	yield load
	for voices in loaded:
		finish(voices.env)


@pytest.mark.parametrize("release", wrapper_releases("Espeak"))
def test_each_voice_speaks_with_its_own_variant(load_voices, release):
	voices = load_voices(release)
	names = {variant["id"]: variant["name"] for variant in voices["en-gb"].variants}
	assert names == {"none": "none", "max": "Max", "f3": "female3"}
	# "default" is the variant NVDA's eSpeak starts with.
	assert voices.activate("en-gb")[-1] == "en-gb+max"
	voices["en-gb"].variant = "f3"
	assert voices.activate("en-gb")[-1] == "en-gb+f3"
	# Not the variant of the voice before it.
	assert voices.activate("fr-fr")[-1] == "fr-fr+max"
	assert voices.activate("en-gb")[-1] == "en-gb+f3"
	voices["en-gb"].variant = "none"
	assert voices.activate("en-gb")[-1] == "en-gb"
	voices["en-gb"].variant = "gone"
	assert voices.activate("en-gb")[-1] == "en-gb+max"


def test_voices_with_the_same_variant_change_with_one_call(load_voices):
	voices = load_voices()
	assert voices.activate("en-gb") == ["en-gb+max"]
	assert voices.activate("fr-fr") == ["fr-fr+max"]


@pytest.mark.parametrize("variant", ["f3", "default", "gone"])
def test_a_new_rate_does_not_set_the_variant_again(load_voices, variant):
	voices = load_voices()
	voices["en-gb"].variant = variant
	voices.activate("en-gb")
	voices["en-gb"].rate = 70
	assert voices.activate("en-gb") == []
	assert voices.env.driver.rate == 70


def test_an_unavailable_variant_is_logged_once_per_voice(load_voices):
	voices = load_voices()
	voices.activate("en-gb")  # "default" is no unavailable variant.
	voices["en-gb"].variant = voices["fr-fr"].variant = "gone"
	for name in ("en-gb", "fr-fr", "en-gb"):
		voices.activate(name)
	assert [args[1:] for args in voices.env.logs if "unavailable" in args[0]] == [
		("gone", "en-gb"),
		("gone", "fr-fr"),
	]
