"""The pauses the stages add, how pauses that meet around an edge break next to a number are merged,
and the plain pauses another synth gets."""

from collections.abc import Iterable, Iterator

from speech.commands import BreakCommand

from .sequence import SpeechCmd, _is_spoken


class NumberBreakCommand(BreakCommand):
	"""Pause between numbers, between two numbers that only whitespace separates, and, with a group
	size above 0, between the pieces of a number."""


class NumberEdgeBreakCommand(NumberBreakCommand):
	"""Pause between a number and the spoken text next to it (group size above 0)."""


class NumberItemEdgeBreakCommand(NumberEdgeBreakCommand):
	"""An edge break at the start or end of the number's item, where the spoken text next to the
	number is in another item: item_wait_factor's break goes in next to it. In number mode with no
	grouping, it is only the pause between a number that ends one item and a number that starts the
	next."""


def _is_edge_break(command: SpeechCmd) -> bool:
	return isinstance(command, NumberEdgeBreakCommand)


def _is_item_edge_break(command: SpeechCmd) -> bool:
	return isinstance(command, NumberItemEdgeBreakCommand)


class PunctuationBreakCommand(BreakCommand):
	"""Pause after a configured punctuation mark."""


class InternalPunctuationBreakCommand(PunctuationBreakCommand):
	"""Pause after a configured punctuation mark that text of the same item follows, or the pause at
	an item's last mark where it stands beside a number edge break inside the item."""


class SegmentBreakCommand(BreakCommand):
	"""Pause at a segment cut: after at most segment_length characters with no other pause."""


class UnspacedSpaceBreakCommand(BreakCommand):
	"""Pause in place of a space between two characters of scripts written without spaces."""


def is_internal_break(command: SpeechCmd) -> bool:
	"""Whether *command* is a pause a stage put inside one NVDA item, which language detection reads
	through: the internal punctuation, segment, number, number edge and unspaced space pauses, but
	not a number edge break at an item's start or end."""
	return isinstance(
		command,
		(InternalPunctuationBreakCommand, SegmentBreakCommand, NumberBreakCommand, UnspacedSpaceBreakCommand),
	) and not isinstance(command, NumberItemEdgeBreakCommand)


def _merge_edge_breaks(speech_sequence: Iterable[SpeechCmd]) -> Iterator[SpeechCmd]:
	"""Yield *speech_sequence* with each run that holds an edge break and another break cut to one break.

	A run is what lies between two non-blank text items (or before the first, or after the last):
	breaks, blank text and other commands. The break kept is the longest; on a tie the first that is
	not an edge break, or the first edge break. The other items of the run keep their order. Runs are
	told apart by position: one break object can sit in several runs.
	"""
	run: list[SpeechCmd] = []
	for item in speech_sequence:
		if _is_spoken(item):
			yield from _merged_run(run)
			run.clear()
			yield item
		else:
			run.append(item)
	yield from _merged_run(run)


def _merged_run(run: list[SpeechCmd]) -> list[SpeechCmd]:
	breaks = [index for index, item in enumerate(run) if isinstance(item, BreakCommand)]
	if len(breaks) < 2 or not any(_is_edge_break(run[index]) for index in breaks):
		return run
	# max keeps the first of equal keys.
	kept = max(breaks, key=lambda index: (run[index].time, not _is_edge_break(run[index])))
	return [item for index, item in enumerate(run) if index == kept or not isinstance(item, BreakCommand)]


def _plain_breaks(speech_sequence: Iterable[SpeechCmd]) -> list[SpeechCmd]:
	"""The sequence with a plain BreakCommand of the same time for each break.

	NVDA's speechXml, which OneCore uses, finds a command's converter by its class name and
	drops the rest of the utterance at a command it has none for.
	"""
	return [BreakCommand(item.time) if isinstance(item, BreakCommand) else item for item in speech_sequence]
