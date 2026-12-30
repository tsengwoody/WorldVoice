# Phase 67: OneCore on older NVDA, pauses for other synthesizers, small cleanups. Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans.
> WorldVoice normal flow: one implementer runs every task in order; the
> orchestrator dispatches the final Fable 5.2 (xhigh effort) review (DEVELOPMENT_WORKFLOW.md §3.3).

**Goal:** OneCore uses DRAIN on NVDA 2024.2 to 2025.3 too, another synthesizer pauses once where WorldVoice pauses once, and seven small cleanups are done.

**Architecture:** The engine test harnesses can load NVDA's drivers from any release tag in `ref/nvda`, so the defect of OneCore is a failing test before it is fixed. The pipeline keeps its own pause classes between the stages and makes them plain once, after the last stage.

**Tech Stack:** Python 3.11 syntax (NVDA 2024.2), pytest and Hypothesis on Python 3.14, NVDA's sources from `ref/nvda`, ruff 0.16.3 through prek 0.4.14, mutmut 3.8.0.

**Spec:** `docs/superpowers/specs/2026-12-30-phase67-old-nvda-and-plain-breaks-design.md`

`W:`, `G:` and `T:` are the paths of the spec.

## Global Constraints

- The spec's defaults O1 to O5 stand. The stop race of its §2.4 is not fixed here.
- No setting key, default, stored value or user interface string changes.
- `docs/engine-interface.md`, `W:runtime/` and `W:bridge/completionPolicies.py` do not change.
- Not edited: `driver/<Engine>/driver/`, `driver/RHVoice`, `driver/VE`, `driver/Cerence`, `driver/sonic/`, `unicodeScripts/*_data.py`. No engine imports another. `ref/` and `storage/` are never staged.
- `EngineAdapter.release` is a class attribute, not a constructor argument, so adapters outside this repository keep working.
- Tabs, 110 columns, ruff 0.16.3. Comments and docstrings say what is and why, without history, branch names or decision codes.
- No `Co-Authored-By`, no `--no-verify`, no `git stash`, no push. Explicit paths are staged.
- No test is weakened, skipped or removed except those the spec names.
- At most three test processes at once, none started below 3 GB of available memory.
- Baseline at `61abe630`: 3371 passed, 1 skipped.

## Review Focus

1. A pipeline stage fails while another synthesizer speaks: it still gets NVDA's plain pauses only, also when every stage fails and the sequence came in with a WorldVoice pause. A WorldVoice pause would make OneCore drop the rest of the text. Task 3.
2. The document or NVDA itself puts a pause next to a number, for another synthesizer: the result is as long as with WorldVoice. Task 3 (the property draws plain breaks).
3. The user stops speech while OneCore speaks on an old NVDA: the stopped text reports nothing and the next text is spoken. Task 2.
4. OneCore cannot start on an old NVDA after NVDA made its token: the token is released once and a null token never. Task 2.
5. `nvda.ini` holds an unknown detection timing: languages are detected, opening and saving the panel writes nothing. Task 6.

## Task 1: The harnesses can load a release's drivers

**Files:** Modify `T:nvda_releases.py`, `T:test_nvda_release_names.py`, `T:onecore_drain_harness.py`, `T:espeak_drain_harness.py`, `T:sapi5_drain_harness.py`, `T:engine_contract_harness.py`, `T:test_sapi5_old_nvda.py`. Create `T:test_engines_on_nvda_releases.py`.

**Interfaces:**
- Produces, in `nvda_releases`: `DEFAULT_RELEASE: str`; `FIRST_COMPLETE: dict[str, str]`; `wrapper_releases(engine: str) -> tuple[str, ...]`; `load_release_driver(monkeypatch, name: str, version: str) -> ModuleType`.
- Produces: `load_onecore`, `load_espeak`, `load_sapi5` with the keyword `release: str | None = None`; `EngineAdapter.release: str | None = None`.

- [ ] **Step 1:** Write `T:test_engines_on_nvda_releases.py`: the cases are each engine with each release of `wrapper_releases(engine)`; the fixture sets `adapter.release` and opens it. Tests:
  - `test_the_wrapper_is_ready`: `Voice.ready() is True` and `Voice.synthDriverClass is outer.SynthDriver`;
  - `test_drain_is_selected_without_a_warning`: `CompletionPolicy.select(...)` has the mode `DRAIN`, and the logger got `[]`;
  - `test_a_segment_ends_and_a_cancelled_one_does_not`: segment 1 gives `SEGMENT_DRAINED`, segment 2 is cancelled after its native call and gives `[]`, segment 3 gives `SEGMENT_DRAINED`.
  Expected: collection fails, `cannot import name 'wrapper_releases'`.
