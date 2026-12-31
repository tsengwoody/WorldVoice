"""The detection language data and its one table of the scripts with a user-chosen assumed language."""

import ast
import sys

import pytest
from addon_loader import WORLDVOICE, load_source
from mutation_support import running_under_mutmut

SCRIPT_LANGUAGES_PATH = WORLDVOICE / "languageDetection/scriptLanguages.py"


@pytest.fixture
def module(monkeypatch):
	return load_source(monkeypatch, "script_languages_under_test", SCRIPT_LANGUAGES_PATH)


# mutmut's rewritten copy imports its own trampoline into every mutated module; the guard judges
# the source, as the hygiene guards do, so it stands aside on that copy.
@pytest.mark.skipif(running_under_mutmut(), reason="mutmut's copy imports mutmut")
def test_script_languages_import_only_the_standard_library():
	# The table loads without NVDA, so a standalone language-switching library could take it as is.
	for node in ast.walk(ast.parse(SCRIPT_LANGUAGES_PATH.read_text(encoding="utf-8"))):
		if isinstance(node, ast.Import):
			modules = [alias.name for alias in node.names]
		elif isinstance(node, ast.ImportFrom):
			assert node.level == 0, ast.unparse(node)
			modules = [node.module]
		else:
			continue
		assert all(module.split(".")[0] in sys.stdlib_module_names for module in modules), ast.unparse(node)


def test_every_detection_script_has_candidates_and_a_candidate_default(module):
	for row in module.DETECTION_SCRIPTS:
		assert row.script in module.SCRIPT_LANGUAGES, row
		assert row.default_language in module.SCRIPT_LANGUAGES[row.script], row
	scripts = [row.script for row in module.DETECTION_SCRIPTS]
	keys = [row.config_key for row in module.DETECTION_SCRIPTS]
	assert len(set(scripts)) == len(scripts) and len(set(keys)) == len(keys)


# The candidates in the detector's order: the first one with an installed voice wins, so a dropped
# script or a reordered tuple changes what is spoken, and a new language goes at the end.
CANDIDATES = {
	"Latin": (
		"en ha so id la sw eu nr zu xh ss st tn ts "
		"cs af pl hr ro sk sl tr hu az et sq ca es gl fr de nl it da is nb sv fi lv pt ve lt tl cy vi no uz "
		"an bs crh fil fo ga gd gn hak haw ht iu jv kaa kl kok ku lb lij mi ms mt mto nci om pap qu quc rup "
		"smj sr su tk"
	),
	"Cyrillic": "ru uk be kk tt uz mn sr mk bg ky ab ba bs crh cv kaa nog tk ug",
	"Arabic": "ar fa ps ur ha kk ky ms sd tk ug uz",
	"Devanagari": "hi sa mr ne bho kok sd",
	"Han": "zh ja ko hak",
	"Hiragana": "ja",
	"Katakana": "ja",
	"Hangul": "ko",
	"Bopomofo": "zh",
	"Armenian": "hy",
	"Hebrew": "he",
	"Bengali": "bn as bpy",
	"Gurmukhi": "pa",
	"Greek": "el grc",
	"Gujarati": "gu",
	"Oriya": "or",
	"Tamil": "ta",
	"Telugu": "te",
	"Kannada": "kn",
	"Malayalam": "ml",
	"Sinhala": "si",
	"Thai": "th",
	"Lao": "lo",
	"Tibetan": "bo",
	"Myanmar": "my shn",
	"Georgian": "ka",
	"Mongolian": "mn",
	"Khmer": "km",
	"Ethiopic": "am ti",
	"Cherokee": "chr",
	"Canadian_Aboriginal": "iu",
}


def test_script_languages_keep_their_scripts_and_candidates(module):
	assert {
		script: " ".join(languages) for script, languages in module.SCRIPT_LANGUAGES.items()
	} == CANDIDATES


def test_every_script_has_the_name_the_lookup_returns(module, monkeypatch):
	# The detector looks a character's script up in the table, so another spelling would never match.
	data = load_source(monkeypatch, "script_data_under_test", WORLDVOICE / "unicodeScripts/script_data.py")
	names = {script for _start, _end, script in data.SCRIPT_RANGES}
	assert set(module.SCRIPT_LANGUAGES) <= names
