"""The engine and log switches, stored in the normal configuration whatever profile is active.

They run over NVDA's own AggregatedSection, whose caches decide which way of writing keeps the values.
"""

import ast
import copy
from types import SimpleNamespace

import pytest
from addon_loader import WORLDVOICE, load_source
from nvda_profiles import Profile, ProfiledConf
from nvda_stubs import StubModules, configobj_stub
from source_rules import SYNTH, addon_files, without_vendored


@pytest.fixture
def env(monkeypatch):
	stubs = StubModules(monkeypatch)
	configobj_stub(stubs)
	logged = []

	def record(level):
		return lambda message: logged.append((level, message))

	stubs.module("logHandler", log=SimpleNamespace(info=record("info"), debugWarning=record("debugWarning")))
	config = stubs.module("config", conf=None)
	module = load_source(monkeypatch, "global_switches_under_test", WORLDVOICE / "globalSwitches.py")

	def configure(base, *names, **profiles):
		config.conf = ProfiledConf(base, **profiles)
		config.conf.activate(*names)
		return config.conf

	return SimpleNamespace(module=module, configure=configure, logged=logged)


def section(name, **values):
	return {"WorldVoice": {name: values}}


@pytest.mark.parametrize(
	"base",
	[{}, {"WorldVoice": {}}, {"WorldVoice": {"engine": {"SAPI5": "False"}, "pipeline": {"scope": "all"}}}],
	ids=["no-section", "empty-section", "other-values"],
)
def test_store_with_a_profile_active_changes_only_the_normal_configuration(env, base):
	# The profile has a value of its own, from a WorldVoice before 7.2. One without any is the profile of
	# test_the_completion_switch_is_stored_in_the_normal_configuration.
	base, word = copy.deepcopy(base), section("engine", VE="False")
	expected = copy.deepcopy(base)
	expected.setdefault("WorldVoice", {}).setdefault("engine", {})["VE"] = True
	word_before = copy.deepcopy(word)
	conf = env.configure(base, "word", word=word)
	# NVDA has read the section, and so remembers which configurations have it.
	conf["WorldVoice"]["engine"]
	switches = env.module.engine_switches

	switches.store({"VE": True})

	assert (base, word, conf.dirty) == (expected, word_before, set())
	assert switches.is_on("VE") and switches.stored() == expected["WorldVoice"]["engine"]
	conf.activate()
	assert switches.is_on("VE")
	assert conf["WorldVoice"]["engine"]["VE"] is True


@pytest.mark.parametrize("stored", [True, False])
def test_a_profile_changes_no_switch(env, stored):
	env.configure(
		section("log", enable=str(stored)),
		"word",
		"excel",
		word=section("log", enable=str(not stored), speechViewer="True"),
		excel=section("log", enable=str(not stored)),
	)
	switches = env.module.log_switches
	assert (switches.is_on("enable"), switches.is_on("speechViewer")) == (stored, False)
	assert switches.stored() == {"enable": str(stored)}


@pytest.mark.parametrize(
	"read_first",
	[("WorldVoice",), ("WorldVoice", "engine"), ("WorldVoice", "pipeline")],
)
def test_switches_stored_first_survive_a_later_write_through_nvda(env, read_first):
	# A new installation: NVDA has looked for the section, which the normal configuration lacks. NVDA
	# makes the section itself at its next write, in place of one it does not know of.
	base = {}
	conf = env.configure(base)
	read = conf
	for name in read_first:
		read = read[name]

	env.module.engine_switches.store({"VE": True})
	conf["WorldVoice"]["pipeline"]["x"] = 5

	assert base == {"WorldVoice": {"engine": {"VE": True}, "pipeline": {"x": 5}}}
	assert env.module.engine_switches.is_on("VE")
	assert conf["WorldVoice"]["engine"]["VE"] is True


def test_switches_follow_the_configuration_nvda_loads(env):
	old = section("log", enable="True")
	conf = env.configure(old)
	switches = env.module.log_switches
	assert switches.is_on("enable")
	new = {}
	conf.load(new)
	assert not switches.is_on("enable")
	switches.store({"enable": True})
	assert (old, new) == (section("log", enable="True"), section("log", enable=True))


@pytest.mark.parametrize("names", [(), ("word",)], ids=["normal-first", "profile-first"])
def test_storing_keeps_nothing_from_the_last_time(env, names):
	# One object for the whole run of NVDA: a remembered configuration, or a remembered way to it,
	# would store the later switches in the profile or in a configuration that is gone.
	base, word = {}, section("engine", VE="False")
	conf = env.configure(base, *names, word=word)
	switches = env.module.engine_switches
	switches.store({"VE": True})

	conf.activate(*(() if names else ("word",)))
	conf["WorldVoice"]["engine"]
	switches.store({"SAPI5": True})
	assert (base, word) == (section("engine", VE=True, SAPI5=True), section("engine", VE="False"))

	new = {}
	conf.load(new)
	conf["WorldVoice"]["engine"]
	switches.store({"OneCore": True})
	conf["WorldVoice"]["pipeline"]["x"] = 5
	assert new == {"WorldVoice": {"engine": {"OneCore": True}, "pipeline": {"x": 5}}}
	conf.activate("word")
	switches.store({"Espeak": True})
	assert new["WorldVoice"]["engine"] == {"OneCore": True, "Espeak": True}
	assert base == section("engine", VE=True, SAPI5=True)


