"""The locale helpers shared by the voice roles, the language detector and the voice picked for a language."""

import ast
import re

import pytest
from addon_loader import WORLDVOICE, load_source
from hypothesis import given, strategies as st


@pytest.fixture
def locales(monkeypatch):
	return load_source(monkeypatch, "locales_under_test", WORLDVOICE / "locales.py")


@pytest.mark.parametrize(
	"locale,primary",
	[
		("ZH-tw", "zh"),
		(None, None),
	],
)
def test_primary_language_is_the_first_subtag(locales, locale, primary):
	assert locales.primary_language(locale) == primary


@pytest.mark.parametrize(
	("language", "windows", "expected"),
	[
		("en", "en_US", "en_US"),
		("EN", "en_US", "en_US"),
		# Another language whose code only starts the same way.
		("es", "est_EE", "es"),
		("en_GB", "en_US", "en_GB"),
		("en", None, "en"),
		(None, None, None),
	],
)
def test_a_language_without_a_region_takes_the_one_windows_uses(locales, language, windows, expected):
	assert locales.with_region(language, windows) == expected


@pytest.mark.parametrize(
	("locale", "language"),
	[
		("cmn", "zh"),
		("yue-HK", "zh"),
		("hyw", "hy"),
		("ltg", "lv"),
		("NO_no", "nb"),
		("wuu-CN", "zh"),
		("arb", "ar"),
		("bh_IN", "bho"),
		# The usual codes stand for themselves, Hakka has no other one, and sc is Sardinian.
		("nb_NO", None),
		("zh_TW", None),
		("hak", None),
		("sc", None),
		(None, None),
	],
)
def test_the_usual_language_of_a_code_documents_use(locales, locale, language):
	assert locales.usual_language(locale) == language


@given(st.text(alphabet=st.sampled_from("aZ-_ßİ"), max_size=8))
def test_primary_language_matches_both_former_helpers(locale):
	# roles.getPrimaryLocale and languageDetection.get_primary_language before phase 36.
	module = load_source(None, "locales_under_test", WORLDVOICE / "locales.py", register=False)
	former_roles = re.split(r"[-_]", locale, maxsplit=1)[0].lower() if locale else locale
	former_detection = locale.replace("-", "_").split("_", maxsplit=1)[0].lower()
	assert module.primary_language(locale) == former_roles == former_detection


def test_locales_imports_nothing():
	# The detector and the voice roles both load it; neither may pull the other in.
	tree = ast.parse((WORLDVOICE / "locales.py").read_text(encoding="utf-8"))
	assert not [node for node in ast.walk(tree) if isinstance(node, ast.Import | ast.ImportFrom)]
