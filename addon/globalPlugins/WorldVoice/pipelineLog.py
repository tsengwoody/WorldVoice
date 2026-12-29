"""Turning the speech pipeline log on and off, shared by the plugin and the log panel."""

from pathlib import Path

import addonHandler
import gui
import wx
from gui.message import displayDialogAsModal
from logHandler import log
from synthDrivers.WorldVoice.globalSwitches import log_switches
from synthDrivers.WorldVoice.pipeline.registry import pl

addonHandler.initTranslation()


class PipelineLogService:
	"""The log's main switch, which is the same in every configuration profile, and its export."""

	def __init__(self, switches=log_switches, exporter=None):
		self._switches = switches
		self._exporter = exporter or exportWithDialog

	@property
	def enabled(self) -> bool:
		return self._switches.is_on("enable")

	def enable(self) -> None:
		self._switches.store({"enable": True})

	def disable(self) -> None:
		self._switches.store({"enable": False})

	def export(self) -> None:
		try:
			self._exporter()
		except Exception:
			log.error("WorldVoice: exporting the pipeline log failed", exc_info=True)


def exportWithDialog(pipelineLogFile=None) -> None:
	"""Ask where to save the pipeline log, move it there and report the result.

	NVDA comes to the front for a dialog and gives the focus back only if the dialog has no parent, so
	none of them gets one.
	"""
	pipelineLogFile = pipelineLogFile or pl
	with wx.FileDialog(
		None,
		# Translators: The title of the Export pipeline log file window
		message=_("Export pipeline log files..."),
		defaultDir="",
		defaultFile="pipeline_log.csv",
		wildcard="csv files (*.csv)|*.csv",
		style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
	) as entryDialog:
		if displayDialogAsModal(entryDialog) != wx.ID_OK:
			return
		dst = Path(entryDialog.GetPath())

	try:
		pipelineLogFile.move_to(dst)
	except Exception as e:
		log.error(f"WorldVoice: cannot export the pipeline log to {dst}", exc_info=True)
		text, caption = _("Cannot export log to {}:\n{}").format(dst, e), _("Speech Pipeline Logging")
		icon = wx.ICON_ERROR
	else:
		text, caption = _("Log exported to:\n{}").format(dst), _("Success")
		icon = wx.ICON_INFORMATION
	gui.messageBox(text, caption, wx.OK | icon)


pipelineLogService = PipelineLogService()


def confirmEnable(*, allowCancel: bool) -> int:
	buttons = wx.YES | wx.NO | (wx.CANCEL if allowCancel else 0)
	return gui.messageBox(
		# Translators: The message displayed
		_(
			"Enabling logging of WorldVoice’s speech pipeline will reduce speech response speed. If you are not debugging, we recommend keeping it disabled. Would you like to enable it anyway?",
		),
		# Translators: The title of the dialog
		_("Speech Pipeline Logging"),
		buttons,
		gui.mainFrame,
	)


def askExport() -> bool:
	return (
		gui.messageBox(
			# Translators: The message displayed
			_(
				"Logging of WorldVoice’s speech pipeline has been disabled. Would you like to export the pipeline log now?",
			),
			# Translators: The title of the dialog
			_("Speech Pipeline Logging"),
			wx.YES | wx.NO,
			gui.mainFrame,
		)
		== wx.YES
	)


def askDisableOnStart() -> bool:
	return (
		gui.messageBox(
			# Translators: The message displayed
			_(
				"Logging of WorldVoice’s speech pipeline is enabled. This may reduce speech response speed. If you are not debugging, we recommend disabling it. Would you like to disable it now?",
			),
			# Translators: The title of the dialog
			_("Speech Pipeline Logging"),
			wx.YES | wx.NO,
			gui.mainFrame,
		)
		== wx.YES
	)
