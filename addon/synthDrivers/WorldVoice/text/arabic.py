# A part of the WorldVoice add-on.
# Arabic-specific text preprocessing for speech synthesis engines.
# Installed engines use break_repeated_runs: see docs/engine-interface.md.

import re

# A run of this many identical Arabic letters is considered pathological.
# Vocalizer Arabic text analysis slows down sharply on unbroken runs of 4 or
# more identical letters, so runs longer than this get broken with spaces.
MAX_REPEATED_RUN = 3

# Arabic script code points where repeated-letter runs trigger the slow
# analysis path: Arabic, Arabic Supplement, Arabic Extended-A, Arabic
# Presentation Forms-A and -B.
_ARABIC_LETTER = "[\\u0600-\\u06ff\\u0750-\\u077f\\u08a0-\\u08ff\\ufb50-\\ufdff\\ufe70-\\ufeff]"
_LONG_RUN_RE = re.compile(rf"({_ARABIC_LETTER})\1{{{MAX_REPEATED_RUN},}}")
_ESCAPE_RE = re.compile(r"\x1b\\.*?\\")


def break_repeated_runs(text):
	"""Break runs of identical Arabic letters longer than MAX_REPEATED_RUN.

	Vocalizer Arabic text analysis slows down sharply (seconds of silence
	before any audio) when the input contains an unbroken run of 4 or more
	identical Arabic letters, regardless of surrounding word boundaries.
	Inserting a space after every MAX_REPEATED_RUN letters turns such a run into
	separate word tokens which the engine analyzes normally; the inserted
	space is inaudible in Arabic speech. Control escape sequences are left
	untouched. Returns *text* unchanged when there is nothing to break.
	"""
	if not text:
		return text

	def _repl(match):
		run = match.group(0)
		return " ".join(run[i : i + MAX_REPEATED_RUN] for i in range(0, len(run), MAX_REPEATED_RUN))

	parts = []
	pos = 0
	for match in _ESCAPE_RE.finditer(text):
		parts.append(_LONG_RUN_RE.sub(_repl, text[pos : match.start()]))
		parts.append(match.group())
		pos = match.end()
	parts.append(_LONG_RUN_RE.sub(_repl, text[pos:]))
	return "".join(parts)
