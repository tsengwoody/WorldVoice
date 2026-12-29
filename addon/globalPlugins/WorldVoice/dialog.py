"""The WorldVoice settings dialog and the panels it offers."""

import builtins

import addonHandler
import config
from gui.settingsDialogs import MultiCategorySettingsDialog
from synthDrivers.WorldVoice.pipeline.context import worldvoice_synth

from .panels.detection import UnicodeDetectionSettingsPanel
from .panels.engine import SpeechEngineSettingsPanel
from .panels.log import LogSettingsPanel
from .panels.pipeline import SpeechPipelinePanel
from .panels.role import SpeechRoleSettingsPanel

addonHandler.initTranslation()


class WorldVoiceSettingsDialog(MultiCategorySettingsDialog):
	dialogTitle = _("Settings")
	INITIAL_SIZE = (1000, 480)
	MIN_SIZE = (470, 240)

	def __init__(self, parent):
		if worldvoice_synth() is not None:
			self.categoryClasses = [
				SpeechPipelinePanel,
				SpeechRoleSettingsPanel,
				SpeechEngineSettingsPanel,
				UnicodeDetectionSettingsPanel,
				LogSettingsPanel,
			]
		else:
			self.categoryClasses = [
				SpeechPipelinePanel,
				SpeechEngineSettingsPanel,
				LogSettingsPanel,
			]
		super().__init__(parent)  # 這時父類別會讀取 self.categoryClasses

	def makeSettings(self, settingsSizer):
		# Here and at each change of category, as in NVDA's own settings dialog.
		super().makeSettings(settingsSizer)
		self._showTitle()

	def onCategoryChange(self, evt):
		super().onCategoryChange(evt)
		if not evt.Skipped:
			self._showTitle()

	def _showTitle(self) -> None:
		"""Name the category and the configuration that its changes go to, in NVDA's form."""
		# The add-on's _ knows only the add-on's strings. The normal configuration must have the name that
		# NVDA's own dialogs give it, so that comes from NVDA's _, under another name because the
		# add-on's catalogs shall not ask translators for it.
		translatedByNvda = builtins._
		profile = None if getattr(self.currentCategory, "isGlobal", False) else config.conf.profiles[-1].name
		configuration = profile or translatedByNvda("normal configuration")
		title = f"{self.dialogTitle}: {self.currentCategory.title} ({configuration})"
		# Translators: The title of the WorldVoice settings dialog. %s is "Settings", the category and the
		# configuration, for example "Settings: Speech Engine (normal configuration)".
		self.SetTitle(_("WorldVoice - %s") % title)
