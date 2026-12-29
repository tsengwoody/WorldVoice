"""Normalize NVDA command objects at the boundary of the pure runtime."""

from collections.abc import Iterable, Iterator

from speech.commands import BreakCommand, IndexCommand, LangChangeCommand, SynthParamCommand

from ..runtime.models import Pause, SelectVoice
from ..speechCommands import WorldVoiceIndexCommand, WVLangChangeCommand


def _isTrackedParameter(command: object) -> bool:
	# Language commands are already voice selections here (lang_cmd_to_voice); a stray one is not
	# replayed.
	return isinstance(command, SynthParamCommand) and not isinstance(
		command,
		(LangChangeCommand, WVLangChangeCommand),
	)


def _isBlank(command: object) -> bool:
	return isinstance(command, str) and not command.strip()


def isSilent(command: object) -> bool:
	"""Whether an engine says nothing for command, so that it needs no engine call of its own.

	Blank text is the same here as in normalizeNvdaCommands, which yields the parameters of a segment
	right before its first other text: so they always come together with that text.
	"""
	return isinstance(command, IndexCommand) or _isBlank(command)


def normalizeNvdaCommands(sequence: Iterable[object]) -> Iterator[object]:
	"""Turn breaks into Pause and replay the synth parameters in effect after every segment start.

	The request builder ends a segment at every Pause and SelectVoice, and each segment is its own
	engine call, which starts from the defaults. So, like NVDA's ParamChangeTracker at the start of
	every utterance (ref/nvda/source/speech/manager.py:83-112), the parameter commands in effect
	(the last of each type that is not a default) are yielded again before the first non-blank text
	after a Pause or SelectVoice. Until that text, a parameter command only updates them, so none is
	yielded twice; other commands and blank text keep their place. Nothing is yielded for parameters
	no spoken text follows: a segment of parameter commands and blank text alone would make an
	engine call that speaks nothing.
	"""
	changed: dict[type, object] = {}
	pending = False
	for command in sequence:
		if isinstance(command, WorldVoiceIndexCommand):
			raise ValueError("Internal segment markers cannot be supplied externally")
		if _isTrackedParameter(command):
			if command.isDefault:
				changed.pop(type(command), None)
			else:
				changed[type(command)] = command
			if pending:
				continue
		elif pending and isinstance(command, str) and not _isBlank(command):
			yield from changed.values()
			pending = False
		if isinstance(command, BreakCommand):
			yield Pause(command.time / 1000)
			pending = True
		else:
			yield command
			if isinstance(command, SelectVoice):
				pending = True
