"""The speech role panel shows each locale's voice and hands the user's edits to its presenter.

The real makeSettings and event handlers run against the fake wx in ui_harness; a recording
presenter stands in for RolePanelPresenter, which has its own tests.
"""

from types import SimpleNamespace

import pytest
from ui_harness import Sizer, fire, load_settings_dialog, make_panel, moveSlider, pressKey

VOICES = {
	"en": [("eva", "Eva (OneCore)"), ("tom", "Tom (SAPI5)")],
	"zh": [("mei", "Mei (VE)")],
}


class Presenter:
	"""One edit of manager's voice settings; as the real store does, it refuses a second open one.

	manager.shows replaces attributes, such as locale_names, for a WorldVoice with other settings.
	"""

	def __init__(self, manager, *, speechSection, setMainVoice):
		if getattr(manager, "edited_by", None) is not None:
			raise RuntimeError("A voice settings edit is already open")
		manager.edited_by = self
		self.manager = manager
		self.setMainVoice = setMainVoice
		self.calls = []
		self.failing = {}
		self.keepEngine, self.keepVoice, self.keepParameters = True, False, True
		self.assigned = {"en": "tom"}
		self.locale_names = [("en", "English"), ("zh", "Chinese")]
		self.instances = {
			"eva": SimpleNamespace(
				rate=10,
				pitch=20,
				volume=30,
				inflection=40,
				rateBoost=False,
				variant="v1",
			),
			"tom": SimpleNamespace(rate=60, pitch=61, volume=62, inflection=63, rateBoost=True, variant="v2"),
			"mei": SimpleNamespace(rate=1, pitch=2, volume=3, inflection=4, rateBoost=False, variant="gone"),
		}
		self.supported = {"eva": {"inflection", "rateBoost"}, "tom": set(), "mei": set()}
		vars(self).update(getattr(manager, "shows", {}))

	def locales(self):
		return list(self.locale_names)

	def voices(self, locale):
		return VOICES.get(locale, [])

	def selectedVoice(self, locale):
		return self.assigned.get(locale, "")

	def voice(self, name):
		return self.instances[name]

	def variants(self, name):
		return [("v1", "Variant 1"), ("v2", "Variant 2")]

	def capabilities(self, name):
		return self.supported[name]

	# RolePanelPresenter's edits and transaction: recorded, so the tests see what the panel called.
	RECORDED = frozenset(
		{
			"selectVoice",
			"setParameter",
			"setVariant",
			"setEngineConsistency",
			"setVoiceConsistency",
			"setParameterConsistency",
			"discard",
			"close",
			"apply",
		},
	)

	def __getattr__(self, name):
		if name not in self.RECORDED:
			raise AttributeError(name)

		def call(*args):
			self.calls.append((name, *args))
			if name in self.failing:
				raise self.failing[name]
			if name == "close":
				self.manager.edited_by = None

		return call


@pytest.fixture
def ui(monkeypatch):
	manager = SimpleNamespace(name="manager")
	synth = SimpleNamespace(name="WorldVoice", voiceManager=manager)
	env = load_settings_dialog(monkeypatch, synth=synth)
	monkeypatch.setattr(env.panels.role, "RolePanelPresenter", Presenter)
	panel = make_panel(env.module.SpeechRoleSettingsPanel)
	sizer = Sizer()
	panel.makeSettings(sizer)
	panel.postInit()
	return SimpleNamespace(env=env, panel=panel, sizer=sizer, presenter=panel._presenter, synth=synth)


def rebuild(ui, **shows):
	"""NVDA ends WorldVoice and starts it again while the panel is open; return the new manager."""
	manager = SimpleNamespace(name="new manager", shows=shows)
	ui.env.current[0] = SimpleNamespace(name="WorldVoice", voiceManager=manager)
	return manager


def switch_away(ui):
	ui.env.current[0] = SimpleNamespace(name="espeak")


def change_rate(ui):
	"""Leave an edit of tom's rate that is not saved."""
	choose(ui.panel, ui.panel._localesChoice, 0)
	moveSlider(ui.panel._sliders["rate"], 15)


def options(panel):
	return [
		panel._keepEngineConsistentCheckBox,
		panel._keepConsistentCheckBox,
		panel._keepParameterConsistentCheckBox,
	]


def assert_emptied(panel):
	"""Nothing is shown and nothing can be changed; Locale Name stays enabled, since it holds the focus."""
	assert (panel._localesChoice.choices, panel._localesChoice.enabled) == ([], True)
	assert (panel._voicesChoice.choices, panel._variantsChoice.choices) == ([], [])
	controls = [panel._voicesChoice, panel._variantsChoice, *sliders(panel), panel._rateBoostCheckBox]
	assert not any(control.enabled for control in controls + options(panel))


def choose(panel, choice, index):
	choice.Select(index)
	fire(choice, "EVT_CHOICE", panel=panel)


