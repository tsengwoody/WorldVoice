"""What the handlers of NVDA's pre_speech get, through the speak of every NVDA release and its extension points."""

import ast
import gc
import sys
import threading
import weakref
from enum import Enum
from types import SimpleNamespace

import pytest
from addon_loader import load_definitions
from nvda_releases import RELEASES, WORKING_TREE, nvda_file
from nvda_stubs import nvda_extension_points
from pipeline_harness import load_pipeline_module, registered_pipeline, stage_settings

SPEECH = "speech/speech.py"
URL = "https://webvpnd2.example.com/a12345"
SEPARATOR = "  "
# The first NVDA that gives the original itself has no release yet.
OLD = RELEASES
ALL = (*RELEASES, WORKING_TREE)
Mode = Enum("Mode", "off beeps talk onDemand")


class Nvda:
	"""One NVDA's own speak over its own extension points, with our pipeline in its filter.

	heard gets what a handler of pre_speech is told, spoken what NVDA passes on to be spoken.
	"""

	def __init__(self, stub_modules, monkeypatch, tmp_path, version, **settings):
		self.module, _ = load_pipeline_module(monkeypatch, stage_settings(**settings))
		self.original = self.module.originalSpeech
		points = nvda_extension_points(monkeypatch, stub_modules)
		self.pre_speech = points.Action()
		self.log = []
		log = SimpleNamespace(
			debug=lambda *args, **kwargs: None,
			debugWarning=lambda *args, **kwargs: self.log.append(args),
			exception=lambda *args, **kwargs: self.log.append(args),
			error=lambda *args, **kwargs: self.log.append(args),
			io=lambda *args: None,
		)
		monkeypatch.setattr(points, "log", log)
		# The filter, made later, takes it from there.
		monkeypatch.setattr(sys.modules["logHandler"], "log", log)
		monkeypatch.setattr(self.original, "log", log)
		module = self.module
		self.conf = {
			"speech": {
				"autoLanguageSwitching": False,
				"autoDialectSwitching": False,
				"unicodeNormalization": False,
				"reportLanguage": False,
				"reportNotSupportedLanguage": "off",
				"symbolLevel": 100,
				"beepSpeechModePitch": 1,
			},
		}
		self.spoken, self.heard, self.beeps = [], [], []
		self.state = SimpleNamespace(
			speechMode=Mode.talk,
			speechMode_beeps_ms=1,
			isPaused=False,
			beenCanceled=False,
			lastReportedLanguage=None,
		)
		marks = lambda: self.conf["speech"]["autoLanguageSwitching"] or self.conf["speech"]["reportLanguage"]
		stub_modules.module("speechViewer", isActive=False)
		stub_modules.module(
			"inputCore",
			logTimeSinceInput=lambda: None,
			manager=SimpleNamespace(isInputHelpActive=False),
		)
		stub_modules.module("scriptHandler", getCurrentScript=lambda: None)
		stub_modules.module("speech.sayAll", SayAllHandler=SimpleNamespace(isRunning=lambda: False))
		command = lambda name: type(name, (), {})
		self.nvda = SimpleNamespace(
			__package__="speech",
			pre_speech=self.pre_speech,
			logBadSequenceTypes=lambda sequence: None,
			characterProcessing=SimpleNamespace(
				SymbolLevel=type("Level", (int,), {"UNCHANGED": -1}),
			),
			Spri=SimpleNamespace(NORMAL="normal"),
			SpeechSequence=list,
			SpeechMode=Mode,
			_speechState=self.state,
			config=SimpleNamespace(conf=self.conf),
			tones=SimpleNamespace(beep=lambda *args: self.beeps.append(args)),
			cancelSpeech=lambda: None,
			getCurrentLanguage=lambda: "en",
			languageHandling=SimpleNamespace(shouldMakeLangChangeCommand=marks),
			LangChangeCommand=module.LangChangeCommand,
			CharacterModeCommand=command("CharacterModeCommand"),
			SuppressUnicodeNormalizationCommand=command("SuppressUnicodeNormalizationCommand"),
			CallbackCommand=command("CallbackCommand"),
			_CancellableSpeechCommand=command("_CancellableSpeechCommand"),
			log=log,
			processText=lambda language, text, *args, **kwargs: text,
			CHUNK_SEPARATOR=SEPARATOR,
			_manager=SimpleNamespace(speak=lambda sequence, priority: self.spoken.append(list(sequence))),
		)
		source = tmp_path / "speech.py"
		source.write_text(nvda_file(version, SPEECH), encoding="utf-8")
		names = ["speak"]
		if "def _setLastSpeechString" in source.read_text(encoding="utf-8"):
			names.append("_setLastSpeechString")
		load_definitions(source, names, vars(self.nvda))
		self.speak = self.nvda.speak
		self.repeats = "_setLastSpeechString" in names
		stub_modules.module("speech").speech = self.nvda
		monkeypatch.setattr(self.original, "speech", SimpleNamespace(speech=self.nvda))
		monkeypatch.setattr(module.speechDictionary, "speech", SimpleNamespace(speech=self.nvda))
		self.filter = registered_pipeline(monkeypatch, module)
		self.nvda.filter_speechSequence = self.filter
		self.handlers = []
		self.on_speech(lambda speechSequence: self.heard.append(speechSequence))

	def on_speech(self, handler):
		self.handlers.append(handler)
		self.pre_speech.register(handler)

	def on_filter(self, handler, first=False):
		self.handlers.append(handler)
		self.filter.register(handler)
		if first:
			self.filter.moveToEnd(handler, False)

	def detect(self, change):
		"""Register what the driver's detection "before" NVDA does: change, and tell the original's keeper."""

		def handler(sequence):
			changed = change(sequence)
			self.original.follow(sequence, changed)
			return changed

		self.on_filter(handler)

	def says(self, *sequence, **options):
		"""What a handler heard for sequence and what was spoken; None for what did not happen."""
		self.heard.clear()
		self.spoken.clear()
		self.speak(list(sequence), **options)
		return (self.heard or [None])[0], (self.spoken or [None])[0]


