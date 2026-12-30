"""STAGES is the single order and log-key source, and stages read settings from their arguments."""

import sys
from types import SimpleNamespace

import pytest
from pipeline_harness import (
	LOG_SWITCH_ORDER,
	ORDER,
	load_pipeline_module,
	punctuation_settings,
	registered_pipeline,
)


def test_stages_order_and_log_keys(monkeypatch):
	module, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))
	assert [stage.log_key for stage in module.STAGES] == ORDER


def test_log_switches_list_each_label_once_in_stage_order(monkeypatch):
	module, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))
	assert module.LOG_SWITCHES == tuple(LOG_SWITCH_ORDER)


@pytest.mark.parametrize(
	"on",
	[(), ("numberLanguage",), ("numberMode",)],
	ids=["none", "other-only", "own-only"],
)
def test_a_stage_logs_under_each_of_its_switches(monkeypatch, on):
	module, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))
	sys.modules["config"].conf["WorldVoice"]["log"] = {
		"enable": True,
		**dict.fromkeys(LOG_SWITCH_ORDER, False),
		**dict.fromkeys(on, True),
	}
	writes = []
	monkeypatch.setattr(module.registry, "pl", SimpleNamespace(write=lambda *args: writes.append(args[1:3])))
	monkeypatch.setattr(module.registry, "current_context", lambda: module.GENERIC_CONTEXT)
	stage = module.Stage(
		"number_mode",
		lambda sequence, s, ctx: list(sequence),
		also_logged_by=("number_language",),
	)
	assert registered_pipeline(monkeypatch, module, [stage]).apply(["a"]) == ["a"]
	assert writes == ([("number_mode", "before"), ("number_mode", "after")] if on else [])


def test_log_switches_list_each_key_once_in_stage_order(monkeypatch):
	module, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))
	f = lambda sequence, s, ctx: sequence
	Stage = module.Stage
	stages = (
		Stage("a", f),
		Stage("b", f, log_switch=False, also_logged_by=("x",)),
		Stage("c", f, also_logged_by=("a", "d")),
		Stage("c", f),
	)
	assert module._log_switches(stages) == ("a", "d", "c")


@pytest.mark.parametrize(
	("on", "pairs"),
	[(("numberMode",), 2), (("numberLanguage",), 1)],
	ids=["mode", "language"],
)
def test_a_number_switch_logs_its_number_stages(monkeypatch, on, pairs):
	# Number-edge-pause spec D4: one number stage, logged by either number switch, labelled "number_mode".
	module, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))
	sys.modules["config"].conf["WorldVoice"]["log"] = {
		"enable": True,
		**dict.fromkeys(LOG_SWITCH_ORDER, False),
		**dict.fromkeys(on, True),
	}
	writes = []
	monkeypatch.setattr(module.registry, "pl", SimpleNamespace(write=lambda *args: writes.append(args[1:3])))
	monkeypatch.setattr(module.registry, "current_context", lambda: module.GENERIC_CONTEXT)
	registered_pipeline(monkeypatch, module).apply(["12,345"])
	assert writes == [("number_mode", "before"), ("number_mode", "after")] * pairs


def test_the_log_shows_each_stage_before_and_after(monkeypatch):
	module, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))
	conf = sys.modules["config"].conf
	conf["general"]["loggingLevel"] = "DEBUG"
	conf["WorldVoice"]["log"] = {"enable": True, "speechViewer": True}
	rows, lines = [], []
	monkeypatch.setattr(module.registry, "pl", SimpleNamespace(write=lambda *row: rows.append(row)))
	monkeypatch.setattr(module.registry, "log", SimpleNamespace(debug=lines.append))
	stages = [
		module.Stage("speech_viewer", lambda sequence, s, ctx: [item.upper() for item in sequence]),
		module.Stage("speech_viewer", lambda sequence, s, ctx: [*sequence, "end"]),
	]
	speech_filter = registered_pipeline(monkeypatch, module, stages)
	lines.clear()
	speech_filter.apply(["a"])
	first, second = rows[0][0], rows[2][0]
	assert first and second and first != second, "one id for the two rows of a stage"
	assert rows == [
		(first, "speech_viewer", "before", ["a"]),
		(first, "speech_viewer", "after", ["A"]),
		(second, "speech_viewer", "before", ["A"]),
		(second, "speech_viewer", "after", ["A", "end"]),
	]
	assert lines == [
		"speech sequence before speech_viewer pipeline: ['a']",
		"speech sequence after speech_viewer pipeline: ['A']",
		"speech sequence before speech_viewer pipeline: ['A']",
		"speech sequence after speech_viewer pipeline: ['A', 'end']",
	]


