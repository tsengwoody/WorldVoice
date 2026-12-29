"""Saving the WorldVoice settings panels writes config before persisting it."""

import types
from collections import OrderedDict

import pytest
from addon_loader import ADDON, load_definitions

PANELS = ADDON / "globalPlugins/WorldVoice/panels"


class RecordingSection(dict):
	def __init__(self, calls, values):
		super().__init__(values)
		self._calls = calls

	def __setitem__(self, key, value):
		self._calls.append(("write", key, value))
		super().__setitem__(key, value)


def _load_panels(calls, logged):
	section = RecordingSection(calls, {"VE": False, "OneCore": True, "SAPI5": False})
	environment = {
		"SettingsPanel": object,
		"_": lambda value: value,
		"OrderedDict": OrderedDict,
		"config": types.SimpleNamespace(conf={"WorldVoice": {"engine": section}}),
		"tones": types.SimpleNamespace(beep=lambda *args: calls.append(("beep",))),
		"log": types.SimpleNamespace(error=lambda *args, **kwargs: logged.append((args, kwargs))),
		"wx": types.SimpleNamespace(YES=2, NO=8, CANCEL=16),
		"gui": types.SimpleNamespace(
			mainFrame=types.SimpleNamespace(onSaveConfigurationCommand=lambda event: calls.append(("save",))),
		),
		"queueHandler": types.SimpleNamespace(
			eventQueue=object(),
			queueFunction=lambda queue, function: calls.append(("queue", function)),
		),
		"core": types.SimpleNamespace(restart=lambda: None),
	}
	load_definitions(PANELS / "base.py", ["BaseSettingsPanel"], environment)
	environment["get_engine_enabled"] = lambda name, section: section[name]
	load_definitions(PANELS / "engine.py", ["SpeechEngineSettingsPanel"], environment)
	return environment, section


def _checkbox(value):
	def is_checked():
		if isinstance(value, BaseException):
			raise value
		return value

	return types.SimpleNamespace(IsChecked=is_checked)


def _engine_panel(environment, *, active, confirm):
	"""The panel with active ticked; the stored section has only OneCore on."""
	panel = environment["SpeechEngineSettingsPanel"]()
	panel.settings = OrderedDict((name, {"label": name}) for name in ("VE", "OneCore", "SAPI5"))
	for name in panel.settings:
		setattr(panel, name + "CheckBox", _checkbox(name in active))
	panel.activeEngine = set(active)
	panel.confirm = confirm
	return panel


def test_engine_change_writes_flags_before_saving_and_restarting():
	calls, logged = [], []
	environment, section = _load_panels(calls, logged)
	panel = _engine_panel(environment, active={"VE"}, confirm=environment["wx"].YES)

	panel.onSave()
	panel.postSave()

	assert calls == [
		("write", "VE", True),
		("write", "OneCore", False),
		("write", "SAPI5", False),
		("save",),
		("queue", environment["core"].restart),
	]
	assert dict(section) == {"VE": True, "OneCore": False, "SAPI5": False}


def test_engine_change_without_restart_writes_flags_only():
	calls, logged = [], []
	environment, _section = _load_panels(calls, logged)
	panel = _engine_panel(environment, active={"VE"}, confirm=environment["wx"].NO)

	panel.onSave()
	panel.postSave()

	assert calls == [("write", "VE", True), ("write", "OneCore", False), ("write", "SAPI5", False)]


def test_engine_change_does_not_restart_after_failed_flag_write():
	calls, logged = [], []
	environment, section = _load_panels(calls, logged)
	panel = _engine_panel(environment, active={"VE"}, confirm=environment["wx"].YES)
	panel.OneCoreCheckBox = _checkbox(RuntimeError("checkbox destroyed"))

	panel.onSave()
	assert panel._restart is False
	panel.postSave()

	assert calls == [("beep",)]
	assert dict(section) == {"VE": False, "OneCore": True, "SAPI5": False}
	assert len(logged) == 1
	args, kwargs = logged[0]
	assert args == ("WorldVoice: failed to save %s settings", "engine")
	assert kwargs == {"exc_info": True}


def test_failed_save_does_not_swallow_keyboard_interrupt():
	calls, logged = [], []
	environment, _section = _load_panels(calls, logged)
	panel = environment["BaseSettingsPanel"]()
	panel.field = "engine"
	panel.settings = OrderedDict((name, {"label": name}) for name in ("VE", "OneCore"))
	panel.VECheckBox = _checkbox(KeyboardInterrupt())
	panel.OneCoreCheckBox = _checkbox(True)

	with pytest.raises(KeyboardInterrupt):
		panel.onSave()

	assert calls == []
	assert logged == []