@pytest.fixture
def nvda_of(stub_modules, monkeypatch, tmp_path):
	def create(version="2026.2", **settings):
		return Nvda(stub_modules, monkeypatch, tmp_path, version, **settings)

	return create


SETTINGS = {
	"group": {"group_size": 3},
	"number": {"number_mode": "number"},
	"segment": {"segment_length": 20, "scaled_segment_wait": 5},
	"value": {"number_mode": "value"},
	"all": {"number_mode": "number", "scaled_item_wait": 5, "scaled_number_wait": 10, "segment_length": 5},
}


def text_of(sequence):
	return [item for item in sequence if isinstance(item, str)]


def heard_as_spoken(heard, spoken):
	"""Whether a handler got the very text NVDA went on with."""
	return [text + SEPARATOR for text in text_of(heard)] == text_of(spoken)


@pytest.mark.parametrize("version", OLD)
@pytest.mark.parametrize("settings", SETTINGS.values(), ids=SETTINGS)
def test_handlers_get_the_text_before_worldvoice(nvda_of, version, settings):
	nvda = nvda_of(version, **settings)
	given = ["link", URL, "costs 12,345"]
	heard, spoken = nvda.says(*given)
	assert heard == given
	# Another add-on joins the items to look for an address, braille joins them with one space.
	assert URL in SEPARATOR.join(text_of(heard)).split()
	assert "12,345" in " ".join(text_of(heard))
	# What is spoken is what the filter gives, as without the stand-in.
	assert text_of(spoken) == [text + SEPARATOR for text in text_of(nvda.filter.apply(given))]
	assert text_of(spoken) != [text + SEPARATOR for text in given]
	assert nvda.log == []


@pytest.mark.parametrize("settings", SETTINGS.values(), ids=SETTINGS)
def test_an_nvda_that_gives_the_original_itself_is_left_alone(nvda_of, settings):
	nvda = nvda_of(WORKING_TREE, **settings)
	told = []
	nvda.on_speech(lambda speechSequence, originalSpeechSequence: told.append(originalSpeechSequence))
	given = ["link", URL, "costs 12,345"]
	heard, _spoken = nvda.says(*given)
	assert text_of(heard) == text_of(nvda.filter.apply(given)) != given
	assert told == [given]


@pytest.mark.parametrize("version", ALL)
def test_all_arguments_reach_the_handlers(nvda_of, version):
	nvda = nvda_of(version, group_size=3)
	told = []
	nvda.on_speech(lambda **arguments: told.append(arguments))
	nvda.says("12345", symbolLevel=300, priority="next")
	assert (told[0]["symbolLevel"], told[0]["priority"]) == (300, "next")


