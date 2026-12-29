# Review: phase66-test-maintenance (the cost of maintaining the tests, final review)

Date: 2026-12-29. Branch: `phase66-test-maintenance` (worktree `/workspace/WorldVoice-phase66`, `master` `465afc7a` to `389cc2ac`, 11 commits: 3 `docs:`, 7 `test:`, 1 `refactor:`; 31 files, +1232/−1127, of which the product is 2 files +32/−37 and `tests/` is 27 files +642/−1090).
Reviewer: Fable 5.2 (read only, adds only this file). Flow: the final review of the normal flow (`DEVELOPMENT_WORKFLOW.md` §3.3). Nobody reviewed this branch before. The environment is Linux, without NVDA and without Windows; at most 3 test processes at a time.

Basis:

- Spec `docs/superpowers/specs/2026-12-29-phase66-test-maintenance-design.md` (decisions D1–D7, all defaults of the orchestrator; results in §10.3); plan `docs/superpowers/plans/2026-12-29-phase66-test-maintenance.md` (Review Focus 1–5); ledger `.superpowers/sdd/2026-12-29-phase66-test-maintenance/progress.md` (6 lines `Ruling:`); `agent-rules.md` (read with 7.2 and NVDA 2024.2); `DEVELOPMENT_WORKFLOW.md` §3.3, §3.4, §7.
- Line numbers are those of `389cc2ac`. `W:` = `addon/synthDrivers/WorldVoice/`, `G:` = `addon/globalPlugins/WorldVoice/`, `T:` = `tests/`. "Base" is `465afc7a`, "tip" is `389cc2ac`.
- The author's report and ledger are taken as claims only. Every item below says whether it was **run** or **read**. The comparison and fault scripts are my own; I read the author's two fault lists (`mut.py`, `fnew.py`) only to keep my faults different from theirs.
- Part E (controls found by their label) was left out on purpose and is not asked for here.

## Conclusion

**Merge after F1 is fixed.** Critical 0, Important 1 (F1), Minor 4 (F2–F5). No finding is in the product: all five are in tests or in the text of the spec. F1–F4 are fixed by about 18 lines in four test files; I ran those lines together in a scratch copy (whole suite `TOTAL {'passed': 3355, 'skipped': 1}`, and they find the faults they are for).

