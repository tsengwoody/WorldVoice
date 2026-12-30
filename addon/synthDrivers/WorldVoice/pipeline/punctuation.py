"""The punctuation pause (punctuation_wait_factor): a break at each configured punctuation mark,
which the stage may also remove."""

import re
import unicodedata
from collections.abc import Iterable, Iterator
from typing import TYPE_CHECKING, Literal

from speech.commands import BreakCommand

from .breaks import NumberBreakCommand, PunctuationBreakCommand, _is_edge_break, _merge_edge_breaks
from .context import SpeechContext
from .sequence import SpeechCmd

if TYPE_CHECKING:
	from .settings import PipelineSettings


def _is_punctuation(ch: str) -> bool:
	return bool(ch) and unicodedata.category(ch).startswith("P")


def _is_number_separator(text: str, index: int) -> bool:
	"""True when the character at *index* sits between digits, as in 12,500 or 3.5."""
	return index > 0 and index + 1 < len(text) and text[index - 1].isdigit() and text[index + 1].isdigit()


def _is_target_punctuation(ch: str, settings: "PipelineSettings", selected: set[str]) -> bool:
	scope = settings.punctuation_scope
	if scope == "all":
		return _is_punctuation(ch)
	if scope == "except":
		return _is_punctuation(ch) and ch not in selected
	return ch in selected


def _split_punctuation_segments(
	text: str,
	settings: "PipelineSettings",
) -> Iterator[tuple[str, str]]:
	"""
	Split *text* into ("text"|"punct", value) segments.

	Consecutive punctuation marks form a single "punct" segment. When
	number protection is enabled, punctuation between digits (e.g. the comma
	in "12,500" or the dot in "3.5") is kept as text.
	"""
	selected = set(settings.punctuation_pause_characters)
	protect_numbers = settings.protect_number_punctuation
	buffer: list[str] = []
	buffer_kind: str | None = None

	def flush() -> Iterator[tuple[str, str]]:
		if buffer:
			yield (buffer_kind or "text", "".join(buffer))
			buffer.clear()

	for index, ch in enumerate(text):
		is_target = _is_target_punctuation(ch, settings, selected)
		if is_target and protect_numbers and _is_number_separator(text, index):
			is_target = False
		kind = "punct" if is_target else "text"
		if buffer_kind is None or kind == buffer_kind:
			buffer.append(ch)
			buffer_kind = kind
			continue
		yield from flush()
		buffer.append(ch)
		buffer_kind = kind
	yield from flush()


def inject_punctuation_pause(
	speech_sequence: Iterable[SpeechCmd],
	settings: "PipelineSettings",
	ctx: SpeechContext,
) -> Iterator[SpeechCmd]:
	"""
	Insert pauses at eligible punctuation and optionally omit those marks
	from the text sent to the synthesizer.

	* The punctuation pause switch turns the whole stage on or off. With it
	  off the sequence passes through unchanged.
	* Punctuation scope controls which marks are affected: all punctuation,
	  selected punctuation only, or all punctuation except selected.
	* With the switch on, every pause point gets a PunctuationBreakCommand.
	  By default (legacy behavior), a 0 ms break is still inserted to keep
	  text separated. When "suppress zero punctuation pause" is enabled and
	  the pause length is 0 ms, no punctuation break is inserted by this stage.
	* Works both between consecutive text items and *inside* a single text
	  item, because a screen reader usually sends a whole sentence as one
	  command.
	* Consecutive punctuation marks count as a single pause point. When
	  number protection is enabled, numeric punctuation such as the comma in
	  "12,500" is skipped.
	* The pause is only inserted when real text follows, and never as the
	  last command of a sequence, so the voice cannot fall silent at the end.
	* The pause length is the global wait units times the punctuation wait
	  factor (PipelineSettings.scaled_punctuation_wait), like every other
	  pause, with no cap.
	* An existing BreakCommand between two text items suppresses only the
	  boundary pause of the item before it. A mark that opens the next item
	  is an internal pause point, so it still gets this pause after the
	  existing break, as in ["a", existing, ". b"].
	* Removal only decides whether the mark at a pause point is dropped. A
	  mark at the end of an item is dropped even when an existing
	  BreakCommand, not this stage, supplies the pause.
	* Removal never brings two number breaks together. When it empties an
	  item between two NumberBreakCommands (only commands and blank text
	  otherwise), the one after it is dropped, so the earlier one is the only
	  pause: ["12", NB, ".", NB, "5"] with an unnamed "." becomes
	  ["12", NB, "5"]. Every other break stays, as removal changes only marks.
	* An edge break of the number stage (NumberEdgeBreakCommand) does not
	  suppress a boundary pause: "Total. 12" in number mode keeps its pause
	  before the number. Only the other breaks do.
	* Where breaks meet around an edge break (between two non-blank text
	  items, with only blank text and other commands among them), only one
	  is kept: the longest, on a tie the first that is not an edge break.
	  The punctuation pause the user tuned for a mark then wins over a
	  shorter number pause (both use the same global wait units), and a 0 ms
	  one never leaves a number glued to the text.
	  Breaks that meet without an edge break are left as they are.
	"""
	if not settings.punctuation_pause_enabled:
		yield from speech_sequence
		return

	# "selected" needs the configured character list; "all" works without it.
	# "except" with an empty list means "except nothing" (i.e. all punctuation).
	if settings.punctuation_scope == "selected" and not settings.punctuation_pause_characters:
		yield from speech_sequence
		return

	yield from _merge_edge_breaks(_punctuation_pauses(speech_sequence, settings))


