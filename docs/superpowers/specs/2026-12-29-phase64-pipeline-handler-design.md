# Phase 64: one filter handler for the speech pipeline

Date: 2026-12-29. Base: `phase64-pipeline-handler` at `5979af91` (tip of phase 63); implemented on `de1c0494`, which adds the fixes after its final review. Roadmap 11, item 10 (core review R1). Ships in 7.2 with phases 62 to 66.

Paths: `W:` is `addon/synthDrivers/WorldVoice/`, `G:` is `addon/globalPlugins/WorldVoice/`, `N:` is `ref/nvda/source/` at `84756356c`. Line numbers are those of the base.

## 1. Summary and recommendation

The pipeline registers nine handlers with NVDA's speech filter. Each one asks for the synthesizer's context and reads all pipeline settings again. This phase registers one handler, which reads both once and runs the nine stages in a loop. Language detection "before NVDA processes speech commands" is a tenth handler, which is registered and unregistered as the settings change. This phase leaves it registered while WorldVoice runs, and it decides at each call.

**Recommendation: do it, as maintenance.** What it is worth, honestly:

- **Users gain nothing they can hear.** The defects that led to the proposal (core review I1, I2) were fixed in the first batch. The time saved is about 0.5 ms per utterance on the Linux machine used here (§8).
- **The code gets simpler.** Whether detection runs no longer depends on five places calling `refreshLanguageDetection` at the right moment. One read serves a whole utterance. `run_stages` can be tested without NVDA's filter.
- **The risk is low, because equality can be tested.** A prototype and today's code gave the same output, CSV rows and log lines for 33,268 random utterances, half of them with failing stages (§9.1).

**One thing can become noticeable, in a rare case.** Where detection stands among the other filters changes when it is switched on during a session (§7.2). It can be heard only if NVDA also reports the language of the text, or another add-on's filter changes text. If the user does not want that, tasks 1 and 2 stand alone and tasks 3 and 4 can be dropped.

Nothing else depends on this phase. Leaving it out of 7.2 costs users nothing.

## 2. Goals, non-goals, decisions

Goals: one handler for the nine stages; one read of the context and the pipeline settings per utterance; detection always registered while WorldVoice runs.

These must stay as they are:

- a failing stage is skipped alone and the log names it;
- another synthesizer gets only ordinary pauses;
- the original text is spoken if the settings cannot be read;
- `speech_viewer` keeps its recording point and its switch;
- nothing is cached between utterances.

Affected: the shared core (`W:pipeline/registry.py`, `W:__init__.py`, `W:languageDetection/settings.py`) and one comment in `G:panels/detection.py`. No engine package, inner driver, `runtime/` module, name of `docs/engine-interface.md`, stored setting, panel or string changes, so all engines are affected alike and each stays installable on its own.

Each of these but D1 is: **Decided by orchestrator with the recommended default; user may override before merge.**

| | Decision | Section |
|---|---|---|
| D1 | **Decided by the user (2026-12-29).** The detection filter keeps the place it gets when WorldVoice starts. It no longer moves to the end when detection is switched on later | §7.2 |
| D2 | If the settings or the context cannot be read, NVDA's log gets one entry per outage that names the pipeline, not nine entries that each name a stage | §6 |
| D3 | ~~The pauses are still made plain after every stage, not once at the end~~ **Corrected by phase 67** (`2026-12-30-phase67-old-nvda-and-plain-breaks-design.md` §3): they are made plain once, after the last stage | §5.2 |
| D4 | The log level and the log switches are still read per stage | §5.4 |
| D5 | The change events of the detection settings, which lose their only listener, are removed in a commit of their own | §5.5 |
| D6 | No readme line for the one handler, as nothing changes for users in normal use | §11 |
| D7 | The comparison with the old code is run once and recorded, not kept as a test | §9.1 |

## 3. What the code does today

### 3.1 The nine stages

`STAGES` (`W:pipeline/registry.py:167-178`) is the only source of the order. A stage is a function `(sequence, settings, ctx)` that gives a sequence.

