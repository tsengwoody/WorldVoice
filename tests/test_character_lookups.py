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
REVIEW = ("GlobalCommands.script_review_currentSymbol", "GlobalCommands._getCurrentLanguageForTextInfo")
NONE = "No symbol replacement"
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
		stub_modules.module(
			"speech",
			__path__=[],
			speech=driver.nvda,
			getCurrentLanguage=lambda: driver.nvda.getCurrentLanguage(),
		)
		stub_modules.module("speech.commands", LangChangeCommand=driver.pipeline.LangChangeCommand)
		load_definitions(NVDA / BEHAVIORS, ["CandidateItem"], vars(self.behaviors), members=METHODS)
		self.commands = stub_modules.module(
			"globalCommands",
			SCRCAT_TEXTREVIEW="",
			_=lambda text: text,
			characterProcessing=driver.characterProcessing,
			getLastScriptRepeatCount=lambda: 0,
			languageHandler=SimpleNamespace(getLanguageDescription=lambda language: language),
			script=lambda **options: lambda function: function,
			speech=driver.nvda,
			textInfos=SimpleNamespace(FieldCommand=SimpleNamespace, UNIT_CHARACTER="character"),
		)
		load_definitions(NVDA / "globalCommands.py", REVIEW, vars(self.commands))
		self.queue = []
		stub_modules.module(
			"queueHandler",
			eventQueue=self.queue,
			queueFunction=lambda queue, function: queue.append(function),
		)
		self.module = load_source(
			monkeypatch,
			"synthDrivers.WorldVoice.characterLookups",
			WORLDVOICE / "characterLookups.py",
		)

	def patch(self, pump=True):
		"""Patch and return the restore. With pump, NVDA's core has run what was queued for it."""
		restore = self.module.patchCharacterLookups(self.synth._characterLocale)
		if pump:
			self.pump()
		return restore

	def pump(self):
		while self.queue:
			self.queue.pop(0)()

	def review(self, symbol, language=None):
		"""What NVDA's "review current symbol" says for symbol, in text marked language."""
		commands, said = self.commands, []
		change = SimpleNamespace(command="formatChange", field={"language": language})
		info = SimpleNamespace(
			text=symbol,
			copy=lambda: info,
			expand=lambda unit: None,
			getTextWithFields=lambda options: [change, symbol],
		)
		commands.api = SimpleNamespace(getReviewPosition=lambda: info)
		commands.ui = SimpleNamespace(message=said.append, browseableMessage=lambda *args: said.append(args))
		synth = SimpleNamespace(
			_getCurrentLanguageForTextInfo=lambda info: commands._getCurrentLanguageForTextInfo(None, info),
		)
		commands.script_review_currentSymbol(synth, None)
		return said[0]

	def read(self, candidate, number=1):
		"""The name NVDA gives the candidate and its description, which a longer candidate does not have."""
		item = self.behaviors.CandidateItem()
		return (
			item.getFormattedCandidateName(number, candidate),
			item.getFormattedCandidateDescription(candidate).split(", ")[0][:8],
		)


@pytest.fixture
def lookups_of(composition, stub_modules, monkeypatch, tmp_path):
	def create(main="en_US", other="zh_CN", *installed, role=True):
		"""main reads, and other with role; NVDA has the voices in installed too, which no role uses."""
		voices = dict(zip("abcde", (main, other, *installed), strict=False))
		roles = {other[:2]: "b"} if role else {}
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


JAPANESE = ("ja_JP", "en_US", "el", "ru_RU")


