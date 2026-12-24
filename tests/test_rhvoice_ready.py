"""RHVoice is ready only when the engine would get at least one voice data folder.

RHVoice_new_tts_engine fails without one, so ready() checks, without loading the library, the
folders the inner driver's __get_resource_paths offers it: the data folders of running RHVoice
voice or language add-ons and of WorldVoice-workspace/RHVoice/voice.
"""

import ctypes
import os
import sys

import pytest
from rhvoice_drain_harness import finish, load_rhvoice

# Where the inner module sits under NVDA's config directory once installed. A driver may ask globalVars
# for that directory or count it from this file, so the fixture sets both.
INNER_UNDER_CONFIG = "addons/WorldVoice/synthDrivers/WorldVoice/driver/RHVoice/driver/__init__.py"


class _Addon:
	def __init__(self, name, path):
		self.name = name
		self.path = str(path)


@pytest.fixture
def env(monkeypatch, tmp_path):
	monkeypatch.delitem(sys.modules, "synthDrivers.WorldVoice.runtime._segmentLifecycle", raising=False)
	monkeypatch.delitem(sys.modules, "synthDrivers.WorldVoice.runtime.segmentHost", raising=False)
	env = load_rhvoice(monkeypatch, tmp_path)
	finish(env)
	config = tmp_path / "使用者 設定"
	monkeypatch.setattr(env.inner, "__file__", str(config / INNER_UNDER_CONFIG))
	monkeypatch.setattr(sys.modules["globalVars"].appArgs, "configPath", str(config))
	env.config = config
	env.voice = config / "WorldVoice-workspace" / "RHVoice" / "voice"
	env.addons = []
	monkeypatch.setattr(sys.modules["addonHandler"], "getRunningAddons", lambda: list(env.addons))
	env.logged = []

	class Log:
		def __getattr__(self, level):
			return lambda message, *args: env.logged.append((level, message % args))

	monkeypatch.setattr(env.outer, "log", Log())
	return env


def _folder(path, *subfolders):
	path.mkdir(parents=True, exist_ok=True)
	for name in subfolders:
		(path / name).mkdir()
	return path


def _addon(env, name, *subfolders):
	env.addons.append(_Addon(name, _folder(env.config / "addons" / name, *subfolders)))


def _workspace_voice(env, name, *subfolders):
	_folder(env.voice / name, *subfolders)


def _unavailable(env):
	message = (
		f"WorldVoice RHVoice engine is unavailable: no voice data in running RHVoice add-ons or {env.voice}"
	)
	return [("info", message)]


def test_not_ready_without_add_ons_or_workspace(env):
	assert env.outer.Voice.ready() is False
	assert env.logged == _unavailable(env)


@pytest.mark.parametrize("subfolder", ["data", "langdata"])
def test_ready_with_a_running_voice_add_on_with_data(env, subfolder):
	_addon(env, "RHVoice-voice-English-Alan", subfolder)
	assert env.outer.Voice.ready() is True
	assert env.logged == []


def test_not_ready_with_a_running_add_on_without_data(env):
	_addon(env, "RHVoice-language-Russian", "other")
	assert env.outer.Voice.ready() is False
	assert env.logged == _unavailable(env)


@pytest.mark.parametrize("name", ["RHVoice-dictionary", "rhvoice-voice-English"])
def test_ignores_a_running_add_on_with_another_name(env, name):
	_addon(env, name, "data")
	assert env.outer.Voice.ready() is False
	assert env.logged == _unavailable(env)


def test_ready_with_a_workspace_voice_with_data(env):
	_workspace_voice(env, "RHVoice-language-Russian", "data")
	assert env.outer.Voice.ready() is True
	assert env.logged == []


def test_not_ready_with_workspace_voices_without_data_or_with_another_name(env):
	_workspace_voice(env, "RHVoice-voice-English-Alan", "other")
	_workspace_voice(env, "Other-voice", "data")
	(env.voice / "RHVoice-voice-file").write_text("", encoding="utf-8")
	assert env.outer.Voice.ready() is False
	assert env.logged == _unavailable(env)


def test_ready_never_loads_the_library(env, monkeypatch):
	def load_library(path):
		raise AssertionError(f"ready() loaded {path}")

	monkeypatch.setattr(ctypes, "CDLL", load_library)
	env.outer.Voice.ready()
	_workspace_voice(env, "RHVoice-voice-English-Alan", "data")
	env.outer.Voice.ready()


def test_ready_checks_exactly_the_folders_the_engine_gets(env):
	_addon(env, "RHVoice-voice-English-Alan", "data", "langdata")
	_addon(env, "RHVoice-language-Russian", "lang2data", "other")
	_addon(env, "RHVoice", "data")
	_addon(env, "RHVoice-voice-Empty")
	_workspace_voice(env, "RHVoice-voice-Spanish", "lang2data", "data")
	_workspace_voice(env, "RHVoice-language-English", "langdata")
	_workspace_voice(env, "Other-voice", "data")
	(env.voice / "RHVoice-voice-file").write_text("", encoding="utf-8")

	# The inner method reads nothing from self, so it runs without building an engine.
	engine = env.inner.SynthDriver._SynthDriver__get_resource_paths(None)

	assert [path.encode("utf-8") for path in env.outer._resourcePaths()] == engine
	assert len(engine) == 6


def test_the_engine_gets_the_voice_folders_in_order(env, monkeypatch):
	_addon(env, "RHVoice-voice-Zoe", "lang2data", "data", "langdata")
	_addon(env, "RHVoice-language-English", "data")
	_workspace_voice(env, "RHVoice-voice-Anna", "data")
	_workspace_voice(env, "RHVoice-language-Russian", "langdata", "data")
	# A disk may list the folders in any order.
	listdir = os.listdir
	monkeypatch.setattr(os, "listdir", lambda path: sorted(listdir(path), reverse=True))
	add_ons = env.config / "addons"
	expected = [
		str(path)
		for path in (
			add_ons / "RHVoice-voice-Zoe" / "data",
			add_ons / "RHVoice-voice-Zoe" / "langdata",
			add_ons / "RHVoice-voice-Zoe" / "lang2data",
			add_ons / "RHVoice-language-English" / "data",
			env.voice / "RHVoice-language-Russian" / "data",
			env.voice / "RHVoice-language-Russian" / "langdata",
			env.voice / "RHVoice-voice-Anna" / "data",
		)
	]
	assert env.outer._resourcePaths() == expected

	given = []

	def new_engine(params):
		for path in params._obj.resource_paths:
			if path is None:
				return 1
			given.append(path.decode("utf-8"))

	monkeypatch.setattr(env.native.RHVoice_new_tts_engine, "function", new_engine)
	env.outer.SynthDriver().terminate()
	assert given == expected
