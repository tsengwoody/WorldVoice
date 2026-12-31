"""The locale NVDA looks characters up in: its own code over the real driver and detector."""

import ast
from types import SimpleNamespace

import pytest
from addon_loader import REF, WORLDVOICE, load_definitions, load_source
from nvda_releases import RELEASES, WORKING_TREE, nvda_file
from spelling_harness import DetectingDriver

NVDA = REF / "nvda/source"
BEHAVIORS = "NVDAObjects/behaviors.py"
METHODS = ("getFormattedCandidateName", "getFormattedCandidateDescription")
# NVDA's symbol loader still calls codecs.open, which Python 3.14 deprecates.
pytestmark = pytest.mark.filterwarnings("ignore:codecs.open:DeprecationWarning")


class Lookups:
	"""NVDA's code that looks characters up, over the voices of a DetectingDriver; patch() has the driver
	decide the locale."""

	def __init__(self, driver, stub_modules, monkeypatch):
		self.driver, self.synth = driver, driver.synth
		self.conf = driver.config.conf["inputComposition"] = {
			"alwaysIncludeShortCharacterDescriptionInCandidateName": True,
		}
		self.behaviors = stub_modules.module(
			"NVDAObjects.behaviors",
			_=lambda text: text,
			characterProcessing=driver.characterProcessing,
			config=driver.config,
			speech=driver.nvda,
		)
		stub_modules.module("NVDAObjects", __path__=[], behaviors=self.behaviors)
		self.warnings = []
		log = SimpleNamespace(debugWarning=lambda *args, **kwargs: self.warnings.append(args))
		stub_modules.module("logHandler", log=log)
		stub_modules.module("speech", __path__=[], speech=driver.nvda)
		stub_modules.module("speech.commands", LangChangeCommand=driver.pipeline.LangChangeCommand)
		load_definitions(NVDA / BEHAVIORS, ["CandidateItem"], vars(self.behaviors), members=METHODS)
		self.module = load_source(
			monkeypatch,
			"synthDrivers.WorldVoice.characterLookups",
			WORLDVOICE / "characterLookups.py",
		)

	def patch(self):
		return self.module.patchCharacterLookups(self.synth._characterLocale)

	def read(self, candidate, number=1):
		"""The name NVDA gives the candidate and its description, which a longer candidate does not have."""
		item = self.behaviors.CandidateItem()
		return (
			item.getFormattedCandidateName(number, candidate),
			item.getFormattedCandidateDescription(candidate).split(", ")[0][:8],
		)


@pytest.fixture
def lookups_of(composition, stub_modules, monkeypatch, tmp_path):
	def create(main="en_US", other="zh_CN", **roles):
		voices = {"a": main, "b": other}
		roles = roles or {other[:2]: "b"}
		driver = DetectingDriver(composition, stub_modules, monkeypatch, tmp_path, voices, roles)
		return Lookups(driver, stub_modules, monkeypatch)

	return create


@pytest.mark.parametrize(
	("main", "other", "candidate", "short", "without"),
	[
		("en_US", "zh_CN", "我", ("1 我们的我", "自称，自己，亦指"), ("1 我", "(我们的我)")),
		("en_US", "zh_TW", "我", ("1 我 as in 我們", "小我"), ("1 我", "我們")),
		("en_US", "zh_CN", "我a", ("1 我们的我, a as in Alfa", ""), ("1 我a", "")),
		("zh_TW", "en_US", "我", ("1 我 as in 我們", "小我"), ("1 我", "我們")),
		("en_US", "zh_CN", "a", ("1 a as in Alfa", ""), ("1 a", "Alfa")),
		("en_US", "zh_CN", "", ("1 ", ""), ("1 ", "")),
	],
	ids=["zh_CN", "zh_TW", "several", "chinese-main", "letter", "empty"],
)
def test_a_candidate_is_described_in_the_language_of_its_characters(
	lookups_of,
	main,
	other,
	candidate,
	short,
	without,
):
	lookups = lookups_of(main, other)
	lookups.patch()
	assert lookups.read(candidate) == short
	lookups.conf["alwaysIncludeShortCharacterDescriptionInCandidateName"] = False
	assert lookups.read(candidate) == without
	assert lookups.warnings == []