def test_one_handler_in_front_of_another_add_ons(monkeypatch):
	module, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))
	installs = []
	monkeypatch.setattr(module.speechDictionary, "install", lambda: installs.append("install"))
	monkeypatch.setattr(module.speechDictionary, "uninstall", lambda: installs.append("uninstall"))
	speech_filter = registered_pipeline(monkeypatch, module)
	module.unregister_stages()
	other = lambda sequence: sequence
	speech_filter.register(other)

	module.register_stages()
	assert list(speech_filter.handlers) == [module.registry.pipeline_filter, other]
	module.unregister_stages()
	assert list(speech_filter.handlers) == [other]
	assert installs == ["install", "uninstall"] * 2


@pytest.mark.parametrize("roles", [True, False], ids=["worldvoice", "other"])
def test_one_utterance_reads_the_context_and_settings_once(monkeypatch, roles):
	module, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))
	contexts, settings, seen = [], [], []

	def current_context():
		contexts.append(module.SpeechContext(supports_roles=roles, language="en", number_language="main"))
		return contexts[-1]

	def effective(supports_roles):
		assert supports_roles is roles
		settings.append(punctuation_settings(0))
		return settings[-1]

	def stage_function(sequence, *given):
		seen.append(given)
		return sequence

	monkeypatch.setattr(module.registry, "current_context", current_context)
	monkeypatch.setattr(module.registry, "pipeline_settings", SimpleNamespace(effective=effective))
	stages = [module.Stage(stage.log_key, stage_function) for stage in module.STAGES]
	speech_filter = registered_pipeline(monkeypatch, module, stages)
	# A setting changed between two utterances counts from the second one on.
	for utterance in (1, 2):
		seen.clear()
		assert speech_filter.apply(["a"]) == ["a"]
		assert (len(contexts), len(settings)) == (utterance, utterance)
		assert len(seen) == len(ORDER)
		assert all(given[0] is settings[-1] and given[1] is contexts[-1] for given in seen)


def test_a_failing_log_write_neither_silences_the_stage_nor_floods_the_log(monkeypatch):
	# A stage that raises is skipped, so a raised write would cost the stage's effect.
	module, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))
	sys.modules["config"].conf["WorldVoice"]["log"] = {"enable": True, "speechViewer": True}
	failing = [OSError("disk full")]

	def write(*args):
		if failing[0]:
			# A full disk, or a command whose repr cannot be encoded.
			raise failing[0]

	errors = recorded_errors(monkeypatch, module)
	monkeypatch.setattr(module.registry, "pl", SimpleNamespace(write=write))
	monkeypatch.setattr(module.registry, "current_context", lambda: module.GENERIC_CONTEXT)
	stage = module.Stage("speech_viewer", lambda sequence, s, ctx: [item.upper() for item in sequence])
	speech_filter = registered_pipeline(monkeypatch, module, [stage])
	assert speech_filter.apply(iter(["a"])) == ["A"]
	assert speech_filter.apply(iter(["b"])) == ["B"]
	message = "WorldVoice could not write its pipeline log"
	assert errors == [((message,), {"exc_info": True})], "every failed write of one outage was logged"
	failing[0] = None
	assert speech_filter.apply(iter(["c"])) == ["C"]
	failing[0] = UnicodeEncodeError("utf-8", "\ud800", 0, 1, "surrogates not allowed")
	assert speech_filter.apply(iter(["d"])) == ["D"]
	assert len(errors) == 2, "a new outage after a successful write was not logged"


