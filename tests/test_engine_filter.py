"""The voice picked for a language: pick_engine_voice for an engine switch, and the pick_voice it uses."""

import importlib
import sys
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

WORLDVOICE = Path(__file__).resolve().parents[1] / "addon" / "synthDrivers" / "WorldVoice"
PACKAGE = "engine_filter_test_worldvoice"

# Table order: engine, language, name. B:x has no language and comes first in B.
VOICES = (
	("A", "de", "de_DE"),
	("A", "hk", "zh_HK"),
	("A", "tw", "zh_TW"),
	("A", "us", "en_US"),
	("B", "x", ""),
	("B", "en", "en"),
	("B", "pt", "pt"),
	("B", "br", "pt-br"),
)


@pytest.fixture
def modules(stub_modules, monkeypatch):
	for name in tuple(sys.modules):
		if name.startswith(PACKAGE + "."):
			monkeypatch.delitem(sys.modules, name)
	stub_modules.package(PACKAGE, WORLDVOICE)
	return (
		importlib.import_module(PACKAGE + ".voices.engineFilter"),
		importlib.import_module(PACKAGE + ".runtime.models"),
	)


@pytest.fixture
def pick(modules):
	return modules[0].pick_engine_voice


@pytest.fixture
def specs(modules):
	models = modules[1]
	return tuple(
		models.VoiceSpec(
			id=voice_id,
			name=f"{engine}:{voice_id}",
			description=f"{engine}:{voice_id}",
			language=language,
			engine=engine,
			locale=language,
		)
		for engine, voice_id, language in VOICES
	)


def test_the_role_voice_of_the_engine_wins(pick, specs):
	assert pick(specs, "A", "de", "A:tw") == "A:tw"


def test_a_role_voice_outside_the_engine_is_ignored(pick, specs):
	role = "B:en"
	assert pick(specs, "A", "de", role) == "A:de"


def test_exact_language_comes_before_primary_language(pick, specs):
	# The primary language alone would pick A:hk, the first zh voice.
	assert pick(specs, "A", "zh_TW", None) == "A:tw"


def test_exact_match_folds_separator_and_case(pick, specs):
	assert pick(specs, "B", "pt_BR", None) == "B:br"


@pytest.mark.parametrize(
	("language", "engine", "expected"),
	[("en", "A", "A:us"), ("zh", "A", "A:hk"), ("en_GB", "B", "B:en")],
)
def test_primary_language_comes_before_the_first_voice(pick, specs, language, engine, expected):
	assert pick(specs, engine, language, None) == expected


def test_a_voice_without_language_is_matched_only_as_fallback(pick, specs):
	assert pick(specs, "B", "en", None) == "B:en"
	assert pick(specs, "B", "fr", None) == "B:x"


def test_a_voice_without_language_never_matches_an_empty_request(pick, modules):
	# Not in table order on purpose: the catalog sorts an empty language first, where the fallback
	# would pick it anyway. Here only the language rule decides.
	models = modules[1]
	specs = tuple(
		models.VoiceSpec(
			id=voice_id,
			name=f"C:{voice_id}",
			description="",
			language=language,
			engine="C",
			locale=language,
		)
		for voice_id, language in (("a", "en"), ("x", ""))
	)
	assert pick(specs, "C", "", None) == "C:a"


# In the order of pick_voice's steps, which is the reverse of the table's.
STEPS = (
	("exact", "zh_TW", False),
	("primary", "zh_HK", False),
	("exact dialect", "zh_TW", True),
	("primary dialect", "zh_CN", True),
	("first ordinary", "de_DE", False),
	("first", "ar_AFB", True),
)


@pytest.mark.parametrize("step", range(len(STEPS)), ids=[voice_id for voice_id, *_ in STEPS])
@pytest.mark.parametrize("language", ["zh_TW", "ZH-tw"])
def test_a_dialect_voice_comes_after_every_ordinary_one_of_the_language(modules, step, language):
	filter_module, models = modules
	left = [
		models.VoiceSpec(voice_id, f"C:{voice_id}", "", locale, "C", locale, dialect=dialect)
		for voice_id, locale, dialect in reversed(STEPS[step:])
	]
	assert filter_module.pick_voice(left, language).id == STEPS[step][0]
	assert filter_module.pick_engine_voice(left, "C", language, None) == f"C:{STEPS[step][0]}"


@pytest.mark.parametrize("dialect", [False, True])
@pytest.mark.parametrize("language", ["zh_CN", "zh"])
def test_equal_voices_are_picked_in_the_order_of_the_table(modules, language, dialect):
	filter_module, models = modules
	voices = [
		models.VoiceSpec(voice_id, f"C:{voice_id}", "", "zh_CN", "C", "zh_CN", dialect=dialect)
		for voice_id in ("b", "a")
	]
	assert filter_module.pick_voice(voices, language).id == "b"


def test_a_dialect_voice_of_the_role_is_kept(modules):
	filter_module, models = modules
	voices = [
		models.VoiceSpec("Fangfang", "C:Fangfang", "", "zh_CN", "C", "zh_CN", dialect=True),
		models.VoiceSpec("Tingting", "C:Tingting", "", "zh_CN", "C", "zh_CN"),
	]
	assert filter_module.pick_engine_voice(voices, "C", "zh_CN", "C:Fangfang") == "C:Fangfang"


def test_an_engine_without_voices_raises(pick, specs):
	with pytest.raises(LookupError):
		pick(specs, "C", "en", None)


def _folded(language):
	return language.replace("-", "_").lower()


NAMES = [f"{engine}:{voice_id}" for engine, voice_id, _language in VOICES]
LANGUAGES = [language for _engine, _voice_id, language in VOICES]


@settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
	engine=st.sampled_from(["A", "B"]),
	language=st.one_of(st.sampled_from(LANGUAGES), st.text(max_size=6)),
	role=st.one_of(st.none(), st.sampled_from(NAMES)),
)
def test_the_pick_is_always_a_voice_of_the_engine(pick, specs, engine, language, role):
	result = pick(specs, engine, language, role)
	(chosen,) = [spec for spec in specs if spec.name == result]
	assert chosen.engine == engine
	own = [spec for spec in specs if spec.engine == engine]
	if role not in {spec.name for spec in own} and any(
		spec.language and _folded(spec.language) == _folded(language) for spec in own
	):
		assert _folded(chosen.language) == _folded(language)
