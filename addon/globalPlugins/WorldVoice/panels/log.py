"""The Log Record panel: the speech pipeline log and a switch for each logged stage."""

import addonHandler
import wx
from gui import guiHelper
from gui.settingsDialogs import SettingsPanel
from synthDrivers.WorldVoice.globalSwitches import log_switches
from synthDrivers.WorldVoice.pipeline.registry import LOG_SWITCHES
from synthDrivers.WorldVoice.pipeline.settings import PIPELINE_SETTINGS

from ..pipelineLog import askExport, confirmEnable, pipelineLogService
from .base import storeSwitches

addonHandler.initTranslation()


# Labels of the log switches that have no pipeline setting of their own.
_STAGE_LOG_LABELS = {
	# Translators: Label for the pipeline log switch of a speech pipeline stage.
	"applySpeechDictionaries": _("Apply speech dictionaries"),
	# Translators: Label for the pipeline log switch of a speech pipeline stage.
	"speechViewer": _("Speech viewer"),
}
# One label per log switch, in LOG_SWITCHES order. A stage named after a pipeline setting uses that
# setting's name: its settings-ring name, else its label (tests keep "&" out of these).
_SETTING_NAMES = {spec.stored_key: spec.display_name or spec.label for spec in PIPELINE_SETTINGS}
_LOG_LABELS = {key: _SETTING_NAMES.get(key) or _STAGE_LOG_LABELS.get(key, key) for key in LOG_SWITCHES}


class LogSettingsPanel(SettingsPanel):
	# Translators: Title of a setting dialog.
	title = _("Log Record")
	# It changes the normal configuration, whatever profile is active; the dialog's title says so.
	isGlobal = True

	def makeSettings(self, sizer):
		self._enableCheckbox = wx.CheckBox(
			self,
			label=_("Enable logging of WorldVoice’s speech pipeline"),
		)
		sizer.Add(self._enableCheckbox, proportion=1, flag=wx.EXPAND)
		groupSizer = wx.StaticBoxSizer(
			wx.StaticBox(self, label=_("Select Speech Pipelines to Enable")),
			wx.VERTICAL,
		)
		sizer.Add(groupSizer, proportion=1, flag=wx.EXPAND)

		self.Bind(wx.EVT_CHECKBOX, self.onEnableCheckboxChange, self._enableCheckbox)
		self._enableCheckbox.SetValue(pipelineLogService.enabled)
		helper = guiHelper.BoxSizerHelper(self, sizer=groupSizer)
		self._checkBoxes: dict[str, wx.CheckBox] = {}
		for key in LOG_SWITCHES:
			checkBox = self._checkBoxes[key] = helper.addItem(wx.CheckBox(self, label=_LOG_LABELS[key]))
			checkBox.SetValue(log_switches.is_on(key))
		self.onEnableCheckboxChange(None)

	def onEnableCheckboxChange(self, event):
		self._enableStages(self._enableCheckbox.GetValue())

	def _enableStages(self, enabled: bool) -> None:
		for checkBox in self._checkBoxes.values():
			checkBox.Enable(enabled)

	def isValid(self) -> bool:
		if self._enableCheckbox.GetValue() and not pipelineLogService.enabled:
			answer = confirmEnable(allowCancel=True)
			if answer == wx.CANCEL:
				self._enableCheckbox.SetValue(False)
				self.onEnableCheckboxChange(None)
				return False
			if answer != wx.YES:
				# "No" keeps logging off; show that instead of a checked box.
				self._enableCheckbox.SetValue(False)
				self.onEnableCheckboxChange(None)
		return True

	def onSave(self):
		enabledBefore = pipelineLogService.enabled
		enabledAfter = self._enableCheckbox.GetValue()
		# Every switch is written on every save, so that a refused value is replaced too. isValid already
		# confirmed turning logging on, or unticked the box when it was declined.
		stored = storeSwitches(log_switches, {"enable": self._enableCheckbox, **self._checkBoxes})
		# The question waits for the user, so it comes last.
		if stored and enabledBefore and not enabledAfter and askExport():
			wx.CallAfter(pipelineLogService.export)
