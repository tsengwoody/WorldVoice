"""The WorldVoice settings panels show the stored settings and save what the user changed.

Each panel's real makeSettings runs against the fake wx in ui_harness, over a fresh WorldVoice
profile and the real pipeline settings service.
"""

import builtins
import sys
from dataclasses import replace
from types import SimpleNamespace

import pytest
from nvda_profiles import Profile, ProfiledConf
from nvda_stubs import RefusingSection
from pipeline_harness import LOG_SWITCH_ORDER
from settings_list import SETTINGS
from ui_harness import (
	CategoryEvent,
	Choice,
	StaticText,
	TextCtrl,
	build_panel,
	dialog_conf,
	fire,
	load_settings_dialog,
)

# SpeechPipelinePanel


def pipeline_env(monkeypatch, **stored):
	conf = dialog_conf(pipeline=stored)
	return load_settings_dialog(monkeypatch, conf=conf)


# Number language is the Voice panel's alone, as NVDA stores it with the driver.
PANEL_SETTINGS = [setting for setting in SETTINGS if setting.key != "number_language"]
# What a choice says for the values the tests store.
CHOICE_TEXTS = {"all": "All Synthesizers (Global)", "number": "number"}


def shown_value(control, setting):
	"""What the control says; the global factor is stored in tens and shown in units."""
	if isinstance(control, Choice):
		return control.GetStringSelection()
	return control.GetValue() * (10 if setting.key == "global_wait_factor" else 1)


