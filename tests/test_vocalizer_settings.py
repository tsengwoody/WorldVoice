"""What the settings of VE and Cerence send to the engine, and what NVDA reads back.

The engines take the speech rate and the pitch in percent of normal, on a logarithmic scale. With rate
boost Sonic changes the speed instead, and the engine speaks at its normal rate. The settings the original
add-ons store in NVDA's configuration are theirs: WorldVoice does not read or change them.
"""

import sys

import pytest
from worldvoice_cancel_wrapper_harness import (
	end_process,
	give_voices,
	install_sonic,
	load_usable_engine,
	set_and_wait,
	speak_and_wait,
)

# What the engine gets for each setting from 0 to 100. Rate and pitch share the lower half.
_SLOW = """
	50 51 51 52 53 54 54 55 56 57 57 58 59 60 61 62 62 63 64 65 66 67 68 69 70 71 72 73 74 75 76 77 78 79
	80 81 82 84 85 86 87 88 90 91 92 93 95 96 97 99 100
"""
RATES = f"""{_SLOW}
	103 106 109 112 115 118 121 125 128 132 136 139 143 147 152 156 160 165 169 174 179 184 189 195 200
	206 211 217 223 230 236 243 250 257 264 271 279 287 295 303 312 320 329 339 348 358 368 378 389 400
"""
PITCHES = f"""{_SLOW}
	101 103 104 106 107 109 110 112 113 115 116 118 120 121 123 125 127 128 130 132 134 136 138 139 141
	143 145 147 149 152 154 156 158 160 162 165 167 169 172 174 177 179 182 184 187 189 192 195 197 200
"""
# The engine takes whole numbers, so these four settings read back as their neighbour.
READ_BACK = {2: 1, 5: 6, 10: 9, 15: 16}
VOICES = {"en_US": ["Ava"], "ru_RU": ["Milena"]}


@pytest.fixture(params=["VE", "Cerence"])
def engine(request):
	return request.param


@pytest.fixture
def env(engine, monkeypatch):
	env = load_usable_engine(monkeypatch, engine)
	env.core = env.new_core()
	yield env
	env.core.terminate()


def command(name, **attributes):
	result = getattr(sys.modules["speech.commands"], name)()
	vars(result).update(attributes)
	return result


def written(env, parameter):
	return [value for _handle, id, value in env.parameters.writes if id == getattr(env.types, parameter)]


@pytest.mark.parametrize(
	("setting", "parameter", "values", "read_back"),
	[
		("rate", "VE_PARAM_SPEECHRATE", [int(value) for value in RATES.split()], READ_BACK),
		("pitch", "VE_PARAM_PITCH", [int(value) for value in PITCHES.split()], READ_BACK),
		("volume", "VE_PARAM_VOLUME", list(range(101)), {}),
	],
	ids=["rate", "pitch", "volume"],
)
def test_every_value_reaches_the_engine_and_reads_back(env, setting, parameter, values, read_back):
	reads = []
	for percent in range(101):
		set_and_wait(env.core, setting, percent)
		reads.append(getattr(env.core, setting))
	assert written(env, parameter) == values
	assert len(env.parameters.writes) == 101
	assert reads == [read_back.get(percent, percent) for percent in range(101)]


def test_rate_boost_moves_the_rate_from_the_engine_to_sonic(env, monkeypatch):
	streams = install_sonic(monkeypatch)
	env.audio = [b"\x01\x02" * 8]
	core = env.core
	core.rateBoost = True
	assert core.rateBoost
	for percent, speed in ((0, 0.5), (50, 3.25), (100, 6.0)):
		core.rate = percent
		speak_and_wait(core, "boosted")
		assert streams[-1].speeds == [speed]
		assert written(env, "VE_PARAM_SPEECHRATE")[-1] == 100
		assert core.rate == percent
	core.rateBoost = False
	assert not core.rateBoost
	speak_and_wait(core, "normal")
	assert streams[-1].speeds == [1.0]
	assert written(env, "VE_PARAM_SPEECHRATE")[-1] == 400
	assert core.rate == 100