def sliders(panel):
	return [panel._sliders[parameter] for parameter in ("rate", "pitch", "volume", "inflection")]


def test_setting_the_main_voice_goes_through_nvdas_change_voice(ui):
	# changeVoice also rebuilds the settings ring and loads the voice dictionary (spec §3.6).
	ui.presenter.setMainVoice("eva")
	assert ui.env.voice_changes == [(ui.synth, "eva")]
	assert ui.env.conf["speech"]["WorldVoice"]["voice"] == "eva"


def test_setting_the_main_voice_without_worldvoice_only_writes_the_config(ui):
	ui.env.current[0] = SimpleNamespace(name="espeak")
	ui.presenter.setMainVoice("eva")
	assert ui.env.voice_changes == []
	assert ui.env.conf["speech"]["WorldVoice"]["voice"] == "eva"


def test_opened_panel_shows_locales_and_consistency_flags_with_no_voice_yet(ui):
	panel, presenter = ui.panel, ui.presenter
	assert presenter.manager is ui.synth.voiceManager
	assert panel._localesChoice.choices == ["English", "Chinese"]
	assert panel._localesChoice.focused is True
	assert ("EVT_WINDOW_DESTROY", panel._onDestroy, None) in panel.bindings
	assert panel.disable is False
	# No locale chosen yet: nothing to edit.
	assert panel._voicesChoice.choices == []
	assert not any(slider.enabled for slider in sliders(ui.panel))
	assert panel._rateBoostCheckBox.enabled is False
	assert (
		panel._keepEngineConsistentCheckBox.value,
		panel._keepConsistentCheckBox.value,
		panel._keepParameterConsistentCheckBox.value,
	) == (True, False, True)


def test_choosing_a_locale_shows_its_assigned_voice_and_parameters(ui):
	panel = ui.panel
	choose(panel, panel._localesChoice, 0)

	assert panel._voicesChoice.choices == ["Not selected", "Eva (OneCore)", "Tom (SAPI5)"]
	assert panel._voicesChoice.selection == 2
	assert [slider.value for slider in sliders(panel)] == [60, 61, 62, 63]
	assert panel._rateBoostCheckBox.value is True
	assert panel._variantsChoice.choices == ["default", "Variant 1", "Variant 2"]
	assert panel._variantsChoice.selection == 2
	# Tom supports neither inflection nor rate boost.
	assert [slider.enabled for slider in sliders(panel)] == [True, True, True, False]
	assert panel._rateBoostCheckBox.enabled is False
	assert ui.presenter.calls == []


def test_locale_without_an_assignment_selects_no_voice(ui):
	panel = ui.panel
	choose(panel, panel._localesChoice, 1)
	assert panel._voicesChoice.choices == ["Not selected", "Mei (VE)"]
	assert panel._voicesChoice.selection == 0
	assert panel._variantsChoice.choices == []
	assert not any(slider.enabled for slider in sliders(panel))


def test_the_entry_without_a_voice_is_translated(ui, monkeypatch):
	# The add-on's _ for this module, as addonHandler.initTranslation sets it.
	translations = {"Not selected": "未選擇", "default": "預設"}
	monkeypatch.setattr(ui.env.panels.role, "_", translations.__getitem__, raising=False)
	panel = ui.panel
	choose(panel, panel._localesChoice, 0)
	assert panel._voicesChoice.choices == ["未選擇", "Eva (OneCore)", "Tom (SAPI5)"]
	choose(panel, panel._voicesChoice, 0)
	assert ui.presenter.calls == [("selectVoice", "en", "")]


def test_a_stored_voice_the_locale_does_not_list_shows_not_selected(ui):
	# For example another engine's role while engine consistency is on: shown, not changed.
	panel = ui.panel
	ui.presenter.assigned["zh"] = "gone"
	choose(panel, panel._localesChoice, 1)
	assert panel._voicesChoice.selection == 0
	assert not any(slider.enabled for slider in sliders(panel))
	assert ui.presenter.calls == []


def test_choosing_a_voice_assigns_it_and_shows_what_it_supports(ui):
	panel = ui.panel
	choose(panel, panel._localesChoice, 0)
	choose(panel, panel._voicesChoice, 1)

	assert ui.presenter.calls == [("selectVoice", "en", "eva")]
	assert [slider.value for slider in sliders(panel)] == [10, 20, 30, 40]
	assert all(slider.enabled for slider in sliders(panel))
	assert panel._rateBoostCheckBox.enabled is True
	assert panel._variantsChoice.selection == 1

	choose(panel, panel._voicesChoice, 0)
	assert ui.presenter.calls[-1] == ("selectVoice", "en", "")
	assert not any(slider.enabled for slider in sliders(panel))