def shape(sequence):
	return [
		item
		if isinstance(item, str)
		else (type(item).__name__, getattr(item, "time", None), getattr(item, "lang", None))
		for item in sequence
	]


def recorded_errors(monkeypatch, module):
	errors = []
	log = SimpleNamespace(error=lambda *args, **kwargs: errors.append((args, kwargs)), debug=print)
	monkeypatch.setattr(module.registry, "log", log)
	return errors


def every_stage_acts(monkeypatch, roles):
	"""The pipeline with settings and an input that give every stage but speech_viewer something to do."""
	settings = pause_settings("value")
	settings.scaled_item_wait = lambda: 30
	settings.scaled_unspaced_script_space_wait = lambda: 40
	settings.segment_length = 12
	settings.scaled_segment_wait = lambda: 50
	module, _ = load_pipeline_module(monkeypatch, settings)
	monkeypatch.setattr(
		sys.modules["speechDictHandler"],
		"processText",
		lambda text: text.replace("cat", "dog"),
	)
	context = number_context(module, "zh_TW") if roles else module.GENERIC_CONTEXT
	monkeypatch.setattr(module.registry, "current_context", lambda: context)
	return module, ["a cat, 12,345 and 1 2", "中文 日本", "the quick brown fox jumps over"]


STAGE_NAMES = [
	"apply_speech_dictionaries",
	"remove_thousands_separators",
	"inject_numbers",
	"inject_unspaced_script_space_pause",
	"item_wait_factor",
	"inject_punctuation_pause",
	"number_wait_factor",
	"inject_segment_pause",
	"speech_viewer",
]


@pytest.mark.parametrize("roles", [True, False], ids=["worldvoice", "other"])
@pytest.mark.parametrize("after_first_item", [False, True], ids=["before", "after"])
@pytest.mark.parametrize("name", STAGE_NAMES)
def test_a_failing_stage_is_skipped(monkeypatch, name, after_first_item, roles):
	module, sequence = every_stage_acts(monkeypatch, roles)
	errors = recorded_errors(monkeypatch, module)
	assert [stage.fn.__name__ for stage in module.STAGES] == STAGE_NAMES
	index = STAGE_NAMES.index(name)
	stages = module.STAGES
	stage = stages[index]

	def failing(speech_sequence, settings, ctx):
		result = iter(stage.fn(speech_sequence, settings, ctx))
		if after_first_item:
			yield next(result)
		raise RuntimeError("a bug in the stage")

	failing.__name__ = name

	def spoken(table):
		return shape(registered_pipeline(monkeypatch, module, table).apply(iter(sequence)))

	before, after = stages[:index], stages[index + 1 :]
	without = spoken([*before, *after])
	if name != "speech_viewer":
		assert without != spoken(stages), "the stage had nothing to do"
	assert spoken([*before, module.Stage(stage.log_key, failing), *after]) == without
	message = "WorldVoice: pipeline stage %s failed and was skipped"
	assert errors == [((message, name), {"exc_info": True})]


def record_stages(monkeypatch, module):
	"""Turn on the log of speech_viewer; return the rows written, without their id."""
	sys.modules["config"].conf["WorldVoice"]["log"] = {"enable": True, "speechViewer": True}
	rows = []
	monkeypatch.setattr(module.registry, "pl", SimpleNamespace(write=lambda _id, *row: rows.append(row)))
	return rows


def spoken_through(monkeypatch, module, stage_function):
	"""What the filter gives for "a", "b", each read once, when *stage_function* is the only stage."""
	stage = module.Stage("speech_viewer", stage_function)
	return registered_pipeline(monkeypatch, module, [stage]).apply(iter(["a", "b"]))


@pytest.mark.parametrize("recording", [False, True])
def test_a_stage_that_changes_its_input_and_fails_changes_nothing(monkeypatch, recording):
	module, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))
	recorded_errors(monkeypatch, module)
	if recording:
		record_stages(monkeypatch, module)
	monkeypatch.setattr(module.registry, "current_context", lambda: module.GENERIC_CONTEXT)

	def stage_function(sequence, settings, ctx):
		sequence[0] = "changed"
		sequence.pop()
		raise RuntimeError("a bug in the stage")

	assert spoken_through(monkeypatch, module, stage_function) == ["a", "b"]


