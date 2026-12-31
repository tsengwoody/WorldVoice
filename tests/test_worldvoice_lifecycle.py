import importlib
import sys
import types
from collections.abc import Callable, Mapping
from typing import Any

import pytest
from addon_loader import WORLDVOICE, load_definitions, load_source
from nvda_profiles import Profile, ProfiledConf
from nvda_stubs import ValidateError, is_boolean, worldvoice_conf
from worldvoice_harness import (
	init_policies,
	load_synth_class,
	load_voice_manager,
	number_language_choice_class,
)


def _bringup():
	module = load_source(None, "lifecycle_bringup", WORLDVOICE / "bringup.py", register=False)
	return {name: getattr(module, name) for name in ("Teardown", "timed", "patch_attribute")}


def _global_switches(config, log):
	"""The real switches and the report of those left in profiles, over config.conf."""
	switches = ["engine_switches", "log_switches", "completion_switches"]
	names = ["GlobalSwitches", *switches, "report_profile_switches"]
	namespace = {
		"config": config,
		"log": log,
		"ValidateError": ValidateError,
		"is_boolean": is_boolean,
		"Callable": Callable,
		"Mapping": Mapping,
		"Any": Any,
	}
	module = load_definitions(WORLDVOICE / "globalSwitches.py", names, namespace)
	return {name: module[name] for name in names[1:]}


def _character_lookups(behaviors, speech, bringup):
	names = ["_lookUp", "_CharacterProcessing", "_delayedDescription", "_replace", "patchCharacterLookups"]
	namespace = {
		"Callable": Callable,
		"NVDAObjects": types.SimpleNamespace(behaviors=behaviors),
		"patch_attribute": bringup["patch_attribute"],
		"queueHandler": types.SimpleNamespace(eventQueue=None, queueFunction=lambda queue, function: None),
		"speech": speech,
	}
	load_definitions(WORLDVOICE / "characterLookups.py", names, namespace)
	return {"patchCharacterLookups": namespace["patchCharacterLookups"]}


