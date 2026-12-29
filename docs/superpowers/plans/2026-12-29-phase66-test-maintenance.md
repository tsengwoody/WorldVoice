# Phase 66: What the Tests Cost to Maintain, Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans.
> WorldVoice normal flow: one implementer runs every task in order; the
> orchestrator dispatches the final Fable 5.2 (xhigh effort) review (DEVELOPMENT_WORKFLOW.md §3.3).

**Goal:** Give the list of settings, the test configuration, the settings a stage reads and the opening of a panel one place each in the tests, and let the three consistency options share reading and writing.

**Architecture:** `nvda_stubs.py` runs the real `installConfspec` once, in place of matching its source text. A hand-written `settings_list.py` is the one list of the settings. The panel tests open every panel through `ui_harness.build_panel`. In the product, a small base class in `mainLocalePolicy.py` reads and writes each option, and that module owns the keys and defaults.

**Tech Stack:** Python 3.11 syntax in `addon/`, pytest over a fake wx and NVDA's own `AggregatedSection` run from `ref/nvda`, ruff 0.16.3 through prek 0.4.14, mutmut 3.8.0.

**Spec:** `docs/superpowers/specs/2026-12-29-phase66-test-maintenance-design.md`. Section and decision numbers below are the spec's.

## Global Constraints

- Nothing a user can notice changes: no behaviour, string, label, log text or stored value. `nvda.ini` keeps its keys, values and places.
- Product code changes only in task 6: `W/voices/mainLocalePolicy.py` and `W/confspec.py`.
- A fault that today's tests find is still found (§10). Every removed test has a replacement or the reason of D6.
- `test_ui_structure.py`, `test_settings_table_guard.py`, `test_main_locale_policy.py`'s five tests, the guards on NVDA's source and the translator comment tests stay (D2).
- The names in `tests/shared_helpers.py` keep their meaning and signature.
- Never edit `driver/<Engine>/driver/`, `driver/sonic/` or `unicodeScripts/*_data.py`. No engine package and no name of `docs/engine-interface.md` changes; each engine stays installable alone.
- Tabs, 110 columns, ruff `0.16.3`. Comments: plain English, what the code does now and why; documents are named by file.
- Nothing in files or messages names contents of the private engine repository.
- git: this worktree only; explicit paths; `git diff --cached --stat` before each commit; `<type>: <summary>` with the reason in the body; no trailer; `TZ=UTC0`; hooks run; no push, merge or stash; never stage `ref`. Files below `docs/` need `git add -f`.
- At most 3 test processes; none while less than 3 GB of memory is available.

`W/` is `addon/synthDrivers/WorldVoice/`. "The suite" is all of `tests/`.
Baseline on Linux at `9f61febd`: 3364 passed, 1 skipped (Windows only). Each task states the count the suite must have after it.

## Review Focus

1. **The user updates WorldVoice and their `nvda.ini` was written by the version before:** every setting is found under its key and keeps its value; an unset one has the same default. Tasks 1 and 2 (`test_confspec_sections`, `test_the_table_is_the_list_of_settings`), and the file round trip of task 6.
2. **An option at the bottom of Speech Role is changed while a profile for one application is active:** it is stored in that profile only, and the normal configuration keeps its own. Task 6 (`test_an_option_is_stored_in_the_profile_that_is_active_now`).
3. **Every setting of Speech Pipeline is changed at once, then OK:** each value lands under its own key, none is swapped with another or lost. Task 2 (`test_pipeline_panel_stores_every_edited_control_in_one_update`, with a different value for each number).
4. **The settings ring changes a pause while NVDA's Voice panel is open, then Cancel, or Apply and then Cancel:** Cancel gives back what was last saved, after NVDA has restored its own settings. Task 5 (`test_cancel_restores_what_the_settings_ring_changed_since_the_last_save`).
5. **The engine switches cannot be stored although the user agreed to the restart:** NVDA does not restart, a beep sounds, and the log says which settings failed. Task 5 (`test_engine_panel_does_not_restart_when_the_switches_were_not_stored`).

---

### Task 1: The real confspec in the tests (§4)

