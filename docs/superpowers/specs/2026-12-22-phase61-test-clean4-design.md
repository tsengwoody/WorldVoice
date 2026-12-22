# Phase 61: test cleanup, round 4

Date: 2026-12-22.
Base: `master` `d5a1564`. Branch: `phase61-test-clean4`. Normal flow (DEVELOPMENT_WORKFLOW.md §3).
Source: the audit `storage/test-clean4.md` (git-ignored; 3932 tests at `d5a1564`). Below, "A §7.1" means point 1 of section 7 of the audit's group A.

| File next to this spec | Content |
|---|---|
| `2026-12-22-phase61-test-clean4-remove.txt` | the 837 ids to remove |
| `2026-12-22-phase61-test-clean4-merge.txt` | the 88 ids that merges replace |
| `2026-12-22-phase61-test-clean4-decide.txt` | the 49 ids of the ten decision items |

## 1. Problem and goal

Many tests repeat a path another test already runs with equal or stronger assertions, and some guard code that production cannot reach. At the same time the audit found faults no test notices. The goal is a smaller suite that catches at least as much: fill the most important gaps, merge, remove, then delete the unreachable code.

What an NVDA user hears or sees does not change. No string, setting or stored value changes.

## 2. Decisions

Decided by the user (2026-12-22):

- Remove all 837 ids, do all the merges, remove all 49 decision ids.
- Delete the unreachable code of items B1, B2, B3, C1, C2 and D3 with its tests. No other add-on code is deleted.
- Fill the most important coverage gaps before anything is removed.
- One final review of the whole branch, no batch reviews.

A removal that looks wrong on closer reading is not made; the id is listed in §9 with the reason.

## 3. Coverage gaps (step 1)

A gap test must pass on today's code and fail on the fault it names. If one shows a real bug, that item stops there and is reported; behaviour is not changed in this phase.

### 3.1 The stand-in

`tests/pipeline_harness.py:206` makes `WVLangChangeCommand` a subclass of NVDA's `LangChangeCommand`. The real class is a `SynthParamCommand` and must not be one (`addon/synthDrivers/WorldVoice/speechCommands.py`, pinned by `tests/test_speech_command_contract.py`). The stand-in becomes a sibling, and `is_language` of `tests/test_pipeline_number_edge_properties.py` recognises both classes. Dropping `WVLangChangeCommand` from either `isinstance` in `pipeline/numberStages.py:145` and `:390` must then fail tests.

### 3.2 Gaps to fill

| Gap | Test (file) |
|---|---|
| B §7.1 driver start and end | `test_a_running_driver_replaces_the_panel_and_spelling_until_it_ends` (`test_worldvoice_lifecycle.py`) |
| A §7.1 OneCore pause, cancel, next speech | `test_speech_after_a_cancelled_pause_is_not_paused_again` (`test_onecore_segment_drain.py`) |
| B §7.2 pause while a voice activates | `test_a_pause_while_the_voice_is_activated_reaches_its_engine` (`test_runtime_scheduler.py`) |
| C §7.2 thousands after text | rows with text before the number, and a thousands-rich generator for the thousands property (`test_pipeline_pause_properties.py`) |
| D §7.1 detection settings after a profile switch | `test_get_follows_a_configuration_profile_switch` (`test_detection_settings.py`) |
| D §7.2 role panel after Apply | three tests (`test_role_presenter.py`) |
| A §7.3 RHVoice queue refusal | `test_speech_the_inner_queue_refuses_leaks_nothing` (`test_rhvoice_segment_drain.py`) |
| A §7.4 VE, Cerence callback before the next call | `test_the_next_native_call_waits_for_a_running_callback` (`test_vocalizer_segment_drain.py`) |
| B §7.3 back to the default variant | `test_back_to_the_default_variant_uses_the_engines_own` (`test_f4_engine_adapters.py`) |
| B §7.4 cancelled queued segment | one assertion in `test_pending_speech_is_cancelled_but_new_request_runs` (`test_runtime_scheduler.py`) |
| B §7.5 two cancels during speak | a second row in `test_cancel_during_speak_stops_again_and_discards_synchronous_done` (`test_runtime_scheduler.py`) |
| B §7.6 discarding terminate | `test_a_discarding_terminate_saves_no_voice` (`test_runtime_composition.py`) |
| D §7.3 update with the old module imported | `test_an_update_does_not_use_the_imported_older_version` (`test_core_install.py`) |
| D §7.4, §7.5 private use, unlisted script | one row and one test (`test_language_detector.py`) |
| D §7.6 "main" is not a locale | `test_a_choice_that_is_no_locale_is_not_listed` (`test_number_language_choice.py`) |

Gaps without a trial that one row or one assertion closes: A §7.2 (OneCore only), A §5 (`_is_owned`), B §7.7, C §7.3, C §7.4, C §7.5, C §7.6 (first two), C §7.8, D §7.7 (`Mn` row).

### 3.3 Gaps left open

- A §7.2 for RHVoice and SAPI5, A §7.5 to §7.9: each needs a new test with its own native setup.
- B §7.8 (57 locks) and §7.9: no cheap test; the audit suggests a recording lock stand-in.
- C §7.6 third case, §7.7, §7.9: new properties or a new log stand-in. C §7.10 is code, not a test, and stays.
- D §7.7 SHA-256 and sort order, §7.8, §7.9: new tests, or a change of the fake log in `ui_harness.py`.