def _punctuation_pauses(
	speech_sequence: Iterable[SpeechCmd],
	settings: "PipelineSettings",
) -> Iterator[SpeechCmd]:
	"""inject_punctuation_pause without the merge of the breaks around an edge break."""
	remove_punctuation = settings.remove_punctuation_characters
	pause_time = settings.scaled_punctuation_wait()
	insert_pause = pause_time > 0 or not settings.suppress_zero_punctuation_pause
	pause_cmd = PunctuationBreakCommand(pause_time) if insert_pause else None

	def is_non_blank_text(command: SpeechCmd) -> bool:
		return isinstance(command, str) and bool(command.strip())

	def is_target_char(ch: str, text: str, index: int) -> bool:
		if not _is_target_punctuation(ch, settings, set(settings.punctuation_pause_characters)):
			return False
		if settings.protect_number_punctuation and _is_number_separator(text, index):
			return False
		return True

	def emit(item: SpeechCmd, pause_text_follows: bool, removal_text_follows: bool) -> Iterator[SpeechCmd]:
		if not isinstance(item, str):
			yield item
			return
		parts = list(_split_punctuation_segments(item, settings))
		stripped = item.rstrip()
		last_non_space = len(stripped) - 1
		boundary_eligible = bool(
			last_non_space >= 0 and is_target_char(stripped[last_non_space], stripped, last_non_space) and removal_text_follows
		)
		boundary_pause = bool(
			last_non_space >= 0 and is_target_char(stripped[last_non_space], stripped, last_non_space) and pause_text_follows
		)
		last_punctuation_index = max(
			(index for index, (kind, _) in enumerate(parts) if kind == "punct"),
			default=-1,
		)
		internal_pause_points = {
			index
			for index, (kind, _) in enumerate(parts)
			if kind == "punct"
			and any(
				later_kind == "text" and later_value.strip() for later_kind, later_value in parts[index + 1 :]
			)
		}
		if remove_punctuation and not internal_pause_points and not boundary_eligible:
			yield item
			return
		for index, (kind, value) in enumerate(parts):
			if kind == "text":
				yield value
				continue
			eligible_here = index in internal_pause_points
			if not remove_punctuation or not (
				eligible_here or boundary_eligible and index == last_punctuation_index
			):
				yield value
			if eligible_here and pause_cmd is not None:
				yield pause_cmd
		# The item ends with a punctuation mark (its last significant
		# character is a configured one); pause before the next text item.
		if boundary_pause and pause_cmd is not None:
			yield pause_cmd

	it = iter(speech_sequence)
	try:
		previous = next(it)
	except StopIteration:
		return

	pending_breaks = []
	# The last break sent since the last non-blank text, if any.
	last_break = None
	for current in it:
		if isinstance(current, BreakCommand):
			pending_breaks.append(current)
			continue
		text_follows = is_non_blank_text(current)
		# An edge break alone does not suppress the boundary pause; _merge_edge_breaks keeps one of the two.
		pause_follows = text_follows and all(map(_is_edge_break, pending_breaks))
		emitted = list(emit(previous, pause_follows, text_follows))
		removed = is_non_blank_text(previous) and not any(map(is_non_blank_text, emitted))
		if (
			removed
			and isinstance(last_break, NumberBreakCommand)
			and pending_breaks
			and isinstance(pending_breaks[0], NumberBreakCommand)
		):
			# Removal left the number breaks around the item next to each other: keep the earlier.
			del pending_breaks[0]
		for command in (*emitted, *pending_breaks):
			if is_non_blank_text(command):
				last_break = None
			elif isinstance(command, BreakCommand):
				last_break = command
			yield command
		pending_breaks.clear()
		previous = current

	yield from emit(previous, False, False)
	yield from pending_breaks
