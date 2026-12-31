# The interface for speech engines

This page is for authors of speech engines for WorldVoice. It is kept current, and
`tests/test_engine_interface.py` compares it with the code.

Everything listed here is public: an engine built on it goes on working with later versions of
WorldVoice. Everything else may change in any version. All of it exists since WorldVoice 7.1; a later
addition names its version.

## The package

Users put an engine into `WorldVoice-workspace` in NVDA's configuration folder, by hand or with
WorldVoice's "File Import":

```
WorldVoice-workspace/
  Example/              the engine's own data can lie here, next to the package
    Example/            the package; the name must be the same, also in upper and lower case
      __init__.py       defines the class Voice
      manifest.json
```

A zip file for "File Import" has `Example/` at its root, not `WorldVoice-workspace/`. WorldVoice puts its files in
place when NVDA starts the next time, before any engine is loaded. If the zip file contains
`Example/Example/__init__.py`, all `.py`, `.pyc` and `.pyd` files of the older package that it lacks are removed;
every other file stays.

The package is imported as the top-level module `Example`. Only the package itself can be imported, not a
module that lies beside it in the outer folder, so put everything into the package. Import WorldVoice by full
names, such as `synthDrivers.WorldVoice.driver`, and NVDA as usual.

`Espeak`, `OneCore` and `SAPI5` belong to WorldVoice and cannot be replaced.

`manifest.json` is a JSON object. All fields are optional, and unknown ones are ignored:

| Field | Meaning | Default |
|---|---|---|
| `label` | the name users see | the folder's name |
| `defaultEnabled` | whether the engine is on until the user chooses | `false` |
| `minimumWorldVoiceVersion` | the oldest WorldVoice the engine works with, as a string of numbers and dots: `"7.1"` | any |

An older WorldVoice does not load the engine and tells the user which version it needs. WorldVoice 7.1 and
older ignore `minimumWorldVoiceVersion`.

## What WorldVoice asks of an engine

`Voice` in the package subclasses `Voice` of `driver`. Its members have defaults, but for the first two:

| Member | Meaning |
|---|---|
| `engine` | the engine's name, equal to the folder's |
| `synthDriverClass` | the NVDA `SynthDriver` that speaks: "the core" |
| `ready()` | whether the engine can be used now, for example whether its files are there; an engine that is not ready is hidden |
| `createCore()`, `destroyCore(core)` | make a working core, or raise and leave nothing behind; release it |
| `voices(core)`, `voiceInfoToMetadata(voice)` | the voices, from the core's `availableVoices`: dictionaries that need `id`, `engine` and `language`, or the voice is left out |
| `supportedSettings()` | the ids of the settings to offer, from the core class; its `supportedSettings` must be a plain class attribute, not a property |
| `variants` | a property: a list of dictionaries with `id` and `name` |
| `applyEngineSettings(core, snapshot)` | apply what is no NVDA setting; the snapshot has `voice_id`, `variant` and `waitfactor` |
| `extraCapabilities` | `{"waitfactor"}` for an engine that takes the wait factor |
| `drainProfile` | a `DrainProfile` for a core that can say when a segment has been played; see below |

A voice's dictionary also has `locale`; without it, `locale` is `language`. Both should be a locale that NVDA
uses, such as `en` or `zh_CN`. WorldVoice reads the speech roles and the detected text a voice is for from the
part of `locale` before `_` or `-`, and NVDA gets `language`: with `cmn`, a Mandarin voice is offered neither for
the Chinese role nor for Chinese text. When the core uses codes of its own, map them in `voiceInfoToMetadata`. The
inherited method sets both keys, so a method that calls it has to change both.

Since WorldVoice 7.2, the inherited method gives both in NVDA's form: `pt-br` becomes `pt_BR`. A method that builds
the dictionary itself has to do so too, or NVDA finds no symbol names of the language and spells with English ones.

Since WorldVoice 7.2, the dictionary may also have `dialect`: true for a voice of a dialect that has the `locale` of
the language because NVDA knows none for the dialect, such as a Sichuanese voice with `zh_CN`. When WorldVoice picks
a voice for NVDA's interface language, at the first start or when the user switches to the engine, it takes such a
voice only when no other voice speaks the language. If none speaks it at all, the first voice without the mark is
taken. Without the key, a voice is an ordinary one. The mark changes nothing else, and older versions ignore it.