def _construction_environment(failure, changes, close_error=None):
	panel = object()
	spelling = object()
	settings_dialogs = types.SimpleNamespace(VoiceSettingsPanel=panel)
	speech_api = types.SimpleNamespace(speakSpelling=spelling, getSingleCharDescription=object())
	gui = types.SimpleNamespace(settingsDialogs=settings_dialogs)
	# NVDA's package offers its module's function under a second name.
	speech = types.SimpleNamespace(speech=speech_api, speakSpelling=spelling)
	behaviors = types.SimpleNamespace(characterProcessing=object())
	bringup = _bringup()
	detectors = []

	class TaskManager:
		def __init__(self, output=None, logger=None):
			changes.append("task started")

		def on_event(self, event):
			pass

		def on_events(self, supplier):
			pass

		def shutdown(self, playbacks=()):
			changes.append("task stopped")

	class VoiceManager:
		playback_ports = ()
		all_languages = ("en",)
		waitfactor = 0

		def __init__(
			self,
			task_manager,
			settings=None,
			bridge=None,
			*,
			index_ledger,
			completion_for,
			engine_classes,
			conf_provider,
			get_language,
			get_windows_language,
		):
			assert index_ledger is bridge.ledger
			assert callable(completion_for)
			assert engine_classes == {"A": object}
			assert conf_provider() is environment["config"].conf
			assert get_language() == "en"
			assert get_windows_language() == "en_US"
			if failure == "manager":
				raise RuntimeError("no voices")
			changes.append("engine started")

		def terminate(self, *, commit=True):
			# Only a failed construction discards unsaved voice settings.
			assert commit is (failure is None)
			changes.append("engine stopped")

	class Bridge:
		def __init__(self, *args, indexLedger, **kwargs):
			self.ledger = indexLedger

		def start(self, handler, *, batchHandler):
			assert handler.__self__ is batchHandler.__self__
			changes.append("bridge started")
			if failure == "bridge":
				raise RuntimeError("bridge failure")

		def close(self):
			changes.append("bridge stopped")
			if close_error is not None:
				raise close_error

	class Ledger:
		def close(self):
			changes.append("ledger stopped")

	class LanguageDetector:
		def __init__(self, languages, **providers):
			assert set(providers) == {"settings", "language", "number_language", "is_internal_break"}
			detectors.append(providers)
			if failure == "detector":
				raise RuntimeError("detector failure")
			changes.append("detector built")

		def add_detected_language_commands(self, sequence):
			return sequence

	class Action:
		def __init__(self, label):
			self.label = label

		def notify(self):
			changes.append(self.label)

	commands = {
		name: type(name, (), {})
		for name in (
			"IndexCommand",
			"CharacterModeCommand",
			"LangChangeCommand",
			"BreakCommand",
			"PitchCommand",
			"RateCommand",
			"VolumeCommand",
		)
	}

	def apply_pipeline():
		if failure == "pipeline":
			raise RuntimeError("pipeline failure")
		changes.append("pipeline started")

	def clear_pipeline():
		changes.append("pipeline stopped")

	repositories = []
	filter_changes = []
	completion_options = []

	def completion_policy(**options):
		completion_options.append(options)
		return types.SimpleNamespace(select=lambda voice_class, core: None)

	def change_filter(what, handler):
		changes.append(f"filter {what}")
		filter_changes.append((what, handler))

	class NVDASynthDriver:
		pass

	logged = []
	config = types.SimpleNamespace(conf=worldvoice_conf())
	engine_configs = []

	def ready_engine_classes(engine_config):
		engine_configs.append(dict(engine_config.items()))
		return {"A": object}

	def unavailable_synth():
		# NVDA's setSynth clears its current synth before constructing the next one.
		raise AssertionError("getSynth() is None while the synth is constructed")

	environment = {
		"BaseSynthDriver": NVDASynthDriver,
		"synthIndexReached": object(),
		"synthDoneSpeaking": object(),
		"WVStart": Action("start"),
		"WVEnd": Action("end"),
		"time": types.SimpleNamespace(perf_counter=lambda: 0),
		"nvdaLog": types.SimpleNamespace(
			debug=lambda *args: None,
			error=lambda *args, **kwargs: logged.append(args),
		),
		"pipeline_scope": types.SimpleNamespace(
			worldvoice_started=apply_pipeline,
			worldvoice_ended=clear_pipeline,
		),
		"pipeline_settings": types.SimpleNamespace(
			get=lambda: types.SimpleNamespace(global_factor_units=1),
			subscribe=lambda listener: changes.append("settings subscribed"),
			unsubscribe=lambda listener: changes.append("settings unsubscribed"),
		),
		"gui": gui,
		"WorldVoiceVoiceSettingsPanel": object(),
		"TaskManager": TaskManager,
		"VoiceManager": VoiceManager,
		"CompletionPolicy": completion_policy,
		"versionInfo": types.SimpleNamespace(version="test"),
		"ready_engine_classes": ready_engine_classes,
		**_global_switches(
			config,
			types.SimpleNamespace(
				info=lambda message: logged.append(("info", message)),
				debugWarning=lambda message: logged.append(("debugWarning", message)),
			),
		),
		"IndexLedger": Ledger,
		"NvdaEventBridge": Bridge,
		"ConfigVoiceSettingsRepository": lambda *args, **kwargs: (
			repositories.append((args, kwargs)) or object()
		),
		"VoiceSettingsStore": lambda repository: object(),
		"config": config,
		"getSynth": unavailable_synth,
		"languageHandler": types.SimpleNamespace(
			getLanguage=lambda: "en",
			getWindowsLanguage=lambda: "en_US",
		),
		"FOLLOW": "default",
		"MAIN": "main",
		"NumberLanguageChoice": number_language_choice_class(),
		"speech": speech,
		"filter_speechSequence": types.SimpleNamespace(
			register=lambda handler: change_filter("registered", handler),
			unregister=lambda handler: change_filter("unregistered", handler),
		),
		"LanguageDetector": LanguageDetector,
		"is_internal_break": lambda command: "pipeline check",
		"detection_settings": types.SimpleNamespace(),
		**bringup,
		**_character_lookups(behaviors, speech, bringup),
		**commands,
	}
	return types.SimpleNamespace(
		environment=environment,
		settings_dialogs=settings_dialogs,
		panel=panel,
		speech=speech,
		speech_api=speech_api,
		spelling=spelling,
		behaviors=behaviors,
		repositories=repositories,
		logged=logged,
		detectors=detectors,
		config=config,
		engine_configs=engine_configs,
		filter_changes=filter_changes,
		completion_options=completion_options,
	)