**Files:**
- Modify: `tests/nvda_stubs.py:77-218`, `tests/nvda_profiles.py:40-73`, `tests/pipeline_harness.py:19,235`
- Test: `tests/test_confspec.py`, `tests/test_config_stub.py:8`, `tests/test_detection_settings.py:142`

**Interfaces:**
- Produces: `nvda_stubs.worldvoice_spec() -> dict`, a new `[WorldVoice]` section of the confspec on each call; `nvda_stubs.pristine_pipeline_settings() -> ModuleType`, `pipeline/settings.py` as written. `worldvoice_conf(**sections)` is unchanged. `pristine_stored_key_for` goes.

- [ ] **Step 1: Rewrite `test_confspec_sections`** over `worldvoice_spec()`: the list of the seven sections in order; the last three entries of `autoLanguageSwitching` as `(key, validator)` pairs; `pipeline == pristine_pipeline_settings().PIPELINE_CONFSPEC` but not the same object; `role == {}`; `engine == {"__many__": "boolean(default=false)"}`; `log == dict.fromkeys(["enable", *LOG_SWITCH_ORDER], "boolean(default=false)")` with the same order; `completion == {"legacyDone": "boolean(default=false)"}`; the six entries of `voices["__many__"]`. `test_confspec_receives_conf` keeps the check of the imports only (D3).
- [ ] **Step 2: Run** `test_confspec.py`. Expected: ImportError, `worldvoice_spec`.
- [ ] **Step 3: Implement** `_confspec_modules()` (cached), `worldvoice_spec()` and `pristine_pipeline_settings()`. NVDA's modules are stand-ins that give a class for any name. Only the modules this function added leave `sys.modules`; what was there before is back.
- [ ] **Step 4:** Compare the defaults of the old and the new `worldvoice_conf()` in one scratch script: equal keys, order, values and types.
- [ ] **Step 5:** `nvda_profiles._spec` takes `worldvoice_spec()`; its validator strips the quotes of a string default. Delete the two comparison tests (§4.3).
- [ ] **Step 6: Run** every test file that imports `nvda_stubs` or `nvda_profiles`. Expected: all pass.
- [ ] **Step 7: Commit** `test: take the test configuration from the add-on's own confspec`. Suite: 3362 passed, 1 skipped.

### Task 2: One list of the settings (§5)

**Files:**
- Create: `tests/settings_list.py`
- Modify: `tests/test_pipeline_settings_service.py`, `test_settings_order.py`, `test_worldvoice_pipeline_settings.py`, `test_settings_panels.py`, `test_pipeline_panels.py:27-79,182-207`, `test_pipeline_pause_properties.py:575`

**Interfaces:**
- Produces: `settings_list.Setting` (`key, stored_key, default, label, driver_id, ring_name, other`), `SETTINGS`, `STORED`, `DEFAULTS`, `STORED_KEYS`, `DRIVER_IDS`, `STANDARD_IDS`.

- [ ] **Step 1: Write** `test_the_table_is_the_list_of_settings`: the tuples `(key, stored_key or None, default, label, driver_id, display_name)` of `PIPELINE_SETTINGS` equal the rows; `DEFAULT_PIPELINE_SETTINGS`, `PIPELINE_CONFIG_KEYS` and the fields of `PipelineSettings` match; every entry with a driver id is in the ring; the four confspec strings pinned today. Every `other` differs from its default, and no two numbers among them are equal.
- [ ] **Step 2: Run it.** Expected: ModuleNotFoundError, `settings_list`.
- [ ] **Step 3: Write the list**, by hand, from the lists it replaces.
- [ ] **Step 4:** Derive the lists of §3.1 from it. `test_pipeline_panel_shows_the_stored_settings` stores `other` for every row and compares labels, with their colon except on a checkbox, and shown values. `test_pipeline_panel_stores_every_edited_control_in_one_update` sets every control and asserts the whole stored section and exactly one call of the service; it replaces `test_pipeline_panels.py:43` and `test_settings_panels.py:313`.
- [ ] **Step 5:** Delete `test_settings_order.py:44` and `test_pipeline_panels.py:27`; `test_log_labels_come_from_the_table` pins the two labels without a setting and the order.
- [ ] **Step 6: Prove it.** On a scratch copy, add the made-up setting `sentence_wait_factor` of §1 to the product. Expected: after one new row only `test_every_source_msgid_has_a_zh_tw_translation` fails.
- [ ] **Step 7: Run** the six files. Expected: all pass.
- [ ] **Step 8: Commit** `test: keep one list of the pipeline settings`. Suite: 3357 passed, 1 skipped (−3 +1 in the service tests, −1 in the order tests, −2 in `test_pipeline_panels.py`, −1 +1 in the panel tests).