def test_a_stage_that_fails_while_its_log_is_recorded_is_skipped(monkeypatch):
	module, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))
	errors = recorded_errors(monkeypatch, module)
	rows = record_stages(monkeypatch, module)
	monkeypatch.setattr(module.registry, "current_context", lambda: module.GENERIC_CONTEXT)

	def stage_function(sequence, settings, ctx):
		yield "changed"
		raise RuntimeError("a bug in the stage")

	assert spoken_through(monkeypatch, module, stage_function) == ["a", "b"]
	assert rows == [("speech_viewer", "before", ["a", "b"])]
	assert len(errors) == 1


def test_a_failing_stage_is_logged_once_per_outage(monkeypatch):
	module, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))
	errors = recorded_errors(monkeypatch, module)
	monkeypatch.setattr(module.registry, "current_context", lambda: number_context(module, "main"))
	failing = [True]

	def stage_function(sequence, settings, ctx):
		if failing[0]:
			raise RuntimeError("a bug in the stage")
		return sequence

	first, second = (module.Stage("speech_viewer", stage_function) for _ in range(2))
	speech_filter = registered_pipeline(monkeypatch, module, [first])
	assert [speech_filter.apply(["a"]) for _ in range(2)] == [["a"]] * 2
	assert len(errors) == 1, "every failure of one outage was logged"
	registered_pipeline(monkeypatch, module, [second]).apply(["a"])
	assert len(errors) == 2, "the outage of one stage hid the failure of another"
	speech_filter = registered_pipeline(monkeypatch, module, [first])
	failing[0] = False
	speech_filter.apply(["a"])
	failing[0] = True
	speech_filter.apply(["a"])
	assert len(errors) == 3, "a new outage after a success was not logged"


@pytest.mark.parametrize("unreadable", ["settings", "context"])
def test_unreadable_settings_are_logged_once_per_outage(monkeypatch, unreadable):
	module, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))
	errors = recorded_errors(monkeypatch, module)
	broken = {"settings": False, "context": False, "stage": False}

	def read(what, value):
		if broken[what]:
			raise KeyError("pipeline")
		return value

	def last_stage(sequence, settings, ctx):
		return read("stage", [item.upper() for item in sequence])

	effective = lambda supports_roles: read("settings", punctuation_settings(0))
	monkeypatch.setattr(module.registry, "pipeline_settings", SimpleNamespace(effective=effective))
	monkeypatch.setattr(module.registry, "current_context", lambda: read("context", module.GENERIC_CONTEXT))
	stages = [*module.STAGES[:-1], module.Stage("speech_viewer", last_stage)]
	speech_filter = registered_pipeline(monkeypatch, module, stages)
	unread = "WorldVoice: the speech pipeline could not read its settings and was skipped"

	for _outage in (1, 2):
		errors.clear()
		broken[unreadable] = True
		assert [speech_filter.apply(iter(["a", "b"])) for _ in range(2)] == [["a", "b"]] * 2
		assert errors == [((unread,), {"exc_info": True})]
		broken[unreadable] = False
		# The outage of the settings does not count as one of the stages.
		broken["stage"] = True
		assert speech_filter.apply(["a"]) == ["a"]
		(_unread, ((message, *arguments), _options)) = errors
		assert "last_stage" in message % tuple(arguments)
		broken["stage"] = False
		assert speech_filter.apply(["a"]) == ["A"]


@pytest.mark.parametrize(
	("text", "numbers"),
	[("1 2", ("1", "2")), ("10\u00a0000", ("10", "000"))],
	ids=["space", "no-break-space"],
)
def test_number_language_and_number_wait_pause_between_numbers(monkeypatch, text, numbers):
	# Decided by the user (2026-10-22): "10 000" with a no-break space is two numbers, with or
	# without a number language.
	settings = punctuation_settings(0)
	settings.scaled_number_wait = lambda: 10
	module, _ = load_pipeline_module(monkeypatch, settings)
	ctx = module.SpeechContext(
		supports_roles=True,
		language="zh",
		number_language="en",
		default_voice_name="Z",
		default_voice_language="zh",
		voice_name_for_language={"zh": "Z", "en": "E"}.get,
	)
	monkeypatch.setattr(module.registry, "current_context", lambda: ctx)
	sequence = registered_pipeline(monkeypatch, module).apply([text])
	first, second = numbers
	assert [
		getattr(item, "lang", item) if not isinstance(item, module.NumberBreakCommand) else ("NB", item.time)
		for item in sequence
	] == ["en", first, "zh", ("NB", 10), "en", second, "zh"]