def test_switching_rate_boost_keeps_the_rate(env):
	core = env.core
	for percent in range(101):
		set_and_wait(core, "rate", percent)
		for boost in (True, False):
			set_and_wait(core, "rateBoost", boost)
			assert core.rate == READ_BACK.get(percent, percent), (percent, boost)


@pytest.mark.parametrize(
	("setting", "value", "parameter", "sent"),
	[
		("rate", 75, "VE_PARAM_SPEECHRATE", 200),
		("rateBoost", True, "VE_PARAM_SPEECHRATE", 100),
		("pitch", 75, "VE_PARAM_PITCH", 141),
		("volume", 75, "VE_PARAM_VOLUME", 75),
	],
	ids=["rate", "rateBoost", "pitch", "volume"],
)
def test_a_setting_waits_for_the_text_being_spoken(env, monkeypatch, setting, value, parameter, sent):
	during = []

	def native(instance, text):
		setattr(env.core, setting, value)
		during.append((getattr(env.core, setting), list(env.parameters.writes)))
		end_process(env, instance)

	monkeypatch.setattr(env.native, "processText2Speech", native)
	speak_and_wait(env.core, "text")
	# The new value reads back at once; the engine, which must not get it beside its own work, later.
	assert during == [(value, [])]
	assert written(env, parameter) == [sent]


def test_each_voice_keeps_its_own_rate_and_pitch(engine, monkeypatch):
	env = load_usable_engine(monkeypatch, engine)
	give_voices(env, monkeypatch, VOICES)
	streams = install_sonic(monkeypatch)
	env.audio = [b"\x01\x02" * 8]
	core = env.core = env.new_core()
	# After each text, what every opened voice has: its rates, then its pitches.
	sent = []
	try:
		for voice, boost, rate, pitch in (
			("Ava", False, 25, 75),
			("Milena", False, 75, 25),
			("Milena", True, 50, 25),
			("Ava", False, 100, 50),
		):
			# In the order WorldVoice applies a voice before a text.
			core.voice = voice
			for setting, value in (("rateBoost", boost), ("rate", rate), ("pitch", pitch)):
				set_and_wait(core, setting, value)
			speak_and_wait(core, "text")
			assert (core.rate, core.pitch) == (rate, pitch)
			sent.append(
				[
					[
						env.parameters.values[instance.pHandleData, id]
						for _voice, instance, _callback in env.opened
					]
					for id in (env.types.VE_PARAM_SPEECHRATE, env.types.VE_PARAM_PITCH)
				],
			)
	finally:
		core.terminate()
	assert sent == [
		[[71], [141]],
		[[71, 200], [141, 71]],
		[[71, 100], [141, 71]],
		[[400, 100], [100, 71]],
	]
	assert [stream.speeds for stream in streams] == [[1.0], [1.0], [3.25], [1.0]]


def every_command():
	return [
		"a",
		command("RateCommand", newValue=60),
		command("RateCommand", newValue=-10),
		command("RateCommand", newValue=130),
		"b",
		command("VolumeCommand", newValue=40),
		command("VolumeCommand", newValue=-5),
		command("VolumeCommand", newValue=130),
		command("PitchCommand", offset=30),
		command("PitchCommand", offset=-20),
		"c",
		command("IndexCommand", index=7),
		command("CharacterModeCommand", state=True),
		"D",
		command("CharacterModeCommand", state=False),
		command("BreakCommand", time=5),
	]


@pytest.mark.parametrize("engine", ["VE"], indirect=True)
def test_ve_takes_rate_volume_and_pitch_inside_speech(env):
	set_and_wait(env.core, "pitch", 75)
	speak_and_wait(env.core, *every_command())
	assert env.spoken == [
		"a~rate=132/~rate=50/~rate=400/ b~vol=40/~vol=0/~vol=100/~pitch=186/~pitch=111/ c"
		"~mrk=7/~tn=spell/d~tn=normal/~pause=5/".replace("~", "\x1b\\").replace("/", "\\"),
	]
	assert [entry for entry in env.logged if entry[0] != "debug"] == []