### Task 3: One stand-in for a stage's settings (§6)

**Files:**
- Modify: `tests/pipeline_harness.py:256`, `test_pipeline_number_edge_properties.py:30`, `test_pipeline_number_edges.py:25`, `test_pipeline_number_groups.py:125`, `test_pipeline_unspaced_space.py:143`, `test_worldvoice_speak.py:353`, `test_pipeline_segment_pause.py:41`

**Interfaces:**
- Consumes: `pristine_pipeline_settings()` of task 1.
- Produces: `pipeline_harness.stage_settings(**given) -> SimpleNamespace`; a pause is given by its method's name and length.

- [ ] **Step 1: Implement** `stage_settings`; an unknown name raises. `punctuation_settings` uses it.
- [ ] **Step 2:** The local functions name only what they set; the three now called `stage_settings` become `make_settings`.
- [ ] **Step 3: Compare** old and new functions in a scratch script, every parameter changed once. Expected: 46 equal results of twelve values each.
- [ ] **Step 4: Run** the files changed. Expected: all pass.
- [ ] **Step 5: Commit** `test: build the settings a stage reads in one place`. Suite: 3357 passed, 1 skipped.

### Task 4: One way to open a panel (§7.1, §7.2)

**Files:**
- Modify: `tests/ui_harness.py:1010,1079`, `tests/test_settings_panels.py:28`, `tests/test_unicode_panel.py:1-95`, `tests/test_role_panel.py:1-106`

**Interfaces:**
- Produces: `ui_harness.build_panel(env, name: str) -> tuple[SettingsPanel, Sizer]`; `env.detection_settings`, the real service over `env.conf`.

- [ ] **Step 1:** Add `build_panel`; load the real `languageDetection/settings.py` in `load_settings_dialog`; `test_settings_panels.py` drops its own `build`.
- [ ] **Step 2:** `test_unicode_panel.build` opens the panel through them. The recording section and the recording synthesizer stay. `test_the_panel_reads_no_configuration_itself` asserts that the panel's module has no `config`, in place of the stand-in that failed on a read.
- [ ] **Step 3:** The fixture of `test_role_panel.py` opens the panel through them, with the real presenter, voice manager and store.
- [ ] **Step 4: Break the product once for each file** (save while disabled; swap two languages; the slider sends another value). Expected: the tests of that file fail.
- [ ] **Step 5: Run** `test_settings_panels.py test_unicode_panel.py test_role_panel.py test_role_panel_ui.py`. Expected: all pass.
- [ ] **Step 6: Commit** `test: open every panel of the settings dialog the same way`. Suite: 3358 passed, 1 skipped.

### Task 5: Panels built by hand go (§7.3)

**Files:**
- Delete: `tests/test_settings_panel_save.py`
- Modify: `tests/test_settings_panels.py`, `test_voice_settings_panel.py`, `test_role_panel_ui.py`, `test_pipeline_panels.py:81-164`, `test_pipeline_log.py:98-117`, `test_role_panel.py:35`

**Interfaces:**
- Consumes: `build_panel` of task 4; `open_panel` of `test_voice_settings_panel.py`.