| # | Function | Log key | Acts when |
|---|---|---|---|
| 1 | `apply_speech_dictionaries` (`registry.py:55`) | `apply_speech_dictionaries` | always; it replaces NVDA's own dictionary step |
| 2 | `remove_thousands_separators` (`numberStages.py:24`) | `number_mode`, no switch of its own | the number mode is not "off" |
| 3 | `inject_numbers` (`numberStages.py:290`) | `number_mode`, also logged by `numberLanguage` | the number mode is not "off", there is a group size, or the number language is a locale; always drops `WVLangChangeCommand` for another synthesizer |
| 4 | `inject_unspaced_script_space_pause` (`unspaced.py:53`) | `unspaced_script_space_wait_factor` | its pause is above 0 |
| 5 | `item_wait_factor` (`items.py:16`) | `item_wait_factor` | its pause is above 0 |
| 6 | `inject_punctuation_pause` (`punctuation.py:63`) | `punctuation_wait_factor` | punctuation pauses are enabled and there are characters to pause at |
| 7 | `number_wait_factor` (`numberStages.py:109`) | `number_wait_factor` | its pause is above 0 |
| 8 | `inject_segment_pause` (`segments.py:18`) | `segment_wait_factor` | segment length and pause are above 0 |
| 9 | `speech_viewer` (`registry.py:51`) | `speech_viewer` | never changes anything; it is the recording point for the finished sequence |

What flows between the stages is only the sequence. Three facts travel on its commands: the class of a break (`breaks.py:11-74`), the attribute that marks an edge break made plain (`breaks.py:27-31`, `:105-122`), and the attribute that marks a number's language wrapper at an item's edge (`sequence.py:16-37`). No stage keeps state between calls or changes its input list.

### 3.2 One handler

`_stage_handler` (`registry.py:110-142`) makes one handler per stage. For each call it:

1. copies the incoming sequence into a list;
2. gets `current_context()` (`context.py:36-43`) and `pipeline_settings.effective(ctx.supports_roles)` (`settings.py:442-443`), which reads all 14 settings (`:415-423`);
3. runs the stage through `_run_logged` (`registry.py:88-107`), which reads the log level and the log switches and, if they ask for it, writes debug lines and CSV rows;
4. reads the result into a list, or for another synthesizer through `_plain_breaks` (`breaks.py:105-114`);
5. on any `Exception` returns the list from step 1 and logs the first failure of an outage under the function's name.

### 3.3 Registration

| Event | What happens |
|---|---|
| The global plugin starts or ends | `attach_global` / `detach_global` (`G:__init__.py:34`, `:57`) |
| WorldVoice starts or ends | `worldvoice_started` / `worldvoice_ended` (`W:__init__.py:302-303`; `:183` in the teardown order) |
| The settings change, a profile switches, the configuration is reset | `PipelineScope._sync` through its subscription (`scope.py:26`) or `resync` (`scope.py:48`, `G:__init__.py:59-64`) |

`PipelineScope._sync` (`scope.py:52-65`) registers while WorldVoice runs or the scope is "all", and calls `register_stages` or `unregister_stages` only when that changes. `register_stages` (`registry.py:198-203`) stops NVDA's own dictionary step (`speechDictionary.py:12-29`), registers the nine handlers and moves them to the front, in order. None of this changes, except that there is one handler to register and move.

Detection (`W:__init__.py:287-297`, `:391-398`, `:540-564`):

- `refreshLanguageDetection` registers the filter while `uwv` is on and the timing is "before", and unregisters it otherwise. It is called when `uwv` is set, when the timing changes, and at the end of every `loadSettings` (`:365`).
- `speak` runs detection itself when `uwv` is on and the timing is "after" (`:375-376`).

### 3.4 NVDA's side

- `speech.speak` is the only caller of the filter (`N:speech/speech.py:1137`). The speech viewer and `pre_speech` get the filtered sequence (`:1147-1148`), so they see only the end result.
- `Filter.apply` calls the handlers in order. If one raises, it logs that and goes on with the value from before it (`N:extensionPoints/__init__.py:102-117`).
- Handlers are held by weak reference. A new one goes to the end; one registered again keeps its place (`N:extensionPoints/util.py:114-136`). `moveToEnd` can only move a handler to one of the two ends (`:138-153`).
- Each call binds the value with `inspect.signature` (`:215-230`). That is why today's handlers avoid `functools.wraps`.
- From NVDA 2025.2 on, NVDA has a filter of its own, `getSpeechSequenceWithLangs`, which adds the name of the language where the text's language changes (`N:speech/languageHandling.py:15-52`). `speech.initialize` registers it after it has started the synthesizer (`N:speech/__init__.py:164`, `:172`). Before 2025.2 there is no such call.
- The code of `apply`, `register` and `moveToEnd` was compared in 2024.1 and the present source: only the formatting and type hints differ.

