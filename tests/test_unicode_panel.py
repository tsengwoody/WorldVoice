"""The Unicode detection panel's shared characters choice, script choices, and what it saves."""

import ast
from types import SimpleNamespace

import pytest
from addon_loader import ADDON, load_definitions
from detector_harness import load_language_detection
from ui_harness import BoxSizerHelper, CheckBox, Choice, Sizer

PLUGIN = ADDON / "globalPlugins/WorldVoice"
PANEL = PLUGIN / "panels/detection.py"


class Synth:
	def __init__(self, manager):
		object.__setattr__(self, "events", [])
		object.__setattr__(self, "name", "WorldVoice")
		object.__setattr__(self, "voiceManager", manager)
		object.__setattr__(self, "uwv", True)

	def __setattr__(self, name, value):
		self.events.append(("set", name))
		object.__setattr__(self, name, value)

	def refreshLanguageDetection(self):
		self.events.append(("refresh",))


class NoConfig:
	"""The panel reaches the detection keys only through the settings service."""

	def __getitem__(self, key):
		raise AssertionError(f"the panel read config[{key!r}] directly")


def build(env, languages, stored, table=None):
	switching = {
		"latinCharactersLanguage": "en",
		"cjkCharactersLanguage": "zh",
		"arabicCharactersLanguage": "ar",
		"cyrillicCharactersLanguage": "ru",
		"devanagariCharactersLanguage": "hi",
		"detectLanguageTiming": "after",
		"sharedCharactersMode": "follow",
		**stored,
	}
	conf = {"WorldVoice": {"autoLanguageSwitching": switching}}
	service = env.settings_module.DetectionSettingsService(lambda: conf)
	notified = []
	service.subscribe(lambda settings, changed: notified.append(changed))
	manager = SimpleNamespace(
		languages=languages,
		locales_to_names_map={locale: f"<{locale}>" for locale in languages},
		catalog=SimpleNamespace(readable_name=lambda locale: f"name of {locale}"),
	)
	synth = Synth(manager)
	environment = {
		"SettingsPanel": object,
		"_": lambda text: text,
		"wx": SimpleNamespace(Choice=Choice, CheckBox=CheckBox),
		"guiHelper": SimpleNamespace(BoxSizerHelper=BoxSizerHelper),
		"config": SimpleNamespace(conf=NoConfig()),
		"worldvoice_synth": lambda: synth,
		"DETECTION_SCRIPTS": table if table is not None else env.script_languages.DETECTION_SCRIPTS,
		"SCRIPT_LANGUAGES": env.script_languages.SCRIPT_LANGUAGES,
		"SHARED_CHARACTERS_MODES": env.script_languages.SHARED_CHARACTERS_MODES,
		"detection_settings": service,
	}
	load_definitions(PANEL, ["UnicodeDetectionSettingsPanel"], environment)
	panel = object.__new__(environment["UnicodeDetectionSettingsPanel"])
	sizer = Sizer()
	panel.makeSettings(sizer)
	return SimpleNamespace(
		panel=panel,
		added=sizer.controls(),
		switching=switching,
		synth=synth,
		notified=notified,
	)


LANGUAGES = ["en", "fr", "zh", "ja", "ar", "en_US", "uk", "ru", "ru_RU", "mr", "hi"]
STORED = {
	"latinCharactersLanguage": "fr",
	"cjkCharactersLanguage": "ja",
	"cyrillicCharactersLanguage": "uk",
	"devanagariCharactersLanguage": "mr",
}
# The shared characters choice comes first, then one choice per script (1..5), then the timing.
MODE = 0
TIMING = 6


def test_controls_choices_and_selections(env):
	built = build(env, LANGUAGES, STORED)
	labels = [control.label for control in built.added]
	assert labels == [
		"When a switched language can also read the next characters:",
		"Language assumed for latin characters:",
		"Language assumed for CJK characters:",
		"Language assumed for arabic characters:",
		"Language assumed for cyrillic characters:",
		"Language assumed for devanagari characters:",
		"Language detection timing:",
	]
	latin, cjk, arabic, cyrillic, devanagari = built.added[MODE + 1 : TIMING]
	assert latin.choices == ["<en>", "<fr>"] and latin.selection == 1
	assert cjk.choices == ["<ja>", "<zh>"] and cjk.selection == 0
	assert arabic.choices == ["<ar>"] and arabic.selection == 0
	assert cyrillic.choices == ["<ru>", "<uk>"] and cyrillic.selection == 1
	assert devanagari.choices == ["<hi>", "<mr>"] and devanagari.selection == 1


def test_save_writes_each_enabled_choice(env):
	built = build(env, LANGUAGES, STORED)
	built.added[1].Select(0)
	built.added[2].Select(1)
	built.added[4].Select(0)
	built.added[5].Select(0)
	built.panel.onSave()
	assert (
		built.switching["latinCharactersLanguage"],
		built.switching["cjkCharactersLanguage"],
		built.switching["arabicCharactersLanguage"],
		built.switching["cyrillicCharactersLanguage"],
		built.switching["devanagariCharactersLanguage"],
	) == ("en", "zh", "ar", "ru", "hi")


