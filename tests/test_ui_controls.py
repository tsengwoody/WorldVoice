"""One builder makes, reads and locates every pipeline control both settings panels show.

The real ui/controls.py runs against ui_harness's fake wx, with specs from the real table.
"""

import sys
from dataclasses import replace

import pytest
from ui_harness import (
	BoxSizerHelper,
	CheckBox,
	Choice,
	SelectOnFocusSpinCtrl,
	SettingsPanel,
	Sizer,
	TextCtrl,
	load_ui_controls,
	make_panel,
	moveSlider,
	pressKey,
)


def build(monkeypatch, key, value, **changes):
	env = load_ui_controls(monkeypatch)
	spec = replace(env.settings.PIPELINE_SETTING_BY_KEY[key], **changes)
	sizer = Sizer()
	env.parent = parent = make_panel(SettingsPanel)
	control = env.controls.makeControl(parent, BoxSizerHelper(parent, sizer=sizer), spec, value)
	return env, spec, sizer, control


def test_a_checkbox_is_added_as_itself_with_its_value(monkeypatch):
	env, _spec, sizer, control = build(monkeypatch, "punctuation_pause_enabled", False)
	assert type(control) is CheckBox
	assert (control.label, control.value) == ("Enable punctuation pause control", False)
	assert sizer.items[0].GetWindow() is control
	# A checkbox is made by the builder itself, so it must be the panel's child like the others.
	assert control.parent is env.parent


@pytest.mark.parametrize(("stored", "selection"), [("WorldVoice", 1), ("nowhere", 0)])
def test_a_choice_lists_its_labels_and_selects_the_value(monkeypatch, stored, selection):
	_env, _spec, _sizer, control = build(monkeypatch, "scope", stored)
	assert type(control) is Choice
	assert control.label == "Effect scope:"
	assert control.choices == ["All Synthesizers (Global)", "Only WorldVoice Synthesizer"]
	assert control.selection == selection


@pytest.mark.parametrize(
	("key", "stored", "shown", "maximum", "label"),
	[
		("global_wait_factor", 30, 3, 10, "Global wait factor:"),
		("number_wait_factor", 40, 40, 100, "Number wait factor:"),
	],
)
def test_a_slider_shows_the_scaled_value_and_range(monkeypatch, key, stored, shown, maximum, label):
	env, _spec, _sizer, control = build(monkeypatch, key, stored)
	assert type(control) is env.gui.nvdaControls.EnhancedInputSlider
	assert (control.label, control.value) == (label, shown)
	assert (control.kwargs["minValue"], control.kwargs["maxValue"]) == (0, maximum)
	assert control.kwargs["style"] == env.controls.wx.SL_HORIZONTAL


@pytest.mark.parametrize(
	("key", "start", "small", "large", "maximum"),
	[("global_wait_factor", 5, 1, 1, 10), ("number_wait_factor", 50, 1, 10, 100)],
)
def test_the_keys_move_a_pipeline_slider_as_nvdas(monkeypatch, key, start, small, large, maximum):
	env, spec, _sizer, control = build(monkeypatch, key, 0)
	wx = env.controls.wx
	for name, moved in (
		(wx.WXK_UP, start + small),
		(wx.WXK_DOWN, start - small),
		(wx.WXK_PAGEUP, start + large),
		(wx.WXK_PAGEDOWN, start - large),
		(wx.WXK_HOME, maximum),
		(wx.WXK_END, 0),
	):
		env.controls.showSliderValue(control, start)
		assert pressKey(control, name)
		assert control.GetValue() == moved, name
		assert env.controls.controlValue(spec, control) == moved * spec.panel_scale
	for end, names in (
		(maximum, (wx.WXK_UP, wx.WXK_PAGEUP, wx.WXK_HOME)),
		(0, (wx.WXK_DOWN, wx.WXK_PAGEDOWN, wx.WXK_END)),
	):
		for name in names:
			env.controls.showSliderValue(control, end)
			assert pressKey(control, name)
			assert control.GetValue() == end, name
	# Left and Right are left to Windows.
	assert not pressKey(control, wx.WXK_LEFT) and not pressKey(control, wx.WXK_RIGHT)


