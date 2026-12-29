"""The real presenter and voice manager under the Speech Role panel."""

import sys
import types

import pytest
from ui_harness import EVT_CHECKBOX, EVT_CHOICE, build_panel, fire, load_settings_dialog, moveSlider
from worldvoice_harness import load_presenter


@pytest.fixture
def real_panel(composition, monkeypatch):
	"""The panel over the real presenter, voice manager and settings store, showing the en locale."""
	c = composition
	c.engine("VE")
	manager = c.create()
	voice_settings = sys.modules[c.package + ".runtime.voiceSettings"]
	env = load_settings_dialog(
		monkeypatch,
		synth=types.SimpleNamespace(name="WorldVoice", voiceManager=manager),
	)
	env.panels.role.RolePanelPresenter = load_presenter(monkeypatch, voice_settings)
	panel, _sizer = build_panel(env, "SpeechRoleSettingsPanel")
	panel._localesChoice.Select(panel._locales.index("en"))
	fire(panel._localesChoice, EVT_CHOICE, panel=panel)
	panel._voicesChoice.Select(1)
	fire(panel._voicesChoice, EVT_CHOICE, panel=panel)
	moveSlider(panel._sliders["rate"], 80)
	assert (env.shown, env.logged, c.store.snapshot("VE:a").rate) == ([], [], 80)
	return types.SimpleNamespace(panel=panel, manager=manager, store=c.store, env=env)


def test_a_failed_change_opens_a_new_edit_of_the_same_store(real_panel, monkeypatch):
	panel, manager = real_panel.panel, real_panel.manager
	with monkeypatch.context() as patch:
		patch.setattr(panel._presenter, "setVariant", lambda name, value: 1 / 0)
		fire(panel._variantsChoice, EVT_CHOICE, panel=panel)
	((message, _caption, _style),) = real_panel.env.shown
	assert "division by zero" in message
	assert (panel._isCurrent(), panel._presenter._manager) == (True, manager)
	assert real_panel.store.snapshot("VE:a").rate == 50
	with pytest.raises(RuntimeError, match="already open"):
		manager.begin_voice_settings_edit()


@pytest.mark.parametrize("finish", ["onDiscard", "onSave", "slider"])
def test_an_ended_voice_manager_is_not_asked_for_a_voice(real_panel, monkeypatch, finish):
	panel, manager = real_panel.panel, real_panel.manager
	real_panel.env.current[0] = None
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
	assert len(real_panel.env.shown) == (0 if finish == "onDiscard" else 1)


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