**Found, not part of this phase:** NVDA 2024.1 has no `filter_speechSequence` at all. It came with 2024.2 (`66f01611e`), and `git grep filter_speechSequence release-2024.1` finds nothing. `W:__init__.py:23` and `W:pipeline/registry.py:18` import the name when they load, so by reading, WorldVoice cannot load on 2024.1, although `buildVars.py:39` names 2024.1 as the minimum. This was not tried on that version. See §15.

### 3.5 What depends on the number, names or order of the handlers

| Place | Dependency | After this phase |
|---|---|---|
| Another add-on's filter | None can stand between two of the nine (§7.1) | the same |
| NVDA's language filter, detection | After the stages, as these move to the front | the same for the stages; detection: §7.2 |
| `LOG_SWITCHES`, the confspec (`W:confspec.py:29`), the Log panel (`G:panels/log.py:27`, `:52`) | From `STAGES` and its log keys | unchanged |
| CSV rows and debug lines | One pair per logged stage, with the log key | the same rows in the same order |
| The error of a failing stage | The function's name, as two stages share a log key | the same text |
| `sayAll.py:33` | Reads the context and settings itself, not through a handler | unchanged |
| `W:confspec.py`, `G:panels/log.py`, `tests/nvda_stubs.py:134-138` | Read `STAGES` or `LOG_SWITCHES`; one parses the source of `STAGES` | the table keeps its form |

## 4. Rejected before, and why this is different

- A cache of the pipeline settings, and one read per pass only for speed (refactor6 §10, refactor7 P2). There is no cache here: every utterance reads the present values. The single read follows from having one handler; speed is not the reason.
- A cached log policy (refactor7 P3). Not proposed (D4).
- Removing `speech_viewer` (refactor6 §10). It stays a stage, with its switch. The core review's sketch of R1 removed the function; that part is not taken over.
- Injecting the synthesizer in place of `getSynth()` (refactor9 §7, item 4). `current_context()` stays as it is.

## 5. Design

### 5.1 The table

`Stage` loses its `handler` and gets two derived fields:

```python
@dataclass(frozen=True)
class Stage:
	log_key: str
	fn: Callable[..., Iterable[SpeechCmd]]
	log_switch: bool = True
	also_logged_by: tuple[str, ...] = ()
	switches: tuple[str, ...]  # field(init=False, ...): the stored keys of the switches that turn its log on
	outage: _Outage            # field(init=False, ...): whether a failure of this stage is a new one
```

`_Outage` holds the rule that `_LogWriter` and `_stage_handler` each write out today: `begins() -> bool` notes a failure and is true for the first since the last success, `ends()` notes a success. There is one per stage, one in `_LogWriter` and one for reading the settings. The `log.error(..., exc_info=True)` stays inside each `except` block, because ruff (LOG014, BLE001) refuses it in a helper; the prototype showed this.

### 5.2 The loop and the handler

```python
def run_stages(speech_sequence, settings, ctx, stages) -> list[SpeechCmd]:
	"""The sequence after every stage; one that raises is left out."""
	sequence = list(speech_sequence)
	for stage in stages:
		try:
			result = _run_logged(stage.log_key, stage.fn, list(sequence), settings, ctx, stage.switches)
			# Only WorldVoice tells the pauses apart; another synth gets plain breaks.
			sequence = list(result) if ctx.supports_roles else _plain_breaks(result)
		except Exception:
			if stage.outage.begins():
				log.error("WorldVoice: pipeline stage %s failed and was skipped", stage.fn.__name__, exc_info=True)
		else:
			stage.outage.ends()
	return sequence


def pipeline_filter(speech_sequence) -> list[SpeechCmd]:
	"""WorldVoice's one handler in NVDA's speech filter."""
	speech_sequence = list(speech_sequence)
	try:
		ctx = current_context()
		settings = pipeline_settings.effective(ctx.supports_roles)
	except Exception:
		...  # §6
		return speech_sequence
	return run_stages(speech_sequence, settings, ctx, STAGES)
```

