"""The Say All patch: NVDA's say-all speaks through a getTextInfoSpeech that adds the configured pause."""

import ast
import importlib
import sys
from types import SimpleNamespace

import pytest
from addon_loader import WORLDVOICE, alias_package, load_definitions
from nvda_profiles import nvda_source
from nvda_stubs import configobj_stub, worldvoice_conf

PACKAGE = "say_all_test_worldvoice"


class BreakCommand:
	def __init__(self, time):
		self.time = time


@pytest.fixture
def say_all(stub_modules, monkeypatch):
	for name in tuple(sys.modules):
		if name.startswith(PACKAGE + "."):
			monkeypatch.delitem(sys.modules, name)
	conf = worldvoice_conf()
	spoken_by_nvda = []

	def get_text_info_speech(*args, **kwargs):
		spoken_by_nvda.append((args, kwargs))
		yield ["first"]
		yield ["second"]

	def initialize(*args):
		raise AssertionError("a new say-all handler drops the wrappers of other add-ons")

	nvda_say_all = stub_modules.module(
		"speech.sayAll",
		initialize=initialize,
		SayAllHandler=SimpleNamespace(_getTextInfoSpeech=get_text_info_speech),
	)
	stub_modules.module("speech", sayAll=nvda_say_all)
	stub_modules.module("speech.commands", BreakCommand=BreakCommand)
	stub_modules.module("speech.types", SpeechSequence=list)
	stub_modules.module("config", conf=conf)
	configobj_stub(stub_modules)
	stub_modules.module("addonHandler", initTranslation=lambda: None)
	stub_modules.module("logHandler", log=SimpleNamespace(error=lambda *args, **kwargs: None))
	synth = SimpleNamespace(name="WorldVoice", speechContext=lambda: SimpleNamespace(supports_roles=True))
	stub_modules.module("synthDriverHandler", getSynth=lambda: synth)
	stub_modules.translation()
	alias_package(monkeypatch, PACKAGE, WORLDVOICE)
	# The pipeline package without its __init__: say-all needs only its context and settings.
	alias_package(monkeypatch, PACKAGE + ".pipeline", WORLDVOICE / "pipeline")
	return SimpleNamespace(
		module=importlib.import_module(PACKAGE + ".pipeline.sayAll"),
		nvda=nvda_say_all,
		get_text_info_speech=get_text_info_speech,
		spoken_by_nvda=spoken_by_nvda,
		pipeline=conf["WorldVoice"]["pipeline"],
		synth=synth,
	)


def speak(say_all, *args, **kwargs):
	"""The sequences of one step of say-all; a pause is shown as "pause"."""
	return [
		"pause" if isinstance(sequence[0], BreakCommand) else sequence[0]
		for sequence in say_all.nvda.SayAllHandler._getTextInfoSpeech(*args, **kwargs)
	]


def speak_say_all(say_all):
	"""Patch, then run a step of say-all."""
	say_all.module.patch()
	return list(say_all.nvda.SayAllHandler._getTextInfoSpeech("info", reason="sayAll"))


def wrap(say_all, name):
	"""What another add-on does: wrap the function in use, in place."""
	handler = say_all.nvda.SayAllHandler
	former = handler._getTextInfoSpeech

	def wrapper(*args, **kwargs):
		yield [name]
		yield from former(*args, **kwargs)

	handler._getTextInfoSpeech = wrapper


def test_say_all_adds_the_scaled_pause_after_nvdas_speech(say_all):
	say_all.pipeline.update(globalWaitFactor=30, sayAllWaitFactor=4)
	sequences = speak_say_all(say_all)
	assert sequences[:2] == [["first"], ["second"]]
	# 30 // 10 units of 4, plus the fixed 100.
	assert [command.time for command in sequences[2]] == [112]
	assert len(sequences) == 3
	assert say_all.spoken_by_nvda == [(("info",), {"reason": "sayAll"})]