- [ ] **Step 2:** Add the four names to `nvda_releases`, with the docstring of spec §2.7 (what the harnesses do, the command, when to run it). An empty environment variable reads as unset.
- [ ] **Step 3:** The three loaders and the adapters. What a named release gets on top of the working tree is the table of spec §2.7. `load_sapi5` skips for an entry of `RELEASES` before 2025.3; an unknown release fails in `release_source`.
- [ ] **Step 4:** Run the new file. Expected: `6 failed, 60 passed`; the failures are `test_drain_is_selected_without_a_warning` for OneCore on 2024.2, 2024.3, 2024.4, 2025.1, 2025.2 and 2025.3, each with `'int' object has no attribute 'value'` in the warning. Then the files that use the harnesses. Expected: as at the base.
- [ ] **Step 5:** Commit the harnesses without the new test file, which goes in with the fix.

## Task 2: OneCore on NVDA before 2026.1

**Files:** Modify `W:driver/OneCore/__init__.py:269`, `:287`, `:699`, `T:onecore_drain_harness.py`, `T:engine_contract_harness.py:157`, `T:test_onecore_segment_drain.py:655`, `:660`, `T:test_wrapper_init_cleanup.py`, `T:test_runtime_composition.py:743`, `:771-806`. Add `T:test_engines_on_nvda_releases.py`.

**Interfaces:**
- Consumes: `load_onecore(monkeypatch, release=...)`.
- Produces: `_isLive(token) -> bool` in the wrapper; `token_value(token) -> int | None` and `empty_token(driver) -> None` in `onecore_drain_harness`.

- [ ] **Step 1:** The `onecore` fixture of `T:test_wrapper_init_cleanup.py` takes a release; the tests `test_onecore_a_failing_step_after_the_token_terminates_it_and_releases_the_host` and `test_onecore_a_failing_token_release_is_logged_and_the_original_error_raised` run on the default release and on 2025.3. Expected: both fail on 2025.3, as the token is not terminated.
- [ ] **Step 2:** `_isLive` with the body and docstring of spec §2.5, used in both places. The two helpers replace `.value` in the tests. Expected: `T:test_engines_on_nvda_releases.py` 66 passed, `T:test_wrapper_init_cleanup.py` passes. Commit.
- [ ] **Step 3:** Change the audio modes in the tests (spec §6, the three rows on `"default"`). Expected: `test_supported_installed_wrapper_is_bound_before_first_drain_speech` passes already, as it sets its own profile; the engine contract's audio mode check fails for OneCore until step 4, or, where it does not, a test of `outer.Voice.drainProfile == DrainProfile()` is added and fails.
- [ ] **Step 4:** `drainProfile = DrainProfile()`. Expected: green. Commit.
- [ ] **Step 5:** Run the command of spec §2.7 with 2025.3 and with 2026.1. Expected: no failure.

## Task 3: Other synthesizers pause once

**Files:** Modify `W:pipeline/registry.py`, `W:pipeline/breaks.py`, `T:test_pipeline_filters.py:491-494`, `T:test_pipeline_number_edges.py`, `T:test_pipeline_stages.py`, `T:test_pipeline_pause_properties.py`, and the four old specs of spec §3.2.

**Interfaces:**
- Produces: `run_stages` keeps its signature; `_plain_breaks(speech_sequence) -> list[SpeechCmd]`; `_is_edge_break` and `_is_item_edge_break` by class.

- [ ] **Step 1:** Tests:
  - `test_property_another_synth_gets_the_pauses_of_worldvoice_made_plain`: through `run_stages` with the real `STAGES`, `shape(run_stages(sequence, settings, GENERIC_CONTEXT, STAGES)) == shape(_plain_breaks(run_stages(sequence, settings, roles_context, STAGES)))`, and every break of the first is exactly a `BreakCommand`. The input and the settings are those of spec §6. Explicit example: `"0.0"` in mode "off" with group size 3 and removal on;
  - `test_a_failing_stage_leaves_another_synth_only_plain_breaks`: the later stage sees `NumberBreakCommand` for both kinds of synthesizer, the result has the plain one for another;
  - `test_another_synth_gets_plain_breaks_when_every_stage_fails`: `["a", NumberBreakCommand(10)]` gives `["a", BreakCommand 10]`;
  - `test_plain_breaks_keep_the_times` in place of `test_plain_breaks_mark_only_edge_breaks`;
  - the row `(False, True, ["12", B10, "5"])` and the two renamed tests of spec §6.
  Expected: these fail, the property with a doubled pause.