- **The stage gets a copy**, as today, so a stage that changes its input and then fails changes nothing.
- ~~**Plain breaks after every stage (D3).** The log then shows the same rows. A failing stage also leaves the same objects behind: a version that made the breaks plain only at the end differed in the comparison test.~~ **Corrected by phase 67** (`2026-12-30-phase67-old-nvda-and-plain-breaks-design.md` §3): the breaks are made plain once, after the last stage and outside the `try`. The log rows are the same either way, as NVDA prints every kind of break as `BreakCommand(time=...)`. The difference in the comparison test was a doubled pause of the old code: it kept both number pauses around a mark that the punctuation stage removed.
- **`stages` has no default value.** `pipeline_filter` looks `STAGES` up at each call, so tests can replace it.
- **`pipeline_filter` is a module function**, so the weak reference stays alive, and it takes one argument, so NVDA can bind it.
- `register_stages` and `unregister_stages` keep their names, as `scope.py` uses them. `order_move_to_start_register` becomes one `moveToEnd(pipeline_filter, False)` inside `register_stages`.

### 5.3 The two moments of detection

```python
def _detectBeforeNvda(self, speechSequence):
	"""NVDA's speech filter for detection, registered from the synth's start to its end."""
	# Before the first load uwv has to be missing, not False: NVDA gives only a missing setting its default.
	if getattr(self, "uwv", False) and self._detectLanguageTiming() == "before":
		return self._detectLanguages(speechSequence)
	return speechSequence
```

- `_initialize` adds the "language detection unregister" cleanup and then registers the bound method, at the place where the filter object is built today. NVDA keeps weak references to bound methods through their instance (`N:extensionPoints/util.py:39-72`), so no attribute has to hold it.
- `pipeline_scope.worldvoice_started()` still runs afterwards (`W:__init__.py:299-303`) and moves the stages to the front.
- `speak` keeps its test for "after" and calls `_detectLanguages`. Both moments read `uwv` and the timing when they run, so exactly one of them acts, unless the setting changes between filtering and speaking (§7.4).
- `_detectLanguages` copies its input into a list. `listable` (`registry.py:40-48`), `addDetectedLanguageCommands`, `refreshLanguageDetection`, `_onDetectionSettings`, its subscription and its teardown step go away. So does the refresh in `loadSettings`; the rest of its `finally` stays.
- With `uwv` off or the timing "after", the filter returns the object it was given.

### 5.4 The log

`_run_logged` does not change. It reads the log level and up to three switches per stage, about 1.8 µs. Reading them once would save about 15 µs per utterance and need another object to pass along (D4).

### 5.5 The change events of the detection settings

`DetectionSettingsService.subscribe`, `unsubscribe`, the notification in `update` and the type `DetectionListener` (`W:languageDetection/settings.py:43-57`, `:86-115`) have no user in the add-on once the driver stops listening. They go, in a commit of their own (D5). `update` still writes only changed values and returns the settings. `Listeners` stays, as the pipeline settings use it. The comment at `G:panels/detection.py:147` then says that the driver reads the settings for each utterance.

## 6. Errors

| What fails | Today | After |
|---|---|---|
| One stage, before or after its first item | Skipped; one log entry per outage with its name | the same |
| Several stages | Each on its own | the same |
| Writing the CSV log | The stage still counts; one entry per outage | the same |
| Reading the log level or a switch raises | Every stage fails, the text stays as it was | the same, as the read stays inside each stage's `try` |
| Reading the context or settings raises | Every stage fails: nine entries for one cause, the text stays as it was | One entry: "WorldVoice: the speech pipeline could not read its settings and was skipped" (D2) |
| One stored value NVDA refuses | The default is used (`settings.py:384-403`) | the same |
| Detection as a filter raises | NVDA logs it and goes on with the sequence from before it | the same |
| Another add-on's filter before ours returns a generator that raises while it is read | The first stage fails, the others run on what is left, nothing; NVDA gets `[]` and stops at once | The handler fails and NVDA keeps the finished generator. The text is lost, as today. As a generator counts as not empty, `speech.speak` goes further before it finds nothing to say: an empty line in the speech viewer, `pre_speech` is notified, and paused speech is cancelled (`N:speech/speech.py:1142-1160`). A filter after ours gets the generator instead of a list; detection "before" turns it into `[]`. **Accepted:** the other filter failed first |
| A stage raises something that is no `Exception` | NVDA catches it; only that stage is missing | NVDA catches it; the utterance goes through without the pipeline, and is lost if it came as a generator. **Accepted:** no source of such an error is known; NVDA's `CallCancelled` is an `Exception` (`N:exceptions.py:9`) |