def test_speech_dictionaries_are_not_applied_yet_as_without_worldvoice(nvda_of, monkeypatch):
	nvda = nvda_of()
	monkeypatch.setattr(
		nvda.module.registry.speechDictHandler,
		"processText",
		lambda text: text.replace("NVDA", "en vee dee ay"),
	)
	assert nvda.says("NVDA") == (["NVDA"], ["en vee dee ay  "])


@pytest.mark.parametrize("version", OLD)
def test_commands_are_the_same_objects_and_run_once(nvda_of, version):
	nvda = nvda_of(version, group_size=3)
	module = nvda.module
	callback, index = nvda.nvda.CallbackCommand(), object()
	given = [callback, "12345", index, module.EndUtteranceCommand(), "67890"]
	heard, spoken = nvda.says(*given)
	assert len(heard) == len(given) and all(one is other for one, other in zip(heard, given, strict=True))
	assert spoken.count(callback) == spoken.count(index) == 1


@pytest.mark.parametrize(
	"version",
	[v for v in RELEASES if nvda_file(v, SPEECH).count("_setLastSpeechString")],
)
def test_repeating_the_last_speech_speaks_the_same_again(nvda_of, version):
	nvda = nvda_of(version, **SETTINGS["all"])
	assert nvda.repeats
	nvda.on_speech(nvda.nvda._setLastSpeechString)
	given = ["costs", "12,345", nvda.nvda.CallbackCommand()]
	_heard, first = nvda.says(*given)
	last, level = nvda.nvda._lastSpeech
	assert last == given[:2]
	_heard, again = nvda.says(*last, symbolLevel=level)
	described = lambda sequence: [getattr(item, "time", item) for item in sequence]
	assert described(again) == described(first[:-1])


def test_a_filter_of_another_add_on_keeps_its_effect(nvda_of):
	upper = lambda sequence: [item.upper() if isinstance(item, str) else item for item in sequence]
	unchanged = lambda sequence: sequence
	copies = lambda sequence: list(sequence)

	def appends(sequence):
		sequence.append("more")
		return sequence

	# Before ours: its change is in what we got.
	nvda = nvda_of(group_size=3)
	nvda.on_filter(upper, first=True)
	assert nvda.says("a12345")[0] == ["A12345"]
	# After ours, and between our two: NVDA's own arguments.
	for after in (upper, appends):
		nvda = nvda_of(group_size=3)
		nvda.on_filter(after)
		heard, spoken = nvda.says("a12345")
		assert heard_as_spoken(heard, spoken) and "a12345" not in heard
		nvda.detect(lambda sequence: ["mark", *sequence])
		heard, spoken = nvda.says("a12345")
		assert heard[0] == "mark" and heard_as_spoken(heard, spoken)
	# After both.
	nvda = nvda_of(group_size=3)
	nvda.detect(lambda sequence: ["mark", *sequence])
	nvda.on_filter(appends)
	heard, spoken = nvda.says("a12345")
	assert (heard[0], heard[-1]) == ("mark", "more") and heard_as_spoken(heard, spoken)
	# One that changes nothing.
	for after in (unchanged, copies):
		nvda = nvda_of(group_size=3)
		nvda.on_filter(after)
		assert nvda.says("a12345")[0] == ["a12345"]
		nvda.detect(lambda sequence: ["mark", *sequence])
		nvda.on_filter(after)
		heard, spoken = nvda.says("a12345")
		assert heard == ["a12345"] and spoken[0] == "mark  "


def test_a_filter_of_another_add_on_that_gives_no_list(nvda_of):
	# NVDA goes through what it is given once, so neither we nor a handler may read a generator before.
	nvda = nvda_of(group_size=3)
	nvda.on_filter(lambda sequence: (item for item in sequence))
	nvda.detect(lambda sequence: ["mark", *sequence])
	heard, spoken = nvda.says("a12345")
	assert heard[0] == "mark" and heard_as_spoken(heard, spoken)
	assert nvda.log == []


