# Phase 67: OneCore on older NVDA, pauses for other synthesizers, small cleanups

Date: 2026-12-30. Base: `phase67-old-nvda-and-plain-breaks` at `61abe630` (tip of master). Ships in 7.2. It joins the three phases 67, 68 and 69 of roadmap 12.

Paths: `W:` is `addon/synthDrivers/WorldVoice/`, `G:` is `addon/globalPlugins/WorldVoice/`, `T:` is `tests/`. `N<release>:` is `ref/nvda` at that release tag, below `source/` unless the path starts with `nvdaHelper/`; read it with `git -C ref/nvda show release-<release>:source/<path>`. Line numbers of our code are those of the base.

## 1. Summary

| Group | What changes | Who notices |
|---|---|---|
| A | OneCore uses DRAIN on NVDA 2024.2 to 2025.3 too, as on 2026.1 and later. The tests run eSpeak, OneCore and SAPI5 over each NVDA release's own drivers | OneCore users on NVDA before 2026.1 |
| B | For synthesizers other than WorldVoice, the pauses are made plain once, after the last stage. A doubled pause inside some numbers goes away | users of scope "All Synthesizers (Global)" with another synthesizer and four more settings that are not defaults |
| C | Seven small cleanups | nobody, unless `nvda.ini` was edited by hand |

**Decided by the user (2026-12-30):**

- D1: OneCore on NVDA before 2026.1 is to use DRAIN, like newer NVDA.
- D2: other synthesizers are to pause once. This overturns a recorded limit and an earlier decision (§3.2).
- The normal test suite runs three small checks for each release. An environment variable runs the full suites on one chosen release.
- One phase does all of it, before 7.2 is released.

## 2. Group A: OneCore on NVDA before 2026.1

### 2.1 The defect

`get_segment_drain_support` reads `self._ocSpeechToken.value` (`W:driver/OneCore/__init__.py:287`). NVDA keeps a `HANDLE` object there only since 2026.1 (`N2026.1:synthDrivers/oneCore.py:240-241`). Before, `ocSpeech_initialize` has no `restype`, so the token is a plain `int` (`N2024.2:synthDrivers/oneCore.py:238`; the code is the same through 2025.3). An `int` has no `value`. The policy catches the `AttributeError` (`W:bridge/completionPolicies.py:88-91`), so OneCore uses LEGACY_DONE and NVDA's log gets one warning: `WorldVoice OneCore uses LEGACY_DONE (NVDA ..., audio unknown, ...): Drain support inspection failed: AttributeError: ...` (`:52-55`).

`_releaseParentNative` has the same mistake (`:269`). It runs only when NVDA's constructor fails after it made its token (`:237-250`). On older NVDA the token is then never released, and the log gets a second error. Normal ending is not affected: it goes through NVDA's own `terminate` (`:691-694`).

Both lines have been there since WorldVoice 7.0.

### 2.2 Does DRAIN work on each release?

The tests replace NVDA's audio layer, so they cannot answer this. It was answered in two ways:

- **Read:** `nvwave.py`, `oneCore.py`, `nvdaHelper/local/wasapi.cpp` and `nvdaHelper/localWin10/oneCoreSpeech.cpp` of every release.
- **Run:** the real wrapper, the release's real `oneCore.py` and the release's real `nvwave.py`, over a timed model of the audio device. The WASAPI model is a Python port of `wasapi.cpp`; the WinMM model is a queue that plays in real time. This is not Windows.

A OneCore segment ends when `idle()` of NVDA's player returns (`W:driver/OneCore/__init__.py:184-203`). So the question is whether `idle()` returns after the audio was played, and only then.

| NVDA | Player OneCore gets | Ends after its audio | Cancel | Pause |
|---|---|---|---|---|
| 2024.2, 2024.3, 2024.4 | WASAPI, the default (`N2024.2:config/configSpec.py:55`, `N2024.2:nvwave.py:1067-1072`) | yes | releases the wait; one old race, §2.4 | holds the end |
| 2024.2, 2024.3, 2024.4 | WinMM, when the user turned WASAPI off (`N2024.2:nvwave.py:611`) | yes | releases the wait | holds the end |
| 2025.1 | WASAPI only; WinMM is gone | yes | releases the wait; one old race, §2.4 | holds the end |
| 2025.2, 2025.3 | WASAPI only | yes | releases the wait | holds the end |
| 2026.1, 2026.2, 2026.3beta6 | WASAPI only | yes, as in use today | as in use today | as in use today |