- **The product change is the same behaviour (run).** The `[WorldVoice]` confspec that NVDA gets is identical at base and tip, key by key, in the same order, with the same validators. Over NVDA's own `AggregatedSection` and the real configobj validator, the three consistency options gave identical traces at base and tip: nothing is read when the objects are built, the defaults, a write of the default, nine combinations of normal configuration and profile, twelve stored spellings (three of them damaged), and writes of values that are not booleans. No import cycle in nine import orders. Both product files parse as Python 3.11.
- **The tests are stronger in some places and weaker in five narrow ones (run).** I put 49 faults of my own into the product, one at a time, on base and on tip: the base finds 43, the tip finds 41. Five are found only by the tip (the new tests of profiles, of the order of the log section, of the voice table, and of the voice option in the role panel). Seven are found only by the base: two of them are the two tests the spec dropped on purpose (D6), and five are not mentioned anywhere (F1–F4). The spec's own rule (§10.2 item 1) calls each of these a defect of the phase. With those lines, the tip finds 46 of 49.
- **No test now checks the product against itself (read and run).** `T:settings_list.py` is written by hand and imports only `typing`; one test compares it with the add-on's table. Where a test takes a value from the product, it is a fixture default or a check that two tables are put together, and the values themselves are pinned by hand elsewhere (table below).
- **No state leaks from the new helpers (run).** After each of 2,125 tests in reverse order and in a shuffled order, none of the stand-in modules, none of the `worldvoice_as_written` modules and no `builtins._` was left behind. 59 tests of the 21 changed test files pass alone, each in its own process.
- **Nothing in the new code is unneeded (read and run).** All eleven stand-in NVDA modules are needed; every new helper has users; no new test is for a state that practically never happens.
- **The numbers are those of the spec.** Whole suite at the tip: `TOTAL {'passed': 3355, 'skipped': 1} 160s 128 files`; at the base: `TOTAL {'passed': 3364, 'skipped': 1} 127s 129 files`. Collected tests 3,365 → 3,356 (19 gone, 10 new). Lines in `T:` 48,889 → 48,441. Engine tests: 751 passed, 0 failed, 0 errors, 0 skipped, at the base and at the tip. `prek` on the changed files, `git diff --check` and the protected paths are clean.
- **The known failure of `test_onecore_segment_drain.py` is not changed by this branch (run).** Alone, in three parallel loops, base and tip in turn: the base failed 3 of 120 runs, the tip 1 of 120. The author measured 2 and 4 of 120. In the whole suite it passed in every run I made (2 of the base, 5 of the tip's code).

Recommendation: fix F1 to F4 in one commit before the merge (they are small and were run together). F5 is two sentences of the spec; the user should see it, because D6 is a default the user may still override.

## Critical

None.

## Important

### F1. The last test commit closes two gaps of the role panel and opens one (`T:test_role_panel_ui.py:393-410`, commit `d14ae2e0`)

`test_voice_and_parameter_consistency_reach_the_presenter` was changed so that the voice box is fired twice, `True` and then `False`, before the parameter box is cleared. That shows which box the voice handler reads. But now the voice box is `False` at the moment the parameter box is set to `False`, so both boxes show the same value.

- **The concrete case.** `G:panels/role.py:375-378`: if `onKeepParameterConsistentChange` sent `self._keepConsistentCheckBox.GetValue()` (the voice box) in place of its own box, the user would clear "keep parameters consistent" and the add-on would store the state of the other option. This is the mistake a copy of the neighbouring handler makes.
- **Evidence (run).** Fault W6 (exactly this edit): the base fails 1 test (this one), the tip passes all 139 tests of `test_role_panel.py`, `test_role_panel_ui.py` and `test_role_presenter.py`, and the whole suite at the tip passes with it too. The six ways to cross the three handlers:

  | Handler reads the box of | Base | Tip | Tip with the fix |
  |---|---|---|---|
  | parameter ← voice (W6) | found | **missed** | found |
  | engine ← voice (W6b) | missed | missed | found |
  | voice ← parameter (W6d) | missed | found | found |
  | voice ← engine (W6e) | missed | found | found |
  | parameter ← engine (W6f) | found | found | found |
  | engine ← parameter (W6g) | found | found | found |

  So `d14ae2e0` gains two and loses one. §10.3 of the spec and the ledger count only the gain ("32 of 33").
- **Fix, 5 lines (run: all six found, the 107 tests of the file pass).** Fire the voice box with `(False, True)`, so that it ends ticked like the two others, and expect `[("setVoiceConsistency", False), ("setVoiceConsistency", True), ("setParameterConsistency", False)]`. The fake presenter starts with engine `True`, voice `False`, parameter `True` (`:32`), so every box that is cleared then differs from both others. One more line closes W6b, which the base misses too: in `test_engine_consistency_reloads_the_locales` (`:382`), `panel._keepConsistentCheckBox.SetValue(True)` before the engine box is cleared. The comment at `:396` needs the new reason ("the other boxes are ticked whenever one is cleared").

## Minor

### F2. Nothing shows any more that `installConfspec` leaves NVDA's own sections alone (`T:test_confspec.py:11-13`)

The base had, at `T:test_confspec.py:22-25`, `conf = SimpleNamespace(spec={"speech": {}})` and `assert list(conf.spec) == ["speech", "WorldVoice"]` under the comment "Only the WorldVoice section is set; NVDA's own sections stay". The new test runs over `worldvoice_spec()`, which starts from an empty spec (`T:nvda_stubs.py:128-132`), and `T:nvda_profiles.py:44-59` no longer runs `installConfspec` over a spec that has `speech`. §4.3 of the spec lists what the test still pins and does not say that this assertion goes.

- **The concrete case.** `W:confspec.py`: `conf.spec = {"WorldVoice": {...}}` in place of `conf.spec["WorldVoice"] = {...}`. NVDA would lose the specification of every section of its own.
- **Evidence (run).** Fault W1: the base fails 366 tests; the tip passes all 456 tests of the related files, and the whole suite.
- **Fix, 4 lines and 1 import (run: W1 found).** At the top of `test_confspec_sections`:

  ```python
  	# Only the WorldVoice section is set; NVDA's own sections stay.
  	conf = SimpleNamespace(spec={"speech": {}})
  	pristine_module("confspec").installConfspec(conf)
  	assert list(conf.spec) == ["speech", "WorldVoice"]
  ```

### F3. The one stand-in gives every stage every setting, so a stage that reads a factor a second time passes (`T:pipeline_harness.py:257-270`)

The stand-ins of the base held only the names the stages read: seven plain settings and five `scaled_*` pauses in six of them, two names in the one for the segment stage. A stage that read anything else raised `AttributeError` in hundreds of tests. `stage_settings` holds all fourteen fields of `PipelineSettings` at their defaults, the seven factors among them, so such a read now only shows where a test gives that setting another value than its default.

- **The concrete case.** `W:pipeline/items.py:28`: `settings.scaled_item_wait() * settings.global_wait_factor // 10`, the global factor applied twice. With the default global factor 10 the result is the same, and where a test uses the real settings nothing shows it either (the whole suite passes).
- **Evidence (run).** Fault W7: the base fails 224 tests; the tip passes the sixteen stage files, `test_worldvoice_speak.py` (238 tests) among them, and the whole suite. Faults W8 and W8b (a stage reads its own raw factor in place of the pause) are still found by the tip, by 13 and 14 tests where the base had 232 and 233. Fault W9 (the segment stage falls back to the group size) is found by the base only because its stand-in for that stage had two names; I do not count it as practical.
- **Fix, about 4 lines (run: W7 found by 224 tests, W8 by 232; the whole suite passes with it).** Leave the factors out, so that the stand-in is the twelve names of the base plus `scaled_sayall_wait`:

  ```python
  	# A stage reads a pause, never the factor it is made of, so there is no factor here to read.
  	plain = {
  		key: value for key, value in real.DEFAULT_PIPELINE_SETTINGS.items() if not key.endswith("_factor")
  	}
  	unknown = given.keys() - waits.keys() - plain.keys()
  	assert not unknown, f"no setting or pause of the pipeline: {unknown}"
  	values = {**plain, **waits, **given}
  ```

  The docstring's "every setting at its default" becomes "every setting but the factors". W9 stays missed. A stand-in with only the given names would find it, but 288 tests rely on the defaults (run), so that is not worth it.

### F4. The guard "the detection panel reads no configuration itself" sees only `import config` (`T:test_unicode_panel.py:296-298`)

The ledger's first ruling keeps this guard so that "a panel that … reads config itself" is not missed. `assert not hasattr(env.panels.detection, "config")` finds `import config` (fault W5b: found) but not `from config import conf` (fault W5: the base fails 21 tests, the tip passes all 110 of the related files). Every module of the add-on writes `import config` today, so the other form is unlikely; the fix is as cheap as the guard.

- **Fix, 2 lines and 1 import (run: W5 and W5b both found).**

  ```python
  	config = sys.modules["config"]
  	assert not any(value is config or value is config.conf for value in vars(env.panels.detection).values())
  ```

### F5. The reason given for dropping the Ctrl+C test is not true (spec `:242`, `:409`; body of `dc941944`)

§7.3 says of `test_failed_save_does_not_swallow_keyboard_interrupt`: "none (D6). Ruff's `BLE001` and `E722` report a handler that would catch it without a stated reason". §14 says this was only read. I ran it: ruff 0.16.3 with the project's configuration reports a bare `except:` (E722) and an `except BaseException:` that does nothing with the error (BLE001), but **not** `except BaseException:` followed by `log.error(..., exc_info=True)`, which is exactly what `storeSwitches` does (`G:panels/base.py`). With that edit (fault W4) `ruff check addon tests` prints "All checks passed!", `test_ruff_reports_nothing` passes, and so does the whole suite. Nothing reports a widened handler any more.

- **My judgment of D6.** Dropping both tests still fits the user's rule of no tests for states that practically never happen: NVDA raises no `KeyboardInterrupt` inside a panel's save (what its watchdog raises to cancel a call, `CallCancelled`, is an `Exception`), and a panel that is being saved has its checkboxes. Faults W3 and W4 are the price, and the base finds both.
- **Fix, 2 sentences of the spec.** Give the true reason at `:242` (the state does not happen in NVDA; no lint rule covers it) and drop the claim at `:409`. The body of `dc941944` says the same ("which the lint rules against bare handlers cover") and cannot be changed; the fix record should say so. If the user would rather keep the guard, it is one test of about 9 lines over the opened engine panel (not run).

### Not counted

Three small things in the new test code that need no fix before the merge: the docstring of `load_settings_dialog` (`T:ui_harness.py:966-977`) lists what `env` has but not the new `env.detection_settings`; `STANDARD_IDS` in `T:settings_list.py:99` has one user and is not a pipeline setting; `test_settings_order.py` imports a `Setting` from `pipeline_harness` beside the list whose rows are another `Setting`.

## What the reviewer verified

| Item | How | Result |
|---|---|---|
| Whole suite at the tip | run, `shards.py`, 3 shards | `TOTAL {'passed': 3355, 'skipped': 1} 160s 128 files` |
| Whole suite at the base | run | `TOTAL {'passed': 3364, 'skipped': 1} 127s 129 files` |
| Whole suite at the tip with the fixes of F1–F4 | run | `TOTAL {'passed': 3355, 'skipped': 1} 136s 128 files` |
| Whole suite at the tip with eight missed faults at once (W1, W3, W4, W5, W6, W6b, W7, W9) | run | 3,354 passed, 1 failed: ruff's import order on the line my own fault added. With that line in its sorted place ruff reports nothing, so no test sees any of the eight |
| Collected tests | run | 3,365 → 3,356: 19 gone, 10 new; the names are those of §4.3, §5, §7.2, §7.3 and §9 |
| Lines | run | `T:` 48,889 → 48,441; `addon/` −5 |
| Engine tests (`DEVELOPMENT_WORKFLOW.md` §7) | run | 751 passed, 0 failed, 0 errors, 0 skipped at the base, at the tip and with the fixes |
| `prek run --files` on the changed files of `addon/` and `tests/` | run | every hook Passed |
| `git diff --check`; inner drivers, sonic, generated Unicode data, `addon/doc`, `addon/locale`, `docs/engine-interface.md` | run | clean; untouched |
| Commits | read | 11, English, `<type>:` with a reason, no trailer |
| Each of the 33 test files that the changed helpers reach most directly, alone | run | all pass |
| The 66 test files that reach a changed helper, reversed, and shuffled (seed 66) | run | 2,125 passed each time |
| The 20 changed test files without `test_worldvoice_speak.py`, shuffled (seed 7), and with the files reversed | run | 604 passed each time |
| 59 tests (first, middle, last of each of the 21 changed test files), each in its own process | run | all pass |
| What is left in `sys.modules` and `builtins` after every test of those runs | run, a recording plugin | none of the eleven stand-in names, of `configobj`, `wx`, `gui`, of `worldvoice_as_written*`, and no `builtins._`. Some `synthDrivers.WorldVoice.*` modules stay: the same 50 names at the base |
| Which of the eleven stand-in NVDA modules the import needs | run, one left out at a time | all eleven |
| `[WorldVoice]` confspec, base against tip | run | identical JSON: keys, order, validators |
| The three options over NVDA's `AggregatedSection` with the real validator | run, 157 lines of trace per side | identical: no read at construction; defaults `True`, `False`, `True` as `bool`; writing the default stores nothing; 9 combinations of normal configuration and profile; `true/TRUE/on/1/yes/false/off/0/no` read as booleans, `maybe`, the empty string and `2` raise `VdtTypeError` on both sides and a write replaces them; writes of other types |
| Import order | run, nine modules imported first in turn | no cycle. `voices/mainLocalePolicy.py` imports only `locales` and `runtime.voiceSettings`, and neither imports `confspec` |
| Python 3.11 | run, `ast.parse(feature_version=(3, 11))` | both product files parse |
| NVDA 2024.2 | read | the changed product code uses no name of NVDA |
| Old stand-ins against `stage_settings` | run, 47 calls, every parameter changed once | the same values for the twelve old names |
| ruff and `except BaseException:` | run | see F5 |
| The made-up setting of §1 | run, with another kind of setting than the author's | see below |
| The known failure, alone under load | run, three parallel loops, base and tip in turn | base 117 of 120 passed, tip 119 of 120 |

**The made-up setting.** The author added a new pause (a slider with a driver setting): 23 tests fail, and 1 after one row in `T:settings_list.py`, the missing translation. I added another kind, a third size like the group size (a spin shown only in the panels). Base: 27 tests fail in 6 files. Tip: 26 in 6 files; after the one row, 6 in 4 files. One is the translation. The other five are places where a decision is written by hand: which settings are sizes and what their range is (`test_a_size_confspec_is_its_range` twice, `test_int_confspec_carries_the_spec_bounds`), which control is made after which (`test_creation_followers_of_the_table`), and the new test that names the panel-only values of one save (`test_saving_stores_the_characters_and_the_sizes_in_one_update_before_nvda_saves`). So the claim of §10.3 holds for a new pause; a new size still costs a few small edits beside the row (five tests in three files). I count that as correct, not as a finding.

My scripts, logs and the fixes as one diff (`fix/proposed-fixes.diff`) are in `/tmp/claude-0/s/336977549802/scratchpad/phase66-final/`. That folder is not kept, so everything a fix needs is written out in F1–F5.

### The 49 faults

W: aimed at what the diff removed or rewrote. S: ordinary faults in the areas the helpers cover. Each was run against the related test files only; a number is the count of failing tests. The last column was run only where it is filled.

| | Fault put into the product | Base | Tip | Tip with the fixes |
|---|---|---|---|---|
| W1 | `installConfspec` replaces NVDA's whole spec | found (366) | **missed** | found (1) |
| W2 | the number language gets another stored key than its stage | found (4) | found (1) | |
| W3 | the boxes of the switches are read outside the guarded store | found (1) | **missed** (D6) | |
| W4 | storing the switches swallows `KeyboardInterrupt` | found (1) | **missed** (D6) | |
| W5 | the detection panel reads a timing through `from config import conf` | found (21) | **missed** | found (1) |
| W5b | the same through `import config` | found (21) | found (1) | found (1) |
| W6 | role panel: the parameter option is sent with the state of the voice box | found (1) | **missed** | found (1) |
| W6b | role panel: the engine option is sent with the state of the voice box | **missed** | **missed** | found (1) |
| W6c | role panel: the parameter box shows the voice option | found (2) | found (2) | found (2) |
| W6d | role panel: the voice option is sent with the state of the parameter box | **missed** | found (1) | found (1) |
| W6e | role panel: the voice option is sent with the state of the engine box | **missed** | found (1) | found (1) |
| W6f | role panel: the parameter option is sent with the state of the engine box | found (2) | found (2) | found (2) |
| W6g | role panel: the engine option is sent with the state of the parameter box | found (1) | found (1) | found (1) |
| W7 | the item stage applies the global factor a second time | found (224) | **missed** | found (224) |
| W8 | the number stage reads the raw factor, not the pause | found (232) | found (13) | found (232) |
| W8b | the unspaced-script stage reads the raw factor, not the pause | found (233) | found (14) | found (233) |
| W9 | the segment stage takes the group size when the segment length is 0 | found (1) | **missed** | **missed** |
| S1 | pipeline panel: two sliders are saved under each other's setting | found (5) | found (6) | |
| S2 | pipeline panel: the item pause is shown in the say-all slider | found (1) | found (1) | |
| S3 | voice panel: Cancel writes every setting back, changed or not | found (1) | found (1) | |
| S5 | engine and log switches: an unticked box is never stored | found (16) | found (14) | |
| S6 | log panel: after No the stage boxes stay usable | found (1) | found (1) | |
| S7 | role panel: the destroy event is not passed on | found (2) | found (2) | |
| S8 | detection panel: the two timings are stored the other way round | found (5) | found (5) | |
| S9 | consistency options: the section is looked up once and kept | found (2) | found (5) | |
| S10 | consistency options: a change goes to the normal configuration, not the active profile | **missed** | found (3) | |
| S11 | the stored name of the voice option changes in the confspec | found (24) | found (24) | |
| S12 | table: the number language is also stored in the pipeline section | found (204) | found (98) | |
| S13 | table: one driver setting leaves the settings ring | found (4) | found (4) | |
| S15 | table: the punctuation pause no longer depends on its switch | found (7) | found (7) | |
| S16 | confspec: the pipeline section is registered empty | found (3) | found (2) | |
| S17 | table: stored keys start with a capital letter | found (72) | found (70) | |
| S18 | table: a setting of the ring is shown only in the pipeline panel | found (7) | found (6) | |
| S19 | confspec: the voice table is shared with NVDA's spec, not copied | found (1) | found (1) | |
| S20 | confspec: `enable` comes after the stage switches in the log section | **missed** | found (1) | |
| S21 | voice confspec: a boolean parameter is declared as a string | **missed** | found (1) | |
| S22 | detection table: Arabic letters are assumed Persian by default | found (1) | found (3) | |
| S23 | table: the global factor is shown unscaled in the pipeline panel | found (10) | found (9) | |
| S24 | table: the default of the punctuation switch is off | found (12) | found (53) | |
| S25 | engine panel: the restart is queued before the configuration is saved | found (2) | found (1) | |
| S26 | switches that cannot be stored: the log names the wrong section | found (2) | found (1) | |
| S27 | switches that cannot be stored: no beep | found (3) | found (2) | |
| S28 | pipeline panel: every setting is stored in an update of its own | found (2) | found (2) | |
| S29 | voice panel: Cancel after Apply gives back what was there when the panel opened | found (2) | found (2) | |
| S30 | voice panel: the pipeline settings are stored after NVDA has saved its own | found (1) | found (1) | |
| S31 | role panel: the end of any control closes the presenter | found (1) | found (1) | |
| S32 | log panel: a switch named after a setting shows the panel label, not the ring name | found (3) | found (2) | |
| S33 | log panel: the label of the speech viewer stage changes | found (1) | found (1) | |
| S34 | log panel: the stage boxes are added in alphabetical order | found (1) | found (1) | |
| | **Found** | **43** | **41** | 46 with the fixes |

Of the 32 ordinary faults the base finds 29 and the tip all 32. Of the 17 aimed ones the base finds 14 and the tip 9.

## The removed tests, one by one

| Removed (collected tests) | What it protected | What shows it at the tip | Faults |
|---|---|---|---|
| `test_config_stub.py::test_pipeline_defaults_match_…` (1), `test_detection_settings.py::test_the_config_stub_reads_…` (1) | the tests' copy of the confspec equals the original | there is no copy any more; the defaults are pinned by the list and by `test_confspec_and_script_keys_keep_the_stored_names_and_defaults` | S16, S22, S24 |
| `test_pipeline_settings_service.py`: three table tests (3); `test_settings_order.py::test_driver_settings_follow_the_table` (1) | keys, stored keys, defaults, order, driver ids | `test_the_table_is_the_list_of_settings`; `EXPECTED_IDS` from the list | W2, S12, S13, S17, S18, S24 |
| `test_pipeline_panels.py::test_log_switch_labels_are_unchanged` (1) | the nine log labels and their order | `test_log_labels_come_from_the_table` (the two stage labels by hand, the order, and the labels of the list by the ring-name rule, which the test writes out itself) | S32, S33, S34 |
| `test_pipeline_panels.py::test_pipeline_panel_saves_once_…` (1), `test_settings_panels.py::test_pipeline_panel_saves_the_edited_controls_to_config` (1) | every control saved under its own key, in one update | `test_pipeline_panel_stores_every_edited_control_in_one_update` | S1, S28 |
| `test_pipeline_panels.py`: two Cancel tests (2), one save test (1) | Cancel restores, also after Apply; one update before NVDA saves | the two new tests of `test_voice_settings_panel.py` | S3, S29, S30 |
| `test_pipeline_log.py::test_log_panel_no_unticks_enable` (1) | a declined start of the log unticks the box | `test_log_panel_declined_enable_never_stores_logging_on` | S6 |
| `test_role_panel.py::test_destroy_closes_the_presenter_only_for_the_panel_itself` (1) | only the panel's own end closes the presenter | `test_only_the_end_of_the_panel_itself_closes_the_presenter` | S7, S31 |
| `test_settings_panel_save.py`: order, no restart, failed write (3) | store, then save, then restart; no restart after No or after a failed store | `test_engine_panel_change_confirmed_restarts_after_every_panel_has_saved`, `…asks_once_when_the_restart_is_declined`, `…does_not_restart_when_the_switches_were_not_stored` | S5, S25, S26, S27 |
| `test_settings_panel_save.py`: failed read (1), Ctrl+C (1) | a box that fails when read; Ctrl+C is not swallowed | nothing (D6) | W3, W4; see F5 |

The test that `storage/test-clean4.md` called the only one to pin the whole list of log labels and their order is covered: all three faults on labels and order are found at the tip.

## Judgment of the five questions

1. **Did the tests get weaker?** In five places that nobody wrote down (F1–F4) and in the two of D6. Everywhere else they are equal or stronger. Nothing I tried in the panels' saving, Cancel, the table, the stored keys, the defaults or the labels is lost. With F1–F4 fixed, what remains is W3 and W4 (D6, accepted; reason to be corrected, F5) and W9 (not practical).
2. **Do shared fixtures hide faults?** No comparison of the product with itself was found.
   - `T:settings_list.py`: literals typed by hand. `test_the_table_is_the_list_of_settings` compares it with the table loaded from the add-on. A wrong key, default, label, driver id or order fails there (read; run for S12, S13, S17 and S24).
   - `worldvoice_conf()`, `ProfiledConf` and `stage_settings` take their defaults from the product. These are fixture values. The base took them from the same source text. The defaults themselves are pinned by the list and by the detection test.
   - `test_confspec_sections` compares two sections with the tables they are put together from. That checks the putting together; the tables are pinned in their own tests, and the three consistency pairs, `role`, `engine`, `log`, `completion` and `voices` are typed by hand here.
   - `test_log_labels_come_from_the_table` writes the ring-name rule out itself and does not import it from the panel.
   - The one real effect of sharing is F3: a wider stand-in, not a hidden comparison.
3. **State leakage.** None found. `_pristine_modules` works inside its own `MonkeyPatch.context()`, pops the modules it imported, and is cached; what it returns is only read (`worldvoice_spec()` builds a new dict on each call, and the copy check of the voice table is still there, S19). The changes to `ui_harness` and `nvda_profiles` add nothing at module level (read): `env.detection_settings` belongs to one test's `env`, and `ProfiledConf` builds its spec anew each time.
4. **Part F.** Stored keys, section, order in the spec, defaults, value conversion, profile behaviour and laziness are unchanged (run, see the table). No cycle. Python 3.11 syntax. `voices/manager.py:74-76` is the only caller and passes the same arguments; nothing else used the removed `_flags`.
5. **Is every piece of new code needed?** Yes. In `T:nvda_stubs.py` 69 new lines replace 146 that matched the text of `confspec.py`; all eleven module names are needed. The import now loads 38 modules of the add-on once per process: a new NVDA import in any of them needs one more name in `_NVDA_MODULES`, and fails loudly until then. `stage_settings` (14 lines) replaces seven stand-ins. `build_panel` is 5 lines, used by three test files. `_Consistency` is 18 lines in place of three copies of the same property. No new test is for a state that practically never happens.

## Review Focus

1. **`nvda.ini` written by the version before.** Holds. The confspec is identical (run), a stored value of each option reads the same on both sides (run), and the stored keys and defaults are pinned by hand (S11 for the options, S17 and S24 for the pipeline settings).
2. **An option changed while a profile is active.** Holds, and is now tested: `test_an_option_is_stored_in_the_profile_that_is_active_now` finds S10, which the base misses.
3. **Every setting of Speech Pipeline changed at once.** Holds: S1 and S28 are found by `test_pipeline_panel_stores_every_edited_control_in_one_update`; each number in the list is different, and the test of the list checks that.
4. **The settings ring changes a pause, then Cancel, or Apply and Cancel.** Holds: S3 and S29 are found by `test_cancel_restores_what_the_settings_ring_changed_since_the_last_save`.
5. **The engine switches cannot be stored.** Holds: no restart, one beep, the section in the log (S26, S27, and the author's own fault for the restart).

## Rulings

| Ruling of the ledger | Judgment |
|---|---|
| The unicode panel test keeps its recording synthesizer and gets an import check | Agreed. The import check is narrower than the ruling says (F4) |
| `pristine_module(name)` in place of `pristine_pipeline_settings()` | Agreed: one accessor for the four modules the tests read, no more code |
| The failure of the drain test is left alone and reported | Agreed. My runs show no change by this branch |
| The round trip uses the configobj copy in the scratchpad | Agreed. I used the same copy, read only, with my own script; the limit is the same (it may differ from the one NVDA ships) |
| `KeyError` where the plan expected `AttributeError` | No effect |
| One gap of the role panel is closed in `d14ae2e0` | Half right: it also opens one (F1) |

## User-visible defaults the user has not confirmed

None. The phase changes no behaviour, stored value, string or label, and D1–D7 are about tests and documents. D6 is the one the user may want to look at again, because its stated reason does not hold (F5).

## Windows checklist

One look for part F, together with the other checks of 7.2:

1. Start NVDA with an `nvda.ini` written by 7.1 in which the three options at the bottom of Speech Role are not at their defaults. No configuration error in the log; the panel shows them as they were.
2. In Speech Role change the three options, press OK, open the panel again, then restart NVDA: they are kept.
3. The same while a configuration profile is active: the change is in the profile only, and the normal configuration has its own values again when the profile is left.

## Observations outside the branch (not counted above, the same on `master`)

- Some tests leave `synthDrivers.WorldVoice.*` modules in `sys.modules` after they end, for example `test_pipeline_unspaced_space.py::test_unspaced_scripts_are_the_users_list` (24 modules) and tests of `test_runtime_drain_integration.py`. The same 50 names at the base and at the tip. No test failed because of it in any order I ran.
- The docstring of `storeSwitches` (`G:panels/base.py`) still promises that a failed read leaves the configuration untouched. That is true, and after D6 no test shows it.

## What could not be verified

- Anything on Windows or in a real NVDA; the checklist above is for that.
- Python 3.11 at run time: only the syntax was checked; the tests run on Python 3.14.
- The mutmut numbers of §10.3 (387 mutants, the same 2 survivors) and the count of private names were not run again.
- The author's 63 faults were not run again; I read the two lists.
- configobj: the copy in the scratchpad (5.1.0.dev0), not the one NVDA ships.
- How often the known failure shows inside the whole suite: seven whole runs, all passed. The comparison above is of the test alone under load.

## 修正記錄

日期：2026-12-29。每一項都先對照程式確認，五項的描述都正確。「修改前」是 `105bc92a`，「修改後」是 `cbac7654`；錯誤用 review 的 `faults.py` 一次放一個，跑相關的測試檔。

| 項目 | 處理 |
|---|---|
| F1 | 已修：`cbac7654`，照建議，另外在語音引擎選項的測試加一行註解說明原因。W6、W6b 修改前都沒有抓到，修改後各有 1 個測試失敗；W6d、W6e、W6f、W6g 前後都抓到 |
| F2 | 已修：`cbac7654`。做法同建議，但測試接著直接檢查同一次 `installConfspec` 寫入的 `conf.spec["WorldVoice"]`，不再另外呼叫 `worldvoice_spec()`。W1 修改前沒有抓到（456 個通過），修改後 1 個失敗 |
| F3 | 已修：`cbac7654`，照建議，docstring 也同步；spec §6 補上。W7 修改前沒有抓到，修改後 224 個失敗；W8 從 13 個變 232 個，W8b 從 15 個變 233 個。W9 照 review 的判斷不處理 |
| F4 | 已修：`cbac7654`，照建議。W5 修改前沒有抓到，修改後 1 個失敗；W5b 前後都抓到 |
| F5 | 已修：和這份記錄同一個 commit。spec §7.3 改寫為真正的原因（NVDA 儲存面板時不會發生 `KeyboardInterrupt`，也沒有 lint 規則會回報），§14 拿掉那一句。§10.3 補上這次 review 的 49 個錯誤：修改前的分支漏掉七個原本抓得到的，其中四個已補回，W3、W4 依 D6 刻意不測，W9 不處理。`dc941944` 的 commit 說明寫著 lint 規則涵蓋這種情況，那句話不對；commit 不改寫，以這裡為準 |

**review 之外：OneCore 的已知失敗。** 已修：`7d0115be`。`test_terminated_driver_is_collected_while_late_native_callback_stays_callable` 在電腦忙碌時偶爾失敗，原因在測試，不是附加元件沒有釋放資源：`terminate()` 之後只回收一次，而傳送語音段事件的執行緒（`WorldVoiceSegmentDelivery`）可能還沒結束，它結束之前會一直握著 driver。`terminate()` 會等這條執行緒，但語音段若在那之後才結束，會再啟動一條新的，測試遇到的是這一條。測試等待的是另一條執行緒（`WorldVoice OneCore`）。現在改為重複回收，直到 driver 消失。

- 三個迴圈同時跑加了記錄的舊測試，270 次中有 3 次回收一次還不夠（舊的測試在這時會失敗）；三次都是工作執行緒已經結束、傳送執行緒還在，再回收一次就釋放了。新的測試 270 次都通過。
- 在暫存的副本中讓傳送執行緒晚 50 毫秒結束：舊的測試 10 次都失敗，新的 10 次都通過。改讓工作執行緒晚 50 毫秒結束：新舊都是 10 次通過。
- callback 一直握著 driver 時，新的測試 3 次都失敗，訊息和以前相同。

修正後的完整測試：`TOTAL {'passed': 3355, 'skipped': 1} 81s 128 files`。產品程式沒有改；引擎測試不使用這次改到的檔案，所以沒有重跑。