As today, an utterance whose settings cannot be read gets no speech dictionary entries, because NVDA's own dictionary step is off while the pipeline is registered. The dictionary stage needs no settings, so it could still run. That would change behaviour, so it is left out.

A small improvement comes along: today an outage of the settings marks every stage as failing, so a stage that fails right afterwards is not logged. With a state of its own for the settings, it is.

## 7. What could become noticeable

### 7.1 Other add-ons between our stages: impossible, today and after

`register_stages` puts the nine handlers next to each other at the front. After that, NVDA's interface lets others only join at the end or move to one of the two ends. This was tested with NVDA's own `Filter`: 200,000 random registrations, removals and moves of four foreign handlers and our own. In all 100,202 states with the stages registered, the nine were adjacent and in order. Only an add-on that changes NVDA's private `_handlers` could get in between. The case the task asked about does not exist.

Handlers in front of the pipeline or behind it get and give the same sequences as before.

### 7.2 The place of the detection filter (D1)

Today detection joins at the end each time it is switched on. After this phase it has its place from the start of the synthesizer.

| Situation | Today | After |
|---|---|---|
| NVDA starts with WorldVoice and detection "before" | stages, detection, NVDA's language filter, add-ons | the same |
| The user changes from another synthesizer to WorldVoice, detection "before" | stages, NVDA's filter, add-ons, detection | the same |
| NVDA starts with WorldVoice, and detection "before" is switched on later: in the panel, through `uwv`, or by a profile with another timing | stages, NVDA's filter, add-ons, detection | stages, detection, NVDA's filter, add-ons |

In the last row NVDA itself gives the "after" order as soon as it is restarted, so today's order depends on the history of the session. The new one depends only on when the synthesizer was started.

Who can hear it:

- **As long as NVDA itself adds no text about languages, practically nobody.** That needs the language report off, its default (`N:config/configSpec.py:47`), and either automatic language switching off, which is what WorldVoice sets at installation, or NVDA's notice about an unsupported language off (third point). Both orders were run over random sequences with the real detector and NVDA's real filter function. With automatic language switching off, 0 of 4,000 sequences differed. With it on and the notice off, 1 of 4,000 did: in the language of leading punctuation.
- **With the language report on (NVDA 2025.2 or later), the name of the language can change its voice.** Today, in the last row, detection also sees the name NVDA has added, for example 「法文」. Afterwards it does not, and the main voice reads it. In the test 922 and 971 of 4,000 sequences differed, with test data chosen to provoke it. One hears it only if the main voice's language and NVDA's interface language are written in different scripts, for example a Chinese interface with an English main voice. That voice may then not be able to read the name, which is what already happens today after a restart.
- **With NVDA's notice about an unsupported language (NVDA 2025.2 or later), the notice can change its voice, also with the language report off.** NVDA adds 「法文 (not supported)」, or the name and a beep, when automatic language switching is on, `reportNotSupportedLanguage` is not "off" (its default is "speech", `N:config/configSpec.py:48`) and the synthesizer has no voice for the marked language (`N:speech/languageHandling.py:39-47`). Today, in the last row, detection cuts the notice up: 「法文 (」 goes to the voice for Chinese and Japanese characters, "not supported)" to the English one. Afterwards the main voice reads all of it, as today after a restart. The experiments above had this notice off and a synthesizer that supports every language; the final review found the case. Repeated with no French voice and test data chosen to provoke it, with the language report off: 567 of 4,000 sequences differed with "speech", 298 with "beep", 0 with "off", and 0 with automatic language switching off. To hear it, the user must have turned automatic language switching on again after installing WorldVoice.
- **With another add-on whose filter adds or changes text**, that text is no longer detected in the last row. No survey of add-ons was made.

All conditions must meet: detection "before" (the default is "after", `W:languageDetection/settings.py:21`), switched on or brought by a profile during the session, and one of the three causes above. **Likelihood: very low, but not zero.** The first-batch spec (§13) noted the order and expected no difference; the experiments show that this holds only while neither NVDA nor another add-on adds text.