@pytest.mark.parametrize("failure", ["manager", "detector", "bridge"])
def test_failed_synth_construction_releases_acquired_resources(failure):
	changes = []
	built = _construction_environment(failure, changes)
	environment, settings_dialogs, panel = built.environment, built.settings_dialogs, built.panel
	speech_api, spelling = built.speech_api, built.spelling
	with pytest.raises(RuntimeError, match="no voices|detector failure|bridge failure"):
		load_synth_class(environment)()

	assert settings_dialogs.VoiceSettingsPanel is panel
	assert speech_api.speakSpelling is built.speech.speakSpelling is spelling
	assert "task stopped" in changes
	assert "bridge stopped" in changes
	assert changes.index("task stopped") < changes.index("bridge stopped")
	assert changes.index("bridge stopped") < changes.index("ledger stopped")
	if "engine stopped" in changes:
		assert changes.index("engine stopped") < changes.index("ledger stopped")
	# Stages register last, so a construction that failed earlier never started them.
	assert "pipeline started" not in changes and "pipeline stopped" not in changes
	assert changes.count("end") == 1
	assert changes.count("settings subscribed") == changes.count("settings unsubscribed")
	assert changes.count("filter registered") == changes.count("filter unregistered") == 0
	if failure == "detector":
		assert "engine stopped" in changes
		assert changes.index("bridge stopped") < changes.index("engine stopped")


def test_a_running_driver_replaces_the_panel_spelling_and_lookups_until_it_ends():
	changes = []
	built = _construction_environment(None, changes)
	nvda_descriptions = built.behaviors.characterProcessing
	nvda_delayed = built.speech_api.getSingleCharDescription
	driver = load_synth_class(built.environment)()
	assert built.behaviors.characterProcessing is not nvda_descriptions
	assert built.speech_api.getSingleCharDescription is not nvda_delayed
	assert built.settings_dialogs.VoiceSettingsPanel is built.environment["WorldVoiceVoiceSettingsPanel"]
	assert built.speech_api.speakSpelling == driver.patchedSpeakSpelling
	assert built.speech.speakSpelling is built.speech_api.speakSpelling
	assert driver._voiceManager.waitfactor == 1
	assert changes.count("pipeline started") == 1
	assert "pipeline stopped" not in changes
	driver.terminate()
	assert built.behaviors.characterProcessing is nvda_descriptions
	assert built.speech_api.getSingleCharDescription is nvda_delayed
	assert built.settings_dialogs.VoiceSettingsPanel is built.panel
	assert built.speech_api.speakSpelling is built.speech.speakSpelling is built.spelling
	assert changes.count("pipeline stopped") == 1


def test_a_package_spelling_function_of_another_add_on_is_left_alone():
	built = _construction_environment(None, [])
	foreign = built.speech.speakSpelling = object()
	driver = load_synth_class(built.environment)()
	assert built.speech.speakSpelling is foreign
	assert built.speech_api.speakSpelling == driver.patchedSpeakSpelling
	driver.terminate()
	assert built.speech.speakSpelling is foreign
	assert built.speech_api.speakSpelling is built.spelling


def test_a_package_that_refuses_the_spelling_patch_leaves_nothing_patched():
	built = _construction_environment(None, [])

	class Package:
		speech = built.speech_api
		speakSpelling = property(lambda self: built.spelling)

	built.environment["speech"] = Package()
	built.environment["VoiceManager"].terminate = lambda self, *, commit=True: None
	with pytest.raises(AttributeError, match="speakSpelling"):
		load_synth_class(built.environment)()
	assert built.speech_api.speakSpelling is built.spelling


def test_the_detection_filter_lives_from_construction_to_terminate():
	# The fake detection settings hold nothing to read, so the filter does not depend on them here.
	changes = []
	built = _construction_environment(None, changes)
	driver = load_synth_class(built.environment)()
	assert built.filter_changes == [("registered", driver._detectBeforeNvda)]
	# The stages, registered afterwards, move in front of it.
	assert (
		changes.index("detector built")
		< changes.index("filter registered")
		< changes.index("pipeline started")
	)
	driver.terminate()
	assert built.filter_changes[1:] == [("unregistered", driver._detectBeforeNvda)]