@pytest.mark.parametrize(
	("stored", "choices", "selection"),
	[
		("de", ["name of de", "<en>", "<fr>"], 0),
		("eu", ["<en>", "name of eu", "<fr>"], 1),
		("xx", ["<en>", "<fr>", "name of xx"], 2),
	],
)
def test_a_stored_language_that_is_not_offered_is_listed_and_kept(env, stored, choices, selection):
	# For example another engine's language while engine consistency is on.
	built = build(env, LANGUAGES, {"latinCharactersLanguage": stored})
	latin = built.added[1]
	assert (latin.choices, latin.selection, latin.enabled) == (choices, selection, True)
	built.added[TIMING].Select(0)
	built.panel.onSave()
	assert built.switching["latinCharactersLanguage"] == stored
	assert built.notified == [{"timing"}]


def test_another_language_can_replace_one_that_is_not_offered(env):
	built = build(env, LANGUAGES, {"latinCharactersLanguage": "eu"})
	built.added[1].Select(2)
	built.panel.onSave()
	assert built.switching["latinCharactersLanguage"] == "fr"
	assert built.notified == [{"script_language"}]


def test_stored_timing_not_offered_selects_the_first(env):
	built = build(env, LANGUAGES, {"detectLanguageTiming": "later"})
	assert built.added[TIMING].selection == 0


def test_script_without_candidates_is_disabled_and_not_saved(env):
	stored = {
		"arabicCharactersLanguage": "fa",
		"cyrillicCharactersLanguage": "bg",
		"devanagariCharactersLanguage": "ne",
	}
	built = build(env, ["en", "zh"], stored)
	for index in (3, 4, 5):
		assert built.added[index].choices == [] and built.added[index].enabled is False
	built.panel.onSave()
	assert {key: built.switching[key] for key in stored} == stored


@pytest.mark.parametrize("timing,timing_changed", [("before", True), ("after", False)])
def test_saving_reports_a_timing_change_to_subscribers_not_to_the_synth(env, timing, timing_changed):
	built = build(env, LANGUAGES, {})
	built.added[TIMING].Select(["before", "after"].index(timing))
	built.synth.events.clear()
	built.panel.onSave()
	assert built.switching["detectLanguageTiming"] == timing
	assert [("timing" in changed) for changed in built.notified] == ([True] if timing_changed else [])
	assert built.synth.events == []


DEFAULT_LABELS = [
	"Language assumed for latin characters:",
	"Language assumed for CJK characters:",
	"Language assumed for arabic characters:",
	"Language assumed for cyrillic characters:",
	"Language assumed for devanagari characters:",
]


def test_detection_panel_lists_every_table_script(env):
	table = env.script_languages.DETECTION_SCRIPTS
	built = build(env, LANGUAGES, STORED)
	assert set(built.panel._script_labels()) == {row.script for row in table}
	assert len(built.panel._script_labels()) == len(table)
	# The controls follow the table, not the labels: reversed rows give reversed controls.
	reversed_built = build(env, LANGUAGES, STORED, table=tuple(reversed(table)))
	assert [control.label for control in reversed_built.added[MODE + 1 : TIMING]] == DEFAULT_LABELS[::-1]
	reversed_built.added[TIMING - 1].Select(0)
	reversed_built.panel.onSave()
	assert reversed_built.switching["latinCharactersLanguage"] == "en"


@pytest.mark.parametrize(
	("stored", "selection"),
	[("follow", 0), ("main", 1)],
)
def test_shared_characters_choice_loads_the_stored_mode(env, stored, selection):
	built = build(env, LANGUAGES, {"sharedCharactersMode": stored})
	choice = built.added[MODE]
	assert choice.label == "When a switched language can also read the next characters:"
	assert choice.choices == ["Follow surrounding text language", "Follow main language"]
	assert choice.selection == selection


def test_saving_the_shared_characters_choice(env):
	built = build(env, LANGUAGES, {})
	built.added[MODE].Select(1)
	built.panel.onSave()
	assert built.switching["sharedCharactersMode"] == "main"
	assert any("shared_characters_mode" in changed for changed in built.notified)


def test_saving_follow_keeps_an_unknown_stored_mode(env):
	# An unknown stored mode reads as follow, so saving follow writes nothing and the value stays for
	# a later version that knows it; an unknown timing is rewritten.
	built = build(env, LANGUAGES, {"sharedCharactersMode": "nearest"})
	built.panel.onSave()
	assert built.switching["sharedCharactersMode"] == "nearest"
	assert not any("shared_characters_mode" in changed for changed in built.notified)


def test_shared_characters_choice_is_enabled_without_shared_voices(env):
	# Its place and state do not depend on the installed voices (spec §6).
	built = build(env, ["en"], {})
	assert built.added[MODE].enabled is True
	assert [control.enabled for control in built.added[MODE + 1 : TIMING]] == [
		True,
		False,
		False,
		False,
		False,
	]


def test_the_dialog_reads_the_tables_without_the_detector():
	# The panel needs the script table and the settings service, not the detector module; no other
	# module of the settings UI imports more of languageDetection.
	allowed = {
		"synthDrivers.WorldVoice.languageDetection.settings",
		"synthDrivers.WorldVoice.languageDetection.scriptLanguages",
	}
	for path in PLUGIN.rglob("*.py"):
		for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
			if isinstance(node, ast.ImportFrom):
				names = [node.module or "", *(f"{node.module}.{alias.name}" for alias in node.names)]
			elif isinstance(node, ast.Import):
				names = [alias.name for alias in node.names]
			else:
				continue
			if any("languageDetection" in name for name in names):
				assert isinstance(node, ast.ImportFrom) and node.module in allowed, ast.unparse(node)


@pytest.fixture
def env(stub_modules, monkeypatch):
	return load_language_detection(stub_modules, monkeypatch)
