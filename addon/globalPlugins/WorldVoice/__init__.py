import os

import addonHandler
import globalPluginHandler
import globalVars
import gui
import systemUtils
import ui
import wx
from logHandler import log
from scriptHandler import script
from synthDrivers.WorldVoice.engineRegistry import WORLDVOICE_VERSION, import_archive
from synthDrivers.WorldVoice.pipeline.sayAll import patch, unpatch
from synthDrivers.WorldVoice.pipeline.scope import pipeline_scope

from .dialog import WorldVoiceSettingsDialog
from .pipelineLog import askDisableOnStart, askExport, confirmEnable, pipelineLogService
from .utils import engineNotice

addonHandler.initTranslation()
ADDON_SUMMARY = addonHandler.getCodeAddon().manifest["summary"]


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	def __init__(self):
		super().__init__()
		self.submenuItem = None
		self.importing = False

		patch()
		pipeline_scope.attach_global()

		if globalVars.appArgs.secure:
			return

		self.createMenu()

		wx.CallAfter(self.checkLogRecord)

	def terminate(self):
		try:
			self.removeMenu()
		except RuntimeError:
			# wxPython raises RuntimeError for a menu whose C++ object is gone.
			pass

		unpatch()
		pipeline_scope.detach_global()

	def createMenu(self):
		self.submenuWorldVoice = wx.Menu()

		item = self.submenuWorldVoice.Append(wx.ID_ANY, _("&Settings"), _("Settings."))
		gui.mainFrame.sysTrayIcon.Bind(wx.EVT_MENU, self.popupSpeechSettingsDialog, item)
		item = self.submenuWorldVoice.Append(wx.ID_ANY, _("&File Import"), _("Import File."))
		gui.mainFrame.sysTrayIcon.Bind(wx.EVT_MENU, self.onFileImport, item)

		self.submenuItem = gui.mainFrame.sysTrayIcon.menu.Insert(
			2,
			wx.ID_ANY,
			_("WorldVoice"),
			self.submenuWorldVoice,
		)

	def removeMenu(self):
		if self.submenuItem is not None:
			try:
				gui.mainFrame.sysTrayIcon.menu.Remove(self.submenuItem)
			except (
				AttributeError
			):  # We can get this somehow from wx python when NVDA is shuttingdown, just ignore
				pass
			self.submenuItem.Destroy()

	def onFileImport(self, event):
		# Translators: Shown and read while File Import unpacks the chosen file, and read when File Import
		# is chosen again meanwhile.
		pleaseWait = _("Please wait while the file is imported.")
		if self.importing:
			ui.message(pleaseWait)
			return
		with wx.FileDialog(
			gui.mainFrame,
			message=_("Import file..."),
			wildcard="zip files (*.zip)|*.zip",
		) as entryDialog:
			if entryDialog.ShowModal() != wx.ID_OK:
				return
			coreZipPath = entryDialog.GetPath()

		try:
			tooNew = self._importInBackground(coreZipPath, pleaseWait)
		except Exception:
			log.exception(
				f"An unexpected error occurred while processing '{os.path.basename(coreZipPath)}'",
			)
			gui.messageBox(
				_("Import fail"),
				_("Import File"),
				wx.OK,
			)
			return
		if tooNew:
			# Translators: Follows the reason why a speech engine cannot be imported.
			advice = _("Nothing was imported. Import the file again after updating WorldVoice.")
			gui.messageBox(
				f"{engineNotice(tooNew, WORLDVOICE_VERSION)}\n{advice}",
				_("Import File"),
				wx.OK | wx.ICON_WARNING,
			)
		elif (
			gui.messageBox(
				# Translators: Asked after a file with speech engines or voices has been imported.
				_(
					"The file has been imported. The new files will be used after NVDA restarts; until then, nothing changes. Do you want to restart NVDA now?",
				),
				_("Import File"),
				wx.OK | wx.CANCEL | wx.ICON_WARNING,
			)
			== wx.OK
		):
			import core
			import queueHandler

			queueHandler.queueFunction(queueHandler.eventQueue, core.restart)

	def _importInBackground(self, path, pleaseWait):
		"""import_archive(path) in a thread, while NVDA goes on speaking; its errors are raised here."""
		tooNew = []
		self.importing = True
		try:
			progress = gui.IndeterminateProgressDialog(gui.mainFrame, _("Import File"), pleaseWait)
			try:
				# NVDA 2024.1's ExecAndPump does not hand back what the function returns.
				systemUtils.ExecAndPump(lambda: tooNew.extend(import_archive(path)))
			finally:
				try:
					progress.done()
				except RuntimeError:
					# wxPython's error for a dialog that is gone: NVDA was told to exit during the import.
					pass
		finally:
			self.importing = False
		return tooNew

	def popupSpeechSettingsDialog(self, event):
		wx.CallAfter(gui.mainFrame.popupSettingsDialog, WorldVoiceSettingsDialog)

	@script(
		description=_("popup speech settings dialog"),
		category=ADDON_SUMMARY,
	)
	def script_popupSpeechSettingsDialog(self, gesture):
		self.popupSpeechSettingsDialog(None)

	@script(
		description=_("switch log record"),
		category=ADDON_SUMMARY,
	)
	def script_switchLogRecord(self, gesture):
		if not pipelineLogService.enabled:
			wx.CallAfter(self.enableLogRecord)
		else:
			wx.CallAfter(self.disableLogRecord)

	def checkLogRecord(self):
		if pipelineLogService.enabled and askDisableOnStart():
			pipelineLogService.disable()
			pipelineLogService.export()

	def enableLogRecord(self):
		if confirmEnable(allowCancel=False) == wx.YES:
			pipelineLogService.enable()
			ui.message(_("turn on WorldVoice`s log record"))

	def disableLogRecord(self):
		pipelineLogService.disable()
		if askExport():
			pipelineLogService.export()
		ui.message(_("turn off WorldVoice`s log record"))