def test_a_construction_that_fails_later_removes_the_detection_filter():
	built = _construction_environment("pipeline", [])
	with pytest.raises(RuntimeError, match="pipeline failure"):
		load_synth_class(built.environment)()
	((first, registered), (last, unregistered)) = built.filter_changes
	assert (first, last) == ("registered", "unregistered") and registered == unregistered


def test_check_reports_the_driver_available():
	# NVDA lists only synths whose check() is true.
	assert load_synth_class(_construction_environment(None, []).environment).check() is True


def test_a_terminate_reached_during_teardown_keeps_the_first_commit():
	changes = []
	built = _construction_environment(None, changes)
	drivers = []
	bridge_class = built.environment["NvdaEventBridge"]

	class ReenteringBridge(bridge_class):
		def close(self):
			super().close()
			# The guard's only observable effect: a terminate reached from inside teardown must not
			# change how the first one ends (Teardown.run itself already runs each step once).
			drivers[0].terminate(commit=False)

	built.environment["NvdaEventBridge"] = ReenteringBridge
	driver = load_synth_class(built.environment)()
	drivers.append(driver)
	driver.terminate()
	after_first = list(changes)
	driver.terminate()
	assert changes == after_first
	for step in ("task stopped", "bridge stopped", "engine stopped", "ledger stopped", "end"):
		assert changes.count(step) == 1, step
	# The voice manager still saved (commit=True): its fake asserts the flag before it logs a stop.
	assert built.logged == []


def test_terminate_drops_the_number_language_choice():
	# Phase 40 review M1: the choice holds the voice manager, which terminate drops with the rest.
	driver = load_synth_class(_construction_environment(None, []).environment)()
	assert driver._numberLanguageChoice is not None
	driver.terminate()
	assert driver._voiceManager is None
	assert driver._numberLanguageChoice is None


def test_the_detector_reads_the_drivers_number_language():
	# Spelling follows the number language (phase 35 spec §5): the detector asks the driver each time.
	built = _construction_environment(None, [])
	driver = load_synth_class(built.environment)()
	(providers,) = built.detectors
	assert providers["number_language"]() == "default"
	driver._set_numlan("main")
	assert providers["number_language"]() == "main"


def test_the_detector_reads_through_the_pipelines_internal_breaks():
	# Spec fix/leading-punctuation-language D13: the driver hands the pipeline's check to the detector.
	built = _construction_environment(None, [])
	load_synth_class(built.environment)()
	(providers,) = built.detectors
	assert providers["is_internal_break"] is built.environment["is_internal_break"]


def test_the_driver_gives_the_voice_settings_repository_a_conf_provider_and_nvda_log():
	built = _construction_environment(None, [])
	load_synth_class(built.environment)()
	((args, kwargs),) = built.repositories
	(provider,) = args
	# NVDA's log, so an invalid stored voice value is reported in NVDA's log as a debug warning.
	assert kwargs == {"logger": built.environment["nvdaLog"]}
	config = built.environment["config"]
	assert provider() is config.conf
	config.conf = worldvoice_conf()
	assert provider() is config.conf


@pytest.mark.parametrize("enabled", ["True", "False"])
def test_the_engines_of_the_normal_configuration_are_loaded(enabled):
	built = _construction_environment(None, [])
	other = {"True": "False", "False": "True"}[enabled]
	base = {"WorldVoice": {"engine": {"VE": enabled}}}
	word = {"WorldVoice": {"engine": {"VE": other, "SAPI5": other}}}
	built.config.conf = ProfiledConf(base, word=Profile(word, "word"))
	built.config.conf.activate("word")
	load_synth_class(built.environment)()
	assert built.engine_configs == [{"VE": enabled}]


@pytest.mark.parametrize(
	("base", "word", "drain", "reports"),
	[
		({}, {}, True, 0),
		({"legacyDone": "True"}, {}, False, 0),
		({"legacyDone": "False"}, {}, True, 0),
		({"legacyDone": "ja"}, {}, True, 1),
		({}, {"legacyDone": "True"}, True, 0),
	],
	ids=["not-set", "on", "off", "damaged", "in-a-profile"],
)
def test_the_completion_setting_is_read_when_worldvoice_starts(base, word, drain, reports):
	built = _construction_environment(None, [])
	word = Profile({"WorldVoice": {"completion": word}}, "word")
	built.config.conf = ProfiledConf({"WorldVoice": {"completion": base}}, word=word)
	built.config.conf.activate("word")
	load_synth_class(built.environment)()
	(options,) = built.completion_options
	assert options["forceUnverifiedDrain"] is drain
	assert [level for level, _message in built.logged] == ["debugWarning"] * reports


