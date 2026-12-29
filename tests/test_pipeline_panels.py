"""Pipeline UI panels save through the pipeline settings service."""

import ast
import types

from addon_loader import ADDON, WORLDVOICE, load_definitions
from pipeline_harness import LOG_SWITCH_ORDER
from ui_harness import PANEL_MODULES, load_settings_dialog, load_voice_panel

PLUGIN = ADDON / "globalPlugins/WorldVoice"
# The settings dialog and its panels, listed so that a missing module fails instead of reading nothing.
DIALOG_FILES = (PLUGIN / "dialog.py", *(PLUGIN / "panels" / f"{name}.py" for name in PANEL_MODULES))
VOICE_PANEL = WORLDVOICE / "ui/voicePanel.py"


class Widget:
	def __init__(self, value):
		self.value = value

	def GetValue(self):
		return self.value


def test_voice_panel_discard_restores_live_pipeline_changes():
	state = {"item_wait_factor": 10, "number_mode": "value"}
	updates = []

	def update(**changes):
		updates.append(changes)
		state.update(changes)

	class Base:
		def onDiscard(self):
			updates.append("nvda discard")

	environment = load_definitions(
		VOICE_PANEL,
		{"WorldVoiceVoiceSettingsPanel"},
		{
			"VoiceSettingsPanel": Base,
			"pipeline_settings": types.SimpleNamespace(
				get=lambda: types.SimpleNamespace(**state),
				update=update,
			),
			"PIPELINE_CONFIG_KEYS": ("item_wait_factor", "number_mode"),
		},
	)
	panel = object.__new__(environment["WorldVoiceVoiceSettingsPanel"])
	panel._pipelineSnapshot = types.SimpleNamespace(**state)
	type(panel).driver = property(lambda self: types.SimpleNamespace(name="WorldVoice"))
	state["item_wait_factor"] = 40

	panel.onDiscard()

	assert updates == ["nvda discard", {"item_wait_factor": 10}]
	assert state["item_wait_factor"] == 10


def voice_panel(monkeypatch, pipeline_settings, driver_name="WorldVoice"):
	"""The real Voice panel over ui_harness's NVDA panel, without makeSettings."""
	module = load_voice_panel(monkeypatch).module
	module.pipeline_settings = pipeline_settings
	panel = object.__new__(module.WorldVoiceVoiceSettingsPanel)
	panel._driver = types.SimpleNamespace(name=driver_name)
	panel.base_calls = []
	# No driver rows: NVDA's onDiscard unbinds the combo boxes it finds there.
	panel.sizerDict = {}
	return module, panel


def test_voice_panel_discard_after_apply_keeps_applied_pipeline_values(monkeypatch):
	state = {"item_wait_factor": 10, "punctuation_pause_characters": ".", "group_size": 3}

	def update(**changes):
		state.update(changes)

	module, panel = voice_panel(
		monkeypatch,
		types.SimpleNamespace(get=lambda: types.SimpleNamespace(**state), update=update),
	)
	module.PIPELINE_CONFIG_KEYS = ("item_wait_factor", "punctuation_pause_characters", "group_size")
	panel._pipelineSnapshot = types.SimpleNamespace(**state)
	panel.punctuationPauseCharactersEdit = Widget(".")
	panel.groupSizeSpin = Widget(3)
	state["item_wait_factor"] = 40

	panel.onSave()  # NVDA Apply
	state["item_wait_factor"] = 70
	panel.onDiscard()  # then Cancel

	assert state["item_wait_factor"] == 40


def test_voice_panel_saves_the_characters_and_group_size_in_one_update(monkeypatch):
	calls = []
	_module, panel = voice_panel(
		monkeypatch,
		types.SimpleNamespace(update=lambda **changes: calls.append(changes), get=lambda: None),
	)
	panel.base_calls = calls
	panel.punctuationPauseCharactersEdit = Widget(" .,")
	panel.groupSizeSpin = Widget(5)

	panel.onSave()

	# One update, so subscribers see both values together, before NVDA saves its own settings.
	assert calls == [{"punctuation_pause_characters": " .,", "group_size": 5}, "onSave"]


def dialog_msgids():
	# The string constant of every _() call in the dialog and its panels.
	return {
		node.args[0].value
		for path in DIALOG_FILES
		for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
		if isinstance(node, ast.Call)
		and isinstance(node.func, ast.Name)
		and node.func.id == "_"
		and node.args
		and isinstance(node.args[0], ast.Constant)
		and isinstance(node.args[0].value, str)
	}


def test_log_labels_come_from_the_table(monkeypatch):
	# A log switch named after a pipeline setting shows that setting's name, translated once in the
	# table; only stages without a setting have a label of their own in the dialog.
	module = load_settings_dialog(monkeypatch).panels.log
	table = {spec.stored_key: spec for spec in module.PIPELINE_SETTINGS}
	assert module._STAGE_LOG_LABELS == {
		"applySpeechDictionaries": "Apply speech dictionaries",
		"speechViewer": "Speech viewer",
	}
	assert list(module._LOG_LABELS) == LOG_SWITCH_ORDER
	for key in LOG_SWITCH_ORDER:
		if key in table:
			label = module._LOG_LABELS[key]
			assert label == (table[key].display_name or table[key].label), key
			assert "&" not in label, key
	strings = {spec.label for spec in table.values()} | (
		{spec.display_name for spec in table.values()} - {None}
	)
	# The overlap check below would pass on an empty set; one string of each module shows it was read.
	one_of_each = {
		"Settings",
		"Your current speech synthesizer is not WorldVoice.",
		"Speech Pipeline",
		"Speech Role",
		"Unicode Detection",
		"Speech Engine",
		"Log Record",
	}
	assert one_of_each <= dialog_msgids()
	assert dialog_msgids() & strings == set()


def test_table_labels_tell_translators_they_name_log_switches(monkeypatch):
	# The Log Record panel shows these table strings as its switch labels; the dialog no longer has a
	# _() call of its own for them, so only the table's comment can tell translators.
	module = load_settings_dialog(monkeypatch).panels.log
	table = {spec.stored_key for spec in module.PIPELINE_SETTINGS}
	lines = (WORLDVOICE / "pipeline/settings.py").read_text(encoding="utf-8").splitlines()
	silent = []
	for key in LOG_SWITCH_ORDER:
		if key not in table:
			continue
		call = f"_({module._LOG_LABELS[key]!r})".replace("'", '"')
		(number,) = [n for n, line in enumerate(lines) if call in line]
		comments = []
		above = number - 1
		while lines[above].lstrip().startswith("#"):
			comments.insert(0, lines[above].strip().lstrip("# "))
			above -= 1
		if "log switch" not in " ".join(comments):
			silent.append(key)
	assert silent == []