@pytest.mark.parametrize("engine", ["Cerence"], indirect=True)
def test_cerence_takes_only_the_pitch_inside_speech(env):
	set_and_wait(env.core, "pitch", 75)
	speak_and_wait(env.core, *every_command())
	assert env.spoken == [
		"a b~pitch=186/~pitch=111/ c~mrk=7/~tn=spell/d~tn=normal/~pause=5/".replace("~", "\x1b\\").replace(
			"/",
			"\\",
		),
	]
	# Each rate and volume command is named in the log and skipped.
	messages = [(level, args[0]) for level, args, _kwargs in env.logged if level != "debug"]
	assert [level for level, _message in messages] == ["debugWarning"] * 6
	assert all("Unsupported speech command" in message for _level, message in messages)


def test_the_offered_settings(env):
	assert [setting.id for setting in env.module.SynthDriver.supportedSettings] == [
		"voice",
		"variant",
		"rate",
		"rateBoost",
		"pitch",
		"volume",
		"waitfactor",
		"normalization",
	]


class RecordedConf:
	"""A section of NVDA's configuration that records every access as (action, dotted name)."""

	def __init__(self, values, seen, name=""):
		self._values, self._seen, self._name = values, seen, name

	def _record(self, action, key):
		self._seen.append((action, f"{self._name}.{key}".lstrip(".")))

	def __getitem__(self, key):
		self._record("read", key)
		value = self._values[key]
		return RecordedConf(value, self._seen, f"{self._name}.{key}") if isinstance(value, dict) else value

	def __setitem__(self, key, value):
		self._record("write", key)
		self._values[key] = value

	def __contains__(self, key):
		self._record("read", key)
		return key in self._values

	isSet = __contains__

	def get(self, key, default=None):
		try:
			return self[key]
		except KeyError:
			return default


@pytest.mark.parametrize(
	("engine", "section"),
	[("VE", "vocalizer_expressive2"), ("Cerence", "CerenceTTS")],
	indirect=["engine"],
)
def test_the_settings_of_the_original_add_on_are_not_used(monkeypatch, engine, section):
	stored = {"variant": "stored", "rate": 333, "pitch": 77, "volume": 11, "waitfactor": 7}
	seen = []
	conf = {
		"audio": {"outputDevice": "speakers"},
		"speech": {
			"outputDevice": "old speakers",
			section: {
				"voices": {"Ava": stored, "Milena": stored},
				"autoLanguageSwitching": {
					"useUnicodeLanguageDetection": True,
					"ignoreNumbersInLanguageDetection": False,
					"ignorePunctuationInLanguageDetection": False,
					"latinCharactersLanguage": "en",
					"CJKCharactersLanguage": "ja",
					"en": {"voice": "Milena"},
				},
			},
		},
	}
	env = load_usable_engine(monkeypatch, engine, conf=RecordedConf(conf, seen))
	give_voices(env, monkeypatch, VOICES)
	core = env.core = env.new_core()
	try:
		assert core.voice == "Ava"
		# Detection would split the text at the Russian word and send it to the other voice.
		speak_and_wait(core, "hello\u041f\u0440\u0438\u0432\u0435\u0442, 12")
		core.voice = "Milena"
		speak_and_wait(core, "second voice")
		assert [voice for voice, _instance, _callback in env.opened] == ["Ava", "Milena"]
	finally:
		core.terminate()
	assert env.spoken == ["hello\u041f\u0440\u0438\u0432\u0435\u0442, 12", "second voice"]
	assert env.parameters.writes == []
	assert seen == [("read", "audio"), ("read", "audio.outputDevice")]


@pytest.mark.parametrize("language", ["ru", "ru_RU"])
def test_the_first_voice_is_chosen_whatever_nvdas_language_is(monkeypatch, engine, language):
	env = load_usable_engine(monkeypatch, engine)
	give_voices(env, monkeypatch, VOICES)
	monkeypatch.setattr(sys.modules["languageHandler"], "getLanguage", lambda: language)
	core = env.core = env.new_core()
	try:
		assert core.voice == "Ava"
		speak_and_wait(core, "text")
		assert [voice for voice, _instance, _callback in env.opened] == ["Ava"]
		assert env.parameters.writes == []
	finally:
		core.terminate()