Why, from the source:

- **WASAPI.** Python's `idle()` first calls `sync()` (`N2024.2:nvwave.py:934-946`, `N2025.1:nvwave.py:361-374`). The native `sync` waits until the play position reaches all audio sent. It leaves early only after a stop, or when the device is lost (`N2024.2:nvdaHelper/local/wasapi.cpp:567-582`). A pause stops the device but keeps the state `playing`, so `sync` goes on waiting (`:597-606`). These functions have the same logic in every release. Only `stop` changed, in 2025.2 (§2.4).
- **WinMM.** `sync` waits for the driver's "done" flag of the last block, or for a stop (`N2024.2:nvwave.py:433-473`). `stop` sets the flag, wakes the waiter and waits for it to leave (`:529-552`). `pause` takes only the device lock, so it works during a wait (`:475-492`).
- **The synthesizer.** `oneCoreSpeech.cpp` is the same from 2024.2 to 2026.1. It calls the callback once for each utterance, with the audio or with nothing after an error (`N2024.2:nvdaHelper/localWin10/oneCoreSpeech.cpp:324-379`). In `oneCore.py` the callback, the queue, `cancel` and the creation of the player do the same in every release. The differences are the token, the configuration section of the output device (`speech` before 2025.1, then `audio`) and the string type.

What was run, for the 12 pairs of release and player above:

- 24 segments (900 ms and 250 ms) each ended 0 to 3 ms after the last sample and none before it. DRAIN was selected without a warning.
- Cancel during feeding and during the tail, pause and resume in the tail, pause then cancel, pause before the first audio, and ending the synthesizer while it speaks: 72 cases, no hang, no late event, and the next segment was spoken.

### 2.3 No combination falls back to LEGACY_DONE

DRAIN and LEGACY_DONE make the same calls to the player, one utterance at a time: LEGACY_DONE calls `sync()` and `idle()` in the callback (`W:driver/OneCore/__init__.py:501-524`), DRAIN calls `idle()` after the callback. A fallback would therefore not make any release safer. What DRAIN adds is that the end and the indexes belong to one segment, so late events of a cancelled one are ignored.

The audio mode does not matter either, so group C changes OneCore's profile to `DrainProfile()` (§4, item 5).

**What becomes different on older NVDA, as on NVDA 2026.1 today:** a segment that fails ends its whole request, once, as `docs/engine-interface.md` says under "When an engine fails". Until now OneCore spoke on with the next part, and NVDA changed the synthesizer after five failures in a row (`N2024.2:synthDrivers/oneCore.py:431-441`). ~~On 2024.2 to 2024.4 an error of the audio device while feeding is such a failure, since NVDA raises it (`N2024.2:nvwave.py:895-932`); from 2025.1 NVDA logs it and goes on (`N2025.1:nvwave.py:334-350`).~~ **Corrected by `fix/stop-while-feeding`:** only on 2024.2 is an error of the audio device while feeding such a failure, since NVDA raises it (`N2024.2:nvwave.py:895-932`); from 2024.3 NVDA logs it and goes on (`N2024.3:nvwave.py:913-929`). Any key makes speech work again.

### 2.4 Two old defects that stay

Neither comes from this phase, and neither is fixed by it. They are recorded because the manual tests may meet them.

**Corrected by `fix/stop-while-feeding`:** item 1 does not stay. That later change fixed it, see the last point of the item; what the item says before that is how it was. Item 2 stays.

