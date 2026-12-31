"""The Unicode detection panel's shared characters choice, script choices, and what it saves."""

import ast
import sys
from types import SimpleNamespace

import pytest
from addon_loader import ADDON
from ui_harness import build_panel, dialog_conf, load_settings_dialog

PLUGIN = ADDON / "globalPlugins/WorldVoice"


class Synth:
	def __init__(self, manager):
		object.__setattr__(self, "events", [])
		object.__setattr__(self, "name", "WorldVoice")
		object.__setattr__(self, "voiceManager", manager)
		object.__setattr__(self, "uwv", True)

	def __setattr__(self, name, value):
		self.events.append(("set", name))
		object.__setattr__(self, name, value)


class Switching(dict):
	"""A stored section that records which keys are written; built.written is that list."""

	def __init__(self, stored, written):
		super().__init__(stored)
		self.written = written

	def __setitem__(self, key, value):
		self.written.append(key)
		super().__setitem__(key, value)


class Built:
	"""The open panel; switching is the section of the configuration active now."""

	def __init__(self, env, languages):
		self.env = env
		manager = SimpleNamespace(
			languages=languages,
			locales_to_names_map={locale: f"<{locale}>" for locale in languages},
			catalog=SimpleNamespace(readable_name=lambda locale: f"name of {locale}"),
		)
		self.synth = env.current[0] = Synth(manager)
		self.written = []
		self.switching = Switching(self.switching, self.written)
		self.panel, sizer = build_panel(env, "UnicodeDetectionSettingsPanel")
		self.added = sizer.controls()

	@property
	def switching(self):
		return self.env.conf["WorldVoice"]["autoLanguageSwitching"]

	@switching.setter
	def switching(self, section):
		self.env.conf["WorldVoice"]["autoLanguageSwitching"] = section


def build(env, languages, stored, table=None):
	section = {"cjkCharactersLanguage": "zh", **stored}
	env.conf["WorldVoice"] = dialog_conf(autoLanguageSwitching=section)["WorldVoice"]
	if table is not None:
		env.panels.detection.DETECTION_SCRIPTS = table
	return Built(env, languages)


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


def test_save_writes_each_changed_choice(env):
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


def test_changes_are_stored_while_another_synthesizer_speaks(env):
	built = build(env, LANGUAGES, STORED)
	built.added[1].Select(0)
	built.added[MODE].Select(1)
	env.current[0] = None
	built.panel.onSave()
	assert built.switching["latinCharactersLanguage"] == "en"
	assert built.switching["sharedCharactersMode"] == "main"


@pytest.mark.parametrize(
	"stored",
	[STORED, {"detectLanguageTiming": "later", "sharedCharactersMode": "nearest"}],
)
def test_saving_without_a_change_writes_nothing(env, stored):
	# An unknown stored timing or mode, of a later version, stays; the panel shows another one.
	built = build(env, LANGUAGES, stored)
	before = dict(built.switching)
	built.panel.onSave()
	assert (built.switching, built.written) == (before, [])


def test_only_the_changed_choice_reaches_the_profile_that_is_active_now(env):
	built = build(env, LANGUAGES, STORED)
	shown = built.switching
	before = dict(shown)
	word = built.switching = {
		**before,
		"latinCharactersLanguage": "en",
		"cjkCharactersLanguage": "zh",
		"detectLanguageTiming": "before",
		"sharedCharactersMode": "main",
	}
	expected = {**word, "cyrillicCharactersLanguage": "ru"}
	built.added[4].Select(0)
	built.panel.onSave()
	assert (built.switching, shown) == (expected, before)


def test_apply_and_ok_write_once(env):
	built = build(env, LANGUAGES, STORED)
	built.added[1].Select(0)
	built.panel.onSave()
	assert built.written == ["latinCharactersLanguage"]
	# Changed elsewhere after Apply: OK leaves it alone.
	built.switching["latinCharactersLanguage"] = "fr"
	built.written.clear()
	built.panel.onSave()
	assert (built.switching["latinCharactersLanguage"], built.written) == ("fr", [])
	# And going back to the first choice is a change again.
	built.switching["latinCharactersLanguage"] = "en"
	built.added[1].Select(1)
	built.panel.onSave()
	assert built.switching["latinCharactersLanguage"] == "fr"


def test_choices_that_could_not_be_stored_are_stored_by_the_next_save(env):
	built = build(env, LANGUAGES, STORED)
	built.added[1].Select(0)
	section, built.switching = built.switching, None
	with pytest.raises(TypeError):
		built.panel.onSave()
	built.switching = section
	built.panel.onSave()
	assert section["latinCharactersLanguage"] == "en"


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
	assert built.written == ["detectLanguageTiming"]


def test_another_language_can_replace_one_that_is_not_offered(env):
	built = build(env, LANGUAGES, {"latinCharactersLanguage": "eu"})
	built.added[1].Select(2)
	built.panel.onSave()
	assert built.switching["latinCharactersLanguage"] == "fr"
	assert built.written == ["latinCharactersLanguage"]


def test_languages_with_a_code_of_three_letters_are_offered(env):
	languages = ["bho", "crh", "en", "fil", "hak", "hi", "hi_IN", "ru", "zh"]
	stored = {"cjkCharactersLanguage": "hak", "devanagariCharactersLanguage": "hi"}
	built = build(env, languages, stored)
	latin, cjk, _arabic, cyrillic, devanagari = built.added[MODE + 1 : TIMING]
	assert latin.choices == ["<crh>", "<en>", "<fil>", "<hak>"]
	assert (cjk.choices, cjk.selection) == (["<hak>", "<zh>"], 0)
	assert cyrillic.choices == ["<crh>", "<ru>"]
	assert devanagari.choices == ["<bho>", "<hi>"]
	devanagari.Select(0)
	built.panel.onSave()
	assert built.written == ["devanagariCharactersLanguage"]
	assert built.switching["devanagariCharactersLanguage"] == "bho"
	reopened = build(env, languages, dict(built.switching)).added[MODE + 5]
	assert reopened.choices[reopened.selection] == "<bho>"


def test_an_unknown_stored_timing_selects_after(env):
	built = build(env, LANGUAGES, {"detectLanguageTiming": "later"})
	assert built.added[TIMING].selection == 1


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
def test_saving_stores_a_timing_change_and_leaves_the_synth_alone(env, timing, timing_changed):
	built = build(env, LANGUAGES, {})
	built.added[TIMING].Select(["before", "after"].index(timing))
	built.synth.events.clear()
	built.panel.onSave()
	assert built.switching["detectLanguageTiming"] == timing
	assert built.written == (["detectLanguageTiming"] if timing_changed else [])
	assert built.synth.events == []


DEFAULT_LABELS = [
	"Language assumed for latin characters:",
	"Language assumed for CJK characters:",
	"Language assumed for arabic characters:",
	"Language assumed for cyrillic characters:",
	"Language assumed for devanagari characters:",
]


def test_detection_panel_lists_every_table_script(env):
	table = env.panels.detection.DETECTION_SCRIPTS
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
	assert built.written == ["sharedCharactersMode"]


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


def test_the_panel_reads_no_configuration_itself(env):
	# It reaches the detection keys only through the settings service.
	config = sys.modules["config"]
	assert not any(value is config or value is config.conf for value in vars(env.panels.detection).values())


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
def env(monkeypatch):
	return load_settings_dialog(monkeypatch)
