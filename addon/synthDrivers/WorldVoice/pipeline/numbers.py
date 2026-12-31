"""The one definition of a number, and the rules for cutting one into spoken pieces.

This module imports only the standard library, so it needs no NVDA module or stub to load.
"""

import re
import unicodedata
from collections.abc import Callable, Iterator
from itertools import pairwise

# The symbols a number may hold between its digits: punctuation and symbols of Latin-1, so
# "12,345", "5-3", "12:30" and "2×3" are one number each. Full-width and CJK punctuation are not.
SYMBOLS = "".join(c for c in map(chr, range(0x100)) if unicodedata.category(c)[0] in "PS")
# A digit is a Unicode decimal digit (category Nd, "\d" in a str pattern): ASCII, full-width,
# Arabic-Indic and the like. Superscripts and circled digits are not digits, and signs and
# separators are ASCII and Latin-1 only, so "１２．５" is two numbers.
# The one definition of a number: an optional sign that is not right after a digit, digits, then
# any number of (symbols, digits). "[SYM]+" rather than "[SYM]*" keeps fullmatch from backtracking
# exponentially; both match the same strings. The sign's lookbehind states "not right after a
# digit"; under left-to-right scanning it is equivalent to a bare "[+-]?", because a digit before
# the sign would already belong to the previous match, so mutation testing reports it as equivalent.
NUMBER_RE = re.compile(rf"(?:(?<!\d)[+-])?\d+(?:[{re.escape(SYMBOLS)}]+\d+)*")
_WORD_CHARACTER_RE = re.compile(r"\w")
# The tokens of one number: its leading signed digit run, further digit runs, and single symbols.
NUMBER_TOKEN_RE = re.compile(rf"^[+-]?\d+|\d+|[{re.escape(SYMBOLS)}]")
# A run of digits and commas that is a whole, valid thousands-separated number: one to three
# digits, then groups of three. The lookarounds keep a longer comma/digit run, as in "1,234,,5" or
# "a,1,234", from losing the commas of a valid part.
THOUSANDS_RE = re.compile(r"(?<![\d,])\d{1,3}(?:,\d{3})+(?!,*\d)")


def strip_thousands(text: str) -> str:
	"""*text* without the commas of each valid thousands run: "12,345,678" -> "12345678"."""
	return THOUSANDS_RE.sub(lambda match: match.group().replace(",", ""), text)


def number_spans(text: str) -> list[tuple[int, int]]:
	"""The (start, end) of every number in *text*, in order: NUMBER_RE's matches, without a leading
	sign that is a hyphen.

	A sign right after a word character is a hyphen, as in "COVID-19" or "中-1", and stays with the
	text before it; after a space, punctuation or at the start it belongs to the number. NVDA's own
	negative number rule in locale/en/symbols.dic reads a sign the same way.
	"""
	spans = []
	for match in NUMBER_RE.finditer(text):
		start = match.start()
		if text[start] in "+-" and start > 0 and _WORD_CHARACTER_RE.match(text[start - 1]):
			start += 1
		spans.append((start, match.end()))
	return spans


def split_spaced_numbers(text: str) -> Iterator[str]:
	"""
	Yield *text* with every number that only whitespace separates from a
	neighbouring number as an item of its own, without that whitespace.

	Everything else is kept verbatim, spaces included, and no empty piece is
	yielded. A hyphen before a number stays with the text (number_spans):
	"COVID-19 2020" gives "COVID-", "19", "2020". Two numbers never touch (one
	ends with a digit and the next cannot start right after it), so a pause can
	only replace whitespace.
	Any whitespace pairs two numbers, a no-break space included, so "10 000"
	written with one is two numbers.
	"""
	spans = number_spans(text)
	gaps = [text[left_end:right_start] for (_, left_end), (right_start, _) in pairwise(spans)]
	# joined[i] is True when numbers i - 1 and i are split apart; the ends are never joined.
	joined = [False, *(gap.isspace() for gap in gaps), False]
	position = 0
	for index, (start, end) in enumerate(spans):
		if not (joined[index] or joined[index + 1]):
			continue
		if not joined[index] and start > position:
			yield text[position:start]
		yield text[start:end]
		position = end
	if position < len(text):
		yield text[position:]


def group_pieces(raw: str, group_size: int) -> list[str]:
	"""The pieces of one number match *raw* cut by *group_size*; joined, they give *raw* back.

	A size of 0 (or less) keeps the match whole. A size above 0 cuts every digit run from the left
	into runs of that many digits, a leading sign joining the first, and makes every symbol a piece
	of its own. The cut is the same in every number mode.
	"""
	if group_size <= 0:
		return [raw]
	pieces: list[str] = []
	for token in NUMBER_TOKEN_RE.findall(raw):
		if token[-1].isdecimal():
			sign = token[0] if token[0] in "+-" else ""
			digits = token[len(sign) :]
			groups = [digits[index : index + group_size] for index in range(0, len(digits), group_size)]
			groups[0] = sign + groups[0]
			pieces.extend(groups)
		else:
			pieces.append(token)
	return pieces


def _symbol(symbol: str, name_of: Callable[[str], str | None]) -> str:
	# Its name, or the symbol itself when NVDA has none, so NVDA's symbol processing decides how it
	# sounds.
	name = name_of(symbol)
	return symbol if name is None else name


def render_piece(piece: str, mode: str, name_of: Callable[[str], str | None]) -> str:
	"""One piece of a number (group_pieces) as *mode* speaks it.

	"none" leaves it as it is. "value" names a piece that is a symbol and leaves digits as they are.
	"number" reads every digit apart, the sign on the first, and every symbol by its name, joined
	with single spaces.
	"""
	if mode == "number":
		spoken = []
		for token in NUMBER_TOKEN_RE.findall(piece):
			if token[-1].isdecimal():
				sign = token[0] if token[0] in "+-" else ""
				spoken.append(sign + " ".join(token[len(sign) :]))
			else:
				spoken.append(_symbol(token, name_of))
		return " ".join(spoken)
	if mode == "value" and not any(character.isdecimal() for character in piece):
		return _symbol(piece, name_of)
	return piece


def number_pieces(
	raw: str,
	mode: str,
	group_size: int,
	name_of: Callable[[str], str | None],
) -> list[str]:
	"""The spoken pieces of one number match: cut by *group_size*, each rendered in *mode*.

	Grouping and the number mode are independent (2026-11-01-feat-number-group-independent-design.md):
	a group size of 0 keeps the match as one piece; above 0 its digit runs are cut into groups and
	every symbol is a piece of its own (group_pieces). Each piece is then spoken as the mode says
	(render_piece): "none" as it is, "value" with symbols named, "number" digit by digit with
	single spaces. The number stage puts a number break between every two pieces
	(numberStages._translate_number).
	"""
	return [render_piece(piece, mode, name_of) for piece in group_pieces(raw, group_size)]
