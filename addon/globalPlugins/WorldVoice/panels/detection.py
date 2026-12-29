"""The Unicode Detection panel: what shared characters take after a switch, and the language assumed
for each script of the detection table."""

import addonHandler
import wx
from gui import guiHelper
from gui.settingsDialogs import SettingsPanel
from synthDrivers.WorldVoice.languageDetection.scriptLanguages import (
	DETECTION_SCRIPTS,
	SCRIPT_LANGUAGES,
	SHARED_CHARACTERS_MODES,
)
from synthDrivers.WorldVoice.languageDetection.settings import detection_settings
from synthDrivers.WorldVoice.pipeline.context import worldvoice_synth

from .base import notWorldVoiceNotice

addonHandler.initTranslation()


class UnicodeDetectionSettingsPanel(SettingsPanel):
	title = _("Unicode Detection")

	def makeSettings(self, sizer):
		self.disable = False
		synth = worldvoice_synth()
		if synth is None:
			notWorldVoiceNotice(self, sizer)
			self.disable = True
			return

		self._manager = synth.voiceManager

		self.localesToNames = self._manager.locales_to_names_map
		self._locales = self._manager.languages
		self._detection = detection_settings.get()

		settingsSizerHelper = guiHelper.BoxSizerHelper(self, sizer=sizer)

		# First and always enabled: it applies whatever voices are installed. Labels in
		# SHARED_CHARACTERS_MODES order.
		sharedCharactersLabels = [
			# Translators: A choice of what a character of a script several languages share takes after
			# language detection switched to another language that can also read it: it stays in that
			# language, as the text around it.
			_("Follow surrounding text language"),
			# Translators: A choice of what a character of a script several languages share takes after
			# language detection switched to another language: the main language (the language the
			# document marks or the main voice's language) when it can read the character, otherwise
			# the language chosen below as assumed for its script.
			_("Follow main language"),
		]
		self._sharedCharactersChoice = settingsSizerHelper.addLabeledControl(
			# Translators: Label of the choice of what a character of a script several languages share
			# (such as a Han character after Japanese kana) takes when language detection has switched
			# to a language that can also read it.
			_("When a switched language can also read the next characters:"),
			wx.Choice,
			choices=sharedCharactersLabels,
		)
		self._sharedCharactersChoice.Select(
			SHARED_CHARACTERS_MODES.index(self._detection.shared_characters_mode),
		)

		# One choice per script of the table, in its order; the labels are this panel's own.
		labels = self._script_labels()
		self._scriptChoices = {
			detectionScript.script: self._addScriptChoice(
				settingsSizerHelper,
				detectionScript.script,
				labels[detectionScript.script],
			)
			for detectionScript in DETECTION_SCRIPTS
		}

		detectLanguageTimingLabel = [
			_("Before NVDA processes speech commands"),
			_("After NVDA processes speech commands"),
		]
		self._DetectLanguageTimingValue = ["before", "after"]
		self._DLTChoice = settingsSizerHelper.addLabeledControl(
			_("Language detection timing:"),
			wx.Choice,
			choices=detectLanguageTimingLabel,
		)
		self._DetectLanguageTiming = self._detection.timing
		try:
			self._DLTChoice.Select(self._DetectLanguageTimingValue.index(self._DetectLanguageTiming))
		except ValueError:
			self._DLTChoice.Select(0)
		self._shown = self._selected()

	def _script_labels(self):
		return {
			# Translators: Label of the choice of the language assumed for Latin letters.
			"Latin": _("Language assumed for latin characters:"),
			# Translators: Label of the choice of the language assumed for Han characters (CJK ideographs).
			"Han": _("Language assumed for CJK characters:"),
			# Translators: Label of the choice of the language assumed for Arabic letters.
			"Arabic": _("Language assumed for arabic characters:"),
			# Translators: Label of the choice of the language assumed for Cyrillic letters.
			"Cyrillic": _("Language assumed for cyrillic characters:"),
			# Translators: Label of the choice of the language assumed for Devanagari letters.
			"Devanagari": _("Language assumed for devanagari characters:"),
		}

	def _addScriptChoice(self, helper, script, label):
		"""A choice of the available two-letter languages written in script, and of the stored one."""
		candidates = set(SCRIPT_LANGUAGES[script])
		offered = candidates & {locale for locale in self._locales if len(locale) == 2}
		stored = self._detection.script_language[script]
		# Without the stored language in the list, saving the panel would replace it unasked.
		locales = sorted(offered | {stored}) if offered else []
		names = [
			self.localesToNames[locale] if locale in offered else self._manager.catalog.readable_name(locale)
			for locale in locales
		]
		choice = helper.addLabeledControl(label, wx.Choice, choices=names)
		if locales:
			choice.Select(locales.index(stored))
		else:
			choice.Disable()
		return choice, locales

	def _selected(self):
		"""The values the choices show: the language of each script with a choice, the timing, the mode."""
		return (
			{
				script: locales[choice.GetCurrentSelection()]
				for script, (choice, locales) in self._scriptChoices.items()
				if choice.IsEnabled()
			},
			self._DetectLanguageTimingValue[self._DLTChoice.GetCurrentSelection()],
			SHARED_CHARACTERS_MODES[self._sharedCharactersChoice.GetCurrentSelection()],
		)

	def onSave(self):
		"""Store what the user changed, whatever synthesizer speaks now.

		Only that: another configuration profile may be active by now, and the other choices still show
		the values of the former one.
		"""
		if self.disable:
			return
		selected = languages, timing, mode = self._selected()
		shownLanguages, shownTiming, shownMode = self._shown
		# The driver reads these settings for each utterance, so nothing has to be told about the change.
		detection_settings.update(
			script_language={
				script: language
				for script, language in languages.items()
				if language != shownLanguages[script]
			},
			timing=timing if timing != shownTiming else None,
			shared_characters_mode=mode if mode != shownMode else None,
		)
		self._shown = selected