def test_each_pipeline_slider_has_nvdas_steps(monkeypatch):
	env = load_ui_controls(monkeypatch)
	parent = make_panel(SettingsPanel)
	helper = BoxSizerHelper(parent, sizer=Sizer())
	steps = {}
	for spec in env.settings.PIPELINE_SETTINGS:
		if spec.control == "slider":
			control = env.controls.makeControl(parent, helper, spec, 0)
			steps[spec.key] = (control.LineSize, control.PageSize)
	assert steps.pop("global_wait_factor") == (1, 1)
	assert steps and set(steps.values()) == {(1, 10)}
	# Both follow the smallest step of the setting; the large one is never below it.
	spec = replace(env.settings.PIPELINE_SETTING_BY_KEY["number_wait_factor"], min_step=20)
	control = env.controls.makeControl(parent, helper, spec, 0)
	assert (control.LineSize, control.PageSize) == (20, 20)


def test_showing_a_value_reports_no_change(monkeypatch):
	env, _spec, _sizer, control = build(monkeypatch, "number_wait_factor", 40)
	events = []
	env.parent.Bind(env.controls.wx.EVT_SLIDER, lambda event: events.append(control.GetValue()), control)
	for enabled in (True, False):
		control.Enable(enabled)
		env.controls.showSliderValue(control, 60 + enabled)
		assert (control.GetValue(), events) == (60 + enabled, [])
	moveSlider(control, 70)
	assert events == [70]


def test_a_spin_uses_nvdas_select_on_focus_control(monkeypatch):
	_env, _spec, _sizer, control = build(monkeypatch, "group_size", 4)
	assert type(control) is SelectOnFocusSpinCtrl
	assert control.label == "Group size:"
	assert (control.GetValue(), control.GetMin(), control.GetMax()) == (4, 0, 2147483647)


def test_a_text_edit_holds_the_value(monkeypatch):
	_env, _spec, _sizer, control = build(monkeypatch, "punctuation_pause_characters", "。，")
	assert type(control) is TextCtrl
	assert (control.label, control.value) == ("Punctuation pause characters:", "。，")


def test_an_unknown_control_kind_is_refused(monkeypatch):
	with pytest.raises(ValueError, match="Unknown control for pipeline setting group_size: 'dial'"):
		build(monkeypatch, "group_size", 3, control="dial")


def _set_value(value):
	return lambda control: control.SetValue(value)


def _select(index):
	return lambda control: control.Select(index)


@pytest.mark.parametrize(
	("key", "stored", "change", "saved"),
	[
		("punctuation_pause_enabled", True, _set_value(False), False),
		("punctuation_pause_characters", "", _set_value(" 。 "), " 。 "),
		("global_wait_factor", 10, _set_value(4), 40),
		("group_size", 3, _set_value(7), 7),
		("scope", "all", _select(1), "WorldVoice"),
		("scope", "all", _select(-1), None),
	],
	ids=["checkbox", "text", "scaled slider", "spin", "choice", "choice without selection"],
)
def test_control_value_reads_what_is_saved(monkeypatch, key, stored, change, saved):
	env, spec, _sizer, control = build(monkeypatch, key, stored)
	change(control)
	assert env.controls.controlValue(spec, control) == saved


@pytest.mark.parametrize(
	("key", "stored"),
	[("punctuation_pause_enabled", True), ("global_wait_factor", 10)],
)
def test_control_row_is_the_checkbox_or_its_sizer(monkeypatch, key, stored):
	env, spec, sizer, control = build(monkeypatch, key, stored)
	row = env.controls.controlRow(control, spec)
	item = sizer.items[0]
	assert row is (item.GetWindow() if spec.control == "checkbox" else item.GetSizer())
	assert row is (control if spec.control == "checkbox" else control.GetContainingSizer())