def test_the_default_variant_is_translated_and_stored_by_its_id(ui, monkeypatch):
	translations = {"Not selected": "未選擇", "default": "預設"}
	monkeypatch.setattr(ui.env.panels.role, "_", translations.__getitem__, raising=False)
	panel = ui.panel
	choose(panel, panel._localesChoice, 0)
	assert panel._variantsChoice.choices == ["預設", "Variant 1", "Variant 2"]
	choose(panel, panel._variantsChoice, 0)
	assert ui.presenter.calls == [("setVariant", "tom", "default")]


def test_a_stored_variant_the_voice_no_longer_has_selects_the_default(ui):
	panel = ui.panel
	choose(panel, panel._localesChoice, 1)
	choose(panel, panel._voicesChoice, 1)
	assert panel._variantsChoice.selection == 0


def test_parameter_controls_edit_the_selected_voice(ui):
	panel = ui.panel
	choose(panel, panel._localesChoice, 0)
	choose(panel, panel._voicesChoice, 1)
	ui.presenter.calls.clear()

	for slider, value in zip(sliders(panel), (15, 25, 35, 45), strict=True):
		moveSlider(slider, value)
	panel._rateBoostCheckBox.SetValue(True)
	fire(panel._rateBoostCheckBox, "EVT_CHECKBOX", panel=panel)
	panel._variantsChoice.Select(2)
	fire(panel._variantsChoice, "EVT_CHOICE", panel=panel)

	assert ui.presenter.calls == [
		("setParameter", "eva", "rate", 15),
		("setParameter", "eva", "pitch", 25),
		("setParameter", "eva", "volume", 35),
		("setParameter", "eva", "inflection", 45),
		("setParameter", "eva", "rateBoost", True),
		("setVariant", "eva", "v2"),
	]


def test_parameter_controls_without_a_voice_change_nothing(ui):
	panel = ui.panel
	choose(panel, panel._localesChoice, 1)  # no voice assigned
	moveSlider(panel._sliders["rate"], 99)
	fire(panel._variantsChoice, "EVT_CHOICE", panel=panel)
	assert ui.presenter.calls == []


def test_role_sliders_are_nvdas_with_nvdas_steps(ui):
	panel = ui.panel
	assert {type(slider) for slider in sliders(panel)} == {ui.env.gui.nvdaControls.EnhancedInputSlider}
	assert {(s.LineSize, s.PageSize, s.Min, s.Max) for s in sliders(panel)} == {(1, 10, 0, 100)}
	# The order of creation is that of object navigation, and here of the Tab key too.
	created = [child for child in panel.children if child in (*sliders(panel), panel._rateBoostCheckBox)]
	assert [child.label for child in created] == [
		"&Rate:",
		"Rate boost",
		"&Pitch:",
		"I&nflection:",
		"V&olume:",
	]


def test_the_keys_move_a_role_slider_as_nvdas(ui):
	# One loop makes the four sliders alike (test_role_sliders_are_nvdas_with_nvdas_steps), and one handler
	# serves them, so the rate stands for all of them.
	panel, wx, parameter = ui.panel, ui.env.wx, "rate"
	choose(panel, panel._localesChoice, 0)
	choose(panel, panel._voicesChoice, 1)
	voice, slider = ui.presenter.instances["eva"], panel._sliders[parameter]
	for key, start, moved in (
		(wx.WXK_UP, 50, 51),
		(wx.WXK_DOWN, 50, 49),
		(wx.WXK_PAGEUP, 50, 60),
		(wx.WXK_PAGEDOWN, 50, 40),
		(wx.WXK_HOME, 50, 100),
		(wx.WXK_END, 50, 0),
		(wx.WXK_PAGEUP, 95, 100),
		(wx.WXK_PAGEDOWN, 5, 0),
	):
		setattr(voice, parameter, start)
		choose(panel, panel._localesChoice, 0)
		panel._voicesChoice.Select(1)
		panel._showVoice("eva")
		ui.presenter.calls.clear()
		assert slider.GetValue() == start
		assert pressKey(slider, key)
		assert slider.GetValue() == moved, key
		assert ui.presenter.calls == [("setParameter", "eva", parameter, moved)], key


# The handler compares the new value with the voice's: a second slider shows that it reads that slider's own
# parameter, not always the rate.
@pytest.mark.parametrize("parameter", ["rate", "inflection"])
def test_a_key_at_the_end_of_the_range_edits_nothing(ui, parameter):
	panel, wx = ui.panel, ui.env.wx
	voice, slider = ui.presenter.instances["tom"], panel._sliders[parameter]
	for end, keys in (
		(100, (wx.WXK_UP, wx.WXK_PAGEUP, wx.WXK_HOME)),
		(0, (wx.WXK_DOWN, wx.WXK_PAGEDOWN, wx.WXK_END)),
	):
		setattr(voice, parameter, end)
		choose(panel, panel._localesChoice, 0)
		for key in keys:
			assert pressKey(slider, key)
			assert (slider.GetValue(), ui.presenter.calls, panel._edited) == (end, [], False), key


