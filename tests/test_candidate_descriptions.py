"""The descriptions of input method candidates: NVDA's own candidate code over the real driver and detector."""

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


class Candidates:
	"""NVDA's CandidateItem over the voices of a DetectingDriver; patch() puts the driver's lookup in it."""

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
			speech=SimpleNamespace(getCurrentLanguage=driver.getCurrentLanguage),
		)
		stub_modules.module("NVDAObjects", __path__=[], behaviors=self.behaviors)
		self.warnings = []
		log = SimpleNamespace(debugWarning=lambda *args, **kwargs: self.warnings.append(args))
		stub_modules.module("logHandler", log=log)
		load_definitions(NVDA / BEHAVIORS, ["CandidateItem"], vars(self.behaviors), members=METHODS)
		self.module = load_source(
			monkeypatch,
			"synthDrivers.WorldVoice.candidateDescriptions",
			WORLDVOICE / "candidateDescriptions.py",
		)

	def patch(self):
		return self.module.patchCandidateDescriptions(self.synth._candidateLocale)

	def read(self, candidate, number=1):
		"""The name NVDA gives the candidate and its description, which a longer candidate does not have."""
		item = self.behaviors.CandidateItem()
		return (
			item.getFormattedCandidateName(number, candidate),
			item.getFormattedCandidateDescription(candidate).split(", ")[0][:8],
		)


@pytest.fixture
def candidates_of(composition, stub_modules, monkeypatch, tmp_path):
	def create(main="en_US", other="zh_CN", **roles):
		voices = {"a": main, "b": other}
		roles = roles or {other[:2]: "b"}
		driver = DetectingDriver(composition, stub_modules, monkeypatch, tmp_path, voices, roles)
		return Candidates(driver, stub_modules, monkeypatch)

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
	candidates_of,
	main,
	other,
	candidate,
	short,
	without,
):
	candidates = candidates_of(main, other)
	candidates.patch()
	assert candidates.read(candidate) == short
	candidates.conf["alwaysIncludeShortCharacterDescriptionInCandidateName"] = False
	assert candidates.read(candidate) == without
	assert candidates.warnings == []


def test_nvda_describes_candidates_itself_without_detection(candidates_of):
	candidates = candidates_of()
	plain = ("1 我", "")
	assert candidates.read("我") == plain
	restore = candidates.patch()
	described = candidates.read("我")
	assert described != plain
	candidates.synth.uwv = False
	assert candidates.read("我") == plain
	# NVDA has not loaded the settings of the synth yet.
	del candidates.synth.uwv
	assert candidates.read("我") == plain
	candidates.synth.uwv = True
	candidates.driver.speech["trustVoiceLanguage"] = False
	assert candidates.read("我") == plain
	candidates.driver.speech["trustVoiceLanguage"] = True
	assert candidates.read("我") == described
	restore()
	assert candidates.behaviors.characterProcessing is candidates.driver.characterProcessing
	assert candidates.warnings == []


@pytest.mark.parametrize("break_it", ["detector", "manager"])
def test_a_failure_leaves_the_candidate_to_nvda(candidates_of, monkeypatch, break_it):
	candidates = candidates_of()
	candidates.patch()
	candidates.behaviors.speech.getCurrentLanguage = lambda: "en_US"
	if break_it == "detector":
		monkeypatch.delattr(candidates.synth, "_languageDetector")
	else:
		monkeypatch.setattr(candidates.synth._voiceManager, "_default_voice_instance", None)
	assert candidates.read("我") == ("1 我", "")
	assert candidates.warnings


def test_an_ended_synth_no_longer_decides(candidates_of):
	# Another add-on may keep the replaced name and put it back after the synth ended.
	candidates = candidates_of()
	candidates.patch()
	candidates.synth._terminated = True
	candidates.synth._voiceManager = None
	candidates.behaviors.speech.getCurrentLanguage = lambda: "en"
	assert candidates.read("我") == ("1 我", "")
	assert candidates.warnings == []


def test_another_add_ons_patch_keeps_working(candidates_of, monkeypatch):
	candidates = candidates_of()
	nvda = candidates.driver.characterProcessing
	# Of the module's function, laid under or over ours.
	original = nvda.getCharacterDescription
	candidates.patch()()
	restore = candidates.patch()
	monkeypatch.setattr(nvda, "getCharacterDescription", lambda *args: [f"{args[0]} {original(*args)[0]}"])
	assert candidates.read("我")[0] == "1 我 as in zh_CN (我们的我)"
	restore()
	# Of the name itself: it is asked, and gets its own back.
	foreign = SimpleNamespace(getCharacterDescription=lambda locale, character: [locale], other="other")
	candidates.behaviors.characterProcessing = foreign
	restore = candidates.patch()
	assert candidates.read("我")[0] == "1 我 as in zh_CN"
	assert candidates.behaviors.characterProcessing.other == "other"
	restore()
	assert candidates.behaviors.characterProcessing is foreign


def test_an_nvda_without_the_name_is_left_alone(candidates_of):
	candidates = candidates_of()
	del candidates.behaviors.characterProcessing
	candidates.patch()()
	assert not hasattr(candidates.behaviors, "characterProcessing")
	assert candidates.warnings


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