def test_thousands_removal_runs_before_number_language(monkeypatch):
	settings = punctuation_settings(0)
	settings.number_mode = "value"
	module, _ = load_pipeline_module(monkeypatch, settings)
	ctx = module.SpeechContext(
		supports_roles=True,
		language="zh",
		number_language="en",
		default_voice_name="Z",
		default_voice_language="zh",
		voice_name_for_language={"zh": "Z", "en": "E"}.get,
	)
	monkeypatch.setattr(module.registry, "current_context", lambda: ctx)
	sequence = registered_pipeline(monkeypatch, module).apply(["12,345,678"])
	assert [getattr(item, "lang", item) for item in sequence] == ["en", "12345678", "zh"]


def test_symbol_names_without_a_number_language_voice_use_the_default_voice_locale(monkeypatch):
	# No voice for the number language: get_voice_name_for_language gives the default voice
	# (voices/manager.py:295-299), so deduplication drops the wrapper and the name comes from the
	# default voice's locale (decided by the user, 2026-10-22, Q1 A; replaces the number-unify F2
	# expectation of the number language's table).
	settings = punctuation_settings(0)
	settings.number_mode = "number"
	module, _ = load_pipeline_module(monkeypatch, settings)
	ctx = module.SpeechContext(
		supports_roles=True,
		language="zh_TW",
		number_language="en",
		default_voice_name="Z",
		default_voice_language="zh_TW",
		voice_name_for_language=lambda language: "Z",
		voice_locale_for_language=lambda language: "zh_TW",
	)
	monkeypatch.setattr(module.registry, "current_context", lambda: ctx)
	sequence = registered_pipeline(monkeypatch, module).apply(["2\u00d73"])
	assert [item for item in sequence if isinstance(item, str)] == ["2 multiplication sign zh tw 3"]
	assert not any(hasattr(item, "lang") for item in sequence)


def pause_settings(number_mode, group_size=2):
	settings = punctuation_settings(20)
	settings.number_mode = number_mode
	settings.scaled_number_wait = lambda: 10
	settings.group_size = group_size
	return settings


def break_types(sequence):
	return {(type(item).__name__, item.time) for item in sequence if not isinstance(item, str)}


# Scope "all" with another synth: NVDA's speechXml (OneCore) finds a command's converter by
# its class name, so a BreakCommand subclass would end the utterance there.
def test_other_synths_get_only_plain_breaks_from_the_stages(monkeypatch):
	module, _ = load_pipeline_module(monkeypatch, pause_settings("value"))
	monkeypatch.setattr(module.registry, "current_context", lambda: module.GENERIC_CONTEXT)
	result = registered_pipeline(monkeypatch, module).apply(["共 12 34 個. 5678 and 3"])
	assert break_types(result) == {("BreakCommand", 10), ("BreakCommand", 20)}


@pytest.mark.parametrize("roles", [True, False], ids=["worldvoice", "other"])
def test_a_failing_stage_leaves_another_synth_only_plain_breaks(monkeypatch, roles):
	module, BreakCommand = load_pipeline_module(monkeypatch, punctuation_settings(0))
	recorded_errors(monkeypatch, module)
	context = number_context(module, "main", roles=roles)
	monkeypatch.setattr(module.registry, "current_context", lambda: context)
	seen = []

	def pausing(sequence, settings, ctx):
		return [*sequence, module.NumberBreakCommand(10)]

	def failing(sequence, settings, ctx):
		raise RuntimeError("a bug in the stage")

	def looking(sequence, settings, ctx):
		seen.extend(sequence)
		return sequence

	stages = [module.Stage("speech_viewer", function) for function in (pausing, failing, looking)]
	result = registered_pipeline(monkeypatch, module, stages).apply(["a"])
	# The stages after it tell the pauses apart; only the synth gets plain ones.
	assert [type(item) for item in seen] == [str, module.NumberBreakCommand]
	assert [type(item) for item in result] == [str, module.NumberBreakCommand if roles else BreakCommand]