def test_showing_values_edits_nothing(ui):
	panel, reported = ui.panel, []
	for slider in sliders(panel):
		# Before the panel's own handler. Even one that then edits nothing could load the panel again
		# while it is being filled, if WorldVoice has just ended.
		slider.Bind(ui.env.wx.EVT_SLIDER, lambda event: (reported.append(event), event.Skip()))
	for show in (
		lambda: choose(panel, panel._localesChoice, 0),
		lambda: choose(panel, panel._localesChoice, 1),
		lambda: choose(panel, panel._localesChoice, 0),
		panel._reload,
		lambda: rebuild(ui, assigned={"en": "eva"}) and panel._reload(),
	):
		show()
		assert panel._edited is False
		assert "setParameter" not in {name for name, *_values in panel._presenter.calls}
	assert [slider.value for slider in sliders(panel)] == [10, 20, 30, 40]
	# These change something, but not a parameter: the values they show are another voice's, or reread.
	for change, call in (
		(lambda: choose(panel, panel._voicesChoice, 2), "selectVoice"),
		(lambda: use(ui, "_keepConsistentCheckBox"), "setVoiceConsistency"),
		(lambda: use(ui, "_keepParameterConsistentCheckBox"), "setParameterConsistency"),
		(lambda: use(ui, "_keepEngineConsistentCheckBox"), "setEngineConsistency"),
	):
		panel._presenter.calls.clear()
		for instance in panel._presenter.instances.values():
			instance.rate += 1
		change()
		assert [name for name, *_values in panel._presenter.calls] == [call]
	assert reported == []
	moveSlider(panel._sliders["rate"], 99)
	assert len(reported) == 1


def test_engine_consistency_reloads_the_locales(ui):
	panel = ui.panel
	ui.presenter.locale_names = [("zh", "Chinese")]
	# The other boxes are ticked, so a handler that reads another box fails.
	panel._keepConsistentCheckBox.SetValue(True)
	panel._keepEngineConsistentCheckBox.SetValue(False)
	fire(panel._keepEngineConsistentCheckBox, "EVT_CHECKBOX", panel=panel)

	assert ui.presenter.calls == [("setEngineConsistency", False)]
	assert panel._localesChoice.choices == ["Chinese"]
	assert panel._locales == ["zh"]


def test_voice_and_parameter_consistency_reach_the_presenter(ui):
	panel = ui.panel
	choose(panel, panel._localesChoice, 0)
	# The other boxes are ticked whenever one is cleared, so a handler that reads another box fails.
	for ticked in (False, True):
		panel._keepConsistentCheckBox.SetValue(ticked)
		fire(panel._keepConsistentCheckBox, "EVT_CHECKBOX", panel=panel)
	ui.presenter.instances["tom"].rate = 77
	panel._keepParameterConsistentCheckBox.SetValue(False)
	fire(panel._keepParameterConsistentCheckBox, "EVT_CHECKBOX", panel=panel)

	assert ui.presenter.calls == [
		("setVoiceConsistency", False),
		("setVoiceConsistency", True),
		("setParameterConsistency", False),
	]
	# The shown parameters are reread: with consistency off each role has its own.
	assert panel._sliders["rate"].value == 77


def test_discard_drops_pending_edits_and_errors_stay_in_the_log(ui):
	ui.panel.onDiscard()
	assert ui.presenter.calls == [("discard",)]

	def broken():
		raise RuntimeError("closed")

	ui.presenter.discard = broken
	ui.panel.onDiscard()  # NVDA closes the dialog regardless
	assert [caption for _message, caption, _style in ui.env.shown] == ["WorldVoice Setting Dialog - Error"]


def test_save_applies_the_pending_edits(ui):
	ui.panel.onSave()
	assert ui.presenter.calls == [("apply",)]


def test_a_failed_save_reports_the_error_and_keeps_the_dialog_open(ui):
	def broken():
		raise OSError("disk full")

	ui.presenter.apply = broken
	with pytest.raises(ValueError):  # NVDA keeps its settings dialog open only on ValueError
		ui.panel.onSave()

	((message, caption, style),) = ui.env.shown
	assert message.startswith("An unexpected error occurred while processing your action.")
	assert "Details: disk full" in message
	assert caption == "WorldVoice Setting Dialog - Error"
	assert style == ui.env.wx.OK | ui.env.wx.ICON_ERROR
	assert ("error", "Failed to save voice settings") in ui.env.logged


def test_controls_used_before_choosing_a_locale_change_nothing(ui):
	panel = ui.panel
	fire(panel._voicesChoice, "EVT_CHOICE", panel=panel)
	moveSlider(panel._sliders["rate"], 99)
	assert ui.presenter.calls == []
	assert ui.env.shown == []


# Loading the panel again in place: NVDA may rebuild WorldVoice while the dialog is open.


