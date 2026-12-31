"""VoiceCatalog: the immutable view of published voices."""

import dataclasses
import importlib
import sys
from collections import OrderedDict, namedtuple
from pathlib import Path

import pytest
from nvda_stubs import normalize_language

WORLDVOICE = Path(__file__).resolve().parents[1] / "addon" / "synthDrivers" / "WorldVoice"
PACKAGE = "catalog_test_worldvoice"
VoiceInfo = namedtuple("VoiceInfo", "id displayName language")


@pytest.fixture
def descriptions():
	return {}


@pytest.fixture
def catalog_module(stub_modules, descriptions, monkeypatch):
	for name in tuple(sys.modules):
		if name.startswith(PACKAGE + "."):
			monkeypatch.delitem(sys.modules, name)
	stub_modules.package(PACKAGE, WORLDVOICE)
	stub_modules.module(
		"languageHandler",
		getLanguageDescription=descriptions.get,
		normalizeLanguage=normalize_language,
	)
	stub_modules.module("logHandler", log=None)
	stub_modules.module("synthDriverHandler", VoiceInfo=VoiceInfo)
	return importlib.import_module(PACKAGE + ".voices.catalog")


@pytest.fixture
def spec():
	models = importlib.import_module(PACKAGE + ".runtime.models")

	def make(id, name, engine, language):
		return models.VoiceSpec(
			id=id,
			name=name,
			description=name,
			language=language,
			engine=engine,
			locale=language,
		)

	return make


def test_catalog_sorts_by_engine_language_name_and_last_duplicate_wins(catalog_module, spec):
	replacement = spec("x", "B:x", "B", "fr")
	catalog = catalog_module.VoiceCatalog.from_specs(
		[spec("y", "A:y", "A", "en_US"), spec("x", "B:x", "B", "de"), replacement],
	)
	assert [v.name for v in catalog.table] == ["A:y", "B:x"]
	assert catalog.by_name["B:x"] is replacement
	assert list(catalog.voice_infos) == ["A:y", "B:x"]
	assert isinstance(catalog.voice_infos, OrderedDict)
	assert catalog.voice_infos["B:x"] == VoiceInfo("B:x", "B:x", "fr")
	assert catalog.all_languages == ("en", "fr")


@pytest.mark.parametrize(
	("code", "language"),
	[
		("zh_cn", "zh_CN"),
		("zh-CN", "zh_CN"),
		("fr-fr", "fr_FR"),
		("EN", "en"),
		("en-gb-x-rp", "en_GB_x_rp"),
		("zh-CN-sichuan", "zh_CN_sichuan"),
		("cmn-latn-pinyin", "cmn_LATN_pinyin"),
		# NVDA has no form of these.
		("x-western", "x-western"),
		("", ""),
		(None, None),
	],
)
def test_nvda_gets_the_language_as_it_writes_it(catalog_module, spec, code, language):
	catalog = catalog_module.VoiceCatalog.from_specs([spec("a", "A:a", "A", code)])
	assert catalog.voice_infos["A:a"].language == language
	assert catalog.engine_voice_infos["A"]["A:a"].language == language
	assert (catalog.table[0].language, catalog.table[0].locale) == (code, code)


def test_the_engines_own_code_decides_the_order(catalog_module, spec):
	codes = ["zh_cn", "zh_TW", "zh_CN", "zh-CN"]
	catalog = catalog_module.VoiceCatalog.from_specs([spec(code, code, "A", code) for code in codes])
	assert [voice.language for voice in catalog.table] == ["zh-CN", "zh_CN", "zh_TW", "zh_cn"]
	assert list(catalog.voice_infos) == ["zh-CN", "zh_CN", "zh_TW", "zh_cn"]


def test_catalog_is_immutable(catalog_module, spec):
	catalog = catalog_module.VoiceCatalog.from_specs([spec("y", "A:y", "A", "en")])
	with pytest.raises(dataclasses.FrozenInstanceError):
		catalog.table = ()
	with pytest.raises(TypeError):
		catalog.by_name["z"] = None
	with pytest.raises(dataclasses.FrozenInstanceError):
		catalog.engines = ()
	with pytest.raises(TypeError):
		catalog.engine_voice_infos["Z"] = None


def test_catalog_groups_voices_by_engine_in_table_order(catalog_module, spec):
	catalog = catalog_module.VoiceCatalog.from_specs(
		[spec("x", "B:x", "B", "de"), spec("y", "A:y", "A", "en_US"), spec("w", "B:w", "B", "de")]
		+ [spec("z", "A:z", "A", "en_GB")],
	)
	assert catalog.engines == ("A", "B")
	assert {engine: list(infos) for engine, infos in catalog.engine_voice_infos.items()} == {
		"A": ["A:z", "A:y"],
		"B": ["B:w", "B:x"],
	}
	for infos in catalog.engine_voice_infos.values():
		assert isinstance(infos, OrderedDict)
		for name, info in infos.items():
			# The same entry, so the voice text keeps its engine suffix.
			assert info is catalog.voice_infos[name]
	assert list(catalog.voice_infos) == ["A:z", "A:y", "B:w", "B:x"]


def test_readable_name(catalog_module, descriptions):
	descriptions["en"] = "English"
	assert catalog_module.EMPTY_CATALOG.readable_name("en") == "English - en"
	assert catalog_module.EMPTY_CATALOG.readable_name("xx") == "xx"
