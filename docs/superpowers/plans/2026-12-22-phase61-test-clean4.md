# Phase 61 Test Cleanup Round 4 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans.
> WorldVoice normal flow: one implementer runs every task in order; the
> orchestrator dispatches the final Opus 5.6 (max effort) review (DEVELOPMENT_WORKFLOW.md §3.3).

**Goal:** Fill the audit's most important coverage gaps, make its 15 merges, remove its 886 ids and delete the unreachable code its decisions name, ending at 2959 + G passed, 0 skipped.

**Architecture:** Steps 1 to 3 change only `tests/`; step 4 changes `addon/` and the tests tied to that code. Removals are made by a script against the exact ids and proven by a collection diff. Coverage is compared arc by arc against the run of `d5a1564`.

**Tech Stack:** Python 3.14, pytest, Hypothesis, coverage.py, ruff 0.16.3 through prek.

**Spec:** `docs/superpowers/specs/2026-12-22-phase61-test-clean4-design.md` with its three id lists. The audit `/workspace/WorldVoice/storage/test-clean4.md` gives the reason for each id.

## Global Constraints

- No user-visible change. `git diff --stat d5a1564 -- addon` stays empty until Task 8.
- Never edit `addon/synthDrivers/WorldVoice/driver/*/driver/*`, `driver/sonic/`, `unicodeScripts/script_data.py`, `unicodeScripts/unspaced_common_data.py`. Engine drivers stay independently installable. Never add Neural. Never stage `ref`.
- Comments and docstrings say what holds now and why; a decision is cited by its file name, never by a code, branch or date alone.
- ruff `==0.16.3`; commits run the prek hooks, never `--no-verify`.
- git: only `/workspace/WorldVoice-phase61`; explicit paths; `<type>: <summary>` in English with a body; no `Co-Authored-By`; no push, merge or stash.
- At most 3 pytest workers; full runs go through `covrun.py`, which stops at MemAvailable < 3 GB.
- Mutants and red checks run in a scratch copy, never in the worktree.
- Deviations are `Ruling:` lines in the ledger.

`$S` = `/tmp/claude-0/s/832529589680/scratchpad/p61`. Full suite: `python3 $S/../tc4/covrun.py NAME --root /workspace/WorldVoice-phase61 --nocov`; without `--nocov` it measures coverage.

## Review Focus

1. **A removed test was the only one to catch a fault an NVDA user would hear.** Task 9: at least 25 mutants, spread over the groups.
2. **A kept test passed only because a removed test ran first.** Task 7: every touched file also runs on its own.
3. **A new concurrency test is flaky** (pause while activating, callback before the next call, cancel twice). Tasks 2 and 3: 20 runs each.
4. **A deleted code path was reachable from a plugin or from a stored setting.** Task 8 Step 1 searches add-on and plugins; the panel tests of the engine and log panels stay green.
5. **A merge kept the path but dropped an assertion.** Task 6: one fault per merge must fail the merged test.

---

### Task 1: Tools and the command stand-in

**Files:** Create (scratch) `$S/collect.sh`, `$S/remove_ids.py`, `$S/mut.py`; Modify `tests/pipeline_harness.py:206`, `tests/test_pipeline_number_edge_properties.py` (`is_language`).

**Interfaces:** Produces `collect.sh NAME` → `$S/NAME.ids`; `mut.py FAULTS` → for each (file, old, new, tests) the pytest result in a scratch copy.

- [ ] Step 1: In the scratch copy, drop `WVLangChangeCommand` from `numberStages.py:145` and `:390`, one at a time. Run `tests/test_pipeline_*.py`. Expected: all pass (the gap).
- [ ] Step 2: Make the stand-in derive from the stub `SpeechCommand`; teach `is_language` both classes. Run `tests/test_pipeline_*.py`. Expected: all pass.
- [ ] Step 3: Repeat Step 1. Expected: both faults fail tests.
- [ ] Step 4: Commit `test: stop the WVLangChangeCommand stand-in from deriving from LangChangeCommand`.

### Task 2: Engine gaps (group A)

**Files:** Modify `tests/test_onecore_segment_drain.py`, `tests/test_rhvoice_segment_drain.py`, `tests/test_vocalizer_segment_drain.py`, `tests/test_engine_control.py`.

- [ ] Step 1: Add the three tests of the spec's table from `test-clean4-A-gap-trials.py`. Assertions as in the trials.
- [ ] Step 2: `test_late_pause_retires_before_cancel_handoff_or_native_close` waits with `stays_false(env.native.condition, lambda: len(env.native.calls) > before)`; `test_control_fault_latches_once_and_abandons_outside_the_lock` asserts `not condition._is_owned()`.
- [ ] Step 3: Run the four files. Expected: pass. Put in each fault in the scratch copy. Expected: the named test fails.
- [ ] Step 4: Commit.

