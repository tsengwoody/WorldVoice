"""Give the handlers of NVDA's pre_speech the text as it was before WorldVoice changed it.

NVDA tells them what it is about to speak only after its speech filter, so with the pipeline in the filter
braille's speech output, NVDA's command to repeat the last speech and other add-ons would get numbers in
groups and texts cut at pauses; an add-on that looks for addresses finds broken ones
(https://github.com/nvaccess/nvda/issues/20766). NVDA 2027.1 gives them the original itself, as
originalSpeechSequence.

The filter handlers of WorldVoice note what they got and what they made of it, and the stand-in for
pre_speech in speech.speech, the one place that notifies it, hands on the former. It does so only when NVDA
passes exactly what WorldVoice made: a change of any other filter must reach the handlers, so then they get
what NVDA passes.
"""

import threading
from dataclasses import dataclass

import speech
from logHandler import log


@dataclass
class _Utterance:
	original: list
	# A copy of what the last handler of ours returned: other filters may change that list itself.
	changed: list


# The utterance between our filter and pre_speech. NVDA runs both in one call of speak, in one thread.
_local = threading.local()


def _with_original(arguments: dict, utterance: _Utterance | None) -> dict:
	if utterance is None or "originalSpeechSequence" in arguments:
		return arguments
	passed = arguments["speechSequence"]
	if passed != utterance.changed or passed == utterance.original:
		return arguments
	return {**arguments, "speechSequence": utterance.original}


class _PreSpeech:
	"""Stands in for the action pre_speech where NVDA notifies it; handlers are on NVDA's own."""

	def __init__(self, action):
		self._action = action

	def __getattr__(self, name):
		return getattr(self._action, name)

	def notify(self, **arguments):
		# Taken before the handlers run, as one of them may speak.
		utterance = getattr(_local, "utterance", None)
		_local.utterance = None
		try:
			arguments = _with_original(arguments, utterance)
		except Exception:  # noqa: BLE001 - the handlers must be told, whatever fails here
			log.debugWarning("WorldVoice: no original text for pre_speech", exc_info=True)
		self._action.notify(**arguments)


_stand_in: _PreSpeech | None = None


def install() -> None:
	global _stand_in

	action = getattr(speech.speech, "pre_speech", None)
	if action is None:
		log.debugWarning("WorldVoice: this NVDA has no speech.speech.pre_speech to give the original text to")
		return
	speech.speech.pre_speech = _stand_in = _PreSpeech(action)


def uninstall() -> None:
	"""Put back what was there, unless another add-on replaced ours: its own then goes on to use ours,
	which passes everything on."""
	global _stand_in

	stand_in, _stand_in = _stand_in, None
	if stand_in is not None and speech.speech.pre_speech is stand_in:
		speech.speech.pre_speech = stand_in._action


def keep(given: list, changed: list) -> None:
	"""Note that the pipeline, the first handler of ours in the filter, turned given into changed."""
	if _stand_in is not None:
		_local.utterance = _Utterance(given, list(changed))


def follow(given: list, changed: list) -> None:
	"""Note that a later handler of ours turned given into changed. Another filter that changed what we made
	before breaks the chain."""
	utterance = getattr(_local, "utterance", None)
	if utterance is not None and given == utterance.changed:
		utterance.changed = list(changed)
