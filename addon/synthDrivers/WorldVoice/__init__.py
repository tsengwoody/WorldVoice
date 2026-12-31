from collections import OrderedDict
from typing import Any

import addonHandler
import config
import extensionPoints
import gui
import languageHandler
import speech
import versionInfo
from autoSettingsUtils.driverSetting import BooleanDriverSetting, DriverSetting, NumericDriverSetting
from autoSettingsUtils.utils import StringParameterInfo
from logHandler import log as nvdaLog
from speech.commands import (
	BreakCommand,
	CharacterModeCommand,
	IndexCommand,
	LangChangeCommand,
	PitchCommand,
	RateCommand,
	VolumeCommand,
)
from speech.extensions import filter_speechSequence
from synthDriverHandler import (
	SynthDriver as BaseSynthDriver,
	changeVoice,
	getSynth,
	synthDoneSpeaking,
	synthIndexReached,
)

from .bridge.commands import isSilent, normalizeNvdaCommands
from .bridge.completionPolicies import CompletionPolicy
from .bridge.indexLedger import IndexLedger
from .bridge.nvdaEvents import NvdaEventBridge
from .bringup import Teardown, patch_attribute, timed
from .characterLookups import patchCharacterLookups
from .confspec import installConfspec
from .engineRegistry import ready_engine_classes
from .globalSwitches import completion_switches, engine_switches, report_profile_switches
from .languageDetection.detector import LanguageDetector
from .languageDetection.settings import detection_settings
from .locales import USUAL_LANGUAGES, primary_language
from .numberLanguage import FOLLOW
from .pipeline import originalSpeech
from .pipeline.breaks import is_internal_break
from .pipeline.context import GENERIC_CONTEXT, SpeechContext
from .pipeline.languageCommands import (
	deduplicate_language_command,
	inject_langchange_reorder,
	lang_cmd_to_voice,
)
from .pipeline.numberStages import detect_with_number_language
from .pipeline.scope import pipeline_scope
from .pipeline.settings import (
	NUMBER_LANGUAGE_CHOICES,
	NUMBER_MODE_CHOICES,
	PIPELINE_SETTINGS,
	pipeline_settings,
)
from .pipeline.spelling import spelling_parts
from .runtime.requestBuilder import queue_speech_sequence
from .runtime.scheduler import TaskManager
from .runtime.voiceSettings import VoiceSettingsStore
from .ui.voicePanel import WorldVoiceVoiceSettingsPanel
from .voices.manager import VoiceManager
from .voices.numberLanguageChoice import NumberLanguageChoice
from .voices.settingsRepository import ConfigVoiceSettingsRepository

_: Any

addonHandler.initTranslation()

installConfspec(config.conf)

WVStart = extensionPoints.Action()
WVEnd = extensionPoints.Action()


