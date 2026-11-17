"""The group size, independent of the number mode (feat/number-group-independent spec §4, §9).

Decided by the user (2026-11-01, U1, U2): the group size cuts the digit runs of a number into
pieces, in every number mode, and the number mode renders each piece.
"""

import re
from types import SimpleNamespace

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st
from pipeline_harness import load_pipeline_module, punctuation_settings, read_back_names, symbol_name

SHARED_ENV = settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
MODES = ("none", "value", "number")


def N(symbol):
	"""The harness's name of a symbol for text in zh."""
	return symbol_name("zh", symbol)


def name_of(symbol):
	"""The namer of the tests: NVDA has no name for "×" here, so it stays as it is."""
	return None if symbol == "×" else N(symbol)


@pytest.fixture
def env(monkeypatch):
	module, BreakCommand = load_pipeline_module(monkeypatch, punctuation_settings(0))
	return SimpleNamespace(module=module, numbers=module.numbers, BreakCommand=BreakCommand)


# Spec §9.2 "Pieces": (raw, size, none, value, number); the "none" column is the cut.
PIECES = [
	pytest.param("123456", 0, ["123456"], ["123456"], ["1 2 3 4 5 6"], id="six-0"),
	pytest.param("123456", 3, ["123", "456"], ["123", "456"], ["1 2 3", "4 5 6"], id="six-3"),
	pytest.param("-1234", 3, ["-123", "4"], ["-123", "4"], ["-1 2 3", "4"], id="sign"),
	pytest.param("+0012", 3, ["+001", "2"], ["+001", "2"], ["+0 0 1", "2"], id="plus-zeros"),
	pytest.param("12.5", 0, ["12.5"], ["12.5"], [f"1 2 {N('.')} 5"], id="dot-0"),
	pytest.param("12.5", 2, ["12", ".", "5"], ["12", N("."), "5"], ["1 2", N("."), "5"], id="dot-2"),
	pytest.param(
		"1.,2",
		1,
		["1", ".", ",", "2"],
		["1", N("."), N(","), "2"],
		["1", N("."), N(","), "2"],
		id="two-symbols",
	),
	pytest.param(
		"１２３４５",
		3,
		["１２３", "４５"],
		["１２３", "４５"],
		["１ ２ ３", "４ ５"],
		id="full-width",
	),
	pytest.param("5×3", 1, ["5", "×", "3"], ["5", "×", "3"], ["5", "×", "3"], id="no-name"),
	pytest.param("123", 2**31 - 1, ["123"], ["123"], ["1 2 3"], id="largest-size"),
]


@pytest.mark.parametrize(("raw", "size"), [("-12", -1)])
def test_group_pieces_of_a_negative_size_is_the_whole_match(env, raw, size):
	assert env.numbers.group_pieces(raw, size) == [raw]


DIGITS = st.text(alphabet="0123456789１２٣", min_size=1, max_size=8)
SYMBOL_RUNS = st.text(alphabet=".,:-+×/", min_size=1, max_size=2)
# A NUMBER_RE match: an optional sign, digits, then any number of (symbols, digits).
RAW_NUMBERS = st.builds(
	lambda sign, first, rest: sign + first + "".join(symbols + digits for symbols, digits in rest),
	st.sampled_from(["", "+", "-"]),
	DIGITS,
	st.lists(st.tuples(SYMBOL_RUNS, DIGITS), max_size=3),
)


def is_digit_piece(piece):
	return any(character.isdecimal() for character in piece)


@SHARED_ENV
@given(raw=RAW_NUMBERS, size=st.integers(0, 12))
def test_property_cut_pieces_join_back_and_hold_at_most_n_digits(env, raw, size):
	# P-G1: the pieces join to the match; digit pieces of a run hold n digits, the last 1..n; a
	# symbol is a piece of its own; size 0 keeps the match whole.
	assert env.numbers.NUMBER_RE.fullmatch(raw)
	pieces = env.numbers.group_pieces(raw, size)
	assert "".join(pieces) == raw
	if size == 0:
		assert pieces == [raw]
		return
	runs, current = [], []
	for piece in pieces:
		if is_digit_piece(piece):
			current.append(piece.lstrip("+-"))
			continue
		assert len(piece) == 1 and piece in env.numbers.SYMBOLS, (raw, pieces)
		if current:
			runs.append(current)
		current = []
	runs.append(current)
	for run in runs:
		assert all(len(piece) == size for piece in run[:-1]), (raw, pieces)
		assert 1 <= len(run[-1]) <= size, (raw, pieces)