DESCRIBED = [
	# The main voice a, another voice b, a character, the language of its text, its description, their voice.
	("en_US", "zh_CN", "我", None, "(我们的我)", "b"),
	("en_US", "zh_TW", "我", "en_US", "我們", "b"),
	("en_US", "zh_TW", "我", "zh", "我們", "b"),
	("en_US", "pt_BR", "c", "pt", "Carlos", "b"),
	("zh_TW", "en_US", "我", None, "我們", "a"),
	("zh_CN", "en_US", "c", None, "Charlie", "b"),
	("en_US", "ru_RU", "ж", None, "Женя", "b"),
	("en_US", "zh_CN", "c", None, "Charlie", "a"),
]


@pytest.mark.parametrize("timing", ["before", "after"])
@pytest.mark.parametrize(
	("main", "other", "character", "language", "description", "voice", "marks"),
	[
		(*case, marks)
		for case in DESCRIBED
		for marks in (None, "autoLanguageSwitching", "reportLanguage")
		# NVDA takes the language of the text only while it marks languages.
		if marks or case[3] is None
	],
	# ASCII, so a case can be selected on the command line.
	ids=lambda value: ascii(value).replace("\\u", "u").strip("'"),
)
def test_a_delayed_description_is_in_the_language_and_voice_of_the_character(
	lookups_of,
	main,
	other,
	character,
	language,
	description,
	voice,
	marks,
	timing,
):
	lookups = lookups_of(main, other)
	if marks:
		lookups.driver.speech[marks] = True
	lookups.patch()
	spoken, given = lookups.driver.move_to(character, language, timing)
	(_, spelled), (_, described) = spoken
	assert (spelled, described.split("、")[0]) == (character, description)
	assert {name for name, _text in spoken} == {f"ok:{voice}"}
	# NVDA reports a language when its marks change, and the description is no text in another one.
	assert len(set(given) - {None}) <= 1
	assert lookups.warnings == []


@pytest.mark.parametrize(
	("character", "language"),
	[(" ", None), ("", None), ("ab", None), ("我", "zh_TW"), ("1", None)],
)
def test_a_delayed_description_nvda_finds_or_does_not_give_stays(lookups_of, character, language):
	lookups = lookups_of()
	lookups.driver.speech["reportLanguage"] = True
	plain = lookups.driver.move_to(character, language)
	restore = lookups.patch()
	assert lookups.driver.move_to(character, language) == plain
	restore()
	assert lookups.warnings == []


def read_candidate(lookups):
	return lookups.read("我")


def move_to(lookups):
	return lookups.driver.move_to("我")


LOOKUPS = pytest.mark.parametrize("look_up", [read_candidate, move_to])


def names(lookups):
	return lookups.behaviors.characterProcessing, lookups.driver.nvda.getSingleCharDescription


@LOOKUPS
def test_nvda_looks_characters_up_itself_without_detection(lookups_of, look_up):
	lookups = lookups_of()
	original = names(lookups)
	plain = look_up(lookups)
	restore = lookups.patch()
	described = look_up(lookups)
	assert described != plain
	lookups.synth.uwv = False
	assert look_up(lookups) == plain
	# NVDA has not loaded the settings of the synth yet.
	del lookups.synth.uwv
	assert look_up(lookups) == plain
	lookups.synth.uwv = True
	lookups.driver.speech["trustVoiceLanguage"] = False
	assert look_up(lookups) == plain
	lookups.driver.speech["trustVoiceLanguage"] = True
	assert look_up(lookups) == described
	restore()
	assert names(lookups) == original
	assert lookups.warnings == []


@pytest.mark.parametrize("break_it", ["detector", "manager"])
def test_a_failure_leaves_the_lookup_to_nvda(lookups_of, monkeypatch, break_it):
	lookups = lookups_of()
	lookups.patch()
	nvda = lookups.driver.nvda
	nvda.getCurrentLanguage = lambda: "en_US"
	if break_it == "detector":
		monkeypatch.delattr(lookups.synth, "_languageDetector")
	else:
		monkeypatch.setattr(lookups.synth._voiceManager, "_default_voice_instance", None)
	assert lookups.read("我") == ("1 我", "")
	assert len(lookups.warnings) == 2
	assert [type(item).__name__ for item in nvda.getSingleCharDescription("我")] == ["BreakCommand"]
	assert len(lookups.warnings) == 3


def test_an_ended_synth_no_longer_decides(lookups_of):
	# Another add-on may keep a replaced name and put it back after the synth ended.
	lookups = lookups_of()
	lookups.patch()
	lookups.synth._terminated = True
	lookups.synth._voiceManager = None
	lookups.driver.nvda.getCurrentLanguage = lambda: "en"
	assert lookups.read("我") == ("1 我", "")
	assert len(list(lookups.driver.nvda.getSingleCharDescription("我"))) == 1
	assert lookups.warnings == []