def test_another_synth_gets_plain_breaks_when_every_stage_fails(monkeypatch):
	# NVDA's speechXml drops the rest of the text at a command it does not know.
	module, BreakCommand = load_pipeline_module(monkeypatch, punctuation_settings(0))
	recorded_errors(monkeypatch, module)
	monkeypatch.setattr(module.registry, "current_context", lambda: module.GENERIC_CONTEXT)

	def failing(sequence, settings, ctx):
		raise RuntimeError("a bug in the stage")

	stages = [module.Stage(stage.log_key, failing) for stage in module.STAGES]
	result = registered_pipeline(monkeypatch, module, stages).apply(["a", module.NumberBreakCommand(10)])
	assert [type(item) for item in result] == [str, BreakCommand]
	assert result[1].time == 10


# Which breaks language detection reads through: the pauses a stage puts inside one NVDA item
# (spec fix/leading-punctuation-language U5, U6, D8, D12).
@pytest.mark.parametrize(
	("name", "expected"),
	[
		("InternalPunctuationBreakCommand", True),
		("SegmentBreakCommand", True),
		("NumberBreakCommand", True),
		("NumberEdgeBreakCommand", True),
		("UnspacedSpaceBreakCommand", True),
		("NumberItemEdgeBreakCommand", False),
		("PunctuationBreakCommand", False),
		("BreakCommand", False),
	],
)
def test_is_internal_break(monkeypatch, name, expected):
	module, _ = load_pipeline_module(monkeypatch, pause_settings("value", 0))
	assert module.is_internal_break(getattr(module, name)(10)) is expected


def test_a_synth_without_roles_gets_a_plain_space_pause(monkeypatch):
	settings = pause_settings("value", 0)
	settings.scaled_unspaced_script_space_wait = lambda: 10
	module, BreakCommand = load_pipeline_module(monkeypatch, settings)
	monkeypatch.setattr(module.registry, "current_context", lambda: module.GENERIC_CONTEXT)
	result = registered_pipeline(monkeypatch, module).apply(["中文 日本"])
	assert [(type(item), item.time) for item in result if not isinstance(item, str)] == [(BreakCommand, 10)]


# Review I1, decided by the user (2026-11-10, option b): a number wrapped for a specific number language
# at its item's edge does not hide the item boundary. With the wrappers taken out, the stages give what
# the same items give under "main", where the stages wrap nothing.
ITEM_EDGE_ITEMS = {
	"end": ["abc 12", '"x"'],
	"start": ['"x"', "12 abc"],
	"end-start": ["abc 12", "34 def"],
	"alone": ["a", "12", "b"],
	"mark-before": ["abc.", "12"],
	"numbers": ["12", "34"],
}
# (group_size, number_wait, punctuation, remove, item_wait)
ITEM_EDGE_SETTINGS = {
	"plain": (0, 0, False, False, 10),
	"number-pause": (0, 10, False, False, 10),
	"groups": (3, 10, False, False, 10),
	# The punctuation settings act only on an item with a mark at its end, so only on "mark-before".
	"groups-punctuation": (3, 0, True, False, 10),
	"number-pause-punctuation": (0, 10, True, False, 10),
	# Removal drops the last mark of the item before a number language's wrapper too.
	"punctuation-remove": (0, 0, True, True, 10),
	"punctuation-remove-item0": (0, 0, True, True, 0),
}


def without_wrappers(module, sequence):
	"""*sequence* without WVLangChangeCommands, the texts they separated joined, whitespace dropped."""
	result = []
	for item in sequence:
		if isinstance(item, module.WVLangChangeCommand):
			continue
		if isinstance(item, str) and result and isinstance(result[-1], str):
			result[-1] += item
		else:
			result.append(item)
	return [
		"".join(item.split()) if isinstance(item, str) else (type(item).__name__, item.time)
		for item in result
		if not isinstance(item, str) or item.strip()
	]