Rejected: moving the filter to the end whenever detection is switched on. That is today's behaviour, but it needs the calls this phase removes.

### 7.3 Settings that change while an utterance is filtered

Today a change from another thread between two stages could mix old and new settings in one utterance. Afterwards the utterance uses one reading. In NVDA's main thread nothing changes settings in between: no stage does.

### 7.4 Profile switches

- **After a switch**, detection runs exactly once if `uwv` is on, and not at all if it is off, today and afterwards. Compared over 18,000 random steps (§9.1).
- **Between the moment NVDA changes the configuration and the moment it tells the synthesizer**, today's registration is still the old one while `speak` already reads the new timing, so detection can run twice or not at all. Afterwards both read the new one. This was reproduced by calling the parts in that order; whether anything speaks in that moment in real use is not known.
- **An utterance filtered before a switch and spoken after it** can still be detected twice or not at all, today and afterwards. It would need a mark on the sequence, and that is a change of behaviour of its own (§13).

### 7.5 Start and end

- WorldVoice's filter is now registered from construction. If construction fails later, the teardown removes it, as today.
- A configuration reset ends the synthesizer and starts it again (`N:core.py:348`, `:393`), so the order is rebuilt as in the first two rows of §7.2.
- If the first load of the settings stops early, `uwv` is missing and the filter does nothing, as today.

## 8. Cost of one utterance

Measured in scratch with Python 3.14 on Linux, NVDA's own `Filter` and `AggregatedSection`, the real settings code and a stand-in for the synthesizer. Best of seven runs.

| Sequence | Settings | Today | Prototype |
|---|---|---|---|
| 2 short items | defaults | 0.63 ms | 0.13 ms |
| a line with numbers and Chinese | defaults | 0.69 ms | 0.19 ms |
| 6 items of a web page | defaults | 0.76 ms | 0.25 ms |
| 6 items of a web page | all pauses on | 0.95 ms | 0.40 ms |

- One reading of the settings costs about 30 µs, and so does one call of a handler by NVDA (the signature). Both happen nine times today and once in the prototype.
- The table leaves out the detection filter. Always registered, it adds about 30 µs per utterance with the timing "after".
- Not measured: the real `speechContext()`. The core review measured 39 µs per call with 150 voices and a locale as number language; the pipeline's share falls from nine calls to one.
- Real computers and NVDA's Python 3.11 and 3.13 will give other numbers. In any case it is far below what one can hear.

## 9. Proof of equal behaviour

### 9.1 Comparison with today's code

Done for this spec with a prototype, and to be repeated by the implementer on the finished code and by the final reviewer independently (D7). Old and new code are loaded side by side as two packages, over the same NVDA `Filter`, `AggregatedSection` and `speech.commands`.

**The pipeline.** Each round draws the settings (all, some missing, some refused by NVDA, some from a profile), the log level and switches, the context (WorldVoice with four number languages and two main languages, or another synthesizer) and foreign handlers in front and behind. It then sends one to four utterances of text and commands, among them an unknown subclass of `BreakCommand`. For half of the utterances one, two or all nine stages fail: at once, after the first item, or after emptying their input. Compared are:

- every item's class with its base classes, its attributes, which items are one object, and which are the caller's own objects;
- the CSV rows, with their grouping by id;
- every debug, warning and error line.

Result with the final prototype: 33,268 utterances equal (two seeds); 16,532 with failing stages, 23,049 changed by the pipeline, 16,409 recorded. Earlier runs with other seeds agree. Five deliberate errors in the prototype were each found at once: no plain breaks, input not copied, an outage that never ends, a wrong log label, one outage for all stages.

**Detection.** The real `SynthDriver` methods of both versions, NVDA's `loadSettings` and three random profiles; random switches, changes of `uwv` and of the timing. 18,000 steps equal; detection ran once whenever `uwv` was on, and never twice.

**Keeping it.** The old code will not be in the repository, so the comparison cannot stay as a test. The script, its seeds and its results go into the progress ledger.

### 9.2 Tests that stay