WorldVoice makes one `Voice` for each voice. In its methods and properties, `self.core` is the core and
`self.id` the voice's id within the engine.

The core has NVDA's `voice`, `availableVoices`, `speak`, `cancel`, `pause` and `terminate`, and the settings
it supports. It notifies NVDA's `synthIndexReached` and `synthDoneSpeaking` with itself as `synth`. It may
have `needsVoiceReload()`, which returns true when its current voice has to be set again.

Without a `drainProfile` this is all: WorldVoice waits for `synthDoneSpeaking`. With one, the core also has
`get_segment_drain_support` and `speak_segment`, and `useWasapi` when the profile is `wasapi_dependent`.

## Testing without DRAIN

WorldVoice calls it DRAIN when it waits until a segment has been played, and LEGACY_DONE when it waits for
`synthDoneSpeaking`. An engine with a `drainProfile` has to work with both, because WorldVoice falls back to
LEGACY_DONE when `get_segment_drain_support` says no.

A setting without a place in the settings dialogs switches DRAIN off for all engines. Type this in NVDA's Python
console, save NVDA's configuration and restart NVDA:

```python
from synthDrivers.WorldVoice.globalSwitches import completion_switches
completion_switches.store({"legacyDone": True})
```

`False` switches DRAIN on again. The setting is `legacyDone` in the section `completion` of `WorldVoice`, in NVDA's
normal configuration; one in a configuration profile has no effect. While it is on, NVDA's log has a warning with
"LEGACY_DONE" for each engine that would use DRAIN.

## When an engine fails

When `speak` raises, or a segment is reported as failed, WorldVoice stops the playback, skips the rest of that
request, reports no further index of it and tells NVDA once that speaking is done. NVDA waits for the indexes
it has sent. So it sends no further speech, and the user hears nothing more, until something cancels speech,
as nearly every key press does.

An engine should therefore not fail a segment for something it can leave out, such as a command it does not
know. It logs that and speaks the rest.

## What an engine may import

Module names are below `synthDrivers.WorldVoice`.

| Module | Name | Public members |
|---|---|---|
| `driver` | `Voice` | the members above |
| | `getVoiceKey(engine, voiceId)` | |
| `driver.speechWorker` (7.2) | `SpeechWorker(core, idle)` | `start()`, `submit(record, commands, synthesize)`, `reportIndexes(record, upTo=None)`, `cancel()`, `terminate(cancel)`, `condition`, `stopGate`, `controlFault`; see below |
| `runtime.barriers` | `AUDIO_FED`, `ENGINE_DONE`, `PLAYED_OUT` | |
| `runtime.playbackWork` | `DrainProfile(wasapi_dependent=False)` | |
| | `DrainSupport(supported, profile, reason)` | |
| | `runtime_profile(engine, nvda_version, audio_mode)` | |
| | `unverified_drain_support(profile, unverified)` | |
| `runtime.segmentHost` | `NativeStrategy`, to subclass | `barriers`; to define: `submit(host, record, commands)`, `stop_native(host, record)`, `stop_player(host)`; optional: `prepare(host, commands, operation)`, `admission_error(host)`, `drain(host, record)` |
| | `SegmentHostSpeaker`, the last base of a core | it needs the core's `SegmentHost` in `self._segmentHost`; to define: `get_segment_drain_support(*, nvda_version, audio_mode)`; it brings `speak_segment(commands, token, *, context, on_event)` |
| | `SegmentHost(engine, strategy)` | `enqueue(commands, operation=None, *, barriers=None, native=None)`, `begin(record)`, `reach(record, barrier)`, `record_error(record, error)`, `close(record)`, `retire(record, *, finish=None)`, `abandon(record)`, `forget(record)`, `consumer(record=None, *, audio=False)`, `bound_callback(record)`, `current()`, `callback_record()`, `admission()`, `cancel()`, `terminate()`, `wait_consumers(record)`, `wait_settled(record)`, `wait_idle()`, `terminated`, `control_error` |
| | `LeasedPlayer(host, player, *, idle_barrier=PLAYED_OUT)` | `feed(data, size=None, onDone=None)`, `idle()`, `pause(switch)` (7.2), `stop()`; to override: `_feed_admitted(record, data, size, on_done)`, `_callback(record, on_done)`, `_stop_failed(error)`; to read: `_host`, `_player`. Everything else, such as `open` and `close`, goes to the real player |
| `runtime.engineControl` | `ControlFaultPolicy(host, condition, drop=None, *, after=None)`, one for each host | `fail(error)`. A failed `stop()` of a `LeasedPlayer` goes there by itself since 7.2; before, the engine had to override `_stop_failed` for that. That `stop()` first repeats a stop that Windows refused, which can take up to about 40 ms |
| | `StopGate(condition)` | `enter()`, `leave()`, `hold()`, `clear` |
| | `QueuedRecords()` | `add(key, record)`, `pop(key)`, `take_all()` |
| | `release_newest_first(releases, *, logger, message)` | |
| `text.arabic` | `break_repeated_runs(text)` | |
| `workspace` | `workspace_path()` | |
| `driver.sonic._sonic` | `initialize()`, `SonicStream(sampleRate, channels)` | `writeShort(data, numSamples)`, `readShort()`, `flush()`, `speed`. NVDA's own module, for NVDA older than 2025; public while WorldVoice supports such an NVDA |