def test_another_add_ons_patch_keeps_working(lookups_of, monkeypatch):
	lookups = lookups_of()
	nvda = lookups.driver.characterProcessing
	# Of the module's function, laid under or over ours.
	original = nvda.getCharacterDescription
	restore = lookups.patch()
	monkeypatch.setattr(nvda, "getCharacterDescription", lambda *args: [f"{args[0]} {original(*args)[0]}"])
	assert lookups.read("我")[0] == "1 我 as in zh_CN (我们的我)"
	restore()
	# Of the names themselves: they are asked, and get their own back.
	foreign = SimpleNamespace(getCharacterDescription=lambda locale, character: [locale], other="other")
	lookups.behaviors.characterProcessing = foreign
	speech = lookups.driver.nvda
	speech.getSingleCharDescription = describe = lambda text, locale=None: iter([locale])
	restore = lookups.patch()
	assert lookups.read("我")[0] == "1 我 as in zh_CN"
	assert lookups.behaviors.characterProcessing.other == "other"
	assert list(speech.getSingleCharDescription("我", locale="en")) == ["zh_CN"]
	restore()
	assert names(lookups) == (foreign, describe)


def test_an_nvda_without_the_names_is_left_alone(lookups_of):
	lookups = lookups_of()
	del lookups.behaviors.characterProcessing, lookups.driver.nvda.getSingleCharDescription
	lookups.patch()()
	assert not hasattr(lookups.behaviors, "characterProcessing")
	assert not hasattr(lookups.driver.nvda, "getSingleCharDescription")
	assert len(lookups.warnings) == 2


@pytest.mark.parametrize("version", [*RELEASES, WORKING_TREE])
def test_only_the_candidate_methods_use_the_replaced_name(version):
	tree = ast.parse(nvda_file(version, BEHAVIORS))
	assert "import characterProcessing" in [ast.unparse(node) for node in tree.body]
	(item,) = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "CandidateItem"]
	methods = {node.name: node for node in item.body if isinstance(node, ast.FunctionDef)}

	def uses(root):
		return [
			ast.unparse(node)
			for node in ast.walk(root)
			if isinstance(node, ast.Attribute) and ast.unparse(node.value) == "characterProcessing"
		]

	names = [
		node for node in ast.walk(tree) if isinstance(node, ast.Name) and node.id == "characterProcessing"
	]
	assert [uses(methods[name]) for name in METHODS] == [["characterProcessing.getCharacterDescription"]] * 2
	assert len(names) == 2
	# The candidates of every kind of input method window take the methods from there.
	for path in (
		"NVDAObjects/inputComposition.py",
		"NVDAObjects/IAccessible/mscandui.py",
		"appModules/windowsinternal_composableshell_experiences_textinput_inputapp.py",
	):
		source = nvda_file(version, path)
		assert "CandidateItem as CandidateItemBehavior" in source
		assert "self.getFormattedCandidateName(" in source and "def getFormattedCandidate" not in source
	lookup = next(
		node
		for node in ast.parse(nvda_file(version, "characterProcessing.py")).body
		if isinstance(node, ast.FunctionDef) and node.name == "getCharacterDescription"
	)
	assert [argument.arg for argument in lookup.args.args] == ["locale", "character"]


@pytest.mark.parametrize("version", [*RELEASES, WORKING_TREE])
def test_only_the_cursor_describes_a_character_through_the_replaced_function(version):
	tree = ast.parse(nvda_file(version, "speech/speech.py"))
	calls = {
		function.name: [ast.unparse(keyword) for keyword in node.keywords]
		for function in tree.body
		if isinstance(function, ast.FunctionDef)
		for node in ast.walk(function)
		if isinstance(node, ast.Call) and ast.unparse(node.func) == "getSingleCharDescription"
	}
	assert calls == {"_getTextInfoSpeech_considerSpelling": ["locale=language"]}
	(function,) = [
		node
		for node in tree.body
		if isinstance(node, ast.FunctionDef) and node.name == "getSingleCharDescription"
	]
	assert [argument.arg for argument in function.args.args] == ["text", "locale"]
	# The speech package offers it under no second name, unlike speakSpelling.
	assert "getSingleCharDescription" not in nvda_file(version, "speech/__init__.py")