def test_reload_edits_the_new_worldvoice_and_shows_its_settings(ui):
	panel, old = ui.panel, ui.presenter
	choose(panel, panel._localesChoice, 0)
	manager = rebuild(
		ui,
		locale_names=[("de", "German"), ("en", "English")],
		assigned={"en": "eva"},
		keepEngine=False,
		keepVoice=True,
		keepParameters=False,
	)
	assert panel._isCurrent() is False

	assert panel._reload() is True

	assert panel._isCurrent() is True
	assert panel._presenter.manager is manager
	assert old.calls == [("close",)]  # Its WorldVoice has ended: nothing left to undo there.
	assert panel._localesChoice.choices == ["German", "English"]
	assert panel._localesChoice.GetStringSelection() == "English"
	assert panel._voicesChoice.GetStringSelection() == "Eva (OneCore)"
	assert [slider.value for slider in sliders(panel)] == [10, 20, 30, 40]
	assert all(slider.enabled for slider in sliders(panel))
	assert [option.value for option in options(panel)] == [False, True, False]


def test_reload_for_the_same_worldvoice_undoes_the_pending_edits_first(ui):
	# The store allows one open edit, so the old one has to be closed before the next.
	change_rate(ui)
	assert ui.panel._reload() is True
	assert ui.presenter.calls[-2:] == [("discard",), ("close",)]
	assert ui.panel._presenter is not ui.presenter
	assert ui.panel._sliders["rate"].value == 60


def test_reload_without_the_selected_locale_selects_none(ui):
	# Selecting another one without a word would let the user give a voice to the wrong language.
	choose(ui.panel, ui.panel._localesChoice, 0)
	rebuild(ui, locale_names=[("zh", "Chinese"), ("fr", "French")])
	assert ui.panel._reload() is True
	assert ui.panel._localesChoice.selection == -1
	assert ui.panel._voicesChoice.choices == []
	assert not any(slider.enabled for slider in sliders(ui.panel))


def test_reload_before_a_locale_was_chosen_selects_none(ui):
	rebuild(ui)
	assert ui.panel._reload() is True
	assert ui.panel._localesChoice.selection == -1
	assert ui.panel._voicesChoice.choices == []


def test_reload_with_no_locale_at_all_shows_empty_lists(ui):
	choose(ui.panel, ui.panel._localesChoice, 0)
	rebuild(ui, locale_names=[])
	assert ui.panel._reload() is True
	panel = ui.panel
	assert (panel._localesChoice.choices, panel._voicesChoice.choices, panel._variantsChoice.choices) == (
		[],
		[],
		[],
	)
	assert not any(slider.enabled for slider in sliders(panel))


@pytest.mark.parametrize("ended", [False, True])
def test_reload_without_worldvoice_empties_the_panel(ui, ended):
	change_rate(ui)
	if ended:
		ui.synth.voiceManager = None
	else:
		switch_away(ui)
	assert ui.panel._reload() is False
	assert ui.panel._presenter is None
	assert ui.panel._isCurrent() is False
	assert ("discard",) not in ui.presenter.calls
	assert ui.env.logged == []
	assert_emptied(ui.panel)

	rebuild(ui)
	assert ui.panel._reload() is True
	assert all(control.enabled for control in [ui.panel._voicesChoice, *options(ui.panel)])


def test_a_failing_reload_is_logged_and_empties_the_panel(ui):
	def broken(locale):
		raise RuntimeError("voice table gone")

	choose(ui.panel, ui.panel._localesChoice, 0)
	manager = rebuild(ui, voices=broken)
	assert ui.panel._reload() is False
	assert ("error", "Failed to reload the Speech Role panel") in ui.env.logged
	assert manager.edited_by is None  # The next reload can open an edit.
	assert_emptied(ui.panel)
	del manager.shows["voices"]
	assert ui.panel._reload() is True


def test_a_failing_discard_does_not_stop_the_reload(ui):
	ui.presenter.failing["discard"] = RuntimeError("closed")
	assert ui.panel._reload() is True
	assert ui.presenter.calls == [("discard",), ("close",)]


@pytest.mark.parametrize("shown", [True, False])
def test_reload_moves_the_focus_before_a_control_is_disabled_or_filled(ui, shown):
	panel, events = ui.panel, []
	panel.shown = shown
	panel._localesChoice.SetFocus = lambda: events.append("focus")
	for control in (panel._localesChoice, panel._voicesChoice, panel._variantsChoice):
		control.SetItems = lambda items: events.append("change")
	for control in (*sliders(panel), panel._rateBoostCheckBox, *options(panel)):
		control.Disable = control.Enable = lambda enable=True: events.append("change")
	rebuild(ui)
	panel._reload()
	assert events.count("focus") == int(shown)
	assert events[0] == ("focus" if shown else "change")