## 4. Merges (step 2)

As described in section 3 of each group: A 3, B 4, C 6, D 2. The trial diffs `storage/test-clean4-{A,B,C}-merge.diff` are starting points. Every assertion of a replaced test is kept, or the audit names the test that has it. Net −87.

## 5. Removals (step 3)

- By script, against the exact ids: a function whose every id is listed goes whole; otherwise only the listed parametrize rows go.
- After each commit the collected ids must equal the previous ids minus the listed ones. Nothing else may disappear, and no kept id may change its name. Exception: a test left with a single row may become a plain test, in a separate commit whose id changes are listed.
- Before deleting: every test the audit names as covering a removal exists after steps 1 and 2, and no test the audit says must stay is on a list.
- Then the helpers, fixtures, imports, assertions and notes listed in section 6 of each group.

## 6. Unreachable code (step 4)

Checked first in `addon/`, `ref/Neural`, `ref/IBM` and `ref/Aisound`: no user outside tests.

| Item | Code |
|---|---|
| B1 | `parameter_consistency` and `roles` of `VoiceManager.__init__` and `_init_policies` (`voices/manager.py:49-50`, `:64-71`, `:78-83`) |
| B2 | the drain profile check at the start of `CompletionPolicy.drainSupport` (`bridge/completionPolicies.py:80-81`); `contractFor` checks it first (`:120`) |
| B3 | `EngineSession.invalidate` and its two calls (`runtime/session.py:108`, `:126`, `:129-131`); `open` gives a new `source_id`, which already forces the next apply |
| C1 | `max_run` of `break_repeated_runs` (`text/arabic.py:18`) |
| C2 | the import fallbacks of `ValidateError` (`pipeline/settings.py:12-25`); `test_without_configobj_a_read_error_is_not_hidden` stays and no longer pretends configobj is missing |
| D3 | the choice branches of `BaseSettingsPanel` (`panels/base.py:33-47`, `:70-72`), its `settingsSizerHelper` parameter, and the unknown-engine branch of `get_engine_enabled` (`engineRegistry/__init__.py:58-59`) |

The inner drivers and the generated Unicode data are not touched.

## 7. Expected counts

| After | Tests |
|---|---|
| Base | 3932 |
| Step 1 | 3932 + G, where G is the number of ids the gap tests add |
| Step 2 | 3845 + G |
| Step 3 | 2959 + G |
| Step 4 | 2959 + G |

0 skipped throughout. The plan's ledger records G and every count.

## 8. Verification

- Full suite, `prek run --all-files`, `git diff --check` and the protected-path checks after each step.
- Executed arcs per file against the run of `d5a1564`: apart from deleted code, only the arcs of section 1.3 of the audit may be lost.
- Mutants in a scratch copy: at least 25 removals spread over the four groups; the fault the removed test caught must fail a remaining test.
- Each gap test is shown to fail on its fault, in a scratch copy.
- Windows, real NVDA and real engines are not exercised. No manual item is needed: the deleted code has no caller.

## 9. Corrections

**Counts.** G is 32. Base 3932, step 1 3964, step 2 3856, step 3 2991, step 4 2992, after the review fixes 2993. Step 2 is 21 below section 7: merging `test_number_stage_worked_examples` away also takes its 21 rows of the removal list. Step 4 is one above it: the RHVoice test below.

**Removals kept.** None. All 837 removals, 88 merges and 49 decisions were carried out.

**Coverage.** Against `d5a1564`, the lost arcs outside deleted code are the ones section 1.3 of the audit lists: `pipeline/punctuation.py` 213 to 218, `bridge/commands.py` 48, the Sonic exits of VE and Cerence and the empty `ui/__init__.py`. Three more arcs of `synthDrivers/WorldVoice/__init__.py` only join the `def` lines of methods a harness no longer loads; the methods still run.

**One test more than planned.** `RHVoice`'s `cancel` drops the records that are still queued. After the removals only thread timing reached that loop, and the removed tests had checked nothing in it. `test_cancel_drops_queued_speech_and_leaks_nothing` reaches it every time. `cancel` does two things to each queued record: it forgets it and it abandons it. The test as first written queued ordinary speech only and failed only when the forgetting was missing; since the review (M2) it queues a segment too, and fails when either half is missing.

**Faults.** 37 faults in scratch copies. In 31 of them a removed test failed on the old code, and a remaining test fails now. Two others failed no test, old or remaining. A stop gate that opens at the first of several stops is now caught by `test_the_gate_stays_closed_until_every_stop_ends` (review M1). VE's own check of the native result only backs up the installed error check, which raises first, so taking it out changes nothing; four others are caught now, though the old tests picked for them did not fail.

**Rulings.**

- `test_without_configobj_a_read_error_is_not_hidden` is now `test_a_read_error_other_than_a_refused_value_is_not_hidden`: its old name no longer fits. Other tests left with one row are renamed for the same reason.
- `start_controlled_playback` keeps its `legacy_after_segment` branch: `test_a_cancelled_late_feed_is_stopped_before_its_successor` uses it.
- `test_worldvoice_request_manager.py` and `test_worldvoice_request_builder.py` stay two files.
- `test_lint_rewrites.py` is now `test_spelling_and_context.py`, after what it tests.
- `test_say_all.py` and `test_worldvoice_speak.py` give the add-on a stub of `configobj`: the import fallback had hidden that it was missing there.