def test_switches_left_in_a_profile_are_reported_when_worldvoice_starts():
	built = _construction_environment(None, [])
	word = Profile({"WorldVoice": {"log": {"enable": "True"}}}, "word")
	built.config.conf = ProfiledConf({}, word=word)
	built.config.conf.activate("word")
	load_synth_class(built.environment)()
	((level, message),) = built.logged
	assert level == "info" and message.endswith(": word")


def manager_providers():
	config = sys.modules["config"]
	return {
		"conf_provider": lambda: config.conf,
		"get_language": lambda: "en",
		"get_windows_language": lambda: "en_US",
	}


def test_voice_manager_logs_close_failures_under_the_published_engine_name(monkeypatch):
	class Engine:
		engine = "class-name"

	def fail(*args):
		raise RuntimeError("close failed")

	module = load_voice_manager(monkeypatch)
	errors = []
	monkeypatch.setattr(
		module,
		"log",
		types.SimpleNamespace(
			error=lambda message, *args, **kwargs: errors.append(message % args),
		),
	)
	manager = object.__new__(module.VoiceManager)
	init_policies(manager)
	manager.task_manager = object()
	manager._terminated = False
	manager._instance_cache = {}
	manager.settings = types.SimpleNamespace(names=lambda: (), end_edit=lambda: None)
	manager._bridge = types.SimpleNamespace(unbind=fail)
	manager._resources = {
		"published": module.EngineResource(
			"published",
			Engine,
			None,
			types.SimpleNamespace(close=fail, source_id=object()),
			None,
		),
	}
	manager.terminate()
	assert errors == ["Failed to unbind engine published", "Failed to close engine published"]


def test_drain_configuration_failure_rolls_back_previously_opened_engines(monkeypatch):
	closed, bound = [], {}

	class Engine:
		@classmethod
		def createCore(cls):
			core = types.SimpleNamespace()
			if cls.engine == "first":
				core.speak_segment = lambda *args, **kwargs: None
			return core

		@classmethod
		def destroyCore(cls, core):
			closed.append(cls.engine)

		@classmethod
		def supportedSettings(cls):
			return []

		@classmethod
		def voices(cls, core):
			return []

	class First(Engine):
		engine = "first"

	class Broken(Engine):
		engine = "broken"

	module = load_voice_manager(monkeypatch)
	package = module.__package__.removesuffix(".voices")
	models = importlib.import_module(package + ".runtime.models")
	from runtime_harness import MemoryRepository

	store = module.VoiceSettingsStore(MemoryRepository())

	def bind(source, source_id, **kwargs):
		bound[source_id] = source

	bridge = types.SimpleNamespace(
		bind=bind,
		unbind=lambda source_id: bound.pop(source_id, None),
		segmentSink=lambda source, context: lambda event: None,
	)
	with pytest.raises(ValueError, match="speak_segment"):
		module.VoiceManager(
			object(),
			store,
			bridge,
			index_ledger=importlib.import_module(package + ".bridge.indexLedger").IndexLedger(),
			completion_for=lambda cls, core: models.CompletionContract(
				models.CompletionMode.DRAIN,
				models.IndexRange(1, 9999),
			),
			engine_classes={"first": First, "broken": Broken},
			**manager_providers(),
		)
	assert closed == ["broken", "first"] and bound == {}


@pytest.mark.parametrize("error", [RuntimeError("bridge failure"), KeyboardInterrupt()])
def test_terminate_cleanup_logs_errors_but_lets_interrupts_through(error):
	changes = []
	built = _construction_environment(None, changes, close_error=error)
	driver = load_synth_class(built.environment)()

	if isinstance(error, KeyboardInterrupt):
		with pytest.raises(KeyboardInterrupt):
			driver.terminate()
		assert built.logged == []
		assert "ledger stopped" not in changes
	else:
		driver.terminate()
		assert built.logged == [("WorldVoice terminate: %s", "event bridge close")]
		assert "ledger stopped" in changes
