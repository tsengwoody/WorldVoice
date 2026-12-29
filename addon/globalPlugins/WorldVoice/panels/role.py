"""The Speech Role panel: the wx side of RolePanelPresenter."""

from functools import wraps

import addonHandler
import config
import synthDriverHandler
import wx
from gui import guiHelper
from gui.settingsDialogs import SettingsPanel
from logHandler import log
from synthDrivers.WorldVoice.pipeline.context import worldvoice_synth

from ..rolePresenter import RolePanelPresenter
from ..utils import guardErrors, reportError, showError
from .base import notWorldVoiceNotice, notWorldVoiceText

addonHandler.initTranslation()


def changesText() -> str:
	return _(
		# Translators: Shown when WorldVoice was restarted or an error occurred while the Speech Role panel
		# was open, so the panel was loaded again.
		"Changes made in the Speech Role panel since they were last applied may not have been saved. Check the settings, and make the changes again if needed.",
	)


def onRunningWorldVoice(*, navigates=False):
	"""Decorator for an event handler of the panel: it runs only on the WorldVoice that is running now.

	If that is no longer the one the panel edits, or if the handler fails, the panel loads itself again
	and the user is told. A handler that only navigates changes nothing, so the reload completes it.
	"""

	def decorator(handler):
		@wraps(handler)
		def wrapper(self, event):
			if not self._isCurrent():
				self._followWorldVoice(lost=not navigates)
				return
			try:
				handler(self, event)
			except Exception as error:
				log.error(f"Unhandled exception in {handler.__qualname__}", exc_info=True)
				edited = self._edited
				self._reload()
				# Last, so that the focus comes back from the message to a panel that works.
				reportError(error, changesText() if edited else None)

		return wrapper

	return decorator