1. **A stop can fail on NVDA 2024.2 to 2025.1 with WASAPI.** `stop` resets the device on the stopping thread. If the feeding thread is just writing, Windows refuses the reset, and NVDA raises the error (`N2025.1:nvdaHelper/local/wasapi.cpp:588-610`). NVDA 2025.2 fixed this by moving the reset to the feeding thread (NVDA commit `7437c809f`, #18434; `N2025.3:nvdaHelper/local/wasapi.cpp:589-625`). In WorldVoice a failed `stop` ends the engine: `LeasedPlayer.stop` latches the error (`W:runtime/segmentHost.py:799-804`), and OneCore speaks nothing more until the synthesizer is loaded again (`W:driver/OneCore/__init__.py:303-309`).
   - In the model, one refused reset latched OneCore on 2024.2 to 2025.1 and did nothing on 2025.2 and later, with DRAIN and with LEGACY_DONE alike.
   - With DRAIN a cancel makes about 5 stops, about 3 of them while audio is being fed; with LEGACY_DONE 4 and 2. So DRAIN may meet the race a little more often. How often it happens on real Windows is not known; no report of it is known.
   - ~~The same `LeasedPlayer` serves other engines, so a fix belongs in the shared code and in a change of its own. It is a question for the user (§8).~~ **Corrected by `fix/stop-while-feeding`:** the user agreed to it. After a refused reset (`AUDCLNT_E_BUFFER_OPERATION_PENDING`, 0x8889000B, or `AUDCLNT_E_NOT_STOPPED`, 0x88890005) `LeasedPlayer.stop` now waits 1, 2, 5, 10 and 20 ms and stops again after each wait. Only a stop refused all six times, or any other error, ends the engine. In the model, the next segment is now spoken after a refused reset on 2024.2 to 2025.1.
2. **Very long speech without a break.** NVDA computes milliseconds in 32 bits (`N2024.2:nvdaHelper/local/wasapi.cpp:203-205`, the same in all later releases). After about 268 s of audio at 16 kHz without a stop, `sync` returns at once, and segments end up to 400 ms early until the next stop. It is a defect of NVDA, for all engines, both ways of completion and every release.

### 2.5 The change

In `W:driver/OneCore/__init__.py`, one module function, used at `:269` and `:287`:

```python
def _isLive(token) -> bool:
	"""Whether ocSpeech_initialize gave a token: NVDA keeps a HANDLE since 2026.1, and a plain int before."""
	return bool(getattr(token, "value", token))
```

`None`, `0` and an empty `HANDLE` all read as false, so the separate check for `None` goes.

### 2.6 eSpeak and SAPI5

Checked for the same kind of defect, a value whose type or meaning changed between releases. None was found.

- **eSpeak:** `_espeak.py` and `espeak.py` differ in imports, in the configuration section of the output device, in the player's `buffered` option (gone in 2025.1), in the language tag function and in setting the rate again (2026.1). The wrapper uses none of these. Its 24 tests pass on every release.
- **SAPI5:** the wrapper is used from 2025.3 only (`W:driver/SAPI5/__init__.py:700-724`); older NVDA uses its own driver. `useWasapi` is a real boolean in every release that has the wrapper (`N2025.3:synthDrivers/sapi5.py:584`, `:659-660`). Its 59 tests pass on 2025.3 and later.

### 2.7 The tests can load a release

`T:onecore_drain_harness.py:269`, `T:espeak_drain_harness.py:303`, `:306` and `T:sapi5_drain_harness.py:323` always load the drivers of the `ref/nvda` working tree.

**`T:nvda_releases.py`:**

- `DEFAULT_RELEASE` is the environment variable `WORLDVOICE_NVDA_RELEASE`, or `WORKING_TREE` when it is missing or empty.
- `FIRST_COMPLETE` moves here from `T:test_nvda_release_names.py:24-27`, with its comment. `wrapper_releases(engine)` returns the entries of `RELEASES` from that one on.
- `load_release_driver(monkeypatch, name, version)` runs `synthDrivers/<name>.py` of that version as the module `synthDrivers.<name>`. For `WORKING_TREE` it loads the file as today. For a release it takes the text from `release_source` and the module from `importlib.util.module_from_spec` with a spec without a loader, so relative imports work.
- The docstring says "Old releases cannot be imported here" (`:3-5`). That is no longer true. It should say that the harnesses can run a release's drivers behind stand-ins, and that the name check reads the source because it needs none.
- An unknown release fails with the message `release_source` has today (`:73-77`).

**The three loaders** take `release=None`, which means `DEFAULT_RELEASE`. For a named release they add what older drivers need. For the working tree they add nothing, so a new dependency of current NVDA still fails a test:

| Harness | Added for a named release |
|---|---|
| OneCore | the module `winVersion`; `NVDAHelper.bstrReturn`; `config.conf["speech"]["outputDevice"]` |
| eSpeak | `config.conf["speech"]["outputDevice"]` |
| SAPI5 | `ctypes.windll.ole32` with `CoTaskMemAlloc` and `CoTaskMemFree` |

`load_sapi5` skips the test, with the reason, for a release before 2025.3. `T:test_sapi5_old_nvda.py:102` passes `release=WORKING_TREE`, since it puts its own release on top.

**`T:engine_contract_harness.py`:** `EngineAdapter` gets the class attribute `release = None`, and the three `open` methods pass it on. It is an attribute, not a constructor argument, so adapters outside this repository keep working.

**New `T:test_engines_on_nvda_releases.py`:** for each engine and each release of `wrapper_releases(engine)` (22 pairs), over the adapter of the engine contract tests:

1. `Voice.ready()` is true and `synthDriverClass` is WorldVoice's wrapper;
2. `CompletionPolicy.select` gives DRAIN, and logs nothing. This check finds D1;
3. one segment ends with `SEGMENT_DRAINED`; the next is cancelled while the native engine speaks and gives no event; a third ends with `SEGMENT_DRAINED`.

One more test checks the harnesses themselves: NVDA's drivers were read from that release. Without it the three checks also pass when a harness loads the wrong release. A test of the same kind in `T:test_engine_segment_contract.py`, which the command below runs, checks the release of the environment variable, or the working tree without one.

The prototype has 66 tests and takes 3 to 4 s.

**The full suites on one release:**

```
WORLDVOICE_NVDA_RELEASE=2025.3 python3 -m pytest -q tests/test_engine_segment_contract.py \
  tests/test_espeak_segment_drain.py tests/test_onecore_segment_drain.py tests/test_sapi5_segment_drain.py \
  tests/test_nvda_ready.py tests/test_runtime_completion_policies.py tests/test_runtime_drain_integration.py \
  tests/test_sapi5_old_nvda.py tests/test_set_voice_in_flight.py tests/test_wrapper_init_cleanup.py
```

These are all test files that use the harnesses. It takes 10 to 14 s for each release. The docstring of `T:nvda_releases.py` gives this command and says when to run it: when `ref/nvda` gets a new release, for that release. `DEVELOPMENT_WORKFLOW.md` §7 should say it too. That file is the user's own note outside the repository, so the orchestrator adds it, not the implementer.

In the prototype, with the fix, two tests fail on 2024.2 to 2025.3 and none on 2026.1 and later. Both read `.value` themselves:

- `T:test_onecore_segment_drain.py::test_capability_rejects_partial_initialization[token]` (`:655`);
- `T:test_wrapper_init_cleanup.py::test_onecore_a_failing_step_after_the_token_terminates_it_and_releases_the_host` (`:145`).

They get two small helpers in `T:onecore_drain_harness.py`: one that empties the driver's token, one that reads a token's value, for both kinds of token.

The normal suite must also cover the second half of the defect. The two tests of a failing constructor after the token (`T:test_wrapper_init_cleanup.py:176` and `:193`) run on the working tree and on 2025.3.

## 3. Group B: pauses for other synthesizers

### 3.1 The defect

With scope "All Synthesizers (Global)", `run_stages` replaces every WorldVoice pause by NVDA's plain `BreakCommand` after each stage (`W:pipeline/registry.py:174-176`). When the punctuation stage removes a mark between two number pauses, it keeps only the first of the two. It recognizes them by their class (`W:pipeline/punctuation.py:210-217`), which is gone for another synthesizer. So both pauses stay:

```
number mode "off", group size 3, number pause 10, punctuation pause on, characters ".,", removal on
"18.0.0"   another synthesizer   "18" B10 B10 "0" B10 B10 "0"
           WorldVoice            "18" NB10 "0" NB10 "0"
"0..0"     another synthesizer   "0" B10 B10 B10 "0"
```

The later stages also have to recognize the pauses next to a number. For these there is a workaround: an attribute on the plain break (`W:pipeline/breaks.py:27-47`, `:105-122`).

A comparison of all code that tells pauses apart shows only this one difference: `W:pipeline/items.py:46` and `W:pipeline/punctuation.py:203`, `:205` use the attribute and give the same result either way.

### 3.2 Two earlier decisions this overturns

- `2026-10-22-feat-number-unify-design.md` §6.4.1 records the doubled pause as a **known limit** (its line 288). At that time each stage was a filter handler of its own, so each had to convert its own output. The limit named a rare condition: a symbol whose name the user cleared. Since the group size works in every number mode, number mode "off" is enough.
- `2026-12-29-phase64-pipeline-handler-design.md` decision **D3** (its lines 41 and 173) kept the conversion after every stage. It was a default of the orchestrator, for two reasons: the log shows the same rows, and a version that converts at the end differed from the old code. Both are now explained. NVDA's `BreakCommand` prints as `BreakCommand(time=...)` for every subclass (`ref/nvda/source/speech/commands.py:210-211`), so the log rows stay the same. The difference is exactly the doubled pause.

The implementation strikes the old text in both files and leaves it readable (`~~...~~`), followed by "**Corrected by phase 67** (`2026-12-30-phase67-old-nvda-and-plain-breaks-design.md`): ...". Two more passages describe the attribute or a field that changes and get the same short note:

- `2026-10-24-feat-number-edge-pause-design.md`, decision D3 (lines 329-335);
- `2026-11-03-feat-segment-pause-design.md`, O3 (line 94), which says `segment_length` is kept (§3.4).

### 3.3 The change

- **`run_stages`** (`W:pipeline/registry.py:159-187`): the classes stay as they are between the stages. After the loop, and outside its `try`, the result goes through `_plain_breaks` once unless the synthesizer is WorldVoice.
- **`W:pipeline/breaks.py`**: `_EDGE_MARKER`, `_ITEM_EDGE`, `_edge_kind` and `_plain_break` go. `_is_edge_break` is `isinstance(command, NumberEdgeBreakCommand)`, `_is_item_edge_break` is `isinstance(command, NumberItemEdgeBreakCommand)`. `_plain_breaks` makes a `BreakCommand` of the same time from each break. Its docstring keeps the reason, NVDA's `speechXml`. The first line of the module's docstring no longer speaks of how an edge break stays recognizable.

What must stay:

- a stage that fails is skipped alone;
- another synthesizer never gets a WorldVoice pause, also when any stage or every stage fails. This is why the conversion is not a stage and not inside the `try`: NVDA's `speechXml` drops the rest of the text at a command it does not know;
- when the settings cannot be read, the text is spoken as it came;
- the rows of the pipeline log.

### 3.4 `PipelineSettings.effective()`

For another synthesizer with scope "Only WorldVoice Synthesizer", the docstring promises that "every pause and removal is off" (`W:pipeline/settings.py:357-377`). Three fields were forgotten, so numbers would still be cut and lose their thousands separators. The `replace` call gets `number_mode="none"`, `group_size=0` and `segment_length=0`.

Users do not notice it. With that scope the pipeline is not registered while another synthesizer speaks (`W:pipeline/scope.py:52-67`), and a profile switch or a configuration reset keeps that up to date (`G:__init__.py:59-64`). No reason against the change was found. The segment pause spec kept `segment_length` "like `group_size`"; as its pause is 0 there, the length has no effect.

## 4. Group C: small cleanups

One commit for each item, or for each group of files that belong together.

1. **`_run_logged`** (`W:pipeline/registry.py:91-96`): `switches` loses its default `None` and is required. Only tests used the default.
2. **`guardErrors`** (`G:utils.py:62-96`): the parameter `callback` goes. Its only user passes a function that does nothing (`G:panels/role.py:404`). It becomes a plain decorator, `@guardErrors`. Logging and the error dialog stay.
3. **`VoiceFacade.loadParameter`** (`W:bridge/voiceFacade.py:62-63`) goes. Only one test calls it. Engines inherit `VoiceFacade` through `Voice`, but the method is not in `docs/engine-interface.md`, so removing it is allowed at any time. RHVoice, VE, Cerence, IBM and Neural go on working.
4. **The detection timing.** `detectLanguageTiming` is read as any text (`W:languageDetection/settings.py:56`). The driver detects languages for `"after"` (`W:__init__.py:372`) and for `"before"` (`:551`). For any other value it never detects, while the panel shows "Before NVDA processes speech commands" (`G:panels/detection.py:87-90`).
   - `W:languageDetection/scriptLanguages.py` gets `TIMING_BEFORE = "before"`, `TIMING_AFTER = "after"` and `DETECTION_TIMINGS = (TIMING_BEFORE, TIMING_AFTER)`, beside `SHARED_CHARACTERS_MODES`.
   - `get()` reads an unknown value as `"after"`, the default. One helper replaces `_shared_characters_mode` (`settings.py:94-97`) and serves both settings: the stored value if it is in the given tuple, else the given default.
   - `update()` raises `ValueError` for an unknown timing before it writes anything, as it does for an unknown mode (`:75-76`).
   - The panel uses `DETECTION_TIMINGS` in place of its own list, and needs no `ValueError` branch. `_DLTChoice` becomes `_timingChoice`; `_DetectLanguageTimingValue` and `_DetectLanguageTiming` go. Labels, order and focus stay.
   - Nothing is written unasked: an unknown stored value stays in `nvda.ini` until the user picks another timing.
5. **OneCore's profile** (`W:driver/OneCore/__init__.py:699`) becomes `DrainProfile()`. OneCore has no `useWasapi`, so the log and the profile always said "audio unknown", and OneCore broke the rule of `docs/engine-interface.md:70`. They now say "default", as for eSpeak. Section 2.3 gives the reason it is safe.
6. **`W:text/__init__.py:5-6`**: the sentence that the path of `text.chunker` "stays public" is wrong; it is not in the engine interface. It becomes: "text.chunker holds the segment cut rule the pipeline uses."
7. **`G:dialog.py:39`**: the only Chinese comment becomes `# reads self.categoryClasses`.

## 5. Engines, settings, strings, errors

- **Engine packages.** RHVoice, VE, Cerence, IBM and Neural are not affected. No name of `docs/engine-interface.md` changes, and that page stays correct as it is. `W:runtime/` and `W:bridge/completionPolicies.py` do not change. `LEGACY_DONE` stays for the setting `legacyDone` and for engines without a profile.
- **Inner drivers** (`driver/<Engine>/driver/`) do not change.
- **Settings.** No key, default or stored value changes. Nothing is migrated.
- **Strings.** None is added or changed, so no translation file changes.
- **Errors.** One entry fewer in the log of older NVDA (§2.1). No new error can be raised, except the `ValueError` of `update()` for a value no caller passes.

## 6. Tests

A trial of all product changes, without test changes, gave 19 failed, 3352 passed, 1 skipped (base: 3371 passed, 1 skipped). All 19 are expected, and the table covers each of them:

| Test | Change | Reason |
|---|---|---|
| `T:test_pipeline_filters.py::test_an_unnamed_symbol_is_left_to_the_punctuation_stage[value-generic-remove]` (`:491-494`) | expect one pause; the comment "a known limit" goes | §3.1 |
| `T:test_pipeline_number_edges.py::test_other_synths_get_marked_edge_breaks` (2) | rename to `..._get_plain_edge_breaks`; expect `B`, not `B*` | the attribute is gone |
| `T:test_pipeline_number_edges.py::test_other_synths_get_edge_breaks_across_items` (2) | the same; `shape()` loses `B*` (`:78`) | the attribute is gone |
| `T:test_pipeline_stages.py::test_a_failing_stage_leaves_another_synth_only_plain_breaks[other]` | the later stage sees the WorldVoice pause, the result has only plain ones | §3.3 |
| `T:test_pipeline_stages.py::test_plain_breaks_mark_only_edge_breaks` | rename; check only class and time | the attribute is gone |
| `T:test_pipeline_settings_service.py::test_effective_matches_the_old_synth_scoping` | store a number mode other than "none"; expect the three fields off | §3.4 |
| `T:test_pipeline_filters.py`: `test_run_logged_records_only_when_switched_on` (3), `test_run_logged_follows_the_switches_of_the_normal_configuration` (2), `test_an_invalid_log_switch_reads_off` | pass `("numberMode",)` | §4, item 1 |
| `T:test_guard_errors.py`: `test_a_failing_callback_is_logged_not_raised` | replace by a test that the error is logged once and shown once | §4, item 2 |
| `T:test_guard_errors.py`: `test_without_a_callback_only_the_message_is_shown` | remove; the test above covers it | §4, item 2 |
| `T:test_guard_errors.py`: `test_interrupts_are_not_trapped` | use `@guardErrors` | §4, item 2 |
| `T:test_runtime_voice_facade.py::test_constructor_and_reload_do_not_activate_core` | reload through `setup.binding.settings.reload(name)` | §4, item 3 |
| `T:test_unicode_panel.py::test_stored_timing_not_offered_selects_the_first` | rename; an unknown timing selects "after" | §4, item 4 |

These pass unchanged but would say something untrue, so they change too:

- `T:test_driver_ui_hooks.py:49`: the row `"neither"` and its comment go. The settings no longer give such a value.
- `T:engine_contract_harness.py:157`: OneCore's `audio_modes` becomes `(("default", True),)`.
- `T:test_onecore_segment_drain.py:660`: the audio mode is `"default"`.
- `T:test_runtime_composition.py:743`: only SAPI5 is `wasapi_dependent`; the test at `:771-806` then expects `"default"` and needs no `useWasapi`.

New tests:

- `T:test_engines_on_nvda_releases.py` (§2.7). Its second check must fail for OneCore on 2024.2 to 2025.3 before the fix.
- **Property test** (Hypothesis): for the same text and settings, another synthesizer gets what a WorldVoice context without number language wrappers gets, with every pause made plain. Random text with digits, marks and blanks, plain breaks and utterance ends; all number modes, group sizes 0 to 4, removal on and off, item, unspaced and segment pauses on and off. The trial passed 3,000 examples on the new code and found `"0.0"` on the old code.
- When every stage fails, a WorldVoice pause already in the sequence still reaches another synthesizer as a plain one.
- An unknown stored timing reads as `"after"`; an unknown timing given to `update()` raises before any write.

Checks before the merge:

- the full suite, `prek run --all-files`, `git diff --check`, and the protected paths of `DEVELOPMENT_WORKFLOW.md` §7;
- the command of §2.7 once for each entry of `RELEASES`: no failure;
- `tests/` files that are not named `test_*` change, and `addon/synthDrivers/WorldVoice/` changes, so the tests of the engine packages run against this worktree: `python3 tools/drivers.py test all --worldvoice <worktree>`;
- mutmut on `pipeline/breaks.py`, `pipeline/registry.py` and `pipeline/settings.py`; record what survives and why.

### 6.1 Manual tests on Windows

**OneCore on a real NVDA older than 2026.1.** 2025.3 is the one that matters most. If possible also 2025.1 or a 2024.x, which have the older `stop` (§2.4). Use WorldVoice with a OneCore voice as the main voice.

1. Ordinary reading: arrow through lines, menus and a web page. Nothing is cut off at the end or left out, and there is no longer gap than before.
2. Stop with Ctrl in the middle of a long line, then read on. Then press Ctrl and the arrow keys quickly for about 30 seconds. Speech must always come back.
3. Pause with Shift in the middle of a line and near its end, wait 5 seconds, resume with Shift. The rest is spoken once. Then pause and press Ctrl instead.
4. Say all over several pages: the cursor follows, no part is missing, and it goes on to the end. Stop it in the middle; the cursor stays near the last words heard.
5. Language switching: text with two languages, both with OneCore voices, then one with OneCore and one with eSpeak. The order is right and nothing overlaps.
6. Change the voice and the rate while it speaks. Switch to another synthesizer and back.
7. **The log** (log level "info" is enough): no line with `WorldVoice OneCore uses LEGACY_DONE`, and no error that names WorldVoice or OneCore. Before the fix the line was there once for each start of WorldVoice.
8. **Proof that DRAIN is in use:** set `legacyDone` as `docs/engine-interface.md` describes under "Testing without DRAIN", and restart. The log now has the line with the reason `DRAIN is switched off by the setting legacyDone` and `audio default`. Set it back to `False` afterwards.
9. On a 2024.x, if one is at hand: turn WASAPI off in NVDA's advanced settings, restart, and repeat steps 1 to 4.

~~If OneCore falls silent in step 2 on 2024.2 to 2025.1 and the log has an error from `stop`, that is the old race of §2.4, item 1. Repeat with `legacyDone` set to see whether it happens there as well.~~ **Corrected by `fix/stop-while-feeding`:** OneCore must not fall silent in step 2 on 2024.2 to 2025.1 either. If it does and the log has an error from `stop`, the new tries of §2.4, item 1, were not enough: report it with the log.

**OneCore on the current NVDA:** steps 1 to 4 briefly, as its profile changes.

**Pauses with another synthesizer:** use NVDA's own eSpeak or OneCore, scope "All Synthesizers (Global)", number mode "off", group size 3, global wait factor 100, number wait factor 50, punctuation pause control on, characters `.,`, removal on. Read `18.0.0`, `3.14` and `1,2,3`. There is one pause between two numbers, as long as with WorldVoice. All of the text is spoken with OneCore.

**Unicode Detection panel:** the timing choice is read, changed and saved as before.

## 7. Readme

`addon/doc/zh_TW/readme.md` gets two lines at the end of the section "WorldVoice 7.2 更新" (it starts at line 109). The orchestrator syncs the other languages later.

> * **OneCore 在較舊的 NVDA 上使用相同的播放完成判斷：** 在 NVDA 2024.2 到 2025.3 上，OneCore 引擎現在和在 NVDA 2026.1 以上版本一樣，以每一段語音是否播放完畢來決定何時繼續。以前這些版本會改用舊的判斷方式，並在 NVDA 的事件記錄留下「WorldVoice OneCore uses LEGACY_DONE」的警告。
> * **其他合成器的數字之間不再重複停頓：** 「作用範圍」為「所有合成器(全域)」並使用 WorldVoice 以外的合成器時，如果數字模式為「不處理」、數字分組位數大於 0，而且開啟「啟用標點停頓控制」與「移除停頓位置的指定標點符號」，數字之間的符號又在「標點停頓字元」中，「3.14」、「18.0.0」這類文字的數字之間現在只停頓一次，和使用 WorldVoice 時相同。以前會連續停頓兩次以上。

Group C and `effective()` get no line: users do not notice them.

## 8. Decisions and questions

Each of these is: **Decided by orchestrator with the recommended default; user may override before merge.**

| | Decision | Section |
|---|---|---|
| O1 | No release and no audio mode falls back to LEGACY_DONE | §2.3 |
| O2 | The environment variable is `WORLDVOICE_NVDA_RELEASE` | §2.7 |
| O3 | An unknown stored detection timing reads as "after", the default. Languages are then detected, where today they are not; it needs a hand-edited `nvda.ini` | §4, item 4 |
| O4 | `effective()` turns the three fields off, rather than only correcting its docstring | §3.4 |
| O5 | Two more old specs get a correction note than the two the task names | §3.2 |

~~**Question for the user, not decided here:** should the stop that can fail on NVDA 2024.2 to 2025.1 (§2.4, item 1) be fixed in a change of its own? A likely fix is that `LeasedPlayer.stop` tries again after that one error before it ends the engine. This phase does not need the answer.~~ **Corrected by `fix/stop-while-feeding`:** yes, and it is fixed that way.

## 9. Order of work

1. The harnesses, `T:nvda_releases.py` and the per-release tests; red for OneCore before 2026.1.
2. The token fix and OneCore's profile; green. The two helpers for both kinds of token.
3. The pauses for other synthesizers with their tests, and the notes in the old specs.
4. `effective()`.
5. The other items of group C.
6. The readme.

## 10. What was run, what was only read, and what only Windows can show

- **Run on Linux:** the product changes of this spec in a copy, for the counts of §6. The `ValueError` of `update()` for the timing (§4, item 4) was added after that run and tried only with the tests of the settings, the panel and the driver: no further failure. The new docstrings of `W:text/__init__.py` and `W:pipeline/breaks.py` were not tried. The per-release tests three times: 66 passed each time. The full suites of §2.7 on all nine releases: 2 failures on each release before 2026.1, both explained in §2.7. The audio models of §2.2 and the stop counts of §2.4. The property test on old and new code.
- **Only read:** NVDA's C++ code, and that eSpeak and SAPI5 have no value that changed its type.
- **Only Windows can show:** real audio devices, Windows' own OneCore voices, the timing of the stop race, and how DRAIN sounds on older NVDA. WorldVoice must not be released with D1 before the manual tests on NVDA 2025.3 passed.
- ~~**Not run:** the tests of the engine packages, and mutmut.~~ Run after the implementation: the engine packages 751 passed; the full suite 3446 passed, 1 skipped; the command of §2.7 on all nine releases without a failure.
- **mutmut** on `pipeline/breaks.py`, `pipeline/registry.py` and `pipeline/settings.py`: 327 mutants, 316 killed, 11 survived. None of the 11 changes what the pipeline does:
  - `_Outage.__init__` and `ends` store `None` for `False` (2): only read with `not`;
  - the debug text of `register_stages` and `unregister_stages` (6): no code reads it;
  - `moveToEnd(pipeline_filter, None)` and without the argument (2): NVDA's default is `False`, and `None` means the same;
  - `<` for the lower `<=` in `PipelineSettingSpec.convert` (1): it resets 0 to the default, and that is 0 for both settings that reset.