def choose_value(control, setting, value):
	if isinstance(control, Choice):
		control.Select(control.choices.index(CHOICE_TEXTS[value]))
	else:
		control.SetValue(value // 10 if setting.key == "global_wait_factor" else value)


def test_pipeline_panel_shows_the_stored_settings(monkeypatch):
	env = pipeline_env(monkeypatch, **{setting.stored_key: setting.other for setting in PANEL_SETTINGS})
	panel, sizer = build_panel(env, "SpeechPipelinePanel")
	controls = sizer.controls()

	assert [control.label for control in controls] == [
		# Only a checkbox has no colon after its label.
		setting.label if isinstance(setting.default, bool) else f"{setting.label}:"
		for setting in PANEL_SETTINGS
	]
	assert [shown_value(*pair) for pair in zip(controls, PANEL_SETTINGS, strict=True)] == [
		CHOICE_TEXTS.get(setting.other, setting.other) for setting in PANEL_SETTINGS
	]
	assert panel._scope_choice.choices == ["All Synthesizers (Global)", "Only WorldVoice Synthesizer"]
	for spin in (panel._group_size_spin, panel._segment_length_spin):
		assert (spin.GetMin(), spin.GetMax()) == (0, 2147483647)
		# NVDA's select-on-focus spin control, as its own Voice panel uses, not a plain wx.SpinCtrl.
		assert type(spin) is env.gui.nvdaControls.SelectOnFocusSpinCtrl is not env.wx.SpinCtrl


def is_spacer(entry):
	return entry.GetSizer() is None and entry.GetWindow() is None


def test_pipeline_panel_rows_are_spaced_as_nvda_spaces_them(monkeypatch):
	# One BoxSizerHelper for the panel: NVDA adds a spacer before every row but the first.
	env = pipeline_env(monkeypatch)
	_panel, sizer = build_panel(env, "SpeechPipelinePanel")
	assert [is_spacer(entry) for entry in sizer.items] == [False, *[True, False] * (len(PANEL_SETTINGS) - 1)]


def test_pipeline_panel_shows_an_unknown_stored_value_as_its_normal_form(monkeypatch):
	# An unknown scope selects the first choice; an unknown mode reads as "value", not "off".
	env = pipeline_env(monkeypatch, scope="nowhere", numberMode="roman")
	panel, _sizer = build_panel(env, "SpeechPipelinePanel")
	assert panel._scope_choice.selection == 0
	assert panel._number_mode_choice.selection == 1


def group_size_enabled(panel):
	return panel._group_size_spin.enabled


def test_pipeline_panel_group_size_stays_enabled_after_every_mode_choice(monkeypatch):
	env = pipeline_env(monkeypatch, numberMode="value")
	panel, _sizer = build_panel(env, "SpeechPipelinePanel")
	choice = panel._number_mode_choice
	spec = sys.modules[type(env.pipeline_settings).__module__].PIPELINE_SETTING_BY_KEY["number_mode"]
	assert choice.choices == [label for _value, label in spec.choices] == ["off", "value", "number"]
	for index in (0, 1, 2, -1):
		choice.Select(index)
		# Nothing listens to the mode any more, so nothing can disable the group size.
		with pytest.raises(LookupError, match="nothing handles EVT_CHOICE"):
			fire(choice, "EVT_CHOICE", panel=panel)
		assert group_size_enabled(panel) is True


@pytest.mark.parametrize(
	("attribute", "stored_key", "values"),
	[
		("_number_mode_choice", "numberMode", ("none", "number")),
		("_scope_choice", "scope", ("all", "WorldVoice")),
	],
	ids=["mode", "scope"],
)
def test_pipeline_panel_keeps_the_stored_choice_when_nothing_is_selected(
	monkeypatch,
	attribute,
	stored_key,
	values,
):
	# A choice with no selection names no value, so the stored mode or scope is kept and the other
	# settings still are saved. The first and the last choice are both stored in turn: one stored
	# value alone is what a panel saving the first choice, the last choice (index -1) or the default
	# would also leave.
	for stored in values:
		with monkeypatch.context() as patch:
			env = pipeline_env(patch, **{stored_key: stored})
			panel, _sizer = build_panel(env, "SpeechPipelinePanel")
			getattr(panel, attribute).Select(-1)
			panel._number_wait_factor_slider.SetValue(33)

			panel.onSave()

			saved = env.conf["WorldVoice"]["pipeline"]
			assert (saved[stored_key], saved["numberWaitFactor"]) == (stored, 33)


def test_pipeline_panel_never_saves_an_entry_pipeline_config_does_not_store(monkeypatch):
	# The guard keeps ordering-only entries out of this panel; onSave still skips one.
	env = pipeline_env(monkeypatch, numberWaitFactor=20, groupSize=3)
	env.panels.pipeline.PIPELINE_SETTINGS = tuple(
		replace(spec, pipeline_config=False) if spec.key == "number_wait_factor" else spec
		for spec in env.settings.PIPELINE_SETTINGS
	)
	panel, _sizer = build_panel(env, "SpeechPipelinePanel")
	panel._number_wait_factor_slider.SetValue(33)
	panel._group_size_spin.SetValue(6)

	panel.onSave()

	saved = env.conf["WorldVoice"]["pipeline"]
	assert (saved["numberWaitFactor"], saved["groupSize"]) == (20, 6)


def test_pipeline_panel_reads_and_saves_an_off_grid_global_wait_on_the_grid(monkeypatch):
	# A hand-edited nvda.ini value reads floored to tens and shows in units. Saving the panel
	# untouched writes the value it shows, 50 (never 570); the setting read back is unchanged.
	# Changed by fix/uniform-settings-save (user, 2026-10-22): the raw 57 was left as is.
	env = pipeline_env(monkeypatch, globalWaitFactor=57)
	panel, _sizer = build_panel(env, "SpeechPipelinePanel")
	assert panel._global_wait_factor_slider.value == 5

	panel.onSave()

	assert env.pipeline_settings.get().global_wait_factor == 50
	assert env.conf["WorldVoice"]["pipeline"]["globalWaitFactor"] == 50


@pytest.mark.parametrize(
	("typed", "saved"),
	[(2147483647, 2147483647), (-1, 0)],
)
def test_pipeline_panel_saves_an_out_of_range_group_size_as_the_default(monkeypatch, typed, saved):
	env = pipeline_env(monkeypatch)
	panel, _sizer = build_panel(env, "SpeechPipelinePanel")
	panel._group_size_spin.SetValue(typed)

	panel.onSave()

	assert env.conf["WorldVoice"]["pipeline"]["groupSize"] == saved


@pytest.mark.parametrize(
	("stored", "shown"),
	[("4", 4), (-1, 0)],
)
def test_pipeline_panel_shows_an_out_of_range_stored_size_as_the_default(monkeypatch, stored, shown):
	env = pipeline_env(monkeypatch, groupSize=stored)
	panel, _sizer = build_panel(env, "SpeechPipelinePanel")
	assert panel._group_size_spin.GetValue() == shown


def nvda_pipeline_section(env, refused=None):
	"""Replace the stored pipeline section with one that refuses and skips like NVDA's."""
	defaults = {spec.stored_key: spec.default for spec in env.settings.PIPELINE_STORED_SETTINGS}
	section = RefusingSection(env.conf["WorldVoice"]["pipeline"], refused, defaults=defaults)
	env.conf["WorldVoice"]["pipeline"] = section
	return section


def test_pipeline_panel_save_fixes_a_refused_stored_size(monkeypatch):
	# Decided by the user (2026-10-22, Q3 and fix/uniform-settings-save): NVDA refuses a stored
	# -1, the panel shows the default 0, and saving the panel untouched writes every shown value;
	# NVDA writes only the 0, the one value that differs from what is stored.
	env = pipeline_env(monkeypatch, groupSize=-1, numberWaitFactor=40)
	error = sys.modules["configobj.validate"].VdtValueTooSmallError(-1)
	section = nvda_pipeline_section(env, {"groupSize": error})
	panel, _sizer = build_panel(env, "SpeechPipelinePanel")
	assert panel._group_size_spin.GetValue() == 0

	panel.onSave()

	assert section.written == ["groupSize"]
	assert (dict(section)["groupSize"], dict(section)["numberWaitFactor"]) == (0, 40)
	assert env.pipeline_settings.get().group_size == 0


def test_pipeline_panel_save_passes_every_value_it_shows(monkeypatch):
	env = pipeline_env(monkeypatch, numberWaitFactor=33)
	passed = []
	update = env.pipeline_settings.update
	monkeypatch.setattr(
		env.pipeline_settings,
		"update",
		lambda **values: passed.append(values) or update(**values),
	)
	panel, _sizer = build_panel(env, "SpeechPipelinePanel")
	panel.onSave()
	(values,) = passed
	assert sorted(values) == sorted(env.settings.PIPELINE_CONFIG_KEYS)


def pause_controls_enabled(panel):
	return (
		panel._remove_punctuation_characters_checkbox.enabled,
		panel._punctuation_wait_factor_slider.enabled,
		panel._punctuation_pause_characters_edit.enabled,
	)


@pytest.mark.parametrize(("pause", "remove"), [(False, True), (True, False)])
def test_pipeline_panel_enables_pause_controls_from_the_stored_switch(monkeypatch, pause, remove):
	env = pipeline_env(monkeypatch, punctuationPauseEnabled=pause, removePunctuationCharacters=remove)
	panel, _sizer = build_panel(env, "SpeechPipelinePanel")
	assert pause_controls_enabled(panel) == (pause, pause, pause)


def test_pipeline_panel_pause_controls_follow_the_switch_only(monkeypatch):
	env = pipeline_env(monkeypatch, punctuationPauseEnabled=False, removePunctuationCharacters=False)
	panel, _sizer = build_panel(env, "SpeechPipelinePanel")
	pause = panel._punctuation_pause_enabled_checkbox
	remove = panel._remove_punctuation_characters_checkbox

	pause.SetValue(True)
	fire(pause, "EVT_CHECKBOX", panel=panel)
	assert pause_controls_enabled(panel) == (True, True, True)

	# Removal decides nothing about the other controls, so nothing listens to it.
	remove.SetValue(True)
	with pytest.raises(LookupError, match="nothing handles"):
		fire(remove, "EVT_CHECKBOX", panel=panel)
	assert pause_controls_enabled(panel) == (True, True, True)

	pause.SetValue(False)
	fire(pause, "EVT_CHECKBOX", panel=panel)
	assert pause_controls_enabled(panel) == (False, False, False)


def test_pipeline_panel_saves_the_disabled_pause_controls(monkeypatch):
	env = pipeline_env(monkeypatch, punctuationPauseEnabled=False)
	panel, _sizer = build_panel(env, "SpeechPipelinePanel")
	panel._remove_punctuation_characters_checkbox.SetValue(True)
	panel._punctuation_wait_factor_slider.SetValue(30)
	panel._punctuation_pause_characters_edit.SetValue("。")

	panel.onSave()

	stored = env.conf["WorldVoice"]["pipeline"]
	assert (stored["removePunctuationCharacters"], stored["punctuationWaitFactor"]) == (True, 30)
	assert stored["punctuationPauseCharacters"] == "。"


def test_pipeline_panel_stores_every_edited_control_in_one_update(monkeypatch):
	env = pipeline_env(monkeypatch)
	updates = []
	env.pipeline_settings.subscribe(updates.append)
	panel, sizer = build_panel(env, "SpeechPipelinePanel")
	for control, setting in zip(sizer.controls(), PANEL_SETTINGS, strict=True):
		choose_value(control, setting, setting.other)

	panel.onSave()

	assert env.conf["WorldVoice"]["pipeline"] == {
		setting.stored_key: setting.other for setting in PANEL_SETTINGS
	}
	assert len(updates) == 1


@pytest.mark.parametrize("characters", [" ", "\u3000"], ids=["space", "ideographic space"])
def test_pipeline_panel_saves_a_space_as_the_characters(monkeypatch, characters):
	# Decided by the user (2026-10-23): a space alone is a valid list; saving keeps it.
	env = pipeline_env(monkeypatch)
	panel, _sizer = build_panel(env, "SpeechPipelinePanel")
	panel._punctuation_pause_characters_edit.SetValue(characters)

	panel.onSave()

	assert env.conf["WorldVoice"]["pipeline"]["punctuationPauseCharacters"] == characters
	panel, _sizer = build_panel(env, "SpeechPipelinePanel")
	assert panel._punctuation_pause_characters_edit.value == characters


def test_pipeline_panel_saved_unchanged_keeps_the_stored_settings(monkeypatch):
	env = pipeline_env(monkeypatch, numberWaitFactor=33)
	section = nvda_pipeline_section(env)
	before = dict(section)
	panel, _sizer = build_panel(env, "SpeechPipelinePanel")
	panel.onSave()
	assert section.written == []
	assert dict(section) == before


# SpeechEngineSettingsPanel

YES, NO = 0x2, 0x8  # wx.YES and wx.NO in ui_harness.
ENGINES = (("OneCore", "OneCore voices", True), ("SAPI5", "SAPI5 voices", False), ("VE", "Vocalizer", False))


def engine_env(monkeypatch, stored, answers=None, unavailable=(), too_new=None, waiting=()):
	env = load_settings_dialog(
		monkeypatch,
		conf=stored if isinstance(stored, ProfiledConf) else dialog_conf(engine=stored),
		engines=ENGINES,
		too_new=too_new,
		waiting=waiting,
		answers=answers,
	)
	env.unavailable_engines = {*unavailable, *(too_new or ())}
	return env


def test_engine_panel_lists_every_engine_with_its_stored_flag(monkeypatch):
	env = engine_env(monkeypatch, {"SAPI5": True, "VE": "False"})
	panel, sizer = build_panel(env, "SpeechEngineSettingsPanel")

	info, group = sizer.items[0].item, sizer.items[1].item
	assert isinstance(info, TextCtrl) and info.value == "Please select one or more speech engines to enable."
	assert group.box.label == "Select Speech Engines to Enable"
	assert [(box.label, box.value) for box in group.controls()] == [
		("OneCore voices", True),  # not stored: the engine's default
		("SAPI5 voices", True),
		("Vocalizer", False),  # a stored string still reads as a flag
	]
	assert panel._storedEngines() == {"OneCore", "SAPI5"}


def with_engines(**switches):
	return {"WorldVoice": {"engine": switches}}


def profiled_conf(base, word):
	conf = ProfiledConf(base, word=Profile(word, "word"))
	conf.activate("word")
	return conf


def test_engine_panel_shows_and_stores_the_normal_configuration(monkeypatch):
	base, word = with_engines(OneCore="True", VE="True"), with_engines(OneCore="False", SAPI5="True")
	conf = profiled_conf(base, word)
	env = engine_env(monkeypatch, conf, answers=[NO])
	panel, sizer = build_panel(env, "SpeechEngineSettingsPanel")
	assert [box.value for box in sizer.items[1].item.controls()] == [True, False, True]
	assert panel._storedEngines() == {"OneCore", "VE"}

	panel._checkBoxes["VE"].SetValue(False)
	assert press_ok_or_apply(panel)

	assert base == with_engines(OneCore=True, SAPI5=False, VE=False)
	assert (conf.named["word"], conf.dirty) == (word, set())


def test_engine_panel_saves_into_the_configuration_loaded_after_a_reset(monkeypatch):
	# NVDA+Control+R while the dialog is open. The panel still shows what it showed; compared with the
	# configuration loaded now, that is a change, though the user touched nothing.
	old, new = with_engines(SAPI5="True"), with_engines(SAPI5="False")
	conf = profiled_conf(old, {})
	env = engine_env(monkeypatch, conf, answers=[YES])
	panel, _sizer = build_panel(env, "SpeechEngineSettingsPanel")
	conf.load(new)
	# A profile is active again: storing through NVDA would now write to it, not to what was loaded.
	conf.activate("word")

	assert press_ok_or_apply(panel)

	assert [caption for _message, caption, _style in env.shown] == ["Speech Engine Change"]
	assert (old, new) == (with_engines(SAPI5="True"), with_engines(OneCore=True, SAPI5=True, VE=False))
	assert env.queued == [("event queue", env.panels.engine.restartOnceDialogsClose)]


def test_engine_panel_refuses_to_save_with_no_engine_enabled(monkeypatch):
	env = engine_env(monkeypatch, {})
	panel, _sizer = build_panel(env, "SpeechEngineSettingsPanel")
	panel._checkBoxes["OneCore"].SetValue(False)

	assert panel.isValid() is False

	((message, caption, style),) = env.shown
	assert "no speech engine is enabled" in message
	assert caption == "No Speech Engine Enabled"
	assert style == env.wx.OK | env.wx.ICON_WARNING
	assert env.conf["WorldVoice"]["engine"] == {}


def test_engine_panel_unchanged_engines_save_without_asking(monkeypatch):
	env = engine_env(monkeypatch, {})
	panel, _sizer = build_panel(env, "SpeechEngineSettingsPanel")
	assert panel.isValid() is True
	panel.onSave()
	assert env.shown == []
	assert env.conf["WorldVoice"]["engine"] == {}
	assert env.queued == []


def test_engine_panel_change_cancelled_keeps_the_dialog_open(monkeypatch):
	env = engine_env(monkeypatch, {}, answers=[0x10])  # wx.CANCEL
	panel, _sizer = build_panel(env, "SpeechEngineSettingsPanel")
	panel._checkBoxes["VE"].SetValue(True)
	assert panel.isValid() is False
	assert [caption for _message, caption, _style in env.shown] == ["Speech Engine Change"]


def test_engine_panel_change_confirmed_restarts_after_every_panel_has_saved(monkeypatch):
	env = engine_env(monkeypatch, {}, answers=[YES])
	panel, _sizer = build_panel(env, "SpeechEngineSettingsPanel")
	panel._checkBoxes["VE"].SetValue(True)
	assert panel.isValid() is True

	panel.onSave()

	assert env.conf["WorldVoice"]["engine"] == {"OneCore": True, "SAPI5": False, "VE": True}
	assert (env.popped, env.queued) == ([], [])  # Panels opened later have not saved yet.
	order = []
	env.gui.mainFrame.onSaveConfigurationCommand = lambda event: order.append(("save", list(env.queued)))
	panel.postSave()
	assert order == [("save", [])]
	assert env.queued == [("event queue", env.panels.engine.restartOnceDialogsClose)]
	panel.postSave()
	assert (len(order), len(env.queued)) == (1, 1)


def test_the_restart_waits_until_no_question_is_open(monkeypatch):
	# The same OK can also export the log. NVDA refuses to restart while the dialogs of the export are open.
	env = engine_env(monkeypatch, {}, answers=[YES])
	panel, _sizer = build_panel(env, "SpeechEngineSettingsPanel")
	panel._checkBoxes["VE"].SetValue(True)
	assert press_ok_or_apply(panel)
	((_queue, restart),) = env.queued
	env.modal_dialogs.append("where to save the log")
	restart()
	for _ in range(2):
		assert (env.restarts, len(env.later)) == ([], 1)
		env.later.pop()()
	env.modal_dialogs.clear()
	env.later.pop()()
	assert (env.restarts, env.later) == ([[]], [])


def test_the_restart_does_not_wait_without_a_question(monkeypatch):
	env = engine_env(monkeypatch, {}, answers=[YES])
	panel, _sizer = build_panel(env, "SpeechEngineSettingsPanel")
	panel._checkBoxes["VE"].SetValue(True)
	assert press_ok_or_apply(panel)
	((_queue, restart),) = env.queued
	restart()
	assert (env.restarts, env.later) == ([[]], [])


def press_ok_or_apply(panel, *, later_panel_fails=False):
	"""NVDA's MultiCategorySettingsDialog._doSave for this panel and one opened after it."""
	if panel.isValid() is False:
		return False
	panel.onSave()
	if later_panel_fails:
		return False
	panel.postSave()
	return True


def test_engine_panel_asks_once_when_the_restart_is_declined(monkeypatch):
	env = engine_env(monkeypatch, {}, answers=[NO, NO])
	panel, _sizer = build_panel(env, "SpeechEngineSettingsPanel")
	panel._checkBoxes["VE"].SetValue(True)
	assert press_ok_or_apply(panel)
	assert press_ok_or_apply(panel)
	assert len(env.shown) == 1
	assert env.conf["WorldVoice"]["engine"]["VE"] is True

	# Compared with what is stored now, so taking it back is a change too.
	panel._checkBoxes["VE"].SetValue(False)
	assert press_ok_or_apply(panel)
	assert len(env.shown) == 2
	assert env.conf["WorldVoice"]["engine"]["VE"] is False
	assert (env.popped, env.queued) == ([], [])


def test_engine_panel_restarts_after_the_next_save_when_another_panel_failed(monkeypatch):
	env = engine_env(monkeypatch, {}, answers=[YES])
	panel, _sizer = build_panel(env, "SpeechEngineSettingsPanel")
	panel._checkBoxes["VE"].SetValue(True)
	assert not press_ok_or_apply(panel, later_panel_fails=True)
	assert env.queued == []
	assert press_ok_or_apply(panel)
	assert len(env.shown) == 1
	assert (env.popped, env.queued) == (
		["save configuration"],
		[("event queue", env.panels.engine.restartOnceDialogsClose)],
	)


def test_engine_panel_does_not_restart_when_the_switches_were_not_stored(monkeypatch):
	env = engine_env(monkeypatch, {}, answers=[YES])
	panel, _sizer = build_panel(env, "SpeechEngineSettingsPanel")
	panel._checkBoxes["VE"].SetValue(True)
	logged = []
	log = SimpleNamespace(error=lambda *args, **kwargs: logged.append((args, kwargs)))
	monkeypatch.setattr(env.panels.base, "log", log)

	def fail(values):
		raise OSError("disk")

	monkeypatch.setattr(env.panels.engine.engine_switches, "store", fail)
	assert press_ok_or_apply(panel)
	assert (env.conf["WorldVoice"]["engine"], env.popped, env.queued) == ({}, [], [])
	assert logged == [(("WorldVoice: failed to save %s settings", "engine"), {"exc_info": True})]
	assert len(env.beeps) == 1


def test_engine_panel_taking_the_change_back_with_no_also_takes_back_the_restart(monkeypatch):
	env = engine_env(monkeypatch, {}, answers=[YES, NO])
	panel, _sizer = build_panel(env, "SpeechEngineSettingsPanel")
	panel._checkBoxes["VE"].SetValue(True)
	assert not press_ok_or_apply(panel, later_panel_fails=True)
	panel._checkBoxes["VE"].SetValue(False)
	assert press_ok_or_apply(panel)
	assert env.conf["WorldVoice"]["engine"]["VE"] is False
	assert (env.popped, env.queued) == ([], [])


def test_engine_panel_does_not_restart_for_a_change_that_was_never_saved(monkeypatch):
	env = engine_env(monkeypatch, {}, answers=[YES])
	panel, _sizer = build_panel(env, "SpeechEngineSettingsPanel")
	panel._checkBoxes["VE"].SetValue(True)
	assert panel.isValid() is True  # Then another panel's isValid blocks the save.
	panel._checkBoxes["VE"].SetValue(False)
	assert press_ok_or_apply(panel)
	assert len(env.shown) == 1
	assert (env.conf["WorldVoice"]["engine"], env.popped, env.queued) == ({}, [], [])


# Spec 2026-11-07-hide-unavailable-engines: an engine that cannot load has no checkbox at all.


def test_engine_panel_hides_an_unavailable_engine(monkeypatch):
	env = engine_env(monkeypatch, {"VE": True}, unavailable={"VE"})
	panel, sizer = build_panel(env, "SpeechEngineSettingsPanel")
	assert [box.label for box in sizer.items[1].item.controls()] == ["OneCore voices", "SAPI5 voices"]
	assert list(panel._checkBoxes) == ["OneCore", "SAPI5"]
	# Still on in the stored config, but hidden: not counted, so OK alone never asks to restart.
	assert panel._storedEngines() == {"OneCore"}


def test_engine_panel_keeps_a_hidden_engine_flag_on_save(monkeypatch):
	# Stored as a string: a write of the hidden engine's flag would turn it into True.
	env = engine_env(monkeypatch, {"VE": "True"}, answers=[0x2], unavailable={"VE"})  # wx.YES
	panel, _sizer = build_panel(env, "SpeechEngineSettingsPanel")
	assert panel.isValid() is True
	panel.onSave()
	assert env.shown == []
	assert env.conf["WorldVoice"]["engine"] == {"VE": "True"}
	assert env.queued == []

	panel._checkBoxes["SAPI5"].SetValue(True)
	assert panel.isValid() is True
	panel.onSave()
	panel.postSave()
	assert env.conf["WorldVoice"]["engine"] == {"OneCore": True, "SAPI5": True, "VE": "True"}
	assert press_ok_or_apply(panel)
	assert len(env.shown) == 1


def test_engine_panel_refuses_when_only_a_hidden_engine_is_enabled(monkeypatch):
	env = engine_env(monkeypatch, {"VE": True}, unavailable={"VE"})
	panel, _sizer = build_panel(env, "SpeechEngineSettingsPanel")
	panel._checkBoxes["OneCore"].SetValue(False)
	assert panel.isValid() is False
	assert [caption for _message, caption, _style in env.shown] == ["No Speech Engine Enabled"]


def test_engine_panel_without_available_engines_saves_without_asking(monkeypatch):
	env = engine_env(monkeypatch, {"VE": True}, unavailable={"OneCore", "SAPI5", "VE"})
	panel, sizer = build_panel(env, "SpeechEngineSettingsPanel")
	assert sizer.items[1].item.controls() == []
	assert panel.isValid() is True
	panel.onSave()
	assert env.shown == []
	assert env.conf["WorldVoice"]["engine"] == {"VE": True}
	assert env.queued == []


def test_engine_panel_says_which_engines_need_a_newer_worldvoice(monkeypatch):
	# Spec 2026-12-26-engine-interface: NVDA reads a panel's description when the focus enters the panel.
	env = engine_env(monkeypatch, {"VE": False}, too_new={"SAPI5": "7.3", "VE": "8.0"})
	panel, sizer = build_panel(env, "SpeechEngineSettingsPanel")

	notice = (
		"The SAPI5 voices speech engine needs WorldVoice 7.3 or later, but this is version 7.2. "
		"Update WorldVoice to use this engine.\n"
		"The Vocalizer speech engine needs WorldVoice 8.0 or later, but this is version 7.2. "
		"Update WorldVoice to use this engine."
	)
	assert panel.panelDescription == notice
	info, text, group = (row.item for row in sizer.items)
	assert isinstance(info, TextCtrl)
	assert type(text) is StaticText and text.label == notice
	assert text.wrapped_at == panel.scaleSize(544)
	assert [box.label for box in group.controls()] == ["OneCore voices"]


def test_engine_panel_names_the_imports_that_are_not_in_use_yet(monkeypatch):
	# Spec 2026-12-26-import-files-in-use: also true for one that only waits for an earlier import.
	waiting = [("VE.zip", []), ("a.zip", [("New", "7.5")]), ("voice.zip", [])]
	env = engine_env(monkeypatch, {}, too_new={"VE": "7.3"}, waiting=waiting)
	panel, sizer = build_panel(env, "SpeechEngineSettingsPanel")
	too_new = (
		"The {} speech engine needs WorldVoice {} or later, but this is version 7.2. "
		"Update WorldVoice to use this engine."
	)
	not_in_use = (
		"The imported file {} is not in use yet. WorldVoice tries again each time NVDA starts. "
		"If you keep seeing this message, restart Windows or import the file again."
	)
	assert panel.panelDescription.splitlines() == [
		too_new.format("Vocalizer", "7.3"),
		not_in_use.format("VE.zip"),
		too_new.format("New", "7.5"),
		not_in_use.format("voice.zip"),
	]
	assert sizer.items[1].item.label == panel.panelDescription


def test_engine_panel_shows_a_waiting_import_by_itself(monkeypatch):
	env = engine_env(monkeypatch, {}, waiting=[("VE.zip", [])])
	panel, _sizer = build_panel(env, "SpeechEngineSettingsPanel")
	assert panel.panelDescription.startswith("The imported file VE.zip")
	assert "\n" not in panel.panelDescription


def test_engine_panel_without_such_an_engine_has_no_notice(monkeypatch):
	env = engine_env(monkeypatch, {}, unavailable={"VE"})
	panel, sizer = build_panel(env, "SpeechEngineSettingsPanel")
	assert len(sizer.items) == 2
	assert panel.panelDescription == ""


# LogSettingsPanel


def with_log(**switches):
	return {"WorldVoice": {"log": switches}}


def log_env(monkeypatch, *, enabled, word=None, **stored):
	"""The Log Record panel over NVDA's configuration; env.log is the log section of the normal one."""
	base = with_log(enable=enabled, **stored)
	conf = ProfiledConf(base) if word is None else profiled_conf(base, word)
	env = load_settings_dialog(monkeypatch, conf=conf)
	env.log = base["WorldVoice"]["log"]
	return env


def test_log_panel_shows_one_switch_per_stage_from_config(monkeypatch):
	env = log_env(monkeypatch, enabled="True", numberMode="True", speechViewer=True)
	panel, sizer = build_panel(env, "LogSettingsPanel")

	assert sizer.items[0].item is panel._enableCheckbox
	assert panel._enableCheckbox.value is True
	group = sizer.items[1].item
	boxes = group.controls()
	labels = env.panels.log._LOG_LABELS
	assert [box.label for box in boxes] == [labels[key] for key in LOG_SWITCH_ORDER]
	assert {key for key, box in zip(LOG_SWITCH_ORDER, boxes, strict=True) if box.value} == {
		"numberMode",
		"speechViewer",
	}
	assert all(box.enabled for box in boxes)


def test_log_panel_shows_and_stores_the_normal_configuration(monkeypatch):
	word = with_log(enable="False", numberMode="False", speechViewer="True")
	env = log_env(monkeypatch, enabled="True", numberMode="True", word=word)
	panel, _sizer = build_panel(env, "LogSettingsPanel")
	assert panel._enableCheckbox.value is True
	assert [key for key, box in panel._checkBoxes.items() if box.value] == ["numberMode"]

	panel._checkBoxes["itemWaitFactor"].SetValue(True)
	assert panel.isValid() is True
	panel.onSave()

	assert env.log == {
		"enable": True,
		**dict.fromkeys(LOG_SWITCH_ORDER, False),
		"numberMode": True,
		"itemWaitFactor": True,
	}
	assert (env.conf.named["word"], env.conf.dirty) == (word, set())


def test_log_panel_save_fixes_an_invalid_switch(monkeypatch):
	# The panel writes every switch, and NVDA compares the old value unvalidated, so saving it
	# untouched writes the shown False over the refused "maybe" (Q3).
	env = log_env(monkeypatch, enabled=True, numberMode="maybe", speechViewer=True)
	panel, _sizer = build_panel(env, "LogSettingsPanel")
	# NVDA refuses a stored "maybe" for a boolean on read; the panel still opens, showing it unticked.
	assert panel._checkBoxes["numberMode"].value is False
	assert panel._checkBoxes["speechViewer"].value is True

	panel.onSave()

	assert (env.log["numberMode"], env.log["speechViewer"]) == (False, True)


def test_log_panel_stage_switches_follow_the_enable_checkbox(monkeypatch):
	env = log_env(monkeypatch, enabled=False)
	panel, sizer = build_panel(env, "LogSettingsPanel")
	boxes = sizer.items[1].item.controls()
	assert not any(box.enabled for box in boxes)

	for ticked in (True, False):
		panel._enableCheckbox.SetValue(ticked)
		fire(panel._enableCheckbox, "EVT_CHECKBOX", panel=panel)
		assert {box.enabled for box in boxes} == {ticked}


def test_log_panel_cancelled_enable_is_unticked_and_blocks_the_save(monkeypatch):
	env = log_env(monkeypatch, enabled=False)
	env.confirm_answer[0] = env.wx.CANCEL
	panel, sizer = build_panel(env, "LogSettingsPanel")
	panel._enableCheckbox.SetValue(True)
	fire(panel._enableCheckbox, "EVT_CHECKBOX", panel=panel)

	assert panel.isValid() is False

	assert env.log_calls == [("confirm", True)]
	assert panel._enableCheckbox.value is False
	assert not any(box.enabled for box in sizer.items[1].item.controls())


def test_log_panel_enabling_turns_logging_on_and_saves_the_switches(monkeypatch):
	env = log_env(monkeypatch, enabled=False, itemWaitFactor="True")
	panel, _sizer = build_panel(env, "LogSettingsPanel")
	panel._enableCheckbox.SetValue(True)
	panel._checkBoxes["numberMode"].SetValue(True)
	panel._checkBoxes["itemWaitFactor"].SetValue(False)

	assert panel.isValid() is True
	panel.onSave()

	assert env.log_calls == [("confirm", True)]
	assert env.log == {"enable": True, "numberMode": True, "itemWaitFactor": False}


@pytest.mark.parametrize("export", [True, False])
def test_log_panel_disabling_offers_to_export_the_log(monkeypatch, export):
	env = log_env(monkeypatch, enabled=True)
	env.export_answer[0] = export
	panel, _sizer = build_panel(env, "LogSettingsPanel")
	panel._enableCheckbox.SetValue(False)

	assert panel.isValid() is True
	panel.onSave()

	assert env.log["enable"] is False
	assert env.log_calls == ["ask export"]
	assert env.wx.called_after == ([(env.pipeline_log.export, ())] if export else [])


def test_log_panel_stores_everything_before_it_asks_about_the_export(monkeypatch):
	# The question waits for the user, and logging goes on meanwhile by what is stored.
	env = log_env(monkeypatch, enabled=True)
	panel, _sizer = build_panel(env, "LogSettingsPanel")
	panel._enableCheckbox.SetValue(False)
	panel._checkBoxes["numberMode"].SetValue(True)
	at_the_question = []
	monkeypatch.setattr(env.panels.log, "askExport", lambda: at_the_question.append(dict(env.log)))

	panel.onSave()

	assert at_the_question == [{"enable": False, "numberMode": True}]


def test_log_panel_asks_nothing_when_the_switches_were_not_stored(monkeypatch):
	env = log_env(monkeypatch, enabled=True)
	panel, _sizer = build_panel(env, "LogSettingsPanel")
	panel._enableCheckbox.SetValue(False)

	def fail(values):
		raise OSError("disk")

	monkeypatch.setattr(env.panels.log.log_switches, "store", fail)
	panel.onSave()

	assert (env.log_calls, env.wx.called_after) == ([], [])
	assert env.logged == [("error", "WorldVoice: failed to save %s settings")]
	assert len(env.beeps) == 1


@pytest.mark.parametrize("enabled", [True, False])
def test_log_panel_unchanged_logging_writes_the_flag_without_prompts(monkeypatch, enabled):
	# Decided by the user (2026-10-22, fix/uniform-settings-save): every save writes the checkbox,
	# like the stage switches; NVDA skips an unchanged value. Nothing is confirmed or exported.
	env = log_env(monkeypatch, enabled=str(enabled))
	panel, _sizer = build_panel(env, "LogSettingsPanel")
	panel._checkBoxes["speechViewer"].SetValue(True)

	assert panel.isValid() is True
	panel.onSave()

	assert (env.log_calls, env.wx.called_after) == ([], [])
	assert env.log == {"enable": str(enabled), "speechViewer": True}


@pytest.mark.parametrize("ticked", [False, True])
def test_log_panel_save_fixes_an_invalid_enable_flag(monkeypatch, ticked):
	# NVDA refuses a stored "maybe" on every read, so it reads as off and warns at each start
	# until a save writes a valid boolean over it: the save writes the checkbox, and NVDA compares
	# it with the stored value unvalidated (fix/uniform-settings-save).
	env = log_env(monkeypatch, enabled="maybe")
	panel, _sizer = build_panel(env, "LogSettingsPanel")
	assert panel._enableCheckbox.value is False
	panel._enableCheckbox.SetValue(ticked)

	assert panel.isValid() is True
	panel.onSave()

	assert env.log["enable"] is ticked


def test_log_panel_declined_enable_never_stores_logging_on(monkeypatch):
	env = log_env(monkeypatch, enabled="maybe")
	env.confirm_answer[0] = env.wx.NO
	panel, _sizer = build_panel(env, "LogSettingsPanel")
	panel._enableCheckbox.SetValue(True)
	fire(panel._enableCheckbox, "EVT_CHECKBOX", panel=panel)
	assert all(box.enabled for box in panel._checkBoxes.values())

	assert panel.isValid() is True
	assert panel._enableCheckbox.value is False
	assert not any(box.enabled for box in panel._checkBoxes.values())
	panel.onSave()

	assert env.log["enable"] is False
	assert env.log_calls == [("confirm", True)]


# What NVDA calls on each panel after building it; none may reach the settings it would edit.
AFTER = {
	"SpeechRoleSettingsPanel": ("postInit", "onDiscard", "onSave"),
	"UnicodeDetectionSettingsPanel": ("onSave",),
}


@pytest.mark.parametrize("name", ["SpeechRoleSettingsPanel", "UnicodeDetectionSettingsPanel"])
def test_panels_for_another_synth_show_the_same_read_only_notice(monkeypatch, name):
	env = load_settings_dialog(monkeypatch, synth=SimpleNamespace(name="espeak"))
	wx = env.wx
	panel, sizer = build_panel(env, name)
	monkeypatch.setattr(env.detection_settings, "update", lambda **changes: pytest.fail("stored"))
	for method in AFTER[name]:
		getattr(panel, method)()
	(item,) = sizer.items
	info = item.item
	assert isinstance(info, TextCtrl) and info.parent is panel
	assert info.value == "Your current speech synthesizer is not WorldVoice."
	assert info.kwargs == {"style": wx.TE_READONLY | wx.TE_MULTILINE | wx.TE_WORDWRAP | wx.BORDER_NONE}
	assert info.background == "panel colour"
	assert (item.proportion, item.flag, item.border) == (1, wx.EXPAND, 0)
	assert panel.disable is True
	assert env.shown == []


# WorldVoiceSettingsDialog


@pytest.mark.parametrize("worldvoice", [True, False])
def test_dialog_offers_role_and_unicode_panels_only_for_worldvoice(monkeypatch, worldvoice):
	synth = SimpleNamespace(name="WorldVoice" if worldvoice else "espeak")
	env = load_settings_dialog(monkeypatch, synth=synth)
	module = env.module

	dialog = module.WorldVoiceSettingsDialog("main frame")

	expected = [module.SpeechPipelinePanel]
	if worldvoice:
		expected.append(module.SpeechRoleSettingsPanel)
	expected.append(module.SpeechEngineSettingsPanel)
	if worldvoice:
		expected.append(module.UnicodeDetectionSettingsPanel)
	expected.append(module.LogSettingsPanel)
	assert dialog.opened_with == expected


NORMAL_TITLE = "WorldVoice - Settings: Speech Pipeline (normal configuration)"


def open_dialog(monkeypatch, conf=None):
	env = load_settings_dialog(monkeypatch, conf=conf, synth=SimpleNamespace(name="WorldVoice"))
	return env, env.module.WorldVoiceSettingsDialog("main frame")


def show_category(env, dialog, name):
	index = dialog.categoryClasses.index(getattr(env.module, name))
	dialog.onCategoryChange(CategoryEvent(index))


def test_the_title_names_the_category_and_the_configuration(monkeypatch):
	_env, dialog = open_dialog(monkeypatch)
	assert dialog.titles == [NORMAL_TITLE]
	_env, dialog = open_dialog(monkeypatch, profiled_conf({}, {}))
	assert dialog.titles == ["WorldVoice - Settings: Speech Pipeline (word)"]


def test_the_title_follows_the_category_and_the_profile_active_then(monkeypatch):
	conf = profiled_conf(Profile(), {})
	env, dialog = open_dialog(monkeypatch, conf)
	show_category(env, dialog, "SpeechRoleSettingsPanel")
	assert dialog.title == "WorldVoice - Settings: Speech Role (word)"
	conf.activate()
	show_category(env, dialog, "UnicodeDetectionSettingsPanel")
	assert dialog.title == "WorldVoice - Settings: Unicode Detection (normal configuration)"
	assert len(dialog.titles) == 3


@pytest.mark.parametrize(
	("name", "title"),
	[("SpeechEngineSettingsPanel", "Speech Engine"), ("LogSettingsPanel", "Log Record")],
)
def test_a_global_panel_always_names_the_normal_configuration(monkeypatch, name, title):
	env, dialog = open_dialog(monkeypatch, profiled_conf({}, {}))
	show_category(env, dialog, name)
	assert dialog.title == f"WorldVoice - Settings: {title} (normal configuration)"


def test_a_skipped_category_change_keeps_the_title(monkeypatch):
	env, dialog = open_dialog(monkeypatch)
	show_category(env, dialog, "SpeechPipelinePanel")
	assert dialog.titles == [NORMAL_TITLE]


def test_the_normal_configuration_has_nvdas_name(monkeypatch):
	# initTranslation gives a module the add-on's _, which knows none of NVDA's strings.
	env = load_settings_dialog(monkeypatch)
	monkeypatch.setattr(env.module, "_", lambda text: f"add-on {text}", raising=False)
	monkeypatch.setattr(builtins, "_", lambda text: f"NVDA {text}")
	dialog = env.module.WorldVoiceSettingsDialog("main frame")
	assert dialog.title == "add-on WorldVoice - Settings: Speech Pipeline (NVDA normal configuration)"


def test_the_title_names_the_profile_activated_last(monkeypatch):
	# One chosen by hand and one triggered by the application; NVDA writes the changes to the second.
	conf = ProfiledConf({}, word=Profile({}, "word"), excel=Profile({}, "excel"))
	conf.activate("word", "excel")
	_env, dialog = open_dialog(monkeypatch, conf)
	assert dialog.title == "WorldVoice - Settings: Speech Pipeline (excel)"


# The title is put together by formatting; these names have what a format or a label could take for its own.
@pytest.mark.parametrize("name", ["50% {quiet}", "100%s", "a (b) & c"])
def test_the_title_shows_any_profile_name_as_it_is(monkeypatch, name):
	conf = ProfiledConf({}, chosen=Profile({}, name))
	conf.activate("chosen")
	_env, dialog = open_dialog(monkeypatch, conf)
	assert dialog.title == f"WorldVoice - Settings: Speech Pipeline ({name})"