def test_nvdas_own_filter_for_language_marks(nvda_of, tmp_path):
	nvda = nvda_of(group_size=3)
	mark = nvda.module.LangChangeCommand("fr")
	mark.isDefault = False
	source = tmp_path / "handling.py"
	source.write_text(nvda_file("2026.2", "speech/languageHandling.py"), encoding="utf-8")
	handling = SimpleNamespace(
		config=nvda.nvda.config,
		speech=nvda.nvda,
		SpeechSequence=list,
		LangChangeCommand=nvda.module.LangChangeCommand,
		ReportNotSupportedLanguage=SimpleNamespace(OFF=SimpleNamespace(value="off")),
		languageHandler=SimpleNamespace(
			normalizeLanguage=lambda language: language,
			getLanguageDescription=lambda language: "French",
		),
		synthDriverHandler=SimpleNamespace(getSynth=lambda: None),
	)
	names = ["getSpeechSequenceWithLangs", "shouldMakeLangChangeCommand", "shouldReportNotSupported"]
	load_definitions(source, [*names, "getLangToReport"], vars(handling))
	nvda.on_filter(handling.getSpeechSequenceWithLangs)
	assert nvda.says(mark, "12345")[0] == [mark, "12345"]
	nvda.conf["speech"]["reportLanguage"] = True
	# The name of the language, which NVDA adds, is only in what NVDA passes.
	heard, _spoken = nvda.says(mark, "12345")
	assert "French" in heard and "12345" not in heard
	# The same language again: NVDA returns a copy with nothing added.
	assert nvda.says(mark, "12345")[0] == [mark, "12345"]


def test_a_filter_that_fails_changes_nothing(nvda_of):
	nvda = nvda_of(group_size=3)

	def fails(sequence):
		raise RuntimeError

	nvda.on_filter(fails)
	assert nvda.says("a12345")[0] == ["a12345"]
	nvda.on_filter(fails, first=True)
	assert nvda.says("a12345")[0] == ["a12345"]


def test_an_utterance_that_is_not_spoken_leaves_nothing_to_the_next(nvda_of):
	nvda = nvda_of(group_size=3)
	drop = lambda sequence: []
	nvda.on_filter(drop)
	assert nvda.says("first") == (None, None)
	nvda.filter.unregister(drop)
	assert nvda.says("a12345")[0] == ["a12345"]
	assert nvda.says() == (None, None)
	# One that does not come through our filter.
	nvda.filter.unregister(nvda.module.registry.pipeline_filter)
	assert nvda.says("a", "123")[0] == ["a", "123"]


def test_a_handler_that_speaks(nvda_of):
	nvda = nvda_of(group_size=3)

	def speaks(speechSequence):
		if speechSequence == ["a12345"]:
			nvda.speak(["b67890"])

	late = []
	nvda.on_speech(speaks)
	nvda.on_speech(lambda speechSequence: late.append(speechSequence))
	nvda.says("a12345")
	assert nvda.heard == [["a12345"], ["b67890"]]
	assert late == [["b67890"], ["a12345"]]
	assert nvda.log == []


def test_a_handler_that_changes_its_list(nvda_of):
	clears = lambda speechSequence: speechSequence.clear()
	nvda = nvda_of(group_size=3)
	spoken = nvda.says("a12345")[1]
	nvda.on_speech(clears)
	given = ["a12345"]
	nvda.spoken.clear()
	nvda.speak(given)
	assert (text_of(nvda.spoken[0]), given) == (text_of(spoken), ["a12345"])
	# Where WorldVoice changes nothing it is NVDA's own list, which NVDA goes on to speak.
	assert nvda.says("abc")[1] is None


def test_threads_do_not_mix(nvda_of):
	nvda = nvda_of(group_size=3)
	inside, go_on = threading.Event(), threading.Event()

	def waits(sequence):
		if threading.current_thread() is not threading.main_thread():
			inside.set()
			go_on.wait(5)
		return sequence

	nvda.on_filter(waits)
	other = threading.Thread(target=lambda: nvda.speak(["b67890"]))
	other.start()
	inside.wait(5)
	nvda.speak(["a12345"])
	go_on.set()
	other.join(5)
	assert nvda.heard == [["a12345"], ["b67890"]]


@pytest.mark.parametrize("mode", list(Mode), ids=lambda mode: mode.name)
def test_handlers_are_told_in_every_speech_mode(nvda_of, mode):
	nvda = nvda_of(group_size=3)
	nvda.state.speechMode = mode
	heard, spoken = nvda.says("a12345")
	assert heard == ["a12345"]
	assert (spoken is not None) == (mode is Mode.talk) and len(nvda.beeps) == (mode is Mode.beeps)