def test_the_pause_is_read_when_say_all_reaches_the_end(say_all):
	say_all.module.patch()
	say_all.pipeline.update(globalWaitFactor=10, sayAllWaitFactor=0)
	assert speak(say_all) == ["first", "second"]


@pytest.mark.parametrize(("scope", "paused"), [("WorldVoice", False), ("all", True)])
def test_another_synth_gets_the_pause_only_when_the_pipeline_covers_every_synth(say_all, scope, paused):
	say_all.synth.name = "espeak"
	say_all.pipeline.update(scope=scope)
	sequences = speak_say_all(say_all)
	assert len(sequences) == (3 if paused else 2)


def test_patching_leaves_the_handler_of_nvda_in_place(say_all):
	# The handler holds the say-all that is running.
	handler = say_all.nvda.SayAllHandler
	say_all.module.patch()
	assert say_all.nvda.SayAllHandler is handler
	assert speak(say_all) == ["first", "second", "pause"]
	say_all.module.unpatch()
	assert say_all.nvda.SayAllHandler is handler
	assert handler._getTextInfoSpeech is say_all.get_text_info_speech


def test_patching_twice_gives_one_pause(say_all):
	say_all.module.patch()
	say_all.module.patch()
	assert speak(say_all) == ["first", "second", "pause"]
	say_all.module.unpatch()
	assert say_all.nvda.SayAllHandler._getTextInfoSpeech is say_all.get_text_info_speech


@pytest.mark.parametrize("order", ["other first", "other last"])
def test_another_add_ons_wrapper_survives(say_all, order):
	if order == "other first":
		wrap(say_all, "other")
	say_all.module.patch()
	if order == "other last":
		wrap(say_all, "other")
	assert speak(say_all) == ["other", "first", "second", "pause"]
	say_all.module.unpatch()
	assert speak(say_all) == ["other", "first", "second"]


def test_patching_again_below_another_add_on_gives_one_pause(say_all):
	# "Reload plugins" ends the plugin and starts it again.
	say_all.module.patch()
	wrap(say_all, "other")
	for _reload in range(2):
		say_all.module.unpatch()
		say_all.module.patch()
		assert speak(say_all) == ["other", "first", "second", "pause"]


def test_a_new_handler_is_patched(say_all):
	# A configuration reset starts speech again, with a new handler.
	say_all.module.patch()
	say_all.nvda.SayAllHandler = SimpleNamespace(_getTextInfoSpeech=say_all.get_text_info_speech)
	say_all.module.patch()
	assert speak(say_all) == ["first", "second", "pause"]
	say_all.module.unpatch()
	assert say_all.nvda.SayAllHandler._getTextInfoSpeech is say_all.get_text_info_speech


@pytest.mark.parametrize("patched", [False, True])
def test_without_a_handler_nothing_happens(say_all, patched):
	if patched:
		say_all.module.patch()
	say_all.nvda.SayAllHandler = None
	say_all.module.patch()
	say_all.module.unpatch()
	assert say_all.nvda.SayAllHandler is None


def test_nvdas_say_all_reads_the_function_from_its_handler_at_each_step():
	# NVDA's own: _getTextInfoSpeech is private, so a new NVDA may change it.
	path = nvda_source("speech/sayAll.py")
	handler = load_definitions(path, ["_SayAllHandler.__init__"], {})["__init__"]
	made = SimpleNamespace()
	handler(made, None, None, "getTextInfoSpeech", None)
	assert made._getTextInfoSpeech == "getTextInfoSpeech"
	(next_line,) = [
		node
		for cls in ast.parse(path.read_text(encoding="utf-8")).body
		if isinstance(cls, ast.ClassDef) and cls.name == "_TextReader"
		for node in cls.body
		if isinstance(node, ast.FunctionDef) and node.name == "nextLine"
	]
	assert "SayAllHandler._getTextInfoSpeech(" in ast.unparse(next_line)
