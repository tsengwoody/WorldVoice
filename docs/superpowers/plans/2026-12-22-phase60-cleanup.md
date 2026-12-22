# Phase 60 Cleanup Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans.
> WorldVoice normal flow: one implementer runs every task in order; the
> orchestrator dispatches the final Opus 5.6 (max effort) review (DEVELOPMENT_WORKFLOW.md §3.3).

**Goal:** Clear detector and number-stage names, comments that state behaviour, no unused code, no `generics` folder and no `sys.path` change by the synth package, with no change an NVDA user can notice.

**Architecture:** Three groups of small commits. Renames, moves, comment changes and code changes are separate commits, and each kind has its own automated proof. Behaviour of the changed stages is compared with the baseline on generated sequences.

**Tech Stack:** Python 3 (NVDA add-on, tabs, ruff `==0.16.3`), pytest + Hypothesis, prek 0.4.14.

**Spec:** `docs/superpowers/specs/2026-12-22-phase60-cleanup-design.md` (§ numbers below refer to it).

## Global Constraints

- Baseline `133c211`: 3934 passed, 0 skipped. `FULL` = `python3 /tmp/claude-0/s/832529589680/scratchpad/tools/fulltest.py /workspace/WorldVoice-phase60`; targeted runs `python3 -m pytest -q -p no:cacheprovider`. `P` = `/tmp/claude-0/s/832529589680/scratchpad/phase60`.
- No setting, string, stored key, log message or behaviour changes. No translation or readme change.
- One kind of change per commit: rename, move, comments, or code.
- Comments state current behaviour and its reason; documents are cited by file name; no bare decision codes, branch names or decision dates. No reason a reader needs is lost.
- Never edit `driver/*/driver/*`, `driver/sonic/`, `unicodeScripts/script_data.py`, `unicodeScripts/unspaced_common_data.py`; engine drivers stay independently installable (no import between engines); no Neural.
- Git: explicit paths, `git diff --cached --stat` before each commit; English `<type>: <summary>` plus a why-body; no `Co-Authored-By`; never `--no-verify`; no `git stash`, push or merge; never stage `ref`; new files under `docs/` need `git add -f`.
- Every group ends with `FULL`, `prek run --all-files`, `git diff --check master`, and the two protected-path commands of `DEVELOPMENT_WORKFLOW.md` §7 (no output).

## Review Focus

1. **Number mode without groups, a number at the end of one item and at the start of the next** (`edge is None` but item breaks wanted): exactly one pause. Task 2, `compare_behaviour.py` and `tests/test_pipeline_number_edges.py`.
2. **A language command in the middle of a run of leading punctuation** (`stretch_targets`, where the renamed parameter met a local of the same name): same voice as before. Task 1, `compare_behaviour.py` over the detector with document language commands.
3. **Installing over 7.1 while it runs**: an old `generics` or `globalPlugins.WorldVoice` in `sys.modules` must not be used. Task 6, `upgrade_check.py`.
4. **A bundled engine with nothing else having put the add-on root on `sys.path`**: it still loads. Task 6, `test_a_bundled_engine_loads_without_a_change_to_sys_path`.
5. **Closing VE or Cerence while a segment is still speaking** (`wait_idle`): the close still waits. Task 5, `test_wait_idle_returns_when_the_resource_is_released` and `tests/test_segment_host.py` `test_wait_idle_returns_once_the_last_segment_retires`.

---

### Task 1: Proof scripts and the detector rename

**Files:**
- Create (scratchpad): `P/prove_comments.py`, `P/prove_rename.py`, `P/prove_move.py`, `P/compare_behaviour.py`
- Modify: `addon/synthDrivers/WorldVoice/languageDetection/detector.py`, `tests/detector_harness.py`

**Interfaces:**
- Produces: `prove_comments.py OLD NEW` and `prove_rename.py OLD NEW old=new[,old=new] FILE...` and `prove_move.py OLD NEW OLDPATH NEWPATH` exit 0 and print `OK` when the proof holds; `compare_behaviour.py BASE_TREE NEW_TREE` prints the number of equal cases.
- Produces: `_SequenceDetection.base_language`, `.current_language`; `stretch_targets(character, stretch_states, current_language, base_language)`.