@pytest.mark.parametrize(
	("voices", "role", "character", "name", "description"),
	[
		# The voice of its language has no description of the character.
		(("zh_TW", "en_US"), True, "ａ", "1 全形字母 a", "(全形字母 a)"),
		(("zh_TW", "en_US"), True, "ⅲ", "1 羅馬數字 3", "(羅馬數字 3)"),
		(("zh_CN", "en_US", "ja_JP"), True, "é", "1 é as in é", "é、二声鹅"),
		# No voice of its language reads it, only the main one.
		(("zh_TW", "en_US", "el"), True, "α", "1 希臘字母 Alpha", "(希臘字母 Alpha)"),
		(
			("zh_CN", "en_US", "ja_JP"),
			True,
			"の",
			"1 の：日本汉字：意同“的、之”",
			"(の：日本汉字：意同“的、之”)",
		),
		(JAPANESE, False, "A", "1 A as in ハンカク エー アルファー", "ハンカク エー アルファー"),
		(JAPANESE, False, "ａ", "1 ａ as in エー アルファー", "エー アルファー"),
		(JAPANESE, False, "α", "1 α as in ギリシア アルファ", "ギリシア アルファ"),
		(JAPANESE, False, "ж", "1 ж as in ロシア ジェー", "ロシア ジェー"),
	],
	ids=[
		"zh-wide-a",
		"zh-roman",
		"zh-e-acute",
		"zh-alpha",
		"zh-no",
		"ja-A",
		"ja-wide-a",
		"ja-alpha",
		"ja-zhe",
	],
)
def test_a_character_keeps_the_description_of_the_main_language(
	lookups_of,
	voices,
	role,
	character,
	name,
	description,
):
	lookups = lookups_of(*voices, role=role)
	plain = lookups.read(character), lookups.driver.move_to(character)
	lookups.patch()
	assert (lookups.read(character), lookups.driver.move_to(character)) == plain
	((read, _), (spoken, _)) = plain
	assert (read, "".join(text for _voice, text in spoken[1:])) == (name, description)
	assert lookups.warnings == []


def test_a_character_without_a_description_of_its_own_keeps_that_of_the_text(lookups_of):
	# The English voice reads the letter, and English has no description of it.
	lookups = lookups_of("en_US", "zh_TW")
	lookups.driver.speech["autoLanguageSwitching"] = True
	plain = lookups.driver.move_to("ａ", "zh_TW")
	lookups.patch()
	assert lookups.driver.move_to("ａ", "zh_TW") == plain
	assert "".join(text for _voice, text in plain[0][1:]) == "(全形字母 a)"


@pytest.mark.parametrize(
	("voices", "character", "name", "description"),
	[
		(("zh_TW", "el"), "α", "1 α as in Αστήρ", "Αστήρ"),
		(("ja_JP", "en_US"), "a", "1 a as in Alfa", "Alfa"),
		(("ja_JP", "ru_RU"), "ж", "1 ж as in Женя", "Женя"),
	],
	ids=["zh-alpha", "ja-a", "ja-zhe"],
)
def test_a_role_decides_whose_description_a_character_gets(lookups_of, voices, character, name, description):
	lookups = lookups_of(*voices)
	lookups.patch()
	assert lookups.read(character)[0] == name
	assert lookups.driver.move_to(character)[0][-1] == ("ok:b", description)
	# The voice is installed, but the main one reads the character.
	lookups = lookups_of(*voices, role=False)
	plain = lookups.read(character), lookups.driver.move_to(character)
	lookups.patch()
	assert (lookups.read(character), lookups.driver.move_to(character)) == plain
	spoken, _marks = plain[1]
	assert {voice for voice, _text in spoken} == {"ok:a"} and spoken[-1][1] != description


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


@pytest.mark.parametrize(
	("main", "other", "symbol", "language", "before", "after"),
	[
		# A character of a script that detection gives to another voice.
		("en_US", "zh_CN", "瓩", None, NONE, "千瓦"),
		("en_US", "zh_TW", "丶", None, NONE, "主"),
		("en_US", "ja_JP", "㍉", "en", NONE, "ミリ"),
		("zh_TW", "en_US", "ⁿ", None, "上標n", "superscript n"),
		# Text marked with a language NVDA has data for only with a country.
		("en_US", "zh_CN", "，", "zh", NONE, "全角逗号"),
		("pt_BR", "en_US", "!", "pt", "bang", "exclamação"),
		# NVDA says the name without its language: the English voice would read the Portuguese one.
		("en_US", "pt_BR", "!", "pt", "bang", "bang"),
		# The other language has no name for it.
		("zh_TW", "en_US", "é", None, "二聲 e", "二聲 e"),
		# Punctuation has no language of its own.
		("en_US", "zh_CN", "，", None, NONE, NONE),
		("en_US", "zh_CN", "，", "zh_TW", "逗號", "逗號"),
		("zh_CN", "en_US", "，", None, "全角逗号", "全角逗号"),
		("en_US", "zh_CN", "!", None, "bang", "bang"),
		("en_US", "zh_CN", "", None, NONE, NONE),
	],
	ids=[
		"zh_CN-script",
		"zh_TW-script",
		"ja-script",
		"en-script",
		"zh-text",
		"pt-text-pt-main",
		"pt-text",
		"no-name",
		"punctuation",
		"zh_TW-text",
		"chinese-main",
		"ascii",
		"empty",
	],
)
def test_a_reviewed_symbol_has_its_name_in_its_own_language(
	lookups_of,
	main,
	other,
	symbol,
	language,
	before,
	after,
):
	lookups = lookups_of(main, other)
	assert lookups.review(symbol, language) == before
	lookups.patch()
	assert lookups.review(symbol, language) == after
	assert lookups.warnings == []