def test_only_a_change_marks_the_panel_as_edited(ui):
	panel = ui.panel
	choose(panel, panel._localesChoice, 0)
	assert panel._edited is False
	for name in CHANGING:
		choose(panel, panel._localesChoice, 0)  # Turning engine consistency on or off clears it.
		use(ui, name)
		assert panel._edited is True, name
		panel._edited = False
	panel._edited = True
	choose(panel, panel._localesChoice, 1)
	assert panel._edited is True


@pytest.mark.parametrize("finish", ["onSave", "onDiscard", "_reload"])
def test_a_save_a_discard_and_a_reload_leave_no_edit(ui, finish):
	change_rate(ui)
	getattr(ui.panel, finish)()
	assert ui.panel._edited is False


def test_a_failed_save_keeps_the_edit(ui):
	change_rate(ui)
	ui.presenter.failing["apply"] = OSError("disk full")
	with pytest.raises(ValueError):
		ui.panel.onSave()
	assert ui.panel._edited is True


def test_a_panel_without_a_presenter_can_be_initialized_cancelled_and_destroyed(ui):
	switch_away(ui)
	ui.panel._reload()
	ui.panel.postInit()
	ui.panel.onDiscard()
	event = SimpleNamespace(GetEventObject=lambda: ui.panel, skipped=0)
	event.Skip = lambda: setattr(event, "skipped", event.skipped + 1)
	ui.panel._onDestroy(event)
	assert event.skipped == 1
	assert ui.env.shown == []
	assert ui.presenter.calls == [("close",)]


# What the user is told, always in one message box.

CHANGES = (
	"Changes made in the Speech Role panel since they were last applied may not have been saved. "
	"Check the settings, and make the changes again if needed."
)
NOT_WORLDVOICE = "Your current speech synthesizer is not WorldVoice."


def error_text(details):
	return (
		"An unexpected error occurred while processing your action.\n\n"
		f"Details: {details}\n\n"
		"A full stack trace has been written to the NVDA log."
	)


def assert_told(ui, *texts):
	style = ui.env.wx.OK | ui.env.wx.ICON_ERROR
	assert ui.env.shown == [("\n\n".join(texts), "WorldVoice Setting Dialog - Error", style)]
	ui.env.shown.clear()


# Every control that changes something: its attribute, or its parameter for a slider, its event and the
# presenter call it makes.
CHANGING = {
	"_voicesChoice": ("EVT_CHOICE", "selectVoice"),
	"_variantsChoice": ("EVT_CHOICE", "setVariant"),
	"rate": ("EVT_SLIDER", "setParameter"),
	"pitch": ("EVT_SLIDER", "setParameter"),
	"volume": ("EVT_SLIDER", "setParameter"),
	"inflection": ("EVT_SLIDER", "setParameter"),
	"_rateBoostCheckBox": ("EVT_CHECKBOX", "setParameter"),
	"_keepEngineConsistentCheckBox": ("EVT_CHECKBOX", "setEngineConsistency"),
	"_keepConsistentCheckBox": ("EVT_CHECKBOX", "setVoiceConsistency"),
	"_keepParameterConsistentCheckBox": ("EVT_CHECKBOX", "setParameterConsistency"),
}


# One control of each handler: the four sliders share theirs, and the rate stands for them where only the
# handler matters. test_parameter_controls_edit_the_selected_voice shows that each slider edits its own
# parameter.
HANDLERS = [name for name in CHANGING if name not in ("pitch", "volume", "inflection")]


def use(ui, name):
	"""Change something with the control, as the user does."""
	event = CHANGING[name][0]
	if event == "EVT_SLIDER":
		slider = ui.panel._sliders[name]
		moveSlider(slider, slider.GetValue() + 1)
		return
	control = getattr(ui.panel, name)
	if event == "EVT_CHECKBOX":
		control.SetValue(not control.GetValue())
	fire(control, event, panel=ui.panel)


def test_choosing_a_locale_after_a_rebuild_shows_its_new_voices_without_a_message(ui):
	choose(ui.panel, ui.panel._localesChoice, 0)
	manager = rebuild(ui, assigned={"zh": "mei"})
	choose(ui.panel, ui.panel._localesChoice, 1)
	assert ui.panel._presenter.manager is manager
	assert ui.panel._localesChoice.GetStringSelection() == "Chinese"
	assert ui.panel._voicesChoice.GetStringSelection() == "Mei (VE)"
	assert ui.presenter.calls == [("close",)]
	assert ui.env.shown == []


def test_choosing_a_locale_after_a_rebuild_tells_about_earlier_changes(ui):
	change_rate(ui)
	rebuild(ui)
	choose(ui.panel, ui.panel._localesChoice, 1)
	assert_told(ui, CHANGES)
	assert ui.panel._localesChoice.GetStringSelection() == "Chinese"


