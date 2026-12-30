"""The WorldVoice global plugin: its NVDA menu, its scripts and File Import.

The real globalPlugins/WorldVoice/__init__.py runs against ui_harness's GUI stubs; its add-on
collaborators record their calls in env.calls.
"""

import sys
import zipfile

import pytest
from ui_harness import MenuItem, load_global_plugin


def plugin(monkeypatch, **options):
	env = load_global_plugin(monkeypatch, **options)
	env.nvda_items = [MenuItem(label) for label in ("Preferences", "Tools", "Help", "Exit")]
	env.tray.menu.items.extend(env.nvda_items)
	env.plugin = env.module.GlobalPlugin()
	return env


def run_called_after(env):
	scheduled, env.wx.called_after[:] = list(env.wx.called_after), []
	for function, args in scheduled:
		function(*args)


def test_starting_adds_the_worldvoice_menu_to_nvdas_menu(monkeypatch):
	env = plugin(monkeypatch)
	p = env.plugin

	assert env.calls == [("patch",), ("attach",)]
	inserted = p.submenuItem
	assert env.tray.menu.items == [*env.nvda_items[:2], inserted, *env.nvda_items[2:]]
	assert inserted.label == "WorldVoice"
	submenu = inserted.submenu
	assert [(item.label, item.help) for item in submenu.items] == [
		("&Settings", "Settings."),
		("&File Import", "Import File."),
	]
	assert [(event, handler, item) for event, handler, item in env.tray.bindings] == [
		("EVT_MENU", p.popupSpeechSettingsDialog, submenu.items[0]),
		("EVT_MENU", p.onFileImport, submenu.items[1]),
	]
	assert env.wx.called_after == [(p.checkLogRecord, ())]


def test_secure_mode_adds_no_menu(monkeypatch):
	env = plugin(monkeypatch, secure=True)
	assert env.tray.menu.items == env.nvda_items
	assert env.plugin.submenuItem is None
	assert env.wx.called_after == []
	# Terminating in secure mode, with no menu, still runs every cleanup step.
	env.calls.clear()
	env.plugin.terminate()
	assert env.calls == [("unpatch",), ("detach",)]


def test_terminating_removes_and_destroys_the_menu(monkeypatch):
	env = plugin(monkeypatch)
	item = env.plugin.submenuItem

	env.plugin.terminate()

	assert env.tray.menu.items == env.nvda_items
	assert item.destroyed is True
	assert env.calls[-2:] == [("unpatch",), ("detach",)]


def test_terminating_unbinds_the_menu_items(monkeypatch):
	# After "Reload plugins" the tray icon lives on; a binding would keep the ended plugin alive.
	env = plugin(monkeypatch)
	other = ("EVT_MENU", object(), env.nvda_items[0])
	env.tray.bindings.append(other)
	env.plugin.terminate()
	assert env.tray.bindings == [other]
	assert env.logged == []


def test_a_missing_tray_icon_stops_no_cleanup(monkeypatch):
	env = plugin(monkeypatch)
	item = env.plugin.submenuItem
	del env.gui.mainFrame.sysTrayIcon

	env.plugin.terminate()

	assert item.destroyed is True
	assert env.calls[-2:] == [("unpatch",), ("detach",)]


def test_a_menu_nvda_already_dismantled_is_still_destroyed(monkeypatch):
	env = plugin(monkeypatch)
	item = env.plugin.submenuItem
	env.gui.mainFrame.sysTrayIcon.menu = None  # NVDA shutting down: Remove raises AttributeError

	env.plugin.terminate()

	assert item.destroyed is True
	assert env.calls[-1] == ("detach",)


def test_a_dead_menu_runtime_error_does_not_stop_cleanup(monkeypatch):
	env = plugin(monkeypatch)
	item = env.plugin.submenuItem

	def dead(menu_item):
		raise RuntimeError("wrapped C/C++ object deleted")

	monkeypatch.setattr(env.tray.menu, "Remove", dead)

	env.plugin.terminate()

	# The RuntimeError leaves removeMenu before Destroy; terminate swallows it and cleans up.
	assert env.calls[-2:] == [("unpatch",), ("detach",)]
	assert item.destroyed is False


def configuration_handlers(env):
	return [
		handler.__name__
		for event in (env.config.post_configProfileSwitch, env.config.post_configReset)
		for handler in event.handlers
	]


def test_a_profile_switch_resyncs_the_pipeline_scope(monkeypatch):
	env = plugin(monkeypatch)
	env.calls.clear()
	env.config.post_configProfileSwitch.notify(prevConf={})
	assert (env.calls, env.logged) == ([("resync",)], [])


