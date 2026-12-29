"""The role panel closes its presenter with itself, and works with the real presenter and voice manager."""

import sys
import types
from functools import partial

import pytest
from addon_loader import ADDON, load_definitions
from ui_harness import (
	EVT_CHECKBOX,
	EVT_CHOICE,
	EVT_SLIDER,
	EVT_WINDOW_DESTROY,
	NOT_FOUND,
	BoxSizerHelper,
	CheckBox,
	Choice,
	SettingsPanel,
	Sizer,
	StaticText,
	fire,
	load_ui_controls,
	make_panel,
	moveSlider,
)
from worldvoice_harness import load_presenter

PANEL = ADDON / "globalPlugins/WorldVoice/panels/role.py"


def load_panel(environment):
	return load_definitions(PANEL, ["SpeechRoleSettingsPanel"], environment)["SpeechRoleSettingsPanel"]


def test_destroy_closes_the_presenter_only_for_the_panel_itself():
	panel_type = load_panel(
		{
			"SettingsPanel": object,
			"_": lambda text: text,
			"guardErrors": lambda **kwargs: lambda method: method,
			"onRunningWorldVoice": lambda **kwargs: lambda method: method,
		},
	)
	panel = object.__new__(panel_type)
	closed, skipped = [], []
	panel._presenter = types.SimpleNamespace(close=lambda: closed.append(True))
	panel._onDestroy(
		types.SimpleNamespace(GetEventObject=lambda: object(), Skip=lambda: skipped.append(True)),
	)
	assert closed == []
	panel._onDestroy(types.SimpleNamespace(GetEventObject=lambda: panel, Skip=lambda: skipped.append(True)))
	assert closed == [True]
	assert skipped == [True, True]


@pytest.fixture
def real_panel(composition, monkeypatch):
	"""The panel over the real presenter, voice manager and settings store, showing the en locale."""
	c = composition
	c.engine("VE")
	manager = c.create()
	voice_settings = sys.modules[c.package + ".runtime.voiceSettings"]
	current = [types.SimpleNamespace(name="WorldVoice", voiceManager=manager)]
	told, logged = [], []
	controls = load_ui_controls(monkeypatch).controls
	environment = {
		"SettingsPanel": SettingsPanel,
		"_": lambda text: text,
		"wraps": lambda function: lambda wrapper: wrapper,
		"partial": partial,
		"addSlider": controls.addSlider,
		"showSliderValue": controls.showSliderValue,
		"wx": types.SimpleNamespace(
			StaticText=StaticText,
			Choice=Choice,
			CheckBox=CheckBox,
			NOT_FOUND=NOT_FOUND,
			EVT_CHOICE=EVT_CHOICE,
			EVT_SLIDER=EVT_SLIDER,
			EVT_CHECKBOX=EVT_CHECKBOX,
			EVT_WINDOW_DESTROY=EVT_WINDOW_DESTROY,
		),
		"guiHelper": types.SimpleNamespace(BoxSizerHelper=BoxSizerHelper),
		"config": types.SimpleNamespace(conf={"speech": {"WorldVoice": {}}}),
		"log": types.SimpleNamespace(
			error=lambda *args, **kwargs: logged.append(args[0]),
			warning=lambda *args: None,
		),
		"RolePanelPresenter": load_presenter(monkeypatch, voice_settings),
		"worldvoice_synth": lambda: current[0],
		"guardErrors": lambda **kwargs: lambda method: method,
		"reportError": lambda error, extra=None: told.append(str(error)),
		"showError": lambda *texts: told.append(texts),
		"notWorldVoiceText": lambda: "not WorldVoice",
	}
	names = ["changesText", "onRunningWorldVoice", "SpeechRoleSettingsPanel"]
	panel = make_panel(load_definitions(PANEL, names, environment)["SpeechRoleSettingsPanel"])
	panel.makeSettings(Sizer())
	panel._localesChoice.Select(panel._locales.index("en"))
	fire(panel._localesChoice, EVT_CHOICE, panel=panel)
	panel._voicesChoice.Select(1)
	fire(panel._voicesChoice, EVT_CHOICE, panel=panel)
	moveSlider(panel._sliders["rate"], 80)
	assert (told, logged, c.store.snapshot("VE:a").rate) == ([], [], 80)
	return types.SimpleNamespace(panel=panel, manager=manager, store=c.store, current=current, told=told)


def test_a_failed_change_opens_a_new_edit_of_the_same_store(real_panel, monkeypatch):
	panel, manager = real_panel.panel, real_panel.manager
	with monkeypatch.context() as patch:
		patch.setattr(panel._presenter, "setVariant", lambda name, value: 1 / 0)
		fire(panel._variantsChoice, EVT_CHOICE, panel=panel)
	assert real_panel.told == ["division by zero"]
	assert (panel._isCurrent(), panel._presenter._manager) == (True, manager)
	assert real_panel.store.snapshot("VE:a").rate == 50
	with pytest.raises(RuntimeError, match="already open"):
		manager.begin_voice_settings_edit()


@pytest.mark.parametrize("finish", ["onDiscard", "onSave", "slider"])
def test_an_ended_voice_manager_is_not_asked_for_a_voice(real_panel, monkeypatch, finish):
	panel, manager = real_panel.panel, real_panel.manager
	real_panel.current[0] = None
	manager.terminate()
	for name in ("get_voice_instance", "get_voice_capabilities", "get_voice_variants", "languages"):
		monkeypatch.setattr(type(manager), name, property(lambda self: pytest.fail("asked")))
	if finish == "onDiscard":
		panel.onDiscard()
	elif finish == "onSave":
		with pytest.raises(ValueError):
			panel.onSave()
		panel.onSave()
	else:
		moveSlider(panel._sliders["rate"], 81)
	assert len(real_panel.told) == (0 if finish == "onDiscard" else 1)


def test_moving_a_slider_back_reaches_every_voice(real_panel):
	panel, store = real_panel.panel, real_panel.store
	real_panel.manager.get_voice_instance("VE:b")
	panel._keepParameterConsistentCheckBox.SetValue(True)
	fire(panel._keepParameterConsistentCheckBox, EVT_CHECKBOX, panel=panel)
	# The value at the start of the edit: the fixture has moved only the rate.
	before = store.snapshot("VE:a").pitch
	panel._edited = False
	for value in (before + 7, before):
		moveSlider(panel._sliders["pitch"], value)
		assert [store.snapshot(name).pitch for name in ("VE:a", "VE:b")] == [value, value]
		assert panel._edited is True
