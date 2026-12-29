"""Shared parts of the WorldVoice settings panels."""

from collections import OrderedDict
from collections.abc import Mapping

import addonHandler
import config
import tones
import wx
from gui import guiHelper
from gui.settingsDialogs import SettingsPanel
from logHandler import log
from synthDrivers.WorldVoice.globalSwitches import GlobalSwitches
from synthDrivers.WorldVoice.pipeline.settings import read_stored

addonHandler.initTranslation()


def _asBool(value):
	if isinstance(value, str):
		return value.lower() not in {"false", "0", ""}
	return bool(value)


class BaseSettingsPanel(SettingsPanel):
	# Translators: Title of a setting dialog.
	title = _("WorldVoice")
	settings = OrderedDict({})  # noqa: RUF012
	field = "WorldVoice"

	def makeSettings(self, settingsSizer):
		settingsSizerHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		for k, v in self.settings.items():
			setattr(
				self,
				k + "CheckBox",
				settingsSizerHelper.addItem(wx.CheckBox(self, label=v["label"])),
			)
			# A value NVDA refuses on read shows the default, so the panel still opens.
			value = read_stored(config.conf["WorldVoice"][self.field], k, v.get("default", False))
			getattr(self, k + "CheckBox").SetValue(_asBool(value))
		return settingsSizerHelper

	def onSave(self) -> None:
		self._writeSettings()

	def _writeSettings(self) -> bool:
		"""Write the panel's widgets to config; return False if any value could not be written.

		Every widget is read before anything is written, so a failed read leaves config untouched.
		"""
		try:
			values = {k: getattr(self, k + "CheckBox").IsChecked() for k in self.settings}
			for k, value in values.items():
				config.conf["WorldVoice"][self.field][k] = value
		except Exception:
			log.error("WorldVoice: failed to save %s settings", self.field, exc_info=True)
			tones.beep(100, 100)
			return False
		return True


def storeSwitches(switches: GlobalSwitches, checkBoxes: Mapping[str, wx.CheckBox]) -> bool:
	"""Store the state of each checkbox under its key; return False if that failed.

	Every box is read before anything is written, so a failed read leaves the configuration untouched.
	"""
	try:
		switches.store({key: checkBox.IsChecked() for key, checkBox in checkBoxes.items()})
	except Exception:
		log.error("WorldVoice: failed to save %s settings", switches.section, exc_info=True)
		tones.beep(100, 100)
		return False
	return True


def notWorldVoiceText() -> str:
	# Translators: Shown in place of a settings panel that needs WorldVoice as the speech synthesizer, and
	# in an error message when WorldVoice stopped being it while the panel was open.
	return _("Your current speech synthesizer is not WorldVoice.")


def notWorldVoiceNotice(panel, sizer):
	"""Show the read-only note that WorldVoice is not the synthesizer in a panel that needs it."""
	infoCtrl = wx.TextCtrl(
		panel,
		value=notWorldVoiceText(),
		style=wx.TE_READONLY | wx.TE_MULTILINE | wx.TE_WORDWRAP | wx.BORDER_NONE,
	)
	infoCtrl.SetBackgroundColour(panel.GetBackgroundColour())
	sizer.Add(infoCtrl, proportion=1, flag=wx.EXPAND)