@pytest.mark.parametrize(
	("items", "group_size", "number_wait", "punctuation", "remove", "item_wait"),
	[
		pytest.param(items, *options, id=f"{name}-{place}")
		for name, options in ITEM_EDGE_SETTINGS.items()
		for place, items in ITEM_EDGE_ITEMS.items()
		if place == "mark-before" or "punctuation" not in name
	],
)
def test_a_number_at_an_item_edge_keeps_the_items_apart(
	monkeypatch,
	items,
	group_size,
	number_wait,
	punctuation,
	remove,
	item_wait,
):
	settings = pause_settings("value", group_size)
	settings.scaled_item_wait = lambda: item_wait
	settings.scaled_number_wait = lambda: number_wait
	settings.punctuation_pause_enabled = punctuation
	settings.remove_punctuation_characters = remove
	module, _ = load_pipeline_module(monkeypatch, settings)
	results = {}
	for numlan in ("zh_TW", "main"):
		context = number_context(module, numlan)
		monkeypatch.setattr(module.registry, "current_context", lambda context=context: context)
		results[numlan] = registered_pipeline(monkeypatch, module).apply(list(items))
	assert any(isinstance(item, module.WVLangChangeCommand) for item in results["zh_TW"])
	assert without_wrappers(module, results["zh_TW"]) == without_wrappers(module, results["main"])


# Numbers wrapped for detection (phase 35 spec §4.4, batch 1 review C1).


class Marker:
	"""A speech command no stage knows, such as NVDA's IndexCommand."""


def number_context(module, numlan, *, roles=True):
	return module.SpeechContext(
		supports_roles=roles,
		language="en",
		number_language=numlan,
		default_voice_name="A:en",
		default_voice_language="en",
		voice_name_for_language={"en": "A:en", "zh_TW": "B:zh"}.get,
	)


def wrapped_shape(module, sequence):
	result = []
	for item in sequence:
		if isinstance(item, module.NumberBreakCommand):
			result.append("NB")
		elif hasattr(item, "lang"):
			result.append(("lang", item.lang))
		else:
			result.append(item)
	return result


def wrap(monkeypatch, sequence, numlan):
	module, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))
	items = sequence(module) if callable(sequence) else sequence
	return module, list(module.wrap_numbers_for_detection(items, number_context(module, numlan)))


EN = ("lang", "en")


@pytest.mark.parametrize(
	("sequence", "expected"),
	[
		(lambda module: ["a 12,5 b"], ["a ", EN, "12,5", EN, " b"]),
		(
			lambda module: ["1", module.NumberBreakCommand(0), "2"],
			[EN, "1", EN, "NB", EN, "2", EN],
		),
	],
	ids=["value", "number"],
)
def test_wrap_numbers_for_detection_wraps_every_match(monkeypatch, sequence, expected):
	module, result = wrap(monkeypatch, sequence, "main")
	assert wrapped_shape(module, result) == expected


def test_wrap_numbers_for_detection_uses_the_locale(monkeypatch):
	module, result = wrap(monkeypatch, ["a 1"], "zh_TW")
	assert wrapped_shape(module, result) == ["a ", ("lang", "zh_TW"), "1", EN]


def test_wrap_numbers_for_detection_tracks_language_commands(monkeypatch):
	def sequence(module):
		nvda = sys.modules["speech.commands"].LangChangeCommand
		return [nvda("de"), "1", nvda(None), "2", module.WVLangChangeCommand("ja"), "3"]

	module, result = wrap(monkeypatch, sequence, "main")
	de, ja = ("lang", "de"), ("lang", "ja")
	assert wrapped_shape(module, result) == [de, de, "1", de, ("lang", None), EN, "2", EN, ja, ja, "3", ja]


def test_wrap_numbers_for_detection_leaves_a_sign_after_a_word_with_it(monkeypatch):
	# Decided by the user (2026-10-23, U1).
	module, result = wrap(monkeypatch, ["x-1 (-2)"], "main")
	assert wrapped_shape(module, result) == ["x-", EN, "1", EN, " (", EN, "-2", EN, ")"]