### Task 3: Core gaps (group B)

**Files:** Modify `tests/test_worldvoice_lifecycle.py`, `tests/test_runtime_scheduler.py`, `tests/test_f4_engine_adapters.py`, `tests/test_runtime_composition.py`, `tests/test_runtime_legacy_adapter.py` or wherever `test_onecore_cached_a_b_a_restores_language` lives.

- [ ] Step 1: Add the tests, the assertion `queued.activated == []`, the `cancels` rows `[1, 2]` with `port.cancel_count == cancels + 1`, and a language check after the switch to b.
- [ ] Step 2: Run; pass. Faults in the scratch copy fail each. 20 repeats of the two concurrency tests pass.
- [ ] Step 3: Commit.

### Task 4: Pipeline gaps (group C)

**Files:** Modify `tests/test_pipeline_number_edges.py`, `tests/test_pipeline_passthrough.py`, `tests/test_pipeline_pause_properties.py`, `tests/test_text_preprocessing.py`, `tests/test_pipeline_punctuation_pause.py`, `tests/test_pipeline_filters.py`.

- [ ] Step 1: Row `46` becomes `共12,345元` → `共12345元`; a row `There are 1,234 people` → `There are 1234 people`; the thousands property draws separators, digit groups and separators.
- [ ] Step 2: Rows for `का`, `กิ` (attached marks), the four punctuation inputs of C §7.4, the symbols of C §7.5, `["10", " 20"]` and `12, Next`, and one row for each Arabic block of C §7.8.
- [ ] Step 3: Run; pass. Faults fail. Commit.

### Task 5: Detection, settings and panel gaps (group D)

**Files:** Modify `tests/test_detection_settings.py`, `tests/test_role_presenter.py`, `tests/test_core_install.py`, `tests/test_language_detector.py`, `tests/test_number_language_choice.py`, `tests/test_generate_unspaced_common.py`.

- [ ] Step 1: Add the tests from `test-clean4-D-gap-trials.py`; the private-use case as a row of `test_a_leading_run_follows_the_text_after_it`; a row `Mn` in `test_select_drops_other_categories`.
- [ ] Step 2: Run; pass. Faults fail. Commit. Full suite: 3932 + G. End-of-step checks.

### Task 6: Merges

**Files:** those of the spec's §4.

- [ ] Step 1: One commit per group. Apply the trial diff, fold in what Tasks 2 to 5 changed in the same tests, and reread every replaced assertion.
- [ ] Step 2: After each: the collection loses exactly the merge ids of that group (C also gains `test_only_the_lookup_modules_of_the_pipeline_look_anything_up` and `test_property_pauses_exactly_between_unspaced_characters`, the latter in place of two); one fault per merge fails the merged test.
- [ ] Step 3: Full suite: 3845 + G. End-of-step checks.

### Task 7: Removals

**Files:** the test files on the remove and decide lists, `tests/runtime_harness.py`, `tests/conftest.py`.

- [ ] Step 1: Check that every covering test the audit names exists and that no must-stay test is listed.
- [ ] Step 2: One commit per group A to D for the remove list, one for the decide list. Each: `remove_ids.py`, then rows it cannot map by hand; collection diff equals the listed ids; the unused helpers and imports of that group go in the same commit so ruff stays clean.
- [ ] Step 3: Leftover assertions, stale notes and single-row tables (section 6 of each group), in separate commits per group, with the id changes listed in the ledger.
- [ ] Step 4: Every touched file passes on its own. Full suite: 2959 + G. Coverage run; lost arcs are those of audit §1.3 only. End-of-step checks.

### Task 8: Unreachable code

**Files:** Modify the seven add-on files of the spec's §6, `tests/conftest.py`, `tests/pipeline_harness.py`, `tests/test_pipeline_settings_service.py`.

- [ ] Step 1: Search `addon/`, `ref/Neural`, `ref/IBM`, `ref/Aisound` for each name. Expected: no user but the code itself.
- [ ] Step 2: One commit per item: B1, B2, B3, C1, C2, D3. Run the files that load the module after each. Expected: pass.
- [ ] Step 3: Full suite with coverage: 2959 + G. End-of-step checks.

### Task 9: Final verification

- [ ] Step 1: At least 25 mutants, each a fault a removed test caught, spread over A to D. Expected: a remaining test fails for each.
- [ ] Step 2: Fill in the spec's §9, commit, and run the full verification once more.

End-of-step checks: full suite, `prek run --all-files`, `git diff --check d5a1564`, and the two protected-path commands of DEVELOPMENT_WORKFLOW.md §7.
