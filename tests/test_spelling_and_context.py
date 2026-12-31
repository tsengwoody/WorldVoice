"""The driver's patched speakSpelling and the speech context of the current synth."""

import types

import pytest
from addon_loader import WORLDVOICE, load_definitions, load_source
from detector_harness import load_language_detection


def _driver_methods(*names, trust_voice_language=True):
	env = {
		"_": lambda text: text,
		"config": types.SimpleNamespace(conf={"speech": {"trustVoiceLanguage": trust_voice_language}}),
	}
	return load_definitions(WORLDVOICE / "__init__.py", ["SynthDriver"], env, members=names)["SynthDriver"]


def _spelling_synth(uwv, trust_voice_language):
	synth = _driver_methods(
		"patchedSpeakSpelling",
		"_textLanguage",
		trust_voice_language=trust_voice_language,
	)()
	synth.uwv = uwv
	synth._voiceManager = types.SimpleNamespace(text_language=lambda language: language)
	calls = []
	synth._realSpellingFunc = lambda *args, **kwargs: calls.append((args, kwargs))
	synth._languageDetector = types.SimpleNamespace(
		process_for_spelling=lambda text, locale: [(text[:2], "en"), (text[2:], "zh")],
	)
	return synth, calls


@pytest.mark.parametrize("uwv", [True, False])
def test_spelling_gives_nvda_the_usual_code_of_a_marked_language(stub_modules, monkeypatch, uwv):
	# NVDA has character descriptions for zh, not for yue.
	synth, calls = _detecting_synth(stub_modules, monkeypatch, ["en", "zh_HK"])
	synth.uwv = uwv
	synth._voiceManager = types.SimpleNamespace(text_language={"yue": "zh"}.get)
	synth.patchedSpeakSpelling("漢", "yue", True, priority=1)
	assert calls == [(("漢", "zh", True), {"priority": 1})]


def test_spelling_follows_detected_parts_when_the_voice_language_is_trusted():
	synth, calls = _spelling_synth(uwv=True, trust_voice_language=True)
	synth.patchedSpeakSpelling("ab中文", "fr", True, priority=2)
	assert calls == [(("ab", "en", True), {"priority": 2}), (("中文", "zh", True), {"priority": 2})]


def test_spelling_passes_through_otherwise():
	for uwv, trust in ((False, True), (True, False)):
		synth, calls = _spelling_synth(uwv=uwv, trust_voice_language=trust)
		synth.patchedSpeakSpelling("ab", "fr", False, priority=1)
		assert calls == [(("ab", "fr", False), {"priority": 1})]


def _detecting_synth(stub_modules, monkeypatch, languages=("en", "fr")):
	"""A synth that spells with the real detector, and the calls of NVDA's function."""
	detection = load_language_detection(stub_modules, monkeypatch)
	synth, calls = _spelling_synth(uwv=True, trust_voice_language=True)
	synth._languageDetector = detection.module.LanguageDetector(
		languages,
		settings=detection.settings,
		language=lambda: "en",
		number_language=lambda: "default",
		is_internal_break=detection.breaks.is_internal_break,
	)
	return synth, calls


@pytest.mark.parametrize("text", ["", None, " ", " \r\n"])
def test_text_without_characters_is_spelled_by_nvda_once(stub_modules, monkeypatch, text):
	# NVDA says "blank" for an empty text, and passes None for a focus without a name. The real
	# detector yields nothing for the one and raises for the other. Blanks alone NVDA names in full.
	synth, calls = _detecting_synth(stub_modules, monkeypatch)
	synth.patchedSpeakSpelling(text, "fr", priority=1)
	assert calls == [((text, "fr", False), {"priority": 1})]


@pytest.mark.parametrize(
	("text", "parts"),
	[("中文 ab \r\n", [("中文 ", "zh"), ("ab", "en")]), ("ab\n", [("ab", "en")])],
)
def test_blanks_at_the_end_are_not_spelled(stub_modules, monkeypatch, text, parts):
	# NVDA drops them from a text that has more, but it sees only the parts: blanks take the main
	# language, so after another language they would be a part of their own, which NVDA names.
	synth, calls = _detecting_synth(stub_modules, monkeypatch)
	synth.patchedSpeakSpelling(text, "zh", priority=1)
	assert calls == [((part, locale, False), {"priority": 1}) for part, locale in parts]


def _context_module(stub_modules, synth, get_synth=None):
	stub_modules.module("synthDriverHandler", getSynth=get_synth or (lambda: synth))
	path = WORLDVOICE / "pipeline/context.py"
	return load_source(None, "pipeline_context_under_test", path, register=False)


def test_worldvoice_synth_returns_only_worldvoice(stub_modules):
	worldvoice = types.SimpleNamespace(name="WorldVoice", speechContext=lambda: "worldvoice context")
	module = _context_module(stub_modules, worldvoice)
	assert module.worldvoice_synth() is worldvoice
	assert module.current_context() == "worldvoice context"
	for other in (types.SimpleNamespace(name="eSpeak"), types.SimpleNamespace(), None):
		module = _context_module(stub_modules, other)
		assert module.worldvoice_synth() is None
		assert module.current_context() is module.GENERIC_CONTEXT


def test_current_context_without_a_synth_is_generic(stub_modules):
	# During NVDA start-up getSynth can raise before any synth exists.
	def no_synth():
		raise RuntimeError("no synth yet")

	module = _context_module(stub_modules, None, get_synth=no_synth)
	assert module.current_context() is module.GENERIC_CONTEXT