- [ ] **Step 2:** The change of spec §3.3. Expected: `T:test_pipeline_*.py` green. Commit.
- [ ] **Step 3:** The notes in the four old specs: old text in `~~...~~`, then `**Corrected by phase 67** (...)`. Commit.

## Task 4: `effective()` turns every number and segment field off

**Files:** Modify `W:pipeline/settings.py:357-377`, `T:test_pipeline_settings_service.py:247-282`.

- [ ] **Step 1:** `test_effective_matches_the_old_synth_scoping` stores `number_mode="number"` and expects `number_mode="none"`, `group_size=0`, `segment_length=0`. Expected: fails on those three.
- [ ] **Step 2:** Add the three to `replace`. Expected: green. Commit.

## Task 5: Cleanups without a user

One commit each. **Files:** `W:pipeline/registry.py`, `G:utils.py`, `G:panels/role.py:404`, `W:bridge/voiceFacade.py:62-63`, `W:text/__init__.py`, `G:dialog.py:39`, and `T:test_pipeline_filters.py`, `T:test_guard_errors.py`, `T:test_runtime_voice_facade.py`.

- [ ] **Step 1:** `_run_logged(label, fn, speech_sequence, settings, ctx, switches)`: the three tests of spec §6 pass `("numberMode",)`. They stay green with either signature, so the red is a call without `switches`, which raises `TypeError` after the change. Commit.
- [ ] **Step 2:** `guardErrors(func)`. Tests: `test_a_failing_handler_is_logged_and_shown_once` (one entry `Unhandled exception in guarded.<locals>.Panel.onChange`, one message) and `test_interrupts_are_not_trapped` use `@guardErrors`; `test_without_a_callback_only_the_message_is_shown` goes. Expected first: `TypeError`. Commit.
- [ ] **Step 3:** `VoiceFacade.loadParameter` goes; its test reloads through `setup.binding.settings.reload(name)`. Commit.
- [ ] **Step 4:** The docstring of `W:text/__init__.py` and the comment of `G:dialog.py:39`, in the words of spec §4. Commit.

## Task 6: An unknown detection timing reads as "after"

**Files:** Modify `W:languageDetection/scriptLanguages.py`, `W:languageDetection/settings.py`, `G:panels/detection.py`, `T:test_detection_settings.py`, `T:test_unicode_panel.py:213`, `T:test_driver_ui_hooks.py:49`.

**Interfaces:** Produces `TIMING_BEFORE = "before"`, `TIMING_AFTER = "after"`, `DETECTION_TIMINGS = (TIMING_BEFORE, TIMING_AFTER)`.

- [ ] **Step 1:** Tests:
  - `test_an_unknown_stored_timing_reads_as_after` for `"later"`, `"Before"` and `""`;
  - `test_unknown_timing_is_rejected_before_any_write`: `update(timing="later", shared_characters_mode="main")` raises `ValueError` matching `'later'`, nothing written;
  - `test_an_unknown_stored_timing_selects_after`: selection 1.
  The existing `test_saving_without_a_change_writes_nothing` covers the unknown value that stays. The row `"neither"` goes. Expected: the three fail.
- [ ] **Step 2:** The change of spec §4, item 4. Expected: green. Commit.

## Task 7: Readme

- [ ] **Step 1:** The two lines of spec §7 at the end of "WorldVoice 7.2 更新" in `addon/doc/zh_TW/readme.md`. Commit.

## Task 8: Verification

- [ ] **Step 1:** Full suite: no failure, 1 skipped, and the count is the baseline plus the new tests.
- [ ] **Step 2:** The command of spec §2.7 for each of the nine entries of `RELEASES`: no failure. On a release before 2025.3 the SAPI5 tests skip with their reason.
- [ ] **Step 3:** The tests of the engine packages against this worktree, expected 751 passed; `export <Engine> --check` for RHVoice, VE and Cerence, expected "matches".
- [ ] **Step 4:** `prek run --all-files`, `git diff --check`, and the protected paths of DEVELOPMENT_WORKFLOW.md §7: nothing.
- [ ] **Step 5:** mutmut on `pipeline/breaks.py`, `pipeline/registry.py` and `pipeline/settings.py`. Each survivor gets a test or a reason, recorded in the spec's §10.