- [ ] **Step 1: Write the new tests.**
  - `test_engine_panel_does_not_restart_when_the_switches_were_not_stored`: `store` raises `OSError`; after OK nothing is saved, queued or stored, one beep, and the log got `("WorldVoice: failed to save %s settings", "engine")` with `exc_info=True`.
  - `test_cancel_restores_what_the_settings_ring_changed_since_the_last_save`: 10 stored, 40 from the ring, Cancel: the calls are `"makeSettings"`, `"onDiscard"`, then an update of `item_wait_factor` to 10 alone. Then 40, Apply, 70, Cancel: 40 is stored.
  - `test_saving_stores_the_characters_and_the_sizes_in_one_update_before_nvda_saves`: the calls are `"makeSettings"`, one update with exactly the characters, the group size and the segment length, `"onSave"`.
  - `test_only_the_end_of_the_panel_itself_closes_the_presenter`: the end of a child control closes nothing, the panel's own does; both events are passed on.
  - `test_log_panel_declined_enable_never_stores_logging_on` gains: the box is unticked and every stage box is disabled.
- [ ] **Step 2: See each fail on its fault,** put into a scratch copy: restart although storing failed; Cancel restores before NVDA; Apply does not renew the values; two updates; the presenter closed by a child; the tick kept. Expected: each new test fails on its fault and passes without it.
- [ ] **Step 3: Commit** `test: cover the panels' saving and closing through the opened panels`. Suite: 3362 passed, 1 skipped.
- [ ] **Step 4: Delete** the tests of the table in §7.3 with what only they used.
- [ ] **Step 5: Run** the files changed. Expected: all pass.
- [ ] **Step 6: Commit** `test: drop the panels built by hand`. Suite: 3352 passed, 1 skipped.

### Task 6: The three consistency options (§9)

**Files:**
- Modify: `W/voices/mainLocalePolicy.py`, `W/confspec.py:18-20`
- Test: `tests/test_confspec.py`, `tests/test_main_locale_policy.py`

**Interfaces:**
- Produces: `mainLocalePolicy.CONSISTENCY_CONFSPEC: dict[str, str]`; `EngineConsistency`, `VoiceConsistency` and `ParameterConsistency` keep their constructors, methods and `enabled`.

- [ ] **Step 1: Write** `test_an_option_is_stored_in_the_profile_that_is_active_now`, for each of the three classes, over `ProfiledConf`: unset gives the default (engine on, voice on, parameters off); writing the value in force stores nothing; the opposite value, written while a profile is active, is stored under the option's key in that profile alone and read back; without the profile the default is back. It passes on today's code: it holds the behaviour that must stay.
- [ ] **Step 2: Write the failing part:** `test_confspec_sections` asserts that the last three entries of `autoLanguageSwitching` are those of `CONSISTENCY_CONFSPEC`, beside the pinned pairs. Run. Expected: FAIL, no attribute `CONSISTENCY_CONFSPEC`.
- [ ] **Step 3: Implement** §9.2.
- [ ] **Step 4: Run** `test_confspec.py test_main_locale_policy.py test_role_presenter.py test_role_panel.py test_profile_voice_writes.py` and the tests of the voice manager. Expected: all pass.
- [ ] **Step 5: Round trip in scratch:** a normal configuration and a profile, written to a file by the code of `master` through NVDA's `AggregatedSection`, are read by the new code, and the other way round. Expected: both codes write byte-equal files and read equal values, with and without the profile.
- [ ] **Step 6: Commit** `refactor: let the three consistency options share reading and writing`. Suite: 3355 passed, 1 skipped.

### Task 7: The proof (§10.2)

- [ ] **Step 1:** The 30 faults and at least ten new ones on copies of `9f61febd` and of the result. Expected: every fault found on the base is found on the result. Otherwise fix the test in a commit `test: ...` and run again.
- [ ] **Step 2:** mutmut on `voices/mainLocalePolicy.py`, `pipeline/settings.py`, `ui/panelLayout.py` and `ui/controls.py`, on both copies. Expected: no new survivor. Record the survivors.
- [ ] **Step 3:** The test ids before and after. Expected: only those named in tasks 1 to 6 differ.
- [ ] **Step 4:** The suite, the engine tests against this worktree, `prek run --files` on the changed files, the protected paths, `git diff --check`.
- [ ] **Step 5:** Put the measured numbers into §1 and §10 of the spec. Commit `docs: record the proof of phase 66`.