1. **The same test file on both sides.** Task 1 changes the tests that call `stage.handler` so that they go through NVDA's own `Filter`: a helper replaces `STAGES` if asked, calls `register_stages()` and returns `filter.apply`. This works with nine handlers and with one, so the tests are green before the change and must stay green after it, untouched.
2. **Settings read once** (red first): one utterance through the filter calls `current_context` once and `effective` once, with the context's `supports_roles`; every stage gets the same two objects. The next utterance reads again.
3. **A failing stage equals skipping it:** `test_a_failing_stage_is_skipped` already does this for all nine stages, before and after the first item, for WorldVoice and another synthesizer. It stays, through the filter.
4. **Settings that cannot be read** (red first for the count): the output is the input, one entry per outage, and a stage that fails afterwards is still logged.
5. **One handler** (red first): after `register_stages()` NVDA's filter holds one handler of ours, in front of a foreign one; `unregister_stages()` removes it.
6. **Two profiles with different timings:** exactly one detection after a switch in each direction. `test_detection_runs_once_after_a_switch_to_another_timing` exists and stays. New and red first: one detection also before NVDA has told the synthesizer.
7. **The detection filter's life** (red first): registered once during construction, whatever `uwv` and the timing are; removed by `terminate`, and by a construction that fails later.
8. **Without `uwv`** the filter returns the object it got and does not create the attribute. `test_a_new_installation_starts_with_language_detection_on` covers the default.

Mutation: `registry.py` is in the mutmut list. The survivors of the changed functions are recorded.

## 10. Test files that change

| File | Change |
|---|---|
| `test_pipeline_stages.py` | Handler loops go through the filter; registration and settings tests as in §9.2 |
| `test_pipeline_filters.py`, `test_pipeline_number_edges.py`, `test_pipeline_nvda_ssml.py`, `test_pipeline_segment_pause.py` | Handler loops go through the filter; the expected values stay |
| `test_driver_ui_hooks.py` | Refresh tests replaced (below) |
| `test_profile_voice_writes.py` | `connect_detection` registers the driver's own filter method; the new test of §9.2, item 6 |
| `test_worldvoice_lifecycle.py` | The fake filter records `register`; no detection subscription; §9.2, item 7 |
| `test_worldvoice_pipeline_settings.py` | `loadSettings` no longer refreshes detection; the rest of that test stays |
| `test_worldvoice_speak.py` | Uses `_detectLanguages` in two places (`:225`, `:435`) |
| `test_runtime_composition.py` | The stub of `listable` goes |
| `test_unicode_panel.py` | The fake `refreshLanguageDetection` goes. With D5, "what was notified" becomes "what was written" |
| `test_detection_settings.py` | With D5: the listener tests go, those of `update` compare the writes |
| `pipeline_harness.py`, `nvda_stubs.py`, `ui_harness.py` (helpers) | The filter helper. `nvda_extension_points` moves to `nvda_stubs.py`, because `ui_harness` imports `pipeline_harness`; it stays importable from `ui_harness` |

That makes 13 test files. Tests that call `stage.fn` directly do not change.

Tests that would only restate the implementation, and go:

- `test_stage_handlers_bind_like_nvda_filter_dispatch`: NVDA's real `Filter` now binds in every test.
- `test_refresh_unregisters_for_detection_after_nvda`, `test_setting_uwv_refreshes_language_detection`, `test_a_timing_change_refreshes_language_detection`, `test_other_detection_changes_leave_the_filter_order_alone`: they check calls to `register` and `unregister` that no longer exist. What they protected is tested as behaviour (§9.2, items 6 to 8).
- `test_detection_settings_unsubscribe_before_the_filter_unregisters`: there is no subscription. `test_construction_failing_after_detection_subscribed_unsubscribes` becomes the failed construction of item 7.
- With D5: `test_listeners_learn_which_fields_changed` and `test_a_failing_listener_is_logged_and_the_others_still_run`. The pipeline settings have their own listener tests.

`test_profile_switches_leave_another_add_ons_filter_in_front`, now `test_a_timing_change_moves_no_filter`, and `test_detection_runs_after_the_stages_registered_later` stay, with the new filter.

## 11. Tasks

First comes task 0, the minimum NVDA version (§15), in commits of its own. With it there are six tasks, so one batch and only the final review. Each is one commit or more, with the tests in the same commit.