def test_wrap_numbers_for_detection_drops_empty_texts(monkeypatch):
	module, result = wrap(monkeypatch, ["", "12", " "], "main")
	assert wrapped_shape(module, result) == [EN, "12", EN, " "]


def detect_numbers(monkeypatch, sequence, numlan, *, roles=True, detect=None):
	module, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))
	items = sequence(module) if callable(sequence) else sequence
	ctx = number_context(module, numlan, roles=roles)
	result = module.detect_with_number_language(items, detect or (lambda seq: seq), ctx)
	return module, items, result


@pytest.mark.parametrize(
	("numlan", "roles"),
	[("default", True), ("en", False)],
	ids=["follow", "other-synth"],
)
def test_detection_wraps_nothing_for_follow_or_another_synth(monkeypatch, numlan, roles):
	_module, items, result = detect_numbers(
		monkeypatch,
		lambda module: ["a1", module.WVLangChangeCommand("zh"), "2"],
		numlan,
		roles=roles,
	)
	assert len(result) == len(items) and all(after is before for after, before in zip(result, items))


def test_detection_sees_the_wrapped_numbers(monkeypatch):
	seen = []
	module, _items, _result = detect_numbers(
		monkeypatch,
		["a 1"],
		"main",
		detect=lambda seq: seen.extend(seq) or seq,
	)
	assert wrapped_shape(module, seen) == ["a ", EN, "1", EN]


@pytest.mark.parametrize(
	("sequence", "expected"),
	[
		# The voice stays: the item comes back whole.
		(["the 1st item"], ["the 1st item"]),
		(["Is it 5?"], ["Is it 5?"]),
		# Two items stay two items.
		(["a", "12", "b"], ["a", "12", "b"]),
		# The voice changes: the wrappers stay and so does the split.
		(["a 1 b"], ["a ", ("lang", "zh_TW"), "1", EN, " b"]),
	],
	ids=["ordinal", "question", "items", "voice-change"],
)
def test_detection_rejoins_what_the_wrappers_split_where_the_voice_stays(monkeypatch, sequence, expected):
	numlan = "zh_TW" if sequence == ["a 1 b"] else "main"
	module, _items, result = detect_numbers(monkeypatch, sequence, numlan)
	assert wrapped_shape(module, result) == expected


def test_detection_keeps_nvdas_language_commands_and_other_commands_between_items(monkeypatch):
	marker = Marker()

	def sequence(module):
		nvda = sys.modules["speech.commands"].LangChangeCommand
		return [nvda("en"), "1", marker, "2", nvda(None), "x 3"]

	module, items, result = detect_numbers(monkeypatch, sequence, "main")
	assert wrapped_shape(module, result) == [EN, "1", marker, "2", ("lang", None), "x 3"]
	assert result[0] is items[0] and result[4] is items[4]


def test_detection_keeps_the_commands_detection_adds(monkeypatch):
	# Detection's own switch right after a number is not a wrapper: nothing joins across it.
	module, _ = load_pipeline_module(monkeypatch, punctuation_settings(0))

	def detect(sequence):
		sequence = list(sequence)
		index = sequence.index("中")
		return [*sequence[:index], module.WVLangChangeCommand("zh_TW"), *sequence[index:]]

	result = module.detect_with_number_language(["1中"], detect, number_context(module, "main"))
	assert wrapped_shape(module, result) == ["1", ("lang", "zh_TW"), "中"]


def test_plain_breaks_keep_the_times(monkeypatch):
	module, BreakCommand = load_pipeline_module(monkeypatch, punctuation_settings(0))
	sequence = [
		module.NumberEdgeBreakCommand(10),
		module.NumberBreakCommand(10),
		module.PunctuationBreakCommand(20),
		BreakCommand(5),
		"x",
	]
	result = module._plain_breaks(sequence)
	assert [type(item) for item in result] == [BreakCommand] * 4 + [str]
	assert [item.time for item in result[:4]] == [10, 10, 20, 5]
	assert result[4] == "x"
