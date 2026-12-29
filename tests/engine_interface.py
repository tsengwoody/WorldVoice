"""What engines may use from WorldVoice: the public interface that docs/engine-interface.md explains.

Installed engines are not updated together with WorldVoice, so a name here changes only by the rules of that
document. A listed member is a method, given with its signature, or a PROPERTY, an ATTRIBUTE or a FIELD.
"""

from collections.abc import Iterator, Mapping
from types import MappingProxyType
from typing import NamedTuple

PROPERTY, ATTRIBUTE, FIELD = "property", "attribute", "field"


class PublicClass(NamedTuple):
	"""A class and its public members; its other members may change at any time."""

	# None: engines are only given such objects, so how they are made may change.
	signature: str | None
	members: Mapping[str, str] = MappingProxyType({})
	# The members an engine has to define. One more would break every installed engine.
	required: frozenset[str] = frozenset()


# {module below synthDrivers.WorldVoice: {name: the signature of a function, a class, or ATTRIBUTE}}
INTERFACE = {
	"driver": {
		"Voice": PublicClass(
			None,
			{
				"core": PROPERTY,
				"engine": ATTRIBUTE,
				"id": FIELD,
				"synthDriverClass": ATTRIBUTE,
				"extraCapabilities": ATTRIBUTE,
				"drainProfile": ATTRIBUTE,
				"variants": PROPERTY,
				"applyEngineSettings": "(self, core, snapshot)",
				"createCore": "(cls)",
				"destroyCore": "(cls, core)",
				"ready": "(cls)",
				"supportedSettings": "(cls)",
				"voiceInfoToMetadata": "(cls, voice)",
				"voices": "(cls, core)",
			},
		),
		"getVoiceKey": "(engine, voiceId)",
	},
	"driver.sonic._sonic": {
		"SonicStream": PublicClass(
			"(sampleRate, channels)",
			{
				"flush": "(self)",
				"readShort": "(self)",
				"writeShort": "(self, data, numSamples)",
				"speed": PROPERTY,
			},
		),
		"initialize": "()",
	},
	"driver.speechWorker": {
		"SpeechWorker": PublicClass(
			"(core, idle)",
			{
				"cancel": "(self)",
				"condition": FIELD,
				"controlFault": FIELD,
				"reportIndexes": "(self, record, upTo=None)",
				"start": "(self)",
				"stopGate": FIELD,
				"submit": "(self, record, commands, synthesize)",
				"terminate": "(self, cancel)",
			},
		),
	},
	"runtime.barriers": {
		"AUDIO_FED": ATTRIBUTE,
		"ENGINE_DONE": ATTRIBUTE,
		"PLAYED_OUT": ATTRIBUTE,
	},
	"runtime.engineControl": {
		"ControlFaultPolicy": PublicClass(
			"(host, condition, drop=None, *, after=None)",
			{"fail": "(self, error)"},
		),
		"QueuedRecords": PublicClass(
			"()",
			{"add": "(self, key, record)", "pop": "(self, key)", "take_all": "(self)"},
		),
		"StopGate": PublicClass(
			"(condition)",
			{"clear": PROPERTY, "enter": "(self)", "hold": "(self)", "leave": "(self)"},
		),
		"release_newest_first": "(releases, *, logger, message)",
	},
	"runtime.playbackWork": {
		"DrainProfile": PublicClass("(wasapi_dependent=False)"),
		"DrainSupport": PublicClass("(supported, profile, reason)"),
		"runtime_profile": "(engine, nvda_version, audio_mode)",
		"unverified_drain_support": "(profile, unverified)",
	},
	"runtime.segmentHost": {
		"LeasedPlayer": PublicClass(
			"(host, player, *, idle_barrier='played_out')",
			{
				"_callback": "(self, record, on_done)",
				"_feed_admitted": "(self, record, data, size, on_done)",
				"_host": FIELD,
				"_player": FIELD,
				"_stop_failed": "(self, error)",
				"feed": "(self, data, size=None, onDone=None)",
				"idle": "(self)",
				"pause": "(self, switch)",
				"stop": "(self)",
			},
		),
		"NativeStrategy": PublicClass(
			"()",
			{
				"barriers": ATTRIBUTE,
				"admission_error": "(self, host)",
				"drain": "(self, host, record)",
				"prepare": "(self, host, commands, operation)",
				"stop_native": "(self, host, record)",
				"stop_player": "(self, host)",
				"submit": "(self, host, record, commands)",
			},
			frozenset({"stop_native", "stop_player", "submit"}),
		),
		"SegmentHost": PublicClass(
			"(engine, strategy)",
			{
				"abandon": "(self, record)",
				"admission": "(self)",
				"begin": "(self, record)",
				"bound_callback": "(self, record)",
				"callback_record": "(self)",
				"cancel": "(self)",
				"close": "(self, record)",
				"consumer": "(self, record=None, *, audio=False)",
				"control_error": PROPERTY,
				"current": "(self)",
				"enqueue": "(self, commands, operation=None, *, barriers=None, native=None)",
				"forget": "(self, record)",
				"reach": "(self, record, barrier)",
				"record_error": "(self, record, error)",
				"retire": "(self, record, *, finish=None)",
				"terminate": "(self)",
				"terminated": PROPERTY,
				"wait_consumers": "(self, record)",
				"wait_idle": "(self)",
				"wait_settled": "(self, record)",
			},
		),
		"SegmentHostSpeaker": PublicClass(
			"()",
			{
				"get_segment_drain_support": "(self, *, nvda_version, audio_mode)",
				"speak_segment": "(self, commands, token, *, context, on_event)",
			},
			frozenset({"get_segment_drain_support"}),
		),
	},
	"text.arabic": {"break_repeated_runs": "(text)"},
	"workspace": {"workspace_path": "()"},
}

# The objects engines are given and do not import, in the same form.
RECEIVED = {
	"runtime.models": {
		"VoiceSnapshot": PublicClass(None, {"variant": FIELD, "voice_id": FIELD, "waitfactor": FIELD}),
	},
	"runtime.playbackWork": {"PlaybackWork": PublicClass(None, {"is_valid": "(self)"})},
	"runtime.segmentHost": {
		"NativeRecord": PublicClass(
			None,
			{
				"abandoned": FIELD,
				"barriers": FIELD,
				"cancelled": FIELD,
				"closed": FIELD,
				"error": FIELD,
				"is_valid": "(self)",
				"native": FIELD,
				"operation": FIELD,
				"work": FIELD,
			},
		),
		"OrdinaryOutcome": PublicClass(None, {"cancelled": FIELD}),
	},
}

# The version a later name appeared in, as "module.name" or "module.class.member". A member without an
# entry is as old as its class, and every other name as old as FIRST_VERSION.
FIRST_VERSION = "7.1"
SINCE = {
	"driver.speechWorker.SpeechWorker": "7.2",
	"runtime.segmentHost.LeasedPlayer.pause": "7.2",
}


def listed_names() -> Iterator[str]:
	"""The names of both tables, written as in SINCE."""
	for table in (INTERFACE, RECEIVED):
		for module, names in table.items():
			for name, public in names.items():
				yield f"{module}.{name}"
				for member in getattr(public, "members", ()):
					yield f"{module}.{name}.{member}"


def since(name: str) -> str:
	"""The WorldVoice version that has name first; name is written as in SINCE."""
	return SINCE.get(name) or SINCE.get(name.rpartition(".")[0], FIRST_VERSION)