# What the add-on stores, what NVDA writes to the file, and a few more words: enough to tell NVDA's reading
# from bool(), from a comparison with "True" and from a short list of words. The full list is NVDA's own.
@pytest.mark.parametrize(
	("stored", "expected"),
	[
		*((value, True) for value in (True, "True", "on", "yes")),
		*((value, False) for value in (False, "False", "0")),
	],
)
def test_a_switch_is_read_as_nvda_reads_a_boolean(env, stored, expected):
	conf = env.configure(section("log", enable=stored))
	assert env.module.log_switches.is_on("enable") is expected
	assert conf["WorldVoice"]["log"]["enable"] is expected
	assert env.logged == []


@pytest.mark.parametrize("base", [{}, {"WorldVoice": {}}, section("log")])
def test_a_switch_that_is_not_stored_is_off(env, base):
	before = copy.deepcopy(base)
	env.configure(base)
	switches = env.module.log_switches
	assert (switches.is_on("enable"), switches.stored(), base) == (False, {}, before)


def test_a_refused_switch_is_off_and_reported_once(env):
	env.configure(section("log", enable="maybe"))
	switches = env.module.log_switches
	assert (switches.is_on("enable"), switches.is_on("enable")) == (False, False)
	((level, message),) = env.logged
	assert level == "debugWarning"
	assert "'enable'" in message and '"maybe"' in message


@pytest.mark.parametrize("names", [(), ("word",)], ids=["normal", "profile"])
def test_storing_replaces_a_refused_switch(env, names):
	base = section("log", enable="maybe")
	env.configure(base, *names, word={})
	env.module.log_switches.store({"enable": False})
	assert base == section("log", enable=False)


@pytest.mark.parametrize("names", [(), ("word",)], ids=["normal", "profile"])
def test_the_completion_switch_is_stored_in_the_normal_configuration(env, names):
	# No panel does it: a user types this in NVDA's Python console, whatever profile is active.
	base, word = {}, {}
	env.configure(base, *names, word=word)
	switches = env.module.completion_switches
	switches.store({"legacyDone": True})
	assert switches.is_on("legacyDone")
	assert (base, word) == (section("completion", legacyDone=True), {})


def test_stored_hands_out_a_copy(env):
	base = section("engine", VE="True")
	env.configure(base)
	env.module.engine_switches.stored()["VE"] = False
	assert base == section("engine", VE="True")


def test_switches_in_active_profiles_are_reported_in_one_line(env):
	named = {
		"word": Profile(section("engine", VE="True"), "word"),
		"chrome": Profile({"WorldVoice": {"log": {"enable": "True"}, "engine": {}}}, "chrome"),
		"excel": Profile({"WorldVoice": {"pipeline": {"scope": "all"}, "log": {}}}, "excel"),
		"empty": Profile({}, "empty"),
		"inactive": Profile(section("log", enable="True"), "inactive"),
	}
	base = Profile(section("engine", VE="True"))
	conf = env.configure(base, "word", "excel", "chrome", "empty", **named)
	env.module.report_profile_switches()
	((level, message),) = env.logged
	assert level == "info"
	assert "word, chrome" in message
	assert not any(name in message for name in ("excel", "empty", "inactive"))
	env.logged.clear()
	conf.activate("excel", "empty")
	env.module.report_profile_switches()
	assert env.logged == []


def other_readers(source):
	"""The lines of source that take the WorldVoice section, but not at once one of its other sections.

	The section is conf["WorldVoice"], where conf is no section itself: conf["speech"]["WorldVoice"] holds
	NVDA's own settings of the synthesizer.
	"""
	tree = ast.parse(source)
	parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
	lines = []
	for node in ast.walk(tree):
		if isinstance(node, ast.Subscript):
			taken, key = node.value, node.slice
		elif isinstance(node, ast.Call) and getattr(node.func, "attr", None) == "get" and node.args:
			taken, key = node.func.value, node.args[0]
		else:
			continue
		if getattr(key, "value", None) != "WorldVoice":
			continue
		if ast.unparse(taken).endswith((".spec", "['speech']")):
			continue
		use = parents[node]
		section = use.slice if isinstance(use, ast.Subscript) and use.value is node else None
		if not isinstance(section, ast.Constant) or section.value in ("engine", "log", "completion"):
			lines.append(node.lineno)
	return lines


@pytest.mark.parametrize(
	("line", "found"),
	[
		('config.conf["WorldVoice"]["engine"]', True),
		('config.conf["WorldVoice"][self.field][k] = value', True),
		('section = conf_provider()["WorldVoice"]', True),
		('conf.get("WorldVoice", {})["log"]', True),
		('conf.get("WorldVoice").get("log")', True),
		('config.conf["WorldVoice"]["completion"]', True),
		('config.conf["WorldVoice"]["pipeline"]', False),
		('config.conf["speech"]["WorldVoice"]["voice"] = name', False),
		('conf.spec["WorldVoice"] = {}', False),
	],
)
def test_other_readers_finds_each_way_to_the_section(line, found):
	assert other_readers(line) == ([1] if found else [])


def test_only_the_global_switches_take_their_sections():
	found = {
		name: lines
		for name, path in without_vendored(addon_files()).items()
		if (lines := other_readers(path.read_text(encoding="utf-8")))
	}
	assert list(found) == [SYNTH + "globalSwitches.py"]