def test_a_reset_resyncs_at_once_and_patches_say_all_later(monkeypatch):
	# NVDA notifies in the middle of the reset and gives say-all its own functions after that, so the
	# patch waits in the queue that runs once the reset is over (core.resetConfiguration).
	env = plugin(monkeypatch)
	env.calls.clear()
	# The handler takes no argument, so it cannot tell a reset to the factory defaults from another.
	env.config.post_configReset.notify(factoryDefaults=True)
	assert env.logged == []
	resynced, (name, queue, queued) = env.calls
	assert (resynced, name, queue) == (("resync",), "queue", "event queue")
	env.calls.clear()
	queued()
	assert env.calls == [("patch",)]


def test_a_reset_patches_say_all_even_if_the_resync_fails(monkeypatch):
	env = plugin(monkeypatch)

	def broken():
		raise RuntimeError("no such filter")

	scope = sys.modules["synthDrivers.WorldVoice.pipeline.scope"].pipeline_scope
	monkeypatch.setattr(scope, "resync", broken)
	env.calls.clear()
	env.config.post_configReset.notify(factoryDefaults=False)  # NVDA logs what a handler raises.
	assert len(env.logged) == 1
	((name, _queue, queued),) = env.calls
	assert name == "queue"
	env.calls.clear()
	queued()
	assert env.calls == [("patch",)]


def test_a_patch_queued_before_the_plugin_ended_does_nothing(monkeypatch):
	env = plugin(monkeypatch)
	env.config.post_configReset.notify(factoryDefaults=False)
	queued = env.calls[-1][-1]
	env.plugin.terminate()
	env.calls.clear()
	queued()
	assert env.calls == []


def test_terminating_unregisters_the_configuration_events(monkeypatch):
	env = plugin(monkeypatch)
	assert configuration_handlers(env) == ["_onProfileSwitch", "_onConfigReset"]
	env.plugin.terminate()
	assert configuration_handlers(env) == []


def test_secure_mode_follows_the_configuration_too(monkeypatch):
	env = plugin(monkeypatch, secure=True)
	assert configuration_handlers(env) == ["_onProfileSwitch", "_onConfigReset"]


def test_settings_menu_and_script_open_the_settings_dialog(monkeypatch):
	env = plugin(monkeypatch)
	run_called_after(env)  # the startup log check
	env.plugin.script_popupSpeechSettingsDialog(None)
	run_called_after(env)
	assert env.popped == [env.settings_dialog]


@pytest.mark.parametrize("enabled", [False, True])
def test_log_script_switches_the_pipeline_log(monkeypatch, enabled):
	env = plugin(monkeypatch, log_enabled=enabled)
	env.wx.called_after.clear()
	env.calls.clear()

	env.plugin.script_switchLogRecord(None)
	run_called_after(env)

	if enabled:
		assert env.calls == [
			"disable",
			("ask", "export"),
			"export",
			("message", "turn off WorldVoice`s log record"),
		]
	else:
		assert env.calls == [("ask", "confirm"), "enable", ("message", "turn on WorldVoice`s log record")]
	assert env.pipeline_log.enabled is not enabled


@pytest.mark.parametrize(
	("name", "log_enabled"),
	[("popupSpeechSettingsDialog", False), ("switchLogRecord", False), ("switchLogRecord", True)],
)
def test_secure_mode_blocks_the_scripts(monkeypatch, name, log_enabled):
	# The menu is missing there, but a gesture the user assigned still reaches the script. The log
	# script has a branch to turn the log on and one to turn it off; neither may run.
	env = plugin(monkeypatch, secure=True, log_enabled=log_enabled)
	env.calls.clear()
	getattr(env.plugin, f"script_{name}")(None)
	run_called_after(env)
	assert env.calls == [("message", "Action unavailable in secure context")]
	assert (env.popped, env.pipeline_log.enabled) == ([], log_enabled)


def test_declined_log_prompts_go_no_further(monkeypatch):
	env = plugin(monkeypatch)
	env.calls.clear()
	env.answers_for["confirm"] = env.wx.NO
	env.plugin.enableLogRecord()
	assert env.calls == [("ask", "confirm")]
	assert env.pipeline_log.enabled is False

	env.pipeline_log.enabled = True
	env.answers_for["export"] = False
	env.calls.clear()
	env.plugin.disableLogRecord()
	# Recording stops either way, so the user hears that it did even without an export.
	assert env.calls == ["disable", ("ask", "export"), ("message", "turn off WorldVoice`s log record")]


