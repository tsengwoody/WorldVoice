"""Saving the panels of the engine and log switches: read every box, store, then save and restart."""

import types

import pytest
from addon_loader import ADDON, load_definitions

PANELS = ADDON / "globalPlugins/WorldVoice/panels"


class Switches:
	"""The global switches of the engines, recording each store."""

	section = "engine"

	def __init__(self, calls, values):
		self.calls, self.values = calls, values
		self.error = None

	def stored(self):
		return dict(self.values)

	def store(self, values):
		if self.error is not None:
			raise self.error
		self.calls.append(("store", dict(values)))
		self.values.update(values)


@pytest.fixture
def env():
	calls, logged = [], []
	switches = Switches(calls, {"VE": False, "OneCore": True, "SAPI5": False})
	names = {
		"SettingsPanel": object,
		"_": lambda value: value,
		"tones": types.SimpleNamespace(beep=lambda *args: calls.append(("beep",))),
		"log": types.SimpleNamespace(error=lambda *args, **kwargs: logged.append((args, kwargs))),
		"wx": types.SimpleNamespace(YES=2, NO=8, CANCEL=16, CheckBox=object),
		"gui": types.SimpleNamespace(
			mainFrame=types.SimpleNamespace(onSaveConfigurationCommand=lambda event: calls.append(("save",))),
		),
		"queueHandler": types.SimpleNamespace(
			eventQueue=object(),
			queueFunction=lambda queue, function: calls.append(("queue", function)),
		),
		"core": types.SimpleNamespace(restart=lambda: None),
		"engine_switches": switches,
		"get_engine_enabled": lambda name, section: section[name],
		"Mapping": dict,
		"GlobalSwitches": Switches,
	}
	load_definitions(PANELS / "base.py", ["storeSwitches"], names)
	load_definitions(PANELS / "engine.py", ["SpeechEngineSettingsPanel"], names)
	return types.SimpleNamespace(**names, names=names, calls=calls, logged=logged, switches=switches)


def _checkbox(value):
	def is_checked():
		if isinstance(value, BaseException):
			raise value
		return value

	return types.SimpleNamespace(IsChecked=is_checked)


def _engine_panel(env, *, active, confirm):
	"""The panel with active ticked; only OneCore is stored as on."""
	panel = env.SpeechEngineSettingsPanel()
	panel._checkBoxes = {name: _checkbox(name in active) for name in ("VE", "OneCore", "SAPI5")}
	panel.activeEngine = set(active)
	panel.confirm = confirm
	return panel


def test_engine_change_writes_flags_before_saving_and_restarting(env):
	panel = _engine_panel(env, active={"VE"}, confirm=env.wx.YES)

	panel.onSave()
	panel.postSave()

	stored = {"VE": True, "OneCore": False, "SAPI5": False}
	assert env.calls == [("store", stored), ("save",), ("queue", env.core.restart)]
	assert env.switches.values == stored


def test_engine_change_without_restart_writes_flags_only(env):
	panel = _engine_panel(env, active={"VE"}, confirm=env.wx.NO)

	panel.onSave()
	panel.postSave()

	assert env.calls == [("store", {"VE": True, "OneCore": False, "SAPI5": False})]


@pytest.mark.parametrize("failing", ["read", "write"])
def test_engine_change_does_not_restart_after_failed_flag_write(env, failing):
	panel = _engine_panel(env, active={"VE"}, confirm=env.wx.YES)
	if failing == "read":
		panel._checkBoxes["OneCore"] = _checkbox(RuntimeError("checkbox destroyed"))
	else:
		env.switches.error = OSError("disk")

	panel.onSave()
	assert panel._restart is False
	panel.postSave()

	assert env.calls == [("beep",)]
	assert env.switches.values == {"VE": False, "OneCore": True, "SAPI5": False}
	((args, kwargs),) = env.logged
	assert args == ("WorldVoice: failed to save %s settings", "engine")
	assert kwargs == {"exc_info": True}


def test_failed_save_does_not_swallow_keyboard_interrupt(env):
	with pytest.raises(KeyboardInterrupt):
		env.storeSwitches(
			env.switches,
			{"VE": _checkbox(KeyboardInterrupt()), "OneCore": _checkbox(True)},
		)

	assert env.calls == []
	assert env.logged == []