- [ ] **Step 1:** Write the scripts. Check each one rejects a bad input: a swapped argument pair, a changed string, a dropped `# noqa`, two swapped functions in the moved file, a stage with one break changed. Expected: every bad input is reported, exit 1.
- [ ] **Step 2:** In `stretch_targets`, rename the loop local `base_language` to `stretch_base`. Commit `refactor: name the base language of a stretch apart from the run's`. Expected: `prove_rename.py` OK with `base_language=stretch_base`, and the tokens it lists are only the two of that loop.
- [ ] **Step 3:** Rename `cur_lang` to `base_language` and `tmp_lang` to `current_language` in both files with a script, then `ruff format`. Expected: `prove_rename.py` OK, no `cur_lang` or `tmp_lang` left; `tests/test_language_detector.py` all pass without a change. Commit `refactor: name the detector's two languages by what they are`.

### Task 2: One `_is_spoken`, `_NumberPauses`, two leftovers

**Files:**
- Modify: `addon/synthDrivers/WorldVoice/pipeline/sequence.py`, `breaks.py`, `punctuation.py`, `numberStages.py`

**Interfaces:**
- Produces: `sequence._is_spoken(item: SpeechCmd) -> bool`; `numberStages._NumberPauses(edge: SpeechCmd | None, gap: SpeechCmd, item_edge: SpeechCmd)`, frozen, with property `between_numbers_only -> bool`; `numberStages._number_pauses(settings) -> _NumberPauses | None`; `_split_numbers_for_language(text: str)`.
- `_inject_item_numbers(speech_sequence, settings, ctx, wraps, pauses)`; `_number_item_segments(..., pauses, edge_before, edge_after)` in place of `edge` and `gap_break`.

- [ ] **Step 1:** Move `_is_spoken` to `sequence.py` and use it in the three places. Commit `refactor: share one check for spoken text`.
- [ ] **Step 2:** Drop `number_re`; inline `_split_by` into `_split_punctuation_segments`. Commit `refactor: drop an unused parameter and a helper with one caller`.
- [ ] **Step 3:** Add `_NumberPauses` and `_number_pauses`; the docstrings that described the tuple describe the dataclass. Commit `refactor: name the three pauses of the number stage`.
- [ ] After each step: `tests/test_pipeline_*.py tests/test_language_detector.py tests/test_worldvoice_speak.py` pass without a change. After step 3: `compare_behaviour.py` against the baseline, all cases equal.

### Task 3: Comments (P60, U2)

**Files:** the owned Python files that `P/scan_comments.py` lists, in three commits: `languageDetection/`; `pipeline/`; the rest (`bridge/commands.py`, `driver/VE/__init__.py`, `driver/Cerence/__init__.py`, `engineRegistry/discovery.py`, `text/chunker.py`, `voices/settingsRepository.py`, `addon/globalPlugins/WorldVoice/panels/log.py`).

- [ ] **Step 1:** Rewrite each line the scan reports, and history words in the same comment. Expected after each commit: `prove_comments.py HEAD~1 HEAD` OK.
- [ ] **Step 2:** `scan_comments.py` lists only the word "spec" as a noun, `voices/roles.py:20` and the file names. Read the whole diff once against the old text for a lost reason.
- [ ] Commits: `docs: state the detection rules without decision codes`, `docs: state the pipeline rules without decision codes`, `docs: state the remaining rules without decision codes`.

### Task 4: Guard test for `effective()`; group 1 checks

**Files:**
- Modify: `tests/test_pipeline_settings_service.py`

- [ ] **Step 1:** Add

```python
test_no_wait_factor_reaches_another_synthesizer_outside_scope_all
	factors = {f.name for f in fields(module.PipelineSettings) if f.name.endswith("_wait_factor")} - {"global_wait_factor"}
	# every factor 30, scope "WorldVoice"
	{name: getattr(settings.effective(False), name) for name in factors} == dict.fromkeys(factors, 0)
```

- [ ] **Step 2:** In a scratch copy, drop `segment_wait_factor=0` from `effective()`. Expected: the test fails there and passes in the worktree. Commit `test: every wait factor is off for other synthesizers`.
- [ ] **Step 3:** Group 1 checks. Expected `FULL`: 3935 passed, 0 skipped.

### Task 5: Unused code (P61)

**Files:**
- Modify: `runtime/scheduler.py`, `runtime/_segmentLifecycle.py`, `runtime/models.py`, `bridge/engineAdapter.py`, `driver/__init__.py` (comment), `engineRegistry/__init__.py`, `addon/globalPlugins/WorldVoice/__init__.py`, `addon/globalPlugins/WorldVoice/rolePresenter.py`
- Test: `tests/test_segment_lifecycle.py`, `tests/test_runtime_scheduler.py`, `tests/test_runtime_legacy_adapter.py`, `tests/test_engine_registry.py`, `tests/test_runtime_composition.py`