@pytest.mark.parametrize(
	"enabled,answer,expected",
	[
		(True, True, [("ask", "disable on start"), "disable", "export"]),
		(True, False, [("ask", "disable on start")]),
		(False, True, []),
	],
)
def test_startup_offers_to_stop_a_log_left_running(monkeypatch, enabled, answer, expected):
	env = plugin(monkeypatch, log_enabled=enabled)
	env.answers_for["disable on start"] = answer
	env.calls.clear()
	run_called_after(env)
	assert env.calls == expected


class FileDialog:
	def __init__(self, answer, path):
		self.answer, self.path, self.opened = answer, path, []

	def __call__(self, parent, **kwargs):
		self.opened.append(kwargs)
		return self

	def __enter__(self):
		return self

	def __exit__(self, *exc):
		return False

	def ShowModal(self):
		return self.answer

	def GetPath(self):
		return self.path


def test_cancelled_import_extracts_nothing(monkeypatch):
	env = plugin(monkeypatch)
	env.calls.clear()
	env.wx.FileDialog = FileDialog(env.wx.ID_CANCEL, "core.zip")

	env.plugin.onFileImport(None)

	assert env.wx.FileDialog.opened == [{"message": "Import file...", "wildcard": "zip files (*.zip)|*.zip"}]
	assert env.calls == []
	assert env.shown == []


PROGRESS = ("progress", "Import File", "Please wait while the file is imported.")
RESTART = (
	"The file has been imported. The new files will be used after NVDA restarts; until then, nothing "
	"changes. Do you want to restart NVDA now?"
)


@pytest.fixture
def importing(monkeypatch):
	"""The plugin, with C:/cores/VE.zip chosen in the file dialog."""
	env = plugin(monkeypatch)
	env.calls.clear()
	env.wx.FileDialog = FileDialog(env.wx.ID_OK, "C:/cores/VE.zip")
	return env


@pytest.mark.parametrize("restart", [True, False])
def test_a_file_is_imported_in_the_background_and_a_restart_offered(importing, restart):
	env = importing
	env.answers.append(env.wx.OK if restart else env.wx.CANCEL)

	env.plugin.onFileImport(None)

	assert env.calls == [
		PROGRESS,
		("import", "C:/cores/VE.zip", True),
		("progress done",),
		*([("queue", "event queue", env.restart)] if restart else []),
	]
	assert env.shown == [(RESTART, "Import File", env.wx.OK | env.wx.CANCEL | env.wx.ICON_WARNING)]


def test_an_engine_that_needs_a_newer_worldvoice_is_not_imported(importing):
	env = importing
	env.too_new.append(("VE", "7.3"))

	env.plugin.onFileImport(None)

	assert env.calls == [PROGRESS, ("import", "C:/cores/VE.zip", True), ("progress done",)]
	((message, caption, style),) = env.shown
	assert message.splitlines() == [
		"The VE speech engine needs WorldVoice 7.3 or later, but this is version 7.2. Update WorldVoice to use this engine.",
		"Nothing was imported. Import the file again after updating WorldVoice.",
	]
	assert (caption, style) == ("Import File", env.wx.OK | env.wx.ICON_WARNING)


def test_a_failed_import_is_told_and_logged_and_can_be_repeated(importing):
	env = importing

	def fail(path):
		raise zipfile.BadZipFile("bad archive")

	env.import_archive = fail
	for _attempt in range(2):
		env.shown.clear()
		env.logged.clear()
		env.calls.clear()
		env.plugin.onFileImport(None)
		assert env.shown == [("Import fail", "Import File", env.wx.OK)]
		assert env.logged == [("exception", "An unexpected error occurred while processing 'VE.zip'")]
		assert env.calls[-1] == ("progress done",)


def test_file_import_chosen_again_during_an_import_only_says_to_wait(importing):
	# NVDA goes on while the file is unpacked. It is not known whether wx lets its menu open again then;
	# if it does, a second import must not start.
	env = importing

	def choose_again(path):
		env.plugin.onFileImport(None)
		return []

	env.import_archive = choose_again
	env.answers.append(env.wx.CANCEL)
	env.plugin.onFileImport(None)

	assert env.wx.FileDialog.opened == [{"message": "Import file...", "wildcard": "zip files (*.zip)|*.zip"}]
	assert env.calls == [
		PROGRESS,
		("import", "C:/cores/VE.zip", True),
		("message", "Please wait while the file is imported."),
		("progress done",),
	]
	assert [message for message, _caption, _style in env.shown] == [RESTART]


def test_nvda_may_exit_during_an_import(importing):
	# NVDA has destroyed its windows by the time the import is done; gui.messageBox answers Cancel then.
	env = importing
	env.exiting = True
	env.answers.append(env.wx.CANCEL)
	env.plugin.onFileImport(None)
	assert env.logged == []
	assert env.calls[-1] == ("progress done",)
