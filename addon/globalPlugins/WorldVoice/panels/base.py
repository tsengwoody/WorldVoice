"""Shared parts of the WorldVoice settings panels."""

from collections.abc import Mapping

import addonHandler
import tones
import wx
from logHandler import log
from synthDrivers.WorldVoice.globalSwitches import GlobalSwitches

addonHandler.initTranslation()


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
