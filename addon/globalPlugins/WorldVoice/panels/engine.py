"""The Speech Engine panel: which engines WorldVoice loads, applied by restarting NVDA."""

import addonHandler
import core
import gui
import queueHandler
import wx
from gui import guiHelper
from gui.message import isModalMessageBoxActive
from gui.settingsDialogs import PANEL_DESCRIPTION_WIDTH, SettingsPanel
from synthDrivers.WorldVoice.engineRegistry import (
	ENGINE_SPECS,
	WAITING_IMPORTS,
	WORLDVOICE_VERSION,
	available_engine_specs,
	get_engine_enabled,
)
from synthDrivers.WorldVoice.globalSwitches import engine_switches

from ..utils import engineNotice, waitingNotice
from .base import storeSwitches

addonHandler.initTranslation()


def restartOnceDialogsClose():
	"""Restart NVDA once no modal dialog of it is open: until then it refuses, and only its log says so.

	The export of the pipeline log, asked for in the same OK, shows its dialogs before the event queue
	runs this.
	"""
	if isModalMessageBoxActive():
		core.callLater(200, restartOnceDialogsClose)
	else:
		core.restart()


class SpeechEngineSettingsPanel(SettingsPanel):
	# Translators: Title of a setting dialog.
	title = _("Speech Engine")
	# It changes the normal configuration, whatever profile is active; the dialog's title says so.
	isGlobal = True
	# The user agreed to a restart for flags that are stored now; postSave carries it out.
	_restart = False

	def makeSettings(self, sizer):
		infoCtrl = wx.TextCtrl(
			self,
			value=_("Please select one or more speech engines to enable."),
			style=wx.TE_READONLY | wx.TE_MULTILINE | wx.TE_WORDWRAP | wx.BORDER_NONE,
		)
		infoCtrl.SetBackgroundColour(self.GetBackgroundColour())
		sizer.Add(infoCtrl, proportion=1, flag=wx.EXPAND)

		tooNew = [(eng.label, eng.needs_worldvoice) for eng in ENGINE_SPECS if eng.needs_worldvoice]
		notices = [
			engineNotice(tooNew, WORLDVOICE_VERSION),
			waitingNotice(WAITING_IMPORTS, WORLDVOICE_VERSION),
		]
		notice = "\n".join(filter(None, notices))
		if notice:
			# As in NVDA's own panels: it reads the description when the focus enters the panel.
			self.panelDescription = notice
			noticeText = wx.StaticText(self, label=notice)
			noticeText.Wrap(self.scaleSize(PANEL_DESCRIPTION_WIDTH))
			sizer.Add(noticeText, flag=wx.EXPAND)

		groupSizer = wx.StaticBoxSizer(
			wx.StaticBox(self, label=_("Select Speech Engines to Enable")),
			wx.VERTICAL,
		)
		sizer.Add(groupSizer, proportion=1, flag=wx.EXPAND)

		# An engine that cannot load gets no checkbox; its stored flag is left as it is.
		stored = engine_switches.stored()
		helper = guiHelper.BoxSizerHelper(self, sizer=groupSizer)
		self._checkBoxes: dict[str, wx.CheckBox] = {}
		for eng in available_engine_specs():
			checkBox = self._checkBoxes[eng.name] = helper.addItem(wx.CheckBox(self, label=eng.label))
			checkBox.SetValue(get_engine_enabled(eng.name, stored))

	def _storedEngines(self) -> set[str]:
		"""The engines stored as enabled now, which Apply may have changed since the panel opened.

		Hidden engines are left out, so one still enabled never prompts a restart.
		"""
		stored = engine_switches.stored()
		return {name for name in self._checkBoxes if get_engine_enabled(name, stored)}

	def isValid(self) -> bool:
		self.activeEngine = {name for name, checkBox in self._checkBoxes.items() if checkBox.IsChecked()}

		# With no engine available there is nothing to enable, and nothing is saved.
		if not self.activeEngine and self._checkBoxes:
			gui.messageBox(
				# Translators: The message displayed
				_("Changes to speech-engine settings can’t be saved because no speech engine is enabled."),
				# Translators: The title of the dialog
				_("No Speech Engine Enabled"),
				wx.OK | wx.ICON_WARNING,
				self,
			)
			return False
		if self.activeEngine != self._storedEngines():
			self.confirm = gui.messageBox(
				# Translators: The message displayed
				_(
					"To enable or disable the speech engine, NVDA needs to save your configuration and restart. Would you like to restart now?",
				),
				# Translators: The title of the dialog
				_("Speech Engine Change"),
				wx.YES | wx.NO | wx.CANCEL | wx.ICON_WARNING,
				self,
			)
			if self.confirm == wx.CANCEL:
				return False
		return True

	def onSave(self):
		if self.activeEngine != self._storedEngines() and storeSwitches(engine_switches, self._checkBoxes):
			self._restart = self.confirm == wx.YES

	def postSave(self):
		# Only now has every panel written its settings, so the saved configuration includes them all.
		if self._restart:
			self._restart = False
			gui.mainFrame.onSaveConfigurationCommand(None)
			queueHandler.queueFunction(queueHandler.eventQueue, restartOnceDialogsClose)