@pytest.mark.parametrize("name", HANDLERS)
def test_a_change_after_a_rebuild_is_not_carried_out_and_the_user_is_told(ui, name):
	choose(ui.panel, ui.panel._localesChoice, 0)
	manager = rebuild(ui)
	use(ui, name)
	assert_told(ui, CHANGES)
	assert ui.presenter.calls == [("close",)]
	assert (ui.panel._presenter.manager, ui.panel._presenter.calls) == (manager, [])
	assert ui.panel._localesChoice.GetStringSelection() == "English"
	# The panel works again.
	use(ui, name)
	assert [call[0] for call in ui.panel._presenter.calls] == [CHANGING[name][1]]
	assert ui.env.shown == []


# Every handler is turned away at the same place, before it runs: one that navigates and one that changes
# something stand for all. The tests before and after this one fail for a handler that is not turned away.
@pytest.mark.parametrize("edited", [False, True])
@pytest.mark.parametrize("name", ["_localesChoice", "_voicesChoice"])
def test_any_action_with_another_synthesizer_empties_the_panel(ui, name, edited):
	if edited:
		change_rate(ui)
	else:
		choose(ui.panel, ui.panel._localesChoice, 0)
	ui.presenter.calls.clear()
	switch_away(ui)
	if name == "_localesChoice":
		choose(ui.panel, ui.panel._localesChoice, 1)
	else:
		use(ui, name)
	assert_told(ui, NOT_WORLDVOICE, *([CHANGES] if edited else []))
	assert ui.presenter.calls == [("close",)]
	assert_emptied(ui.panel)


@pytest.mark.parametrize("name", HANDLERS)
def test_a_change_that_fails_reloads_the_panel_and_reports_the_error(ui, name):
	choose(ui.panel, ui.panel._localesChoice, 0)
	ui.presenter.failing[CHANGING[name][1]] = RuntimeError("voice table gone")
	use(ui, name)
	assert_told(ui, error_text("voice table gone"), CHANGES)
	assert any(
		level == "error" and text.startswith("Unhandled exception in SpeechRoleSettingsPanel.on")
		for level, text in ui.env.logged
	)
	assert ui.presenter.calls[-2:] == [("discard",), ("close",)]
	assert ui.panel._isCurrent() is True
	assert ui.panel._presenter is not ui.presenter
	assert ui.panel._localesChoice.GetStringSelection() == "English"
	assert ui.env.wx.called_after == []  # The dialog stays open.


@pytest.mark.parametrize("edited", [False, True])
def test_choosing_a_locale_that_fails_names_the_changes_only_if_there_are_any(ui, edited):
	if edited:
		change_rate(ui)
	failures = [RuntimeError("busy")]

	def voices(locale):
		if failures:
			raise failures.pop()
		return VOICES[locale]

	ui.presenter.voices = voices
	choose(ui.panel, ui.panel._localesChoice, 1)
	assert_told(ui, error_text("busy"), *([CHANGES] if edited else []))
	assert ui.panel._voicesChoice.choices == ["Not selected", "Mei (VE)"]


def test_a_handler_and_a_reload_that_both_fail_give_one_message(ui):
	def broken(locale):
		raise RuntimeError("voice table gone")

	ui.synth.voiceManager.shows = {"voices": broken}
	ui.presenter.voices = broken
	choose(ui.panel, ui.panel._localesChoice, 0)
	assert_told(ui, error_text("voice table gone"))
	assert_emptied(ui.panel)


@pytest.mark.parametrize("edited", [False, True])
def test_a_rebuilt_worldvoice_that_cannot_be_shown_is_an_error_not_another_synthesizer(ui, edited):
	def broken(locale):
		raise RuntimeError("voice table gone")

	if edited:
		change_rate(ui)
	rebuild(ui, voices=broken)
	choose(ui.panel, ui.panel._localesChoice, 0)
	assert_told(ui, error_text("voice table gone"), *([CHANGES] if edited else []))
	assert_emptied(ui.panel)
	switch_away(ui)
	choose(ui.panel, ui.panel._localesChoice, 0)
	assert_told(ui, NOT_WORLDVOICE)


def test_the_message_comes_after_the_reload(ui):
	# When the box closes, the focus goes back to Locale Name in a panel that works.
	change_rate(ui)
	rebuild(ui)
	ui.panel._localesChoice.focused = False
	at_message = []
	ui.env.gui.messageBox = lambda *args: at_message.append(
		(ui.panel._isCurrent(), ui.panel._localesChoice.focused),
	)
	use(ui, "rate")
	assert at_message == [(True, True)]


def test_the_message_about_a_failed_change_comes_after_the_reload(ui):
	choose(ui.panel, ui.panel._localesChoice, 0)
	ui.presenter.failing["setParameter"] = RuntimeError("voice table gone")
	ui.panel._localesChoice.focused = False
	at_message = []
	ui.env.gui.messageBox = lambda *args: at_message.append(
		(
			ui.presenter.calls[-1],
			ui.panel._presenter not in (None, ui.presenter),
			ui.panel._localesChoice.focused,
		),
	)
	use(ui, "rate")
	assert at_message == [(("close",), True, True)]