class SpeechRoleSettingsPanel(SettingsPanel):
	"""Edits the roles and voice settings of the running WorldVoice.

	The dialog is not modal, and NVDA may end or rebuild WorldVoice while it is open, for example on a
	profile switch or an audio device change. The panel then loads itself again in the same controls.
	"""

	title = _("Speech Role")
	NO_SELECT = "no-select"

	# The voice manager the panel edits, and its one open edit; None while the panel shows nothing.
	_manager = None
	_presenter = None
	# Whether the user changed something since the last save, discard or reload.
	_edited = False
	# Why the last reload could not show the running WorldVoice, or None.
	_reloadError = None

	def makeSettings(self, sizer):
		self.disable = False
		synth = worldvoice_synth()
		if synth is None:
			notWorldVoiceNotice(self, sizer)
			self.disable = True
			return

		self.Bind(wx.EVT_WINDOW_DESTROY, self._onDestroy)

		settingsSizerHelper = guiHelper.BoxSizerHelper(self, sizer=sizer)
		helpLabel = wx.StaticText(
			self,
			label=_("Select a language, and then configure the voice to be used:"),
		)
		helpLabel.Wrap(self.GetSize()[0])
		settingsSizerHelper.addItem(helpLabel)
		self._localesChoice = settingsSizerHelper.addLabeledControl(
			_("Locale Name:"),
			wx.Choice,
			choices=[],
		)
		self.Bind(wx.EVT_CHOICE, self.onLocaleChanged, self._localesChoice)
		self._voicesChoice = settingsSizerHelper.addLabeledControl(_("Voice Name:"), wx.Choice, choices=[])
		self.Bind(wx.EVT_CHOICE, self.onVoiceChange, self._voicesChoice)
		self._variantsChoice = settingsSizerHelper.addLabeledControl(_("Variant:"), wx.Choice, choices=[])
		self.Bind(wx.EVT_CHOICE, self.onVariantChange, self._variantsChoice)

		self._rateSlider = settingsSizerHelper.addLabeledControl(
			_("&Rate:"),
			wx.Slider,
			value=50,
			minValue=0,
			maxValue=100,
			style=wx.SL_HORIZONTAL,
		)
		self.Bind(wx.EVT_SLIDER, self.onSpeechRateSliderScroll, self._rateSlider)

		self._rateBoostCheckBox = wx.CheckBox(
			self,
			label=_("Rate boost"),
		)
		settingsSizerHelper.addItem(self._rateBoostCheckBox)
		self.Bind(wx.EVT_CHECKBOX, self.onRateBoostChange, self._rateBoostCheckBox)

		self._pitchSlider = settingsSizerHelper.addLabeledControl(
			_("&Pitch:"),
			wx.Slider,
			value=50,
			minValue=0,
			maxValue=100,
			style=wx.SL_HORIZONTAL,
		)
		self.Bind(wx.EVT_SLIDER, self.onPitchSliderScroll, self._pitchSlider)

		self._inflectionSlider = settingsSizerHelper.addLabeledControl(
			_("I&nflection:"),
			wx.Slider,
			value=50,
			minValue=0,
			maxValue=100,
			style=wx.SL_HORIZONTAL,
		)
		self.Bind(wx.EVT_SLIDER, self.onInflectionSliderScroll, self._inflectionSlider)

		self._volumeSlider = settingsSizerHelper.addLabeledControl(
			_("V&olume:"),
			wx.Slider,
			value=50,
			minValue=0,
			maxValue=100,
			style=wx.SL_HORIZONTAL,
		)
		self.Bind(wx.EVT_SLIDER, self.onVolumeSliderScroll, self._volumeSlider)

		self._keepEngineConsistentCheckBox = wx.CheckBox(
			self,
			label=_("Keep main engine and locale engine consistent"),
		)
		settingsSizerHelper.addItem(self._keepEngineConsistentCheckBox)
		self.Bind(wx.EVT_CHECKBOX, self.onKeepEngineConsistentChange, self._keepEngineConsistentCheckBox)

		self._keepConsistentCheckBox = wx.CheckBox(
			self,
			label=_("Keep main speech role and locale speech role consistent"),
		)
		settingsSizerHelper.addItem(self._keepConsistentCheckBox)
		self.Bind(wx.EVT_CHECKBOX, self.onKeepVoiceConsistentChange, self._keepConsistentCheckBox)

		self._keepParameterConsistentCheckBox = wx.CheckBox(
			self,
			label=_("Keep parameter settings consistent between different speech roles"),
		)
		settingsSizerHelper.addItem(self._keepParameterConsistentCheckBox)
		self.Bind(
			wx.EVT_CHECKBOX,
			self.onKeepParameterConsistentChange,
			self._keepParameterConsistentCheckBox,
		)

		self._open(synth.voiceManager)

	def postInit(self):
		if self.disable:
			return

		if self._presenter is not None:
			self._updateVoicesSelection()
		self._localesChoice.SetFocus()

	def onPanelActivated(self):
		# WorldVoice may have come back while another category was shown. With changes to lose, or with
		# another synthesizer, the next action or OK reloads the panel and tells the user.
		if not self.disable and not self._edited and not self._isCurrent() and worldvoice_synth() is not None:
			# Before the panel is shown, so that the focus stays in the list of categories.
			self._reload()
		super().onPanelActivated()

	def _isCurrent(self) -> bool:
		"""Whether the panel edits the WorldVoice that is running now."""
		synth = worldvoice_synth()
		return self._manager is not None and synth is not None and synth.voiceManager is self._manager

	def _open(self, manager, locale=None):
		"""Start an edit of manager's settings and show them.

		locale is selected again. If it is None or gone, none is selected: selecting another one without
		telling the user could give a voice to the wrong language.
		"""
		self._manager = manager
		self._presenter = RolePanelPresenter(
			manager,
			speechSection=lambda: config.conf["speech"]["WorldVoice"],
			setMainVoice=self._setMainVoice,
		)
		self._showNothing()
		self._showLocales()
		if locale in self._locales:
			self._localesChoice.Select(self._locales.index(locale))
		self._keepEngineConsistentCheckBox.SetValue(self._presenter.keepEngine)
		self._keepConsistentCheckBox.SetValue(self._presenter.keepVoice)
		self._keepParameterConsistentCheckBox.SetValue(self._presenter.keepParameters)
		for control in self._alwaysUsable():
			control.Enable()
		self._updateVoicesSelection()

	def _closePresenter(self, *, discard=False):
		"""End the open edit, if there is one; with discard, undo what it previewed first."""
		presenter = self._presenter
		self._presenter = self._manager = None
		if presenter is None:
			return
		if discard:
			try:
				presenter.discard()
			except Exception:
				log.error("Failed to discard voice settings", exc_info=True)
		presenter.close()

	def _reload(self) -> bool:
		"""Show the settings of the WorldVoice running now, dropping every change that is not saved.

		Return False if there is none, or if it cannot be shown; the panel is then empty and disabled.
		"""
		locale = self._currentLocale()
		self._edited = False
		self._reloadError = None
		if self.IsShown():
			# First, because a control that is disabled below must not hold the focus.
			self._localesChoice.SetFocus()
		try:
			# A WorldVoice that has ended keeps nothing to undo. Its store and the new one's each allow
			# one open edit, so the old edit always ends before the next begins.
			self._closePresenter(discard=self._isCurrent())
			synth = worldvoice_synth()
			if synth is not None and synth.voiceManager is not None:
				self._open(synth.voiceManager, locale)
				return True
		except Exception as error:
			log.error("Failed to reload the Speech Role panel", exc_info=True)
			self._reloadError = error
			self._closePresenter()
		self._showNothing()
		return False

	def _followWorldVoice(self, *, lost: bool):
		"""Reload the panel after the WorldVoice it edits has ended, and tell the user what that means.

		lost: what the user just did is not carried out. Without that and without earlier changes, a
		panel that shows the new WorldVoice needs no message.
		"""
		edited = self._edited
		shown = self._reload()
		changes = changesText() if edited or (lost and shown) else None
		if self._reloadError is not None:
			reportError(self._reloadError, changes)
		elif not shown:
			showError(*filter(None, (notWorldVoiceText(), changes)))
		elif changes:
			showError(changes)

	def _alwaysUsable(self):
		"""The controls that do not depend on the selected voice, but for Locale Name."""
		return (
			self._voicesChoice,
			self._variantsChoice,
			self._keepEngineConsistentCheckBox,
			self._keepConsistentCheckBox,
			self._keepParameterConsistentCheckBox,
		)

	def _showNothing(self):
		"""Empty the lists and disable every control but Locale Name, which may hold the focus."""
		self._locales = []
		self._localesChoice.SetItems([])
		self._updateVoicesSelection()
		self._variantsChoice.SetItems([])
		self.sliderDisable()
		for control in self._alwaysUsable():
			control.Disable()

	def _showLocales(self):
		locales = self._presenter.locales()
		self._locales = [locale for locale, _name in locales]
		self._localesChoice.SetItems([name for _locale, name in locales])

	@staticmethod
	def _setMainVoice(name):
		current = worldvoice_synth()
		if current is not None:
			# NVDA's changeVoice: the settings ring and the voice dictionary follow the new voice.
			synthDriverHandler.changeVoice(current, name)
		config.conf["speech"]["WorldVoice"]["voice"] = name

	def _getSelectedVoiceName(self):
		index = self._voicesChoice.GetCurrentSelection()
		if index == wx.NOT_FOUND:
			return ""
		if index < 0 or index >= len(self._voiceNamesByChoiceIndex):
			return ""
		return self._voiceNamesByChoiceIndex[index]

	def _currentLocale(self):
		index = self._localesChoice.GetCurrentSelection()
		return self._locales[index] if 0 <= index < len(self._locales) else None

	def _updateVoicesSelection(self):
		locale = self._currentLocale()
		if locale is None:
			self._voiceNamesByChoiceIndex = []
			self._voicesChoice.SetItems([])
			return
		voices = self._presenter.voices(locale)
		self._voiceNamesByChoiceIndex = [""] + [name for name, _label in voices]
		self._voicesChoice.SetItems([self.NO_SELECT] + [label for _name, label in voices])
		try:
			self._voicesChoice.Select(
				self._voiceNamesByChoiceIndex.index(self._presenter.selectedVoice(locale)),
			)
		except ValueError:
			self._voicesChoice.Select(0)
		self._showVoice(self._getSelectedVoiceName())

	def _showVoice(self, voiceName):
		if voiceName:
			voiceInstance = self._presenter.voice(voiceName)
			self._rateSlider.SetValue(voiceInstance.rate)
			self._pitchSlider.SetValue(voiceInstance.pitch)
			self._volumeSlider.SetValue(voiceInstance.volume)
			self._inflectionSlider.SetValue(voiceInstance.inflection)
			self._rateBoostCheckBox.SetValue(voiceInstance.rateBoost)
		self._updateVariantsSelection()
		self.sliderDisable()
		self.sliderEnable()

	def _updateVariantsSelection(self):
		voiceName = self._getSelectedVoiceName()
		if not voiceName:
			self._variantsChoice.SetItems([])
			return
		variants = self._presenter.variants(voiceName)
		self._variantsChoice.SetItems(variants)
		try:
			self._variantsChoice.Select(variants.index(self._presenter.voice(voiceName).variant))
		except ValueError:
			self._variantsChoice.Select(0)

	@onRunningWorldVoice(navigates=True)
	def onLocaleChanged(self, event):
		self._updateVoicesSelection()

	@onRunningWorldVoice()
	def onVoiceChange(self, event):
		locale = self._currentLocale()
		if locale is None:
			return
		voiceName = self._getSelectedVoiceName()
		self._edited = True
		self._presenter.selectVoice(locale, voiceName)
		self._showVoice(voiceName)

	@onRunningWorldVoice()
	def onVariantChange(self, event):
		voiceName = self._getSelectedVoiceName()
		if voiceName:
			self._edited = True
			self._presenter.setVariant(voiceName, self._variantsChoice.GetStringSelection())

	@onRunningWorldVoice()
	def onKeepEngineConsistentChange(self, event):
		self._edited = True
		self._presenter.setEngineConsistency(self._keepEngineConsistentCheckBox.GetValue())
		self._showLocales()
		self._updateVoicesSelection()

	@onRunningWorldVoice()
	def onKeepVoiceConsistentChange(self, event):
		self._edited = True
		self._presenter.setVoiceConsistency(self._keepConsistentCheckBox.GetValue())

	@onRunningWorldVoice()
	def onKeepParameterConsistentChange(self, event):
		self._edited = True
		self._presenter.setParameterConsistency(self._keepParameterConsistentCheckBox.GetValue())
		self._showVoice(self._getSelectedVoiceName())

	def sliderEnable(self):
		voiceName = self._getSelectedVoiceName()
		if voiceName:
			supportedSettings = self._presenter.capabilities(voiceName)
			self._rateSlider.Enable()
			self._pitchSlider.Enable()
			self._volumeSlider.Enable()
			if "inflection" in supportedSettings:
				self._inflectionSlider.Enable()
			if "rateBoost" in supportedSettings:
				self._rateBoostCheckBox.Enable()

	def sliderDisable(self):
		self._rateSlider.Disable()
		self._pitchSlider.Disable()
		self._volumeSlider.Disable()
		self._inflectionSlider.Disable()
		self._rateBoostCheckBox.Disable()

	def _setParameter(self, parameter, value):
		voiceName = self._getSelectedVoiceName()
		if voiceName:
			self._edited = True
			self._presenter.setParameter(voiceName, parameter, value)

	@onRunningWorldVoice()
	def onSpeechRateSliderScroll(self, event):
		self._setParameter("rate", self._rateSlider.GetValue())

	@onRunningWorldVoice()
	def onPitchSliderScroll(self, event):
		self._setParameter("pitch", self._pitchSlider.GetValue())

	@onRunningWorldVoice()
	def onVolumeSliderScroll(self, event):
		self._setParameter("volume", self._volumeSlider.GetValue())

	@onRunningWorldVoice()
	def onInflectionSliderScroll(self, event):
		self._setParameter("inflection", self._inflectionSlider.GetValue())

	@onRunningWorldVoice()
	def onRateBoostChange(self, event):
		self._setParameter("rateBoost", self._rateBoostCheckBox.GetValue())

	@guardErrors(callback=lambda self: None)
	def onDiscard(self):
		if self.disable or self._presenter is None:
			return
		self._presenter.discard()
		self._edited = False

	def _onDestroy(self, event):
		# Child control destruction also bubbles through the panel.
		if event.GetEventObject() is self:
			self._closePresenter()
		event.Skip()

	def onSave(self):
		if self.disable:
			return
		if not self._isCurrent():
			if not self._edited:
				self._reload()  # So the panel is right after Apply.
				return
			log.warning("WorldVoice ended while the voice settings were open; role settings not saved")
			self._followWorldVoice(lost=True)
			# As below: the dialog stays open, for the user to check the settings.
			raise ValueError("WorldVoice voice settings were not saved: WorldVoice has ended")
		try:
			self._presenter.apply()
		except Exception as error:
			log.error("Failed to save voice settings", exc_info=True)
			reportError(error)
			# NVDA's settings dialog aborts the save and stays open only on ValueError.
			raise ValueError("WorldVoice voice settings were not saved") from error
		self._edited = False