A record, which a host and its strategy pass around, has `native`, `barriers`, `error`, `cancelled`,
`closed`, `abandoned` and `is_valid()`; `operation`, which is `None` for ordinary speech; and `work`, which is
`None` or has `is_valid()`. What `retire` returns is `None` or has `cancelled`.

Docstrings at the top of these modules and on their classes give the ideas and the lock order; most methods
have none. They also mention members that are not public; only the table counts.

`tests/plugin_engine.py` shows how the parts fit together. It serves WorldVoice's tests and has no sound, so
it is an example to read, not an engine to run in NVDA.

## A worker for an engine without one

`SpeechWorker` is the queue and the thread for a core that speaks one request after another. It takes each record
through the steps a `SegmentHost` needs, reports the indexes and, for ordinary speech, `synthDoneSpeaking`. An error
costs the engine one request, not the thread. What the engine does for it:

| Member | What the engine must know |
|---|---|
| `SpeechWorker(core, idle)` | Make it after `core._segmentHost`, whose strategy declares `AUDIO_FED` and `PLAYED_OUT`, in place of a `ControlFaultPolicy`. `idle()` is called on the worker when all audio of a record has been fed. It waits until that was played and reaches `PLAYED_OUT`, as `LeasedPlayer.idle` does |
| `start()` | Call it last in the core's constructor. A constructor that fails earlier only has to call `terminate()` of the host |
| `submit(record, commands, synthesize)` | Call it in the strategy's `submit`. `synthesize()` is called on the worker. It returns when all audio of the request has been fed, at once when there is none, or when the record was cancelled. When it raises, this request fails |
| `reportIndexes(record, upTo=None)` | Call it from any thread when the engine has reached an index: it reports the record's indexes up to and with `upTo`. Every call has to end before `synthesize()` returns, or indexes may be reported in the wrong order. The worker reports those that are left when `synthesize()` returns, so an engine that cannot tell where an index is does not need it |
| `cancel()` | Call it in the core's `cancel`, inside `admission()` of the host. It returns the record the worker is busy with, or `None`. Before leaving `admission()`, stop the synthesis of that record and the player |
| `terminate(cancel)` | Call it in the core's `terminate` with the core's own `cancel`, and release the engine only after it. It waits for the worker without a limit, so a `cancel` that fails must still have told the synthesis to stop. The host has already ended when `cancel` is called: one that does nothing once `terminated` is true would leave the worker waiting for ever. It returns `False` when the worker was ended before |
| `stopGate`, `condition` | Only for an engine whose stop can hit the next request: the worker begins none inside `with worker.stopGate.hold():`. When the stop starts on one thread and ends on another, use `enter()` and `leave()` of the gate, each while holding `condition`. In the lock order, `condition` is the engine's own lock: take `admission()` first when you need both |
| `controlFault` | Its `fail(error)` is for a native stop that failed: this core then speaks nothing more. A failed `stop()` of the `LeasedPlayer` goes there by itself |

## How it may change

- **Added** at any time: a name, an optional argument of something engines call, a member with a default. This
  page then names the version. An engine that uses it raises its `minimumWorldVoiceVersion`. The same holds for a
  default that changes and is named here with a version: raise it when the engine relies on the new one.
- **Replaced**: the old form goes on working for at least one release and writes a warning to the log that
  names the engine and the new form.
- **Removed**: only in a new major version, after that warning, and announced in the readme.

An engine that imports something removed is not loaded, and the log says what it lacks. A member that is used
only later, for example while speaking, fails only then, with an error in the log.
