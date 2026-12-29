"""The stage table and the one handler that runs it in NVDA's filter_speechSequence: every stage in
order, with one reading of the settings and context of the synth that speaks, and logged on request.

Here too are the two stages too small for a module of their own (apply_speech_dictionaries and
speech_viewer), and listable, with which the synth makes language detection a filter.
"""

import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from functools import wraps
from pathlib import Path
from typing import TYPE_CHECKING

import config
import speechDictHandler
from logHandler import log
from speech.extensions import filter_speechSequence

from ..globalSwitches import log_switches
from . import speechDictionary
from .breaks import _plain_breaks
from .context import SpeechContext, current_context
from .items import item_wait_factor
from .numberStages import inject_numbers, number_wait_factor, remove_thousands_separators
from .punctuation import inject_punctuation_pause
from .recorder import PipelineLog
from .segments import inject_segment_pause
from .sequence import SpeechCmd
from .settings import pipeline_settings, stored_key_for
from .unspaced import inject_unspaced_script_space_pause

if TYPE_CHECKING:
	from .settings import PipelineSettings

# The pipeline log is addon/log/pipeline.csv; parents[3] of a module in pipeline/ is addon/.
pl = PipelineLog(Path(__file__).resolve().parents[3] / "log" / "pipeline.csv")


def listable(func):
	@wraps(func)
	def wrapper(speech_sequence):
		speech_sequence = list(speech_sequence)
		speech_sequence = func(speech_sequence)
		speech_sequence = list(speech_sequence)
		return speech_sequence

	return wrapper


def speech_viewer(speech_sequence, settings: "PipelineSettings", ctx: SpeechContext):
	return list(speech_sequence)


def apply_speech_dictionaries(speech_sequence, settings: "PipelineSettings", ctx: SpeechContext):
	for item in speech_sequence:
		if isinstance(item, str):
			yield speechDictHandler.processText(item)
		else:
			yield item


class _Outage:
	"""Tells the first failure of something from those that follow it before the next success."""

	def __init__(self):
		self._ongoing = False

	def begins(self) -> bool:
		"""Note a failure; whether it is the first since the last success."""
		first, self._ongoing = not self._ongoing, True
		return first

	def ends(self) -> None:
		"""Note a success."""
		self._ongoing = False


class _LogWriter:
	"""Write pipeline log rows without letting a failed write reach the stage that is logged.

	A stage that raises is skipped, so a raised write would cost the utterance that stage's effect.
	The first failure of an outage is logged; the next successful write ends the outage.
	"""

	def __init__(self):
		self._outage = _Outage()

	def write(self, *row):
		try:
			pl.write(*row)
		except Exception:
			# A full disk raises OSError; a command whose repr cannot be encoded, ValueError.
			if self._outage.begins():
				log.error("WorldVoice could not write its pipeline log", exc_info=True)
		else:
			self._outage.ends()


_log_writer = _LogWriter()


def _run_logged(label, fn, speech_sequence, settings, ctx, switches=None):
	"""Run one stage, logged under *label* when debugging or recording and any of *switches* (stored
	keys of the log section; by default the switch of *label*) is on."""
	debug = config.conf["general"]["loggingLevel"] == "DEBUG"
	recording = log_switches.is_on("enable")
	switched_on = any(log_switches.is_on(key) for key in switches or (stored_key_for(label),))
	if not ((debug or recording) and switched_on):
		return fn(speech_sequence, settings, ctx)
	_id = uuid.uuid4().hex
	speech_sequence = list(speech_sequence)
	if debug:
		log.debug(f"speech sequence before {label} pipeline: {speech_sequence}")
	if recording:
		_log_writer.write(_id, label, "before", speech_sequence)
	speech_sequence = list(fn(speech_sequence, settings, ctx))
	if debug:
		log.debug(f"speech sequence after {label} pipeline: {speech_sequence}")
	if recording:
		_log_writer.write(_id, label, "after", speech_sequence)
	return speech_sequence