@SHARED_ENV
@given(raw=RAW_NUMBERS, size=st.integers(0, 12))
def test_property_render_keeps_the_digits_and_names_the_symbols(env, raw, size):
	# P-G2: "none" keeps each piece; "value" names symbol pieces only; "number" reads the digits
	# one by one with single spaces, and names every symbol.
	numbers = env.numbers
	names = {N(symbol): symbol for symbol in numbers.SYMBOLS}
	for piece in numbers.group_pieces(raw, size):
		assert numbers.render_piece(piece, "none", name_of) == piece
		value = numbers.render_piece(piece, "value", name_of)
		assert value == (piece if is_digit_piece(piece) else (name_of(piece) or piece))
		number = numbers.render_piece(piece, "number", name_of)
		assert read_back_names(number, names).replace(" ", "") == piece, (piece, number)
		assert not re.search(r"\d\d", number) and "  " not in number, (piece, number)
		assert number == number.strip(), (piece, number)


@pytest.mark.parametrize(("raw", "size", "cut", "value", "number"), PIECES)
def test_number_pieces_by_mode_and_size(env, raw, size, cut, value, number):
	# Spec §4.1: number_pieces keeps its signature; it cuts by the size, then renders by the mode.
	pieces = env.numbers.number_pieces
	assert [pieces(raw, mode, size, name_of) for mode in MODES] == [cut, value, number]


def stage_settings(mode, size, wait=10, item=0, chars=""):
	return SimpleNamespace(
		number_mode=mode,
		scope="WorldVoice",
		punctuation_pause_characters=chars,
		punctuation_pause_enabled=bool(chars),
		remove_punctuation_characters=False,
		scaled_item_wait=lambda: item,
		scaled_number_wait=lambda: wait,
		scaled_unspaced_script_space_wait=lambda: 0,
		scaled_punctuation_wait=lambda: 50,
		group_size=size,
		segment_length=0,
		scaled_segment_wait=lambda: 0,
	)


def context(module, numlan="default"):
	return module.SpeechContext(
		supports_roles=True,
		language="zh",
		number_language=numlan,
		default_voice_name="Z",
		default_voice_language="zh",
		voice_name_for_language={"zh": "Z", "en": "E"}.get,
	)


def shape(env, sequence):
	module = env.module
	commands = __import__("sys").modules["speech.commands"]
	result = []
	for item in sequence:
		if isinstance(item, str):
			result.append(item)
		elif isinstance(item, module.NumberEdgeBreakCommand):
			result.append(("E", item.time))
		elif isinstance(item, module.NumberBreakCommand):
			result.append(("NB", item.time))
		elif isinstance(item, env.BreakCommand):
			result.append(("B", item.time))
		elif isinstance(item, commands.EndUtteranceCommand):
			result.append("EU")
		elif hasattr(item, "lang"):
			result.append(("L", item.lang))
		else:
			result.append(item)
	return result


def every_stage(env, sequence, settings, ctx):
	for stage in env.module.STAGES:
		sequence = list(stage.fn(sequence, settings, ctx))
	return sequence


E, NB = ("E", 10), ("NB", 10)


@pytest.mark.parametrize("space", [" ", " "], ids=["space", "nbsp"])
@pytest.mark.parametrize("size", [0, 3])
@pytest.mark.parametrize(
	("mode", "first", "second"),
	[("none", "10", "20"), ("value", "10", "20"), ("number", "1 0", "2 0")],
)
def test_numbers_that_only_whitespace_separates_get_one_break(env, mode, first, second, size, space):
	# U5, G1: one break of the number pause, in every mode and with any group size; number mode's own
	# spaces stay inside the number.
	result = every_stage(env, [f"10{space}20"], stage_settings(mode, size), context(env.module))
	assert shape(env, result) == [first, NB, second]