# NVDA hides a panel while another category is shown, and activates it when the user comes back.


def leave_and_return(ui):
	"""Return whether the panel was shown already when Locale Name took the focus, once per time it did."""
	panel, focused = ui.panel, []
	panel._localesChoice.SetFocus = lambda: focused.append(panel.shown)
	panel.onPanelDeactivated()
	panel.onPanelActivated()
	assert panel.shown is True
	return focused


def test_an_emptied_panel_is_filled_when_the_user_returns_to_it_after_worldvoice_did(ui):
	switch_away(ui)
	choose(ui.panel, ui.panel._localesChoice, 0)
	assert_told(ui, NOT_WORLDVOICE)
	leave_and_return(ui)
	assert_emptied(ui.panel)  # WorldVoice is not back yet.

	manager = rebuild(ui)
	assert leave_and_return(ui) == []  # The focus stays in the list of categories.
	assert ui.panel._presenter.manager is manager
	assert ui.panel._localesChoice.choices == ["English", "Chinese"]
	assert all(control.enabled for control in [ui.panel._voicesChoice, *options(ui.panel)])
	assert ui.env.shown == []


def test_returning_to_a_panel_that_is_current_or_edited_leaves_it_alone(ui):
	change_rate(ui)
	leave_and_return(ui)
	ui.panel._edited = False
	leave_and_return(ui)
	assert ui.panel._presenter is ui.presenter

	ui.panel._edited = True
	rebuild(ui)
	leave_and_return(ui)  # The user is told on the next action or on OK, not here.
	assert (ui.panel._presenter, ui.panel._edited) == (ui.presenter, True)


def test_returning_while_another_synthesizer_runs_does_not_empty_the_panel_silently(ui):
	switch_away(ui)
	leave_and_return(ui)
	assert ui.panel._localesChoice.choices == ["English", "Chinese"]
	choose(ui.panel, ui.panel._localesChoice, 0)
	assert_told(ui, NOT_WORLDVOICE)


def test_returning_to_a_panel_opened_without_worldvoice_keeps_its_notice(monkeypatch):
	env = load_settings_dialog(monkeypatch, synth=SimpleNamespace(name="espeak"))
	panel = make_panel(env.module.SpeechRoleSettingsPanel)
	panel.makeSettings(Sizer())
	env.current[0] = SimpleNamespace(name="WorldVoice", voiceManager=SimpleNamespace())
	panel.onPanelActivated()
	assert panel._presenter is None


@pytest.mark.parametrize("change_synth", [rebuild, switch_away])
def test_save_without_changes_on_an_ended_worldvoice_is_silent(ui, change_synth):
	choose(ui.panel, ui.panel._localesChoice, 0)
	change_synth(ui)
	ui.panel.onSave()
	assert ui.presenter.calls == [("close",)]
	assert ui.env.shown == []
	if change_synth is rebuild:
		assert ui.panel._isCurrent() is True  # Right after Apply.
		assert ui.panel._presenter.calls == []
	else:
		assert_emptied(ui.panel)


@pytest.mark.parametrize(
	("change_synth", "texts"),
	[(rebuild, [CHANGES]), (switch_away, [NOT_WORLDVOICE, CHANGES])],
)
def test_save_of_changes_to_an_ended_worldvoice_keeps_the_dialog_open_once(ui, change_synth, texts):
	change_rate(ui)
	ui.presenter.calls.clear()
	change_synth(ui)
	with pytest.raises(ValueError):  # NVDA keeps its settings dialog open only on ValueError
		ui.panel.onSave()
	assert_told(ui, *texts)
	assert ui.presenter.calls == [("close",)]

	ui.panel.onSave()
	assert ui.env.shown == []
	if change_synth is rebuild:
		assert ui.panel._presenter.calls == [("apply",)]


@pytest.mark.parametrize("change_synth", [rebuild, switch_away])
def test_cancel_after_worldvoice_ended_raises_nothing(ui, change_synth):
	change_rate(ui)
	change_synth(ui)
	ui.presenter.calls.clear()
	ui.panel.onDiscard()
	# WorldVoice undid the open edit itself when it ended, and refuses to do so again.
	assert (ui.env.shown, ui.presenter.calls, ui.panel._edited) == ([], [], False)


def test_only_the_end_of_the_panel_itself_closes_the_presenter(ui):
	# The destruction of a child control reaches the panel too.
	skipped = []
	for source, closed in ((ui.panel._localesChoice, []), (ui.panel, [("close",)])):
		event = SimpleNamespace(
			GetEventObject=lambda source=source: source,
			Skip=lambda: skipped.append(True),
		)
		ui.panel._onDestroy(event)
		assert ui.presenter.calls == closed
	assert skipped == [True, True]