@dataclass(frozen=True)
class Stage:
	"""One step of the pipeline: a function from a speech sequence, the settings and the context to a
	speech sequence, and how it is logged."""

	log_key: str
	fn: Callable[..., Iterable[SpeechCmd]]
	# False: the stage logs under the switch of a later stage with the same log key.
	log_switch: bool = True
	# The switches that also turn this stage's log on; its rows still carry its log key.
	also_logged_by: tuple[str, ...] = ()
	# The stored keys of every switch that turns this stage's log on.
	switches: tuple[str, ...] = field(init=False, repr=False, compare=False)
	outage: _Outage = field(init=False, repr=False, compare=False, default_factory=_Outage)

	def __post_init__(self):
		switches = tuple(stored_key_for(key) for key in (*self.also_logged_by, self.log_key))
		object.__setattr__(self, "switches", switches)


# The order the stages run in; the log switches derive from it.
STAGES: tuple[Stage, ...] = (
	Stage("apply_speech_dictionaries", apply_speech_dictionaries),
	Stage("number_mode", remove_thousands_separators, log_switch=False),
	Stage("number_mode", inject_numbers, also_logged_by=("number_language",)),
	Stage("unspaced_script_space_wait_factor", inject_unspaced_script_space_pause),
	Stage("item_wait_factor", item_wait_factor),
	Stage("punctuation_wait_factor", inject_punctuation_pause),
	Stage("number_wait_factor", number_wait_factor),
	# After every stage that adds a pause, so the segment count restarts at each one.
	Stage("segment_wait_factor", inject_segment_pause),
	Stage("speech_viewer", speech_viewer),
)


def _log_switches(stages: Iterable[Stage]) -> tuple[str, ...]:
	"""Each switch of the stages with a switch of their own once: its also_logged_by keys, then its log
	key, each as the key nvda.ini stores the switch under (NVDA camelCase)."""
	keys = (key for stage in stages if stage.log_switch for key in (*stage.also_logged_by, stage.log_key))
	return tuple(dict.fromkeys(stored_key_for(key) for key in keys))


# One log switch per log key, in the order of the stage that owns it; rows and debug lines keep the log key.
LOG_SWITCHES: tuple[str, ...] = _log_switches(STAGES)


def run_stages(
	speech_sequence: Iterable[SpeechCmd],
	settings: "PipelineSettings",
	ctx: SpeechContext,
	stages: Iterable[Stage],
) -> list[SpeechCmd]:
	"""The sequence after every stage; a stage that raises is left out.

	Each stage gets a copy, so one that changes its input and then fails changes nothing. Its result is
	read into a list here, because a generator raises only while it is read. The first failure of a
	stage's outage is logged; its next success ends the outage.
	"""
	sequence = list(speech_sequence)
	for stage in stages:
		try:
			result = _run_logged(stage.log_key, stage.fn, list(sequence), settings, ctx, stage.switches)
			# Only WorldVoice tells the pauses apart; another synth gets plain breaks.
			sequence = list(result) if ctx.supports_roles else _plain_breaks(result)
		except Exception:
			if stage.outage.begins():
				# The function's name: two stages share a log key.
				log.error(
					"WorldVoice: pipeline stage %s failed and was skipped",
					stage.fn.__name__,
					exc_info=True,
				)
		else:
			stage.outage.ends()
	return sequence


_settings_outage = _Outage()


def pipeline_filter(speech_sequence: Iterable[SpeechCmd]) -> list[SpeechCmd]:
	"""WorldVoice's handler in NVDA's speech filter: every stage, with one reading of the settings.

	Without the settings or the context, the text is spoken as it came. NVDA keeps only a weak
	reference to a handler and binds the sequence to its signature, so this is a module function with
	one parameter.
	"""
	speech_sequence = list(speech_sequence)
	try:
		ctx = current_context()
		settings = pipeline_settings.effective(ctx.supports_roles)
	except Exception:
		if _settings_outage.begins():
			log.error(
				"WorldVoice: the speech pipeline could not read its settings and was skipped",
				exc_info=True,
			)
		return speech_sequence
	_settings_outage.ends()
	return run_stages(speech_sequence, settings, ctx, STAGES)


def register_stages():
	log.debug("register pipeline stages")
	speechDictionary.install()
	filter_speechSequence.register(pipeline_filter)
	# To the front, before the handlers of other add-ons and language detection.
	filter_speechSequence.moveToEnd(pipeline_filter, False)


def unregister_stages():
	log.debug("unregister pipeline stages")
	filter_speechSequence.unregister(pipeline_filter)
	speechDictionary.uninstall()