@pytest.mark.parametrize(
	("mode", "text", "expected"),
	[
		("value", "1,234,567", ["123", NB, "456", NB, "7"]),
		("value", "12,345.678", ["123", NB, "45", NB, N("."), NB, "678"]),
		# Not a valid thousands run: the comma stays, a named piece of its own.
		("value", "1,23", ["1", NB, N(","), NB, "23"]),
		("number", "12,345", ["1 2 3", NB, "4 5"]),
		("number", "12,345.678", ["1 2 3", NB, "4 5", NB, N("."), NB, "6 7 8"]),
		("number", "1,23", ["1", NB, N(","), NB, "2 3"]),
	],
)
def test_thousands_then_groups(env, mode, text, expected):
	# U3: value and number modes remove the thousands separators first, then group (number mode
	# since 2026-11-17, decided by the user).
	result = every_stage(env, [text], stage_settings(mode, 3), context(env.module))
	assert shape(env, result) == expected


@pytest.mark.parametrize(
	("text", "expected"),
	[
		("12,345", ["1 2 3 4 5"]),
		("12,345,678", ["1 2 3 4 5 6 7 8"]),
		# Not valid thousands runs: the commas stay and are named.
		("3,14", [f"3 {N(',')} 1 4"]),
		("1,234,,5", [f"1 {N(',')} 2 3 4 {N(',')} {N(',')} 5"]),
	],
)
def test_number_mode_reads_a_thousands_run_without_its_commas(env, text, expected):
	# Decided by the user (2026-11-17): number mode drops the commas of a valid thousands run too.
	result = every_stage(env, [text], stage_settings("number", 0), context(env.module))
	assert shape(env, result) == expected


def language(code):
	return __import__("sys").modules["speech.commands"].LangChangeCommand(code)


def end_utterance():
	return __import__("sys").modules["speech.commands"].EndUtteranceCommand()


@pytest.mark.parametrize(
	("sequence", "expected"),
	[
		(lambda: ["10", " ", "20"], ["1 0", E, "2 0"]),
		(lambda: ["10", language("en"), "20"], ["1 0", E, ("L", "en"), "2 0"]),
		(lambda: ["10", end_utterance(), "20"], ["1 0", "EU", "2 0"]),
		(lambda: ["第1", "章"], ["第1", "章"]),
		(lambda: ["10", "a", "20"], ["1 0", "a", "2 0"]),
		(lambda: ["a 10", "20 b", "c"], ["a 1 0", E, "2 0 b", "c"]),
	],
	ids=[
		"blank-item",
		"language",
		"utterance-end",
		"text-next",
		"text-between",
		"three",
	],
)
def test_number_mode_without_groups_keeps_numbers_in_two_items_apart(env, sequence, expected):
	# Spec §4.3 G2 and O2: one break between a number that ends one spoken item and a number that
	# starts the next spoken item of the utterance, whatever commands lie between; none next to text
	# (U4) and none across an utterance end.
	result = every_stage(env, sequence(), stage_settings("number", 0), context(env.module))
	assert shape(env, result) == expected


# Properties of spec §9.3 (Hypothesis).

PAUSES = st.integers(0, 60)


@SHARED_ENV
@given(raw=RAW_NUMBERS, mode=st.sampled_from(MODES), size=st.integers(1, 12), wait=PAUSES)
def test_property_lone_number_is_its_pieces_with_one_break_between_each_two(env, raw, mode, size, wait):
	# P-G3: a lone number is its rendered pieces, in order, with one number break of the pause
	# between each two, in every mode, at any pause (O1).
	module = env.module
	result = list(module.inject_numbers([raw], stage_settings(mode, size, wait), context(module)))
	pieces = module.numbers.number_pieces(raw, mode, size, N)
	assert result[0::2] == pieces, (raw, result)
	breaks = result[1::2]
	assert len(breaks) == len(pieces) - 1
	assert all(type(item) is module.NumberBreakCommand and item.time == wait for item in breaks)
	assert all(item is breaks[0] for item in breaks)