def test_a_failure_of_ours_leaves_nvdas_arguments(nvda_of, monkeypatch):
	nvda = nvda_of(group_size=3)

	def fails(*args):
		raise RuntimeError

	monkeypatch.setattr(nvda.original, "_with_original", fails)
	heard, spoken = nvda.says("a12345")
	assert heard_as_spoken(heard, spoken) and "a12345" not in heard
	assert len(nvda.log) == 1


def test_nothing_outlives_the_utterance(nvda_of):
	class Command:
		pass

	nvda = nvda_of(group_size=3)
	nvda.on_speech(lambda speechSequence: None)
	command = Command()
	kept = weakref.ref(command)
	nvda.says("a12345", command)
	nvda.heard.clear()
	nvda.spoken.clear()
	del command
	gc.collect()
	assert kept() is None


def test_the_name_follows_the_stages(nvda_of):
	nvda = nvda_of(group_size=3)
	registry, speech = nvda.module.registry, nvda.nvda
	ours = speech.pre_speech
	assert ours is not nvda.pre_speech
	# All else is asked of NVDA's object, on which the handlers are.
	assert list(ours.handlers) == list(nvda.pre_speech.handlers)
	registry.unregister_stages()
	assert speech.pre_speech is nvda.pre_speech
	assert nvda.says("a12345")[0] == ["a12345"]
	registry.register_stages()
	assert speech.pre_speech is not nvda.pre_speech
	# Another add-on's under ours comes back, and one over ours stays and still works.
	registry.unregister_stages()
	theirs = SimpleNamespace(notify=nvda.pre_speech.notify)
	speech.pre_speech = theirs
	registry.register_stages()
	assert nvda.says("a12345")[0] == ["a12345"]
	registry.unregister_stages()
	assert speech.pre_speech is theirs
	registry.register_stages()
	over = SimpleNamespace(notify=speech.pre_speech.notify)
	speech.pre_speech = over
	registry.unregister_stages()
	assert speech.pre_speech is over
	assert nvda.says("a12345")[0] == ["a12345"]
	registry.register_stages()
	assert nvda.says("a12345")[0] == ["a12345"]


def test_an_nvda_without_the_name_only_warns(nvda_of):
	nvda = nvda_of(group_size=3)
	registry = nvda.module.registry
	registry.unregister_stages()
	del nvda.nvda.pre_speech
	registry.register_stages()
	assert len(nvda.log) == 1
	command = type("Command", (), {})()
	kept = weakref.ref(command)
	assert len(nvda.filter.apply(["a12345", command])) > 2
	# Nothing would take it.
	del command
	gc.collect()
	assert kept() is None
	registry.unregister_stages()
	assert not hasattr(nvda.nvda, "pre_speech")


def test_language_detection_without_the_pipeline_keeps_nothing(nvda_of):
	nvda = nvda_of(group_size=3)
	nvda.detect(lambda sequence: ["mark", *sequence])
	nvda.filter.unregister(nvda.module.registry.pipeline_filter)
	assert nvda.says("a12345")[0] == ["mark", "a12345"]


@pytest.mark.parametrize("version", ALL)
def test_speak_tells_the_handlers_once_through_the_replaced_name(version):
	tree = ast.parse(nvda_file(version, SPEECH))
	imported = [
		alias.name
		for node in tree.body
		if isinstance(node, ast.ImportFrom) and node.module == "extensions"
		for alias in node.names
	]
	assert imported.count("pre_speech") == 1
	uses = [node for node in ast.walk(tree) if isinstance(node, ast.Name) and node.id == "pre_speech"]
	(speak,) = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "speak"]
	calls = {
		ast.unparse(node.func): node
		for node in ast.walk(speak)
		if isinstance(node, ast.Call) and "peech" in ast.unparse(node.func)
	}
	notify = calls["pre_speech.notify"]
	assert len(uses) == 1 and calls["filter_speechSequence.apply"].lineno < notify.lineno
	given = {keyword.arg: ast.unparse(keyword.value) for keyword in notify.keywords}
	original = {"originalSpeechSequence": "originalSpeechSequence"} if version == WORKING_TREE else {}
	assert given == {
		"speechSequence": "speechSequence",
		"symbolLevel": "symbolLevel",
		"priority": "priority",
		**original,
	}
	# The object other add-ons register with, not one speech.speech makes.
	assert "pre_speech = Action()" in nvda_file(version, "speech/extensions.py")