class SynthDriver(BaseSynthDriver):
	name = "WorldVoice"
	description = "WorldVoice"
	supportedCommands = {  # noqa: RUF012
		IndexCommand,
		CharacterModeCommand,
		LangChangeCommand,
		BreakCommand,
		PitchCommand,
		RateCommand,
		VolumeCommand,
	}
	supportedNotifications = {synthIndexReached, synthDoneSpeaking}  # noqa: RUF012

	@classmethod
	def check(cls):
		return True

	@staticmethod
	def _pipelineDriverSetting(spec):
		# An ordering-only entry (number language) is stored by NVDA; the others in the pipeline section.
		options = {
			"availableInSettingsRing": spec.ring,
			"defaultVal": spec.default,
			"useConfig": not spec.pipeline_config,
		}
		if spec.display_name is not None:
			options["displayName"] = spec.display_name
		if spec.kind is bool:
			return BooleanDriverSetting(spec.driver_id, spec.label, **options)
		if spec.kind is int:
			return NumericDriverSetting(
				spec.driver_id,
				spec.label,
				minVal=spec.min_value,
				maxVal=spec.max_value,
				minStep=spec.min_step,
				**options,
			)
		return DriverSetting(spec.driver_id, spec.label, **options)

	@staticmethod
	def _engineSetting():
		"""The speech engine whose voices availableVoices lists; it follows the voice, so nothing stores it."""
		return DriverSetting(
			"engine",
			# Translators: Label for a setting in voice settings dialog, right above Voice: the speech engine
			# whose voices the Voice list and the settings ring offer. Choosing one switches to a voice of
			# that engine. Kept short like NVDA's own Voice and Variant labels.
			_("&Engine"),
			availableInSettingsRing=False,
			useConfig=False,
		)

	def _driverSettings(self, capabilities):
		"""The synth settings; ``capabilities`` None lists every optional voice setting."""
		settings = [
			SynthDriver._engineSetting(),
			SynthDriver.VoiceSetting(),
			SynthDriver.VariantSetting(),
			SynthDriver.RateSetting(),
		]
		if capabilities is None or "rateBoost" in capabilities:
			settings.append(SynthDriver.RateBoostSetting())
		settings.append(SynthDriver.PitchSetting())
		if capabilities is None or "inflection" in capabilities:
			settings.append(SynthDriver.InflectionSetting())
		settings.append(SynthDriver.VolumeSetting())
		settings.append(
			BooleanDriverSetting(
				"uwv",
				_("Detect language based on Unicode characters"),
				availableInSettingsRing=True,
				defaultVal=True,
				displayName=_("Detect language based on Unicode characters"),
			),
		)
		for spec in PIPELINE_SETTINGS:
			if spec.driver_id is None:
				continue
			settings.append(self._pipelineDriverSetting(spec))
		return settings

	@property
	def supportedSettings(self):
		capabilities = self._voiceManager.get_voice_capabilities(self._voiceManager.default_voice_name)
		return self._driverSettings(capabilities.settings)

	@property
	def allSupportedSettings(self):
		return self._driverSettings(None)

	def _get_initialSettingsRingSetting(self):
		# NVDA's answer is rate's index in supportedSettings (synthDriverHandler.py:417-429), but the
		# ring indexes its own list, which skips the engine setting; count in the ring's list.
		ring = [setting for setting in self.supportedSettings if setting.availableInSettingsRing]
		for index, setting in enumerate(ring):
			if setting.id == "rate":
				return index
		return 0 if ring else None

	_TEARDOWN_ORDER = (
		"task manager shutdown",
		"language detection unregister",
		"pipeline cleanup",
		"voice settings panel restore",
		"character lookups restore",
		"spelling function restore",
		"event bridge close",
		"pipeline settings unsubscribe",
		"voice manager terminate",
		"index ledger close",
		"end notification",
	)

	def __init__(self):
		self._terminated = False
		self._terminateCommit = True
		self._numberLanguageChoice = None
		self._realSpellingFunc = None
		self._taskManager = None
		self._voiceManager = None
		self._eventBridge = None
		self._settingsStore = None
		self._indexLedger = None
		self._teardown = Teardown(self._TEARDOWN_ORDER, nvdaLog)
		try:
			self._initialize()
		except BaseException:
			# Release acquired resources even on KeyboardInterrupt, then re-raise.
			self.terminate(commit=False)
			raise

	def _initialize(self):
		with timed(nvdaLog, "total"):
			with timed(nvdaLog, "WVStart.notify"):
				self._teardown.add("end notification", WVEnd.notify)
				WVStart.notify()

			with timed(nvdaLog, "voice settings panel patch"):
				self._teardown.add(
					"voice settings panel restore",
					patch_attribute(gui.settingsDialogs, "VoiceSettingsPanel", WorldVoiceVoiceSettingsPanel),
				)

			with timed(nvdaLog, "TaskManager"):
				self._settingsStore = VoiceSettingsStore(
					ConfigVoiceSettingsRepository(lambda: config.conf, logger=nvdaLog),
				)
				# One ledger spans every binding of a live core in this runtime. A core
				# handed to a new runtime must first close, or retain its original ledger.
				self._indexLedger = IndexLedger()
				self._teardown.add("index ledger close", self._indexLedger.close)
				self._eventBridge = NvdaEventBridge(
					self,
					doneEvent=synthDoneSpeaking,
					indexEvent=synthIndexReached,
					getSynth=getSynth,
					indexLedger=self._indexLedger,
				)
				self._teardown.add("event bridge close", self._eventBridge.close)
				tasks = self._taskManager = TaskManager(output=self._eventBridge, logger=nvdaLog)

				def shutdownTasks():
					# The voice manager comes later, so it may not exist yet.
					manager = self._voiceManager
					tasks.shutdown(manager.playback_ports if manager is not None else ())

				self._teardown.add("task manager shutdown", shutdownTasks)
				self._eventBridge.start(tasks.on_event, batchHandler=tasks.on_events)

			report_profile_switches()
			with timed(nvdaLog, "VoiceManager"):
				self._completionPolicy = CompletionPolicy(
					nvdaVersion=versionInfo.version,
					logger=nvdaLog,
					forceUnverifiedDrain=not completion_switches.is_on("legacyDone"),
				)
				self._voiceManager = VoiceManager(
					task_manager=self._taskManager,
					settings=self._settingsStore,
					bridge=self._eventBridge,
					index_ledger=self._indexLedger,
					completion_for=self._completionPolicy.select,
					engine_classes=ready_engine_classes(engine_switches.stored()),
					conf_provider=lambda: config.conf,
					get_language=languageHandler.getLanguage,
					get_windows_language=languageHandler.getWindowsLanguage,
				)
				manager = self._voiceManager
				self._teardown.add(
					"voice manager terminate",
					lambda: manager.terminate(commit=self._terminateCommit),
				)
				self._numberLanguageChoice = NumberLanguageChoice(manager)

			self._applyPipelineSettings(pipeline_settings.get())
			pipeline_settings.subscribe(self._applyPipelineSettings)
			self._teardown.add(
				"pipeline settings unsubscribe",
				lambda: pipeline_settings.unsubscribe(self._applyPipelineSettings),
			)

			with timed(nvdaLog, "speakSpelling patch"):
				self._patchSpelling()

			with timed(nvdaLog, "LanguageDetector"):
				self._languageDetector = LanguageDetector(
					list(self._voiceManager.all_languages),
					settings=detection_settings,
					language=lambda: self.language,
					number_language=self._numberLanguage,
					is_internal_break=is_internal_break,
				)
				self._teardown.add(
					"language detection unregister",
					lambda: filter_speechSequence.unregister(self._detectBeforeNvda),
				)
				# It stays registered until the synth ends and decides at each call whether to detect. The
				# pipeline runs before it: registered below, or earlier for all synths, it goes to the front.
				filter_speechSequence.register(self._detectBeforeNvda)

			# After the detector it asks.
			with timed(nvdaLog, "character lookups patch"):
				self._teardown.add(
					"character lookups restore",
					patchCharacterLookups(self._characterLocale),
				)

			self._voice = None

			# Stages see a fully built synth: voices and the number language exist.
			with timed(nvdaLog, "pipeline register"):
				self._teardown.add("pipeline cleanup", pipeline_scope.worldvoice_ended)
				pipeline_scope.worldvoice_started()

	def _patchSpelling(self):
		"""Replace NVDA's speakSpelling under both of its names, until the synth ends.

		speech.speech calls it for lines, words and typed characters; the commands that spell a title,
		the focus, the selection and so on call the name the speech package offers.
		"""
		self._realSpellingFunc = speech.speech.speakSpelling
		patched = self.patchedSpeakSpelling
		restores = []

		def restore():
			for restoreOne in restores:
				restoreOne()

		# First, so a second patch that fails leaves nothing patched.
		self._teardown.add("spelling function restore", restore)
		restores.append(patch_attribute(speech.speech, "speakSpelling", patched))
		# Another add-on's function under the package name stays: ours would bypass it or be called by it.
		if speech.speakSpelling is self._realSpellingFunc:
			restores.append(patch_attribute(speech, "speakSpelling", patched))

	def terminate(self, *, commit=True):
		if self._terminated:
			return
		self._terminated = True
		self._terminateCommit = commit
		try:
			self._teardown.run()
		finally:
			self._taskManager = self._eventBridge = self._voiceManager = self._indexLedger = None
			self._numberLanguageChoice = None

	# Whether setting a voice parameter also stores it; not while a configuration is being loaded.
	_storesVoiceParameters = True

	def loadSettings(self, onlyChanged=False):
		"""Take the settings of the active configuration, storing none of them.

		NVDA calls this at start, when no voice is set yet, and on a profile switch, with onlyChanged:
		storing a value then would copy it into the profile. The Voice panel's Cancel is the third
		caller. The values tried there are stored already, so restoring the old ones stores them too.
		Cancel does not read the voices again: the main voice speaks with NVDA's values, and going
		back to its own first would make every difference look like a value the user tried. Nor does
		it adopt values, which would take edits pending in an open Speech Role panel for stored ones.
		"""
		manager = self._voiceManager
		cancelling = not onlyChanged and self._voice is not None
		if not cancelling:
			# First, so NVDA compares with this configuration's values, not the previous one's.
			manager.reload()
		self._storesVoiceParameters = cancelling
		try:
			super().loadSettings(onlyChanged)
		finally:
			self._storesVoiceParameters = True
			# Pipeline settings are not NVDA driver config; re-read them for this profile.
			self._applyPipelineSettings(pipeline_settings.get())
			if not cancelling:
				manager.adopt_loaded_parameters()

	def _applyPipelineSettings(self, settings):
		manager = self._voiceManager
		if manager is not None:
			manager.waitfactor = min(settings.global_factor_units, 9)

	def speak(self, speechSequence):
		if self._terminated:
			return
		if self.uwv and self._detectLanguageTiming() == "after":
			speechSequence = self._detectLanguages(speechSequence)

		ctx = self.speechContext()
		speechSequence = inject_langchange_reorder(speechSequence)
		speechSequence = deduplicate_language_command(speechSequence, ctx)
		speechSequence = lang_cmd_to_voice(speechSequence, ctx)

		queue_speech_sequence(
			self._taskManager,
			normalizeNvdaCommands(speechSequence),
			self._voiceManager.default_voice_name,
			self._voiceManager.resolve_playback,
			is_silent=isSilent,
		)

	def _detectLanguages(self, speechSequence):
		# The number language decides the digits: the pipeline wraps each number for detection,
		# wherever detection runs (before NVDA's processing as a filter, or after it in speak).
		return detect_with_number_language(
			speechSequence,
			self._languageDetector.add_detected_language_commands,
			self.speechContext(),
		)

	def patchedSpeakSpelling(self, text, locale=None, useCharacterDescriptions=False, priority=None):
		# NVDA says "blank" for a text that is empty or None; detection has no part to give for it.
		if text and self.uwv and config.conf["speech"]["trustVoiceLanguage"]:
			# NVDA's own rule for blanks at the end (getSpellingSpeech). It sees only the parts, and would
			# name the blanks when they are a part of their own.
			if not text.isspace():
				text = text.rstrip()
			for part, loc in self._spellingParts(text, locale):
				self._realSpellingFunc(part, loc, useCharacterDescriptions, priority=priority)
		else:
			self._realSpellingFunc(text, locale, useCharacterDescriptions, priority=priority)

	def _spellingParts(self, text, locale):
		"""text in parts by detection, with the locale NVDA spells each part in."""
		detected = self._languageDetector.process_for_spelling(text, locale)
		given = self.language if locale is None else locale
		return spelling_parts(detected, given, self.speechContext())

	def _characterLocale(self, character, locale):
		"""The locale spelling uses for character, where NVDA looks it up without spelling it.

		locale, which NVDA would use (None is the main language), without detection or when that does not
		change it. NVDA may ask before the first load, when uwv is missing, as in _detectBeforeNvda.
		"""
		if self._terminated or not getattr(self, "uwv", False):
			return locale
		if not character or not config.conf["speech"]["trustVoiceLanguage"]:
			return locale
		detected = next(detected for _part, detected in self._spellingParts(character, locale))
		return locale if detected == self.language and locale is None else detected

	def cancel(self):
		if self._terminated:
			return
		self._voiceManager.cancel()

	def pause(self, switch):
		if self._terminated:
			return
		self._taskManager.pause_current(switch)

	@property
	def voiceManager(self):
		"""The voice manager the settings panels read; None after terminate."""
		return self._voiceManager

	def speechContext(self) -> SpeechContext:
		manager = self._voiceManager
		if manager is None:
			return GENERIC_CONTEXT
		voice = manager.default_voice_instance
		return SpeechContext(
			supports_roles=True,
			language=self.language,
			number_language=self._numberLanguage(),
			default_voice_name=voice.name,
			default_voice_language=voice.language,
			voice_name_for_language=manager.get_voice_name_for_language,
			voice_locale_for_language=manager.get_voice_locale_for_language,
		)

	def _setVoiceParameter(self, name, value):
		instance = self._voiceManager.default_voice_instance
		setattr(instance, name, value)
		if not self._storesVoiceParameters:
			return
		instance.commit()
		if self._voiceManager.parameter_consistency.enabled:
			self._voiceManager.on_voice_parameter_consistent(instance)

	def _get_volume(self):
		return self._voiceManager.default_voice_instance.volume

	def _set_volume(self, value):
		self._setVoiceParameter("volume", value)

	def _get_rate(self):
		return self._voiceManager.default_voice_instance.rate

	def _set_rate(self, value):
		self._setVoiceParameter("rate", value)

	def _get_pitch(self):
		return self._voiceManager.default_voice_instance.pitch

	def _set_pitch(self, value):
		self._setVoiceParameter("pitch", value)

	def _get_inflection(self):
		return self._voiceManager.default_voice_instance.inflection

	def _set_inflection(self, value):
		self._setVoiceParameter("inflection", value)

	def _getAvailableVoices(self):
		return self._voiceManager.voice_infos_for_engine(self.engine)

	def _get_availableVoices(self):
		# NVDA's property keeps the first list for good (synthDriverHandler.py:274-277); this one
		# follows the current engine, so the Voice list and the settings ring offer only its voices.
		return self._getAvailableVoices()

	def _get_availableLanguages(self):
		# Every engine's languages: NVDA's languageIsSupported reads this, and other engines' voices
		# still speak their languages through the speech roles. So do texts marked with another code of
		# such a language: they get its role.
		languages = {info.language for info in self._voiceManager.voice_infos.values()}
		spoken = {primary_language(language) for language in languages}
		return languages | {code for code, usual in USUAL_LANGUAGES.items() if usual in spoken}

	def _get_availableEngines(self):
		return OrderedDict(
			(engine, StringParameterInfo(engine, engine)) for engine in self._voiceManager.engines
		)

	def _get_engine(self):
		return self._voiceManager.engine_of(self.voice)

	def _set_engine(self, value):
		if value == self.engine:
			return
		if value not in self.availableEngines:
			raise LookupError(value)
		# No stop, as in _set_voice: NVDA's panel cancels speech first. changeVoice also rebuilds the
		# settings ring for the new voice list and loads the new voice's dictionary.
		changeVoice(self, self._voiceManager.voice_name_for_engine(value, languageHandler.getLanguage()))

	def _get_voice(self):
		if self._voice is None:
			return self._voiceManager.initial_voice_name(languageHandler.getLanguage())
		return self._voiceManager.default_voice_name

	def _set_voice(self, voiceName):
		if voiceName != self._voiceManager.default_voice_name:
			# No stop: like NVDA's own drivers, speech already queued keeps its voice, and NVDA
			# cancels speech itself before an interactive voice change. A direct engine stop
			# would leave the scheduler waiting for a segment drain that never comes.
			# Raises LookupError for an unavailable voice, before the choice is recorded.
			self._voiceManager.default_voice_name = voiceName
		self._voice = voiceName

	def _get_availableVariants(self):
		values = OrderedDict([("default", StringParameterInfo("default", _("default")))])
		for item in self._voiceManager.get_voice_variants(self._voiceManager.default_voice_name):
			values[item["id"]] = StringParameterInfo(item["id"], item["name"])
		return values

	def _get_variant(self):
		"""The main voice's variant, or "default" when the voice has no variant of the stored name.

		NVDA may hand over a variant of another voice: a configuration profile's voice takes the variant
		of the normal configuration. The engines then speak with the default, and NVDA's settings ring
		raises an error for a value that availableVariants does not list.
		"""
		variant = self._voiceManager.default_voice_instance.variant
		if variant == "default":
			return variant
		offered = self._voiceManager.get_voice_variants(self._voiceManager.default_voice_name)
		return variant if any(item["id"] == variant for item in offered) else "default"

	def _set_variant(self, value):
		self._setVoiceParameter("variant", value)

	def _get_rateBoost(self):
		return self._voiceManager.default_voice_instance.rateBoost

	def _set_rateBoost(self, enable):
		self._setVoiceParameter("rateBoost", enable)

	def _get_uwv(self):
		return self._uwv

	def _set_uwv(self, value):
		self._uwv = value

	def _detectLanguageTiming(self):
		return detection_settings.get().timing

	def _detectBeforeNvda(self, speechSequence):
		"""The handler in NVDA's speech filter that detects languages before NVDA processes the text.

		speak detects them for the other timing. Both read uwv and the timing when they run, so one of
		them acts after any change of the settings, such as a profile switch.
		"""
		# Before the first load uwv has to be missing, not False: NVDA gives only a missing setting its
		# default.
		if getattr(self, "uwv", False) and self._detectLanguageTiming() == "before":
			detected = self._detectLanguages(speechSequence)
			originalSpeech.follow(speechSequence, detected)
			return detected
		return speechSequence

	def _get_availableNumlans(self):
		values = {value: StringParameterInfo(value, label) for value, label in NUMBER_LANGUAGE_CHOICES}
		for locale in self._numberLanguageChoice.listed_locales():
			values[locale] = StringParameterInfo(locale, self._numlanDisplayName(locale))
		return values

	def _get_numlan(self):
		return self._numberLanguageChoice.stored

	def _numberLanguage(self):
		"""The number language speech uses."""
		return self._numberLanguageChoice.spoken

	def _set_numlan(self, value):
		if not self._numberLanguageChoice.store(value):
			nvdaLog.debugWarning("WorldVoice: unknown number language %r, using %r", value, FOLLOW)

	def _get_availableNummods(self):
		return {value: StringParameterInfo(value, label) for value, label in NUMBER_MODE_CHOICES}

	def _numlanDisplayName(self, locale):
		# Settings-ring entries show the language description only.
		description = languageHandler.getLanguageDescription(locale)
		return f"{description}" if description else locale


class _PipelineSetting:
	"""A synth attribute stored only in the pipeline config, never in NVDA's speech config."""

	def __init__(self, key):
		self._key = key

	def __get__(self, synth, owner=None):
		if synth is None:
			return self
		return getattr(pipeline_settings.get(), self._key)

	def __set__(self, synth, value):
		pipeline_settings.update(**{self._key: value})


for _spec in PIPELINE_SETTINGS:
	# An ordering-only entry keeps the driver's own property (numlan).
	if _spec.driver_id is not None and _spec.pipeline_config:
		setattr(SynthDriver, _spec.driver_id, _PipelineSetting(_spec.key))