class Recorder:
	"""A control that records every call; GetSelection and GetCurrentSelection answer separately."""

	def __init__(self, value=None, selection=None, current=None):
		self.calls = []
		self.results = {"GetValue": value, "GetSelection": selection, "GetCurrentSelection": current}

	def __getattr__(self, name):
		def method(*args):
			self.calls.append((name, *args))
			return self.results.get(name)

		return method


def helpers(monkeypatch):
	env = load_ui_controls(monkeypatch)
	env.layout = sys.modules["synthDrivers.WorldVoice.ui.panelLayout"]
	env.spec = lambda key: next(spec for spec in env.settings.PIPELINE_SETTINGS if spec.key == key)
	env.specs = env.layout.panelSpecs(env.settings.PIPELINE_SETTINGS, env.layout.PIPELINE_PANEL)
	env.recorders = {spec.key: Recorder() for spec in env.specs}
	return env


def names(calls):
	return [name for name, *_args in calls]


PAUSE_DEPENDENTS = (
	"remove_punctuation_characters",
	"punctuation_wait_factor",
	"punctuation_pause_characters",
)


def test_read_control_without_a_control_is_absent(monkeypatch):
	env = helpers(monkeypatch)
	assert (
		env.controls.readControl(env.spec("number_mode"), None, ["none", "value", "number"])
		is env.layout.ABSENT
	)


def test_read_control_reads_a_table_choice_by_its_current_selection(monkeypatch):
	env = helpers(monkeypatch)
	control = Recorder(selection=0, current=1)
	assert env.controls.readControl(env.spec("scope"), control) == "WorldVoice"
	assert "GetSelection" not in names(control.calls)


@pytest.mark.parametrize(("selection", "value"), [(2, "c"), (-1, None)])
def test_read_control_reads_a_driver_choice_from_its_options(monkeypatch, selection, value):
	# No selection (-1) names no option, although Python's list[-1] is the last one.
	env = helpers(monkeypatch)
	control = Recorder(selection=selection, current=0)
	assert env.controls.readControl(env.spec("number_mode"), control, ["a", "b", "c"]) == value
	assert "GetCurrentSelection" not in names(control.calls)


def test_read_control_ignores_driver_options_for_a_checkbox(monkeypatch):
	env = helpers(monkeypatch)
	control = Recorder(value=False, selection=0, current=0)
	assert env.controls.readControl(env.spec("punctuation_pause_enabled"), control, []) is False
	assert control.calls == [("GetValue",)]


def apply(env, read, missing=()):
	env.controls.applyDependencies(
		env.specs,
		read,
		lambda spec: None if spec.key in missing else env.recorders[spec.key],
	)


def test_apply_dependencies_leaves_dependents_of_an_absent_controller_alone(monkeypatch):
	env = helpers(monkeypatch)
	apply(env, lambda key: env.layout.ABSENT)
	assert {key: recorder.calls for key, recorder in env.recorders.items() if recorder.calls} == {}


def test_apply_dependencies_skips_a_dependent_without_a_control(monkeypatch):
	env = helpers(monkeypatch)
	apply(
		env,
		{"number_mode": "number", "punctuation_pause_enabled": True}.__getitem__,
		missing={"remove_punctuation_characters"},
	)
	assert env.recorders["remove_punctuation_characters"].calls == []
	for key in ("punctuation_wait_factor", "punctuation_pause_characters"):
		assert env.recorders[key].calls == [("Enable", True)], key


def test_apply_dependencies_only_enables_dependents(monkeypatch):
	# Disabled controls keep their values because nothing but Enable is called on them.
	env = helpers(monkeypatch)
	apply(env, {"punctuation_pause_enabled": True}.__getitem__)
	for key, recorder in env.recorders.items():
		if key in PAUSE_DEPENDENTS:
			assert recorder.calls == [("Enable", True)], key
		else:
			assert recorder.calls == [], key