1. **Tests through NVDA's filter.** The helper and the five pipeline test files. No product code changes, and the suite is green.
2. **One handler.** `_Outage`, `Stage`, `run_stages`, `pipeline_filter`, registration; tests 2, 4 and 5 of §9.2 red first. The tests of task 1 must pass without an edit. Then the pipeline comparison (§9.1).
3. **Detection always registered.** `_detectBeforeNvda`; `listable` and the refresh code go; tests 6 to 8. Then the detection comparison.
4. **Remove the change events of the detection settings** (D5), and correct the comment in the detection panel.
5. **Verification.** `DEVELOPMENT_WORKFLOW.md` §7, mutmut on `registry.py`, both comparisons on the final code with new seeds, the module docstring of `registry.py` and other comments that speak of nine handlers. Results into the ledger.

Tasks 1 and 2 are complete without 3 and 4. They need no readme line (D6), string or translation.

## 12. Questions for the user

Both were **decided by the user (2026-12-29)**.

- **Q1 (D1).** Is it acceptable that detection keeps its place from the start of the synthesizer (§7.2)? Yes; tasks 3 and 4 are done.
- **Q2.** WorldVoice named NVDA 2024.1 as its minimum but needs a filter that came with 2024.2 (§3.4). The minimum becomes 2024.2, in this phase (§15).

## 13. Left out, and why

- **An utterance that is filtered before a profile switch and spoken after it** (§7.4): changes behaviour.
- **Dictionary entries when the settings cannot be read** (§6): changes behaviour.
- **Reading the log switches once per utterance** (D4): no benefit worth the extra object.
- **Moving detection into the pipeline's handler.** Detection has to run after the stages, only for WorldVoice, and may have foreign filters between it and the stages; one handler would change that order for everyone.
- **`PipelineScope`, `sayAll.py`, `speechDictionary.py`:** they work and do not depend on the number of handlers.

## 14. What was run, what was only read, and what only Windows can show

**Run**, in scratch copies: the comparisons of §9.1, the measurement of §8, the adjacency test of §7.1, the order experiments of §7.2, the failure of settings and context (nine log entries against one, the text unchanged in both), and the existing test files one by one against the prototype. The last showed which files depend on the handlers; apart from the hygiene guard, which rejected the prototype's first form and accepts the final one, only files of §10 failed.

**Only read:** NVDA's profile, reset and start sequences; the missing filter in 2024.1 (from git). Neither the complete test suite nor mutmut was run for this spec.

**To check on Windows**, after phase 66 in the common 7.2 package:

1. General reading, spelling and say all with WorldVoice; numbers, punctuation and item pauses as before.
2. Detection "before" and "after" with mixed text; two profiles with different timings, switching in both directions.
3. Scope "all" with OneCore and eSpeak: pauses, and no missing text.
4. "Revert to saved configuration" and a change to another synthesizer and back.
5. The pipeline log with every switch on: one pair of rows per stage, in the usual order.
6. For D1, on NVDA 2025.2 or later, with detection switched to "before" during the session: (a) NVDA's language report on, a page in another language; (b) the language report off and automatic language switching on, a text marked in a language WorldVoice has no voice for.

## 15. The minimum NVDA version becomes 2024.2

**Decided by the user (2026-12-29).** `speech.extensions.filter_speechSequence` is imported when WorldVoice loads, and NVDA has it from 2024.2 on (§3.4). A manifest that names 2024.1 lets NVDA install an add-on that cannot load.

- `addon_minimumNVDAVersion` in `buildVars.py` is "2024.2". Nothing else there changes.
- The tests that treat 2024.1 as a supported release start at 2024.2. Comments that name 2024.1 as the oldest version are corrected. Finished specs and plans stay as they are.
- **New guard.** `test_nvda_release_names.py` covered only the names the three bundled engines list, which is why nobody noticed. A new test looks up every NVDA module and name that the add-on imports when it is loaded in the source of the oldest supported release. It fails with 2024.1 as the minimum. It sees imported names, not attributes reached through a module; those were checked once with a script.
- `readme.md` for zh_TW gets one line in the 7.2 section: the minimum changes from 2024.1 to 2024.2, WorldVoice could not be used on 2024.1 since 5.0 already (every tag from `v5.0` to `7.1` imports the name when it loads), and who uses 2024.1 has to update NVDA first.
- Code that exists only for 2024.1 stays; the report of this phase lists it.

NVDA checks the minimum when an add-on is installed and when it starts, so on 2024.1 WorldVoice is reported as incompatible instead of failing with an error. This is by reading; Windows was not used.