ITEM = object()
SEPARATORS = st.sampled_from([" ", "  ", " ", "　", ITEM])
SPACED_NUMBERS = st.lists(
	st.tuples(st.text(alphabet="0123456789", min_size=1, max_size=7), SEPARATORS),
	min_size=2,
	max_size=4,
)


def items_of(numbers):
	"""The text items of *numbers*, a list of (number, separator after it): ITEM starts a new item."""
	items, current = [], ""
	for index, (number, separator) in enumerate(numbers):
		current += number
		if index == len(numbers) - 1:
			break
		if separator is ITEM:
			items.append(current)
			current = ""
		else:
			current += separator
	return [*items, current]


@SHARED_ENV
@given(
	numbers=SPACED_NUMBERS,
	mode=st.sampled_from(MODES),
	size=st.integers(0, 10),
	item=st.sampled_from([0, 10, 30]),
	numlan=st.sampled_from(["default", "main", "en"]),
	wait=st.integers(1, 60),
)
def test_property_two_numbers_never_share_a_run(env, numbers, mode, size, item, numlan, wait):
	# P-U5 (decided by the user, 2026-11-01, U5): after every stage, no break-free run of text holds
	# digits of two source numbers; without groups every run is one whole source number, so number
	# mode's own spaces never split a number.
	owners = [index for index, (number, _separator) in enumerate(numbers) for _digit in number]
	result = every_stage(
		env,
		items_of(numbers),
		stage_settings(mode, size, wait, item),
		context(env.module, numlan),
	)
	runs, current, position = [], [], 0
	for entry in result:
		if isinstance(entry, env.BreakCommand):
			runs.append(current)
			current = []
		elif isinstance(entry, str):
			for character in entry:
				if character.isdecimal():
					current.append(owners[position])
					position += 1
	runs.append(current)
	runs = [run for run in runs if run]
	assert position == len(owners), (numbers, result)
	assert all(len(set(run)) == 1 for run in runs), (numbers, result)
	if size == 0:
		assert [(run[0], len(run)) for run in runs] == [
			(index, len(number)) for index, (number, _s) in enumerate(numbers)
		], (
			numbers,
			result,
		)


THOUSANDS_TEXT = st.text(alphabet="0123456789,.a -", max_size=16)


@SHARED_ENV
@given(text=THOUSANDS_TEXT, size=st.integers(1, 10), wait=PAUSES, mode=st.sampled_from(["value", "number"]))
def test_property_groups_after_the_thousands_step(env, text, size, wait, mode):
	# P-U3: value and number modes with groups strip valid thousands separators first, then cut.
	module = env.module
	run_settings, ctx = stage_settings(mode, size, wait), context(module)
	stripped = module.remove_thousands_separators([text], run_settings, ctx)
	both = shape(env, module.inject_numbers(list(stripped), run_settings, ctx))
	alone = shape(env, module.inject_numbers([module.numbers.strip_thousands(text)], run_settings, ctx))
	assert both == alone


NONE_TEXT = st.text(alphabet="0123456789+-.,:aZ共第章。  　", max_size=16)


@SHARED_ENV
@given(text=NONE_TEXT, size=st.integers(1, 10), wait=PAUSES)
def test_property_off_with_groups_keeps_every_character(env, text, size, wait):
	# P-none: off with a group size cuts but changes no character; only with a pause above 0 does
	# the whitespace that only separates two numbers become the gap break (G1).
	module = env.module
	result = list(module.inject_numbers([text], stage_settings("none", size, wait), context(module)))
	parts = list(module._split_numbers_for_language(text))
	gaps = {
		index for index, (_kind, value) in enumerate(parts) if 0 < index < len(parts) - 1 and value.isspace()
	}
	expected = "".join(
		value for index, (_kind, value) in enumerate(parts) if not (wait > 0 and index in gaps)
	)
	assert "".join(item for item in result if isinstance(item, str)) == expected, (text, result)