def test_the_window_of_a_reviewed_symbol_names_the_language_of_the_text(lookups_of):
	# NVDA makes the title from the language it asked in.
	lookups = lookups_of()
	lookups.patch()
	lookups.commands.getLastScriptRepeatCount = lambda: 1
	message, title = lookups.review("瓩")
	assert (message, title) == ("Character: 瓩\nReplacement: 千瓦", "Expanded symbol (en_US)")


def test_the_commands_are_patched_when_nvda_runs(lookups_of):
	# NVDA loads globalCommands with the first gesture, long after the synth.
	lookups = lookups_of()
	nvda = lookups.commands.characterProcessing
	restore = lookups.patch(pump=False)
	assert lookups.commands.characterProcessing is nvda
	lookups.pump()
	assert lookups.commands.characterProcessing is not nvda
	restore()
	assert lookups.commands.characterProcessing is nvda
	# The synth ends before that.
	lookups.patch(pump=False)()
	lookups.pump()
	assert lookups.commands.characterProcessing is nvda


def read_candidate(lookups):
	return lookups.read("我")


def move_to(lookups):
	return lookups.driver.move_to("我")


def review(lookups):
	return lookups.review("瓩")


LOOKUPS = pytest.mark.parametrize("look_up", [read_candidate, move_to, review])


def names(lookups):
	return (
		lookups.behaviors.characterProcessing,
		lookups.driver.nvda.getSingleCharDescription,
		lookups.commands.characterProcessing,
	)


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
	assert lookups.review("瓩") == NONE
	assert len(lookups.warnings) == 4


def test_an_ended_synth_no_longer_decides(lookups_of):
	# Another add-on may keep a replaced name and put it back after the synth ended.
	lookups = lookups_of()
	lookups.patch()
	lookups.synth._terminated = True
	lookups.synth._voiceManager = None
	lookups.driver.nvda.getCurrentLanguage = lambda: "en"
	assert lookups.read("我") == ("1 我", "")
	assert len(list(lookups.driver.nvda.getSingleCharDescription("我"))) == 1
	assert lookups.review("瓩") == NONE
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
	lookups.commands.characterProcessing = symbols = SimpleNamespace(
		processSpeechSymbol=lambda locale, symbol: "名" if locale == "zh_CN" else symbol,
		SymbolLevel="level",
	)
	restore = lookups.patch()
	assert lookups.review("我") == "名"
	assert lookups.commands.characterProcessing.SymbolLevel == "level"
	assert lookups.read("我")[0] == "1 我 as in zh_CN"
	assert lookups.behaviors.characterProcessing.other == "other"
	assert list(speech.getSingleCharDescription("我", locale="en")) == ["zh_CN"]
	restore()
	assert names(lookups) == (foreign, describe, symbols)


def test_an_nvda_without_the_names_is_left_alone(lookups_of):
	lookups = lookups_of()
	del lookups.behaviors.characterProcessing, lookups.driver.nvda.getSingleCharDescription
	del lookups.commands.characterProcessing
	lookups.patch()()
	assert not hasattr(lookups.behaviors, "characterProcessing")
	assert not hasattr(lookups.driver.nvda, "getSingleCharDescription")
	assert not hasattr(lookups.commands, "characterProcessing")
	assert len(lookups.warnings) == 3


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


@pytest.mark.parametrize("version", [*RELEASES, WORKING_TREE])
def test_only_the_review_command_names_a_symbol_in_the_commands(version):
	tree = ast.parse(nvda_file(version, "globalCommands.py"))
	assert "import characterProcessing" in [ast.unparse(node) for node in tree.body]
	calls = [
		(function.name, ast.unparse(node))
		for function in ast.walk(tree)
		if isinstance(function, ast.FunctionDef)
		for node in ast.walk(function)
		if isinstance(node, ast.Call)
		and ast.unparse(node.func)
		in ("characterProcessing.processSpeechSymbol", "characterProcessing.getCharacterDescription")
	]
	assert calls == [
		("script_review_currentSymbol", "characterProcessing.processSpeechSymbol(curLanguage, text)"),
	]