**Interfaces:**
- Produces: `SegmentLifecycle.wait_idle(self) -> None`; `SegmentLifecycle.admit_producer(self, operation) -> ProducerLease | None`.

- [ ] **Step 1:** Delete all of §3.2 and run `FULL`. Expected: exactly 10 failures: 5 in `test_segment_lifecycle.py`, 2 in `test_runtime_legacy_adapter.py`, 1 each in `test_runtime_scheduler.py`, `test_engine_registry.py`, `test_runtime_composition.py`. Any other failure means the code was used: stop and look.
- [ ] **Step 2:** Adjust the tests:
  - removed: `test_cancel_current_preserves_queued_request_and_gates_stop`, `test_wait_idle_wakes_on_token_cancel_without_polling`, `test_wait_idle_rechecks_still_wanted_on_wake_waiters`;
  - `test_wait_idle_returns_true_when_resource_is_released` → `test_wait_idle_returns_when_the_resource_is_released`, with no result to compare: the first call returns, the second returns only after the release;
  - `test_nested_lease_retires_before_successor` → `test_a_lease_retired_twice_counts_once`: two leases, the first retired twice, the operation still waits for the second;
  - `test_a_child_producer_is_refused_after_a_faulted_operation_retired` → `test_a_producer_is_refused_after_a_faulted_operation_retired`, without `parent`;
  - `test_labels_and_defaults_come_from_the_manifest` reads `ENGINE_SPEC_INDEX[name].label` and `.default_enabled`; the unknown engine goes;
  - the two `supports_variants` assertions go.
- [ ] **Step 3:** Commits, each green: `refactor: remove unused scheduler and lifecycle code`, `refactor: remove unused engine labels and capability`, `refactor: remove dead lines from the global plugin`.
- [ ] **Step 4:** Group 2 checks. Expected `FULL`: 3932 passed, 0 skipped (3935 − 3).

### Task 6: `coreArchive.py` moves, `sys.path` stays alone (P62)

**Files:**
- Move: `addon/generics/coreArchive.py` → `addon/globalPlugins/WorldVoice/coreArchive.py`
- Modify: `addon/globalPlugins/WorldVoice/__init__.py`, `addon/installTasks.py`, `buildVars.py`, `addon/synthDrivers/WorldVoice/__init__.py`, `engineRegistry/discovery.py`
- Test: `tests/test_core_install.py`, `tests/test_engine_discovery.py`, `tests/test_engine_registry.py`, `tests/test_hygiene_guards.py`, `tests/test_naming_layers.py`, `tests/test_runtime_composition.py`, `tests/test_worldvoice_lifecycle.py`, `tests/ui_harness.py`

**Interfaces:**
- Produces: `EngineSpec.import_root: str | None`, `None` for a bundled engine; `_load_module(module_name: str, import_root: str | None)`.

- [ ] **Step 1:** `git mv`, then only what must follow the path: the import, `installTasks.py`, `buildVars.py`, the paths and stand-ins in the tests, and `test_generics_is_imported_only_after_the_package_that_adds_its_path` (removed: nothing is imported from `generics`). Expected: `prove_move.py` OK. Commit `refactor: move the core archive code into the global plugin`.
- [ ] **Step 2:** Failing tests first:

```python
# tests/test_runtime_composition.py, the package import test: in place of sys.path[0] == add-on root
sys.path == path_before
# tests/test_engine_discovery.py
test_discovery_...: import_root is None for the two bundled engines
# tests/test_engine_registry.py
test_a_bundled_engine_loads_without_a_change_to_sys_path
	# a bundled spec whose package is written under the aliased driver folder or an existing one stubbed ready
	load_engine_class(spec) is its Voice; sys.path == path_before
```

  Expected: each fails because the add-on root was added.
- [ ] **Step 3:** Remove the `sys.path` change of the synth package and the import root of bundled engines. Expected: all pass. Commit `refactor: leave sys.path alone for WorldVoice's own code`.
- [ ] **Step 4:** `_applyPipelineSettings` reads `settings.global_factor_units`; the stand-in settings of `tests/test_worldvoice_lifecycle.py:161` gets that name. Commit `refactor: read the global wait units from the settings`.
- [ ] **Step 5:** Build a bundle in a scratch clone and run `P/upgrade_check.py` on it (§4). Expected: the new file is there, no `generics/`, the core archive is extracted by the new code.
- [ ] **Step 6:** Group 3 checks. Expected `FULL`: 3932 passed, 0 skipped (3932 − 1 hygiene guard + 1 new engine test).
