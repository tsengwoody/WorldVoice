# Phase 63: Settings Interface, Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans.
> WorldVoice normal flow: one implementer runs the tasks in order, in three batches (1-5, 6-10, 11-15),
> and stops after each. The orchestrator dispatches a batch review (Fable 5.2, high) after batches A and B,
> and the final review of the whole branch (Fable 5.2, xhigh) after batch C (DEVELOPMENT_WORKFLOW.md §3.2, §3.3).

**Goal:** Make the engine and log switches global, let sliders and the dialog title work as NVDA's own, and stop the settings panels from storing or losing values without a word.

**Architecture:** A new core module owns the two groups of global switches and is the only code that touches their sections. Each of the two switch panels owns its checkboxes; what they share is one function. The dialog title, the sliders and the Voice panel use NVDA's own classes and methods instead of copies. The other tasks are local changes in one module each.

**Tech Stack:** Python 3.11 syntax (NVDA 2024.1), wxPython through NVDA's `gui`, pytest over the fakes of `tests/ui_harness.py` and NVDA code run from `ref/nvda`, ruff 0.16.3 through prek 0.4.14.

**Spec:** `docs/superpowers/specs/2026-12-29-phase63-settings-ui-design.md`. Section numbers below are the spec's; its facts, traps and decisions (D1 to D10) apply and are not repeated here.

## Global Constraints

- Product code runs on Python 3.11 and uses only NVDA names that exist in 2024.1. Tabs, 110 columns, ruff as pinned (`0.16.3`).
- Core modules (`addon/synthDrivers/WorldVoice/` without `ui/`, `bridge/`, `driver/`, `__init__.py`, `confspec.py`) use snake_case names inside; the global plugin and `ui/` use NVDA's camelCase.
- Never edit `driver/<Engine>/driver/`, `driver/sonic/` or `unicodeScripts/*_data.py`; no engine package changes, and each stays installable alone.
- Settings keep their names, forms and ranges. No profile file is cleaned, no engine is carried over (D1, Q1).
- Labels, order, focus and messages of the panels change only where the spec says so.
- A new user-visible string has `_()` with a `# Translators:` comment directly above and a zh_TW entry; only "Not selected" goes into seven catalogs (Task 8).
- The readme lines go into the existing section "WorldVoice 7.2 更新" of `addon/doc/zh_TW/readme.md` (Task 15); no new version section, `buildVars.py` unchanged.
- Comments and docs: plain English, what the code does now and why.
- Nothing in the commits describes engine packages that are not in this repository; that the engine tests were run may be said.
- git: this worktree only; explicit paths; `git diff --cached --stat` before each commit; `<type>: <summary>` with the reason in the body; no trailer; `TZ=UTC0`; hooks run; no push, merge or stash; never stage `ref`. Files below `docs/` need `git add -f`.
- At most 3 test processes; none while less than 3 GB of memory is available.

`W/` is `addon/synthDrivers/WorldVoice/`, `G/` is `addon/globalPlugins/WorldVoice/`. "The suite" is all of `tests/`.
Baseline on Linux at `eabfcb6e`: 3204 passed, 1 skipped (Windows only). The engine tests against this worktree: 743 passed.

## Review Focus

1. **NVDA's configuration is reverted or reset while the settings dialog is open, then OK is pressed:** the switches go into the configuration that is loaded now, and the panel compares with that one, so no restart question is missed. Task 2 (`test_engine_panel_saves_into_the_configuration_loaded_after_a_reset`).
2. **A profile whose name has a percent sign or braces, such as "50% {quiet}":** the title shows the name as it is and the dialog opens. Task 5 (`test_the_title_shows_any_profile_name_as_it_is`).
3. **A slider moved away and back to its old value, with "keep parameters consistent" on:** the other voices follow both steps, and the panel still counts as edited. Task 7 (`test_moving_a_slider_back_reaches_every_voice`).
4. **The rate changed with NVDA's settings ring while the Speech Role panel is open, then the synthesizer is switched:** the ring's rate is kept, because NVDA stores it itself; only what was tried in the panel is dropped. Task 10 (`test_a_ring_change_during_an_open_edit_is_kept_by_nvda`).
5. **"Reload plugins" (NVDA+Control+F3) while another add-on has wrapped WorldVoice's say-all function:** exactly one pause after each reload, never one more. Task 14 (`test_patching_again_below_another_add_on_gives_one_pause`).

---

## Batch A: global switches and the title

### Task 1: The global switches (§3.2, §3.3)

**Files:** Create `W/globalSwitches.py`, `tests/test_global_switches.py`. Modify `tests/nvda_profiles.py`, `tests/nvda_stubs.py`, `tests/source_rules.py` (`CORE`), `tests/test_core_install.py`, `tests/test_nvda_config_guards.py`, `pyproject.toml` (`source_paths` of mutmut).

**Interfaces:** Produces

```python
class GlobalSwitches:
	section: str
	def __init__(self, section: str, conf_provider=lambda: config.conf, logger=log): ...
	def stored(self) -> dict[str, Any]: ...              # a copy of the normal configuration's section, {} without one
	def is_on(self, key: str) -> bool: ...               # False when nothing is stored or the value is refused
	def store(self, values: Mapping[str, bool]) -> None: ...

engine_switches = GlobalSwitches("engine")
log_switches = GlobalSwitches("log")
def report_profile_switches(conf_provider=lambda: config.conf, logger=log) -> None: ...   # D1, one info line
```

Test side: `nvda_stubs.NormalConf(dict)`, NVDA's `config.conf` with only the normal configuration (`name = None`, `profiles == [itself]`), returned by `worldvoice_conf` and used by `test_core_install.py` in place of its `BaseConf`; `configobj_stub` has configobj's `is_boolean`; `nvda_profiles.Profile(dict)` with a `name`; `ProfiledConf.profiles` is NVDA's list (normal configuration first), the named ones are `ProfiledConf.named`; its validator refuses what configobj refuses for a boolean.

- [ ] Step 1: Change the test helpers as above. Run every test file that uses them (`test_core_install.py`, `test_profile_voice_writes.py`, `test_config_stub.py`). Expected: pass, no assertion changed.
- [ ] Step 2: `tests/test_global_switches.py`, over `ProfiledConf`; `base`, `word` are its dicts:

  | Test | Assertion |
  |---|---|
  | `test_store_with_a_profile_active_changes_only_the_normal_configuration` [no section, empty section, other values] | the base has the value beside its other ones, `word` equals its copy from before, `dirty == set()`; `is_on` is true at once and after `activate()` |
  | `test_a_profile_changes_no_switch` | base on and profile "False", and the opposite: `is_on` and `stored()` give the base's |
  | `test_switches_stored_first_survive_a_later_write_through_nvda` | base `{}`; read `conf["WorldVoice"]["engine"]`; `store({"VE": True})`; `conf["WorldVoice"]["pipeline"]["x"] = 5`; the base has both (fact 1) |
  | `test_switches_follow_the_configuration_nvda_loads` | after `base` is replaced, as a reset does, the new values are read and written |
  | `test_a_switch_is_read_as_nvda_reads_a_boolean` | `True`, `"True"`, `"on"`, `"yes"`, `"1"` on; `False`, `"False"`, `"off"`, `"no"`, `"0"` and nothing stored off |
  | `test_a_refused_switch_is_off_and_reported_once` | `"maybe"` is off; two reads give one debug warning that names the key and the value |
  | `test_storing_replaces_a_refused_switch` [profile active or not] | the base has `False` |
  | `test_stored_hands_out_a_copy` | changing it changes nothing |
  | `test_switches_in_active_profiles_are_reported_in_one_line` | two profiles with a switch, one without: one info line with exactly the two names; without any, no line |

  Run `pytest -q tests/test_global_switches.py`. Expected: FAIL, no module `globalSwitches`.
- [ ] Step 3: Write `W/globalSwitches.py`. `store` writes through `conf["WorldVoice"][section]` while `len(conf.profiles) == 1` and otherwise into `profiles[0]`, creating the missing sections; its docstring gives both reasons. `is_on` uses `configobj.validate.is_boolean`. No cache. Expected: pass.
- [ ] Step 4: Prove the third test: with only the raw path it fails (the engine switch is gone). Record it in the ledger.
- [ ] Step 5: Guards in `test_nvda_config_guards.py`: `test_nvda_writes_to_the_profile_activated_last` (`_getUpdateSection`), `test_nvda_saves_the_normal_configuration_from_the_first_profile` (`save`), `test_a_profile_switch_builds_a_new_root` (`_handleProfileSwitch`), `test_a_reset_builds_a_new_list_of_profiles` (`reset`). Expected: pass at once; they pin NVDA.
- [ ] Step 6: `CORE` gets `globalSwitches.py`, mutmut's list the new module. `pytest -q tests/test_naming_layers.py tests/test_hygiene_guards.py`: pass. Run the new tests once against 2024.1's `config/__init__.py` in a scratch copy: pass. Commit `feat: keep switches in the normal configuration` (helpers in a commit of their own before it).

### Task 2: The synthesizer and the Speech Engine panel (§3.3, §3.4, §4)

**Files:** Modify `W/__init__.py`, `G/panels/engine.py`, `G/panels/base.py`; `tests/ui_harness.py`, `tests/test_settings_panels.py`, `tests/test_settings_panel_save.py`, `tests/test_worldvoice_lifecycle.py`, `tests/test_runtime_composition.py`.

**Interfaces:** Consumes `engine_switches`, `report_profile_switches`. Produces `base.storeSwitches(switches: GlobalSwitches, checkBoxes: Mapping[str, wx.CheckBox]) -> bool` (reads every box, then stores; on an error logs `"WorldVoice: failed to save %s settings", switches.section` with its traceback, beeps and returns `False`) and `SpeechEngineSettingsPanel._checkBoxes: dict[str, wx.CheckBox]`.

- [ ] Step 1: In `test_worldvoice_lifecycle.py`, `test_the_engines_of_the_normal_configuration_are_loaded` [base on and profile off, base off and profile on]: the mapping given to `ready_engine_classes` holds the base's values; `test_switches_left_in_a_profile_are_reported_when_worldvoice_starts`. Expected: FAIL with the profile's value; no report.
- [ ] Step 2: `W/__init__.py` calls `report_profile_switches()` and passes `engine_switches.stored()`. Expected: pass. Commit `feat: load the engines the normal configuration enables`.
- [ ] Step 3: Panel tests with a profile active: `test_engine_panel_shows_and_stores_the_normal_configuration`; `test_engine_panel_saves_into_the_configuration_loaded_after_a_reset`. Move the tests of `test_settings_panel_save.py` to `storeSwitches` and the panel's `_checkBoxes`; each of its five behaviours stays checked. Expected: FAIL, the profile's values and no `_checkBoxes`.
- [ ] Step 4: `storeSwitches` in `base.py`; the panel derives from `SettingsPanel`, has `isGlobal = True`, builds `_checkBoxes` in a loop over `available_engine_specs()` and shows `get_engine_enabled(name, engine_switches.stored())`. `isValid`, `onSave`, `postSave` keep their rules (§4). Expected: pass. Commit `feat: store the engine switches in the normal configuration`.

### Task 3: The pipeline and the log service (§3.3)

**Files:** Modify `W/pipeline/registry.py`, `G/pipelineLog.py`; `tests/pipeline_harness.py`, `tests/test_pipeline_filters.py`, `tests/test_pipeline_log.py`, and the harness of every test that imports `registry.py`.

**Interfaces:** Consumes `log_switches`. Produces `PipelineLogService(switches=log_switches, exporter=None)` with `enabled`, `enable()`, `disable()`, `export()`.

- [ ] Step 1: `test_run_logged_follows_the_switches_of_the_normal_configuration` [base on and profile off, the opposite]; `test_an_invalid_log_switch_reads_off` stores the raw text "maybe". Expected: FAIL, the profile decides.
- [ ] Step 2: `_run_logged` asks `log_switches.is_on`. Expected: pass. Commit `feat: log the pipeline by the switches of the normal configuration`.
- [ ] Step 3: `test_the_service_switches_the_normal_configuration` with a profile active; `test_service_reads_an_invalid_enable_flag_as_off` with a raw "maybe". Expected: FAIL, the profile has the value.
- [ ] Step 4: `PipelineLogService` over `log_switches`. Expected: pass. Commit `feat: turn the pipeline log on and off in the normal configuration`.

### Task 4: The Log panel; the shared panel class goes (§4)

**Files:** Modify `G/panels/log.py`, `G/panels/base.py`; `tests/ui_harness.py`, `tests/test_settings_panels.py`, `tests/test_settings_panel_save.py`, `tests/test_pipeline_log.py`, `tests/test_global_switches.py`.

**Interfaces:** Produces `LogSettingsPanel._checkBoxes`, `LogSettingsPanel._enableStages(enabled: bool) -> None`. Removes `BaseSettingsPanel`, `_asBool`.

- [ ] Step 1: `test_log_panel_shows_and_stores_the_normal_configuration` with a profile active, over the real service; `test_log_panel_stores_everything_before_it_asks_about_the_export` (at the question the base has "enable" and the stage switches); `test_log_panel_asks_nothing_when_the_switches_were_not_stored`. The tests that use `...CheckBox` attributes and `sliderEnable`/`sliderDisable` use `_checkBoxes` and `_enableStages`. Expected: FAIL.
- [ ] Step 2: The panel derives from `SettingsPanel`, has `isGlobal = True`, shows `log_switches.is_on(key)` and saves with one `storeSwitches(log_switches, {"enable": self._enableCheckbox, **self._checkBoxes})`; it asks about the export only after that succeeded. Expected: pass.
- [ ] Step 3: Remove `BaseSettingsPanel` and `_asBool`. `rg "BaseSettingsPanel|_asBool" addon tests`: no output.
- [ ] Step 4: Source guard `test_only_the_global_switches_read_their_sections`: in every module of the add-on, the WorldVoice section of a configuration is followed at once by a literal key other than "engine" and "log", except in `globalSwitches.py`. Prove it with the old line of `base.py`. Commit `refactor: give the log panel its own checkboxes`.

  The rename in the Speech Role panel (`_enableParameters`, §4) is in Task 7, which rewrites those lines.

### Task 5: The dialog title (§5)

**Files:** Modify `G/dialog.py`; `tests/ui_harness.py` (`MultiCategorySettingsDialog`), `tests/test_settings_panels.py`, `tests/test_nvda_config_guards.py` or a new guard beside `test_nvda_settings_copy.py`.

**Interfaces:** Consumes the panel attribute `isGlobal`. Produces `WorldVoiceSettingsDialog._showTitle() -> None`.

- [ ] Step 1: The fake dialog gets `currentCategory`, `makeSettings` (selects the first category) and `onCategoryChange(evt)` (skips for the category that is shown), as NVDA's. Tests: `test_the_title_names_the_category_and_the_configuration` ("WorldVoice - Settings: Speech Pipeline (normal configuration)", with "Word" active "(Word)"); `test_the_title_follows_the_category`; `test_a_global_panel_always_names_the_normal_configuration` [Speech Engine, Log Record]; `test_a_skipped_category_change_keeps_the_title`; `test_the_normal_configuration_has_nvdas_name` (NVDA's `_` and the add-on's `_` differ); `test_the_title_shows_any_profile_name_as_it_is`. Expected: FAIL with "WorldVoice - Settings".
- [ ] Step 2: Override `makeSettings` and `onCategoryChange`; `_showTitle` as in §5; the call in `__init__` goes. NVDA's `_` is bound to another name first, with a comment. Expected: pass; `tests/test_translator_comments.py` passes without a new catalog entry.
- [ ] Step 3: Guard: NVDA's `NVDASettingsDialog` still has the two overrides, and its catalogs still have "normal configuration". Commit `feat: name the category and the configuration in the dialog title`.

### After batch A

- [ ] The suite: baseline plus the new tests, 1 skipped. `prek run --files <changed files>`: all passed. `git diff --check`. `msgfmt --check` of the zh_TW catalog. No protected path changed (DEVELOPMENT_WORKFLOW.md §7). The engine tests: 743 passed. Mutations by hand in a scratch copy, recorded in the ledger. Stop and report.

---

## Batch B: sliders and the Speech Role panel

### Task 6: Slider functions and the Speech Pipeline panel (§6)

**Files:** Modify `W/ui/controls.py`; `tests/ui_harness.py`, `tests/test_ui_controls.py`, `tests/test_nvda_settings_copy.py`.

**Interfaces:** Produces `addSlider(helper, label, *, value, minimum, maximum, lineStep, pageStep) -> nvdaControls.EnhancedInputSlider` and `showSliderValue(slider, value) -> None`. Test side: `EnhancedInputSlider(Slider)` whose `SetValue` sends `EVT_SLIDER` without an event object; `moveSlider(slider, value)`, a user's move.

- [ ] Step 1: Guard `test_nvda_enhanced_slider_reports_every_set_value`: NVDA's class calls `ProcessEvent` in `SetValue` and does not call `SetValue` in `__init__`. Expected: pass.
- [ ] Step 2: `test_a_slider_is_nvdas_with_nvdas_steps`: the type, 1 and 10 for a slider from 0 to 100; 1 and 1 for `global_wait_factor`; the shown value and range as today. `test_showing_a_value_reports_no_change`. Expected: FAIL, `Slider`.
- [ ] Step 3: Write both functions; `makeControl` uses `addSlider` with `toDisplay(min_step)` and `toDisplay(max(10, min_step))`. Expected: pass, the panel tests unchanged but for the type. Commit `feat: move WorldVoice's sliders with NVDA's keys`.

### Task 7: The Speech Role sliders (§6, D4; §4 for the renames)

**Files:** Modify `G/panels/role.py`; `tests/test_role_panel_ui.py`, `tests/test_role_panel.py`, `tests/test_ui_structure.py`.

**Interfaces:** Consumes Task 6. Produces `_enableParameters(voiceName: str) -> None` in place of `sliderEnable`/`sliderDisable`, and one table of the four sliders in creation order: rate, (rate boost), pitch, inflection, volume.

- [ ] Step 1: Replace the pairs `SetValue` + `fire` by `moveSlider`. New: `test_showing_values_edits_nothing` [open, locale, voice, each consistency option, reload] (no `setParameter`; showing alone leaves `_edited` false); `test_a_move_edits_once`; `test_a_key_at_the_end_of_the_range_edits_nothing`; `test_role_sliders_are_nvdas_with_nvdas_steps`; `test_moving_a_slider_back_reaches_every_voice` (real presenter and store). Expected: FAIL.
- [ ] Step 2: The table, one loop, `showSliderValue` in `_showVoice`; `_setParameter` returns when the voice has the value. Expected: pass.
- [ ] Step 3: Source guards in `test_ui_structure.py`: no `wx.Slider(` or `wx.Slider` argument in `G/` and `W/ui/` but in `showSliderValue`; no `.SetValue(` on a slider of the role panel. Commit `feat: move the speech role sliders with NVDA's keys`.

### Task 8: "Not selected" (§7, D5)

**Files:** Modify `G/panels/role.py`, the seven `addon/locale/*/LC_MESSAGES/nvda.po`; `tests/test_role_panel_ui.py`.

**Interfaces:** none new; `NO_SELECT` goes.

- [ ] Step 1: Three expectations become "Not selected"; `test_the_entry_without_a_voice_is_translated`: the first entry is the translation, and choosing it gives `""`. Expected: FAIL, "no-select".
- [ ] Step 2: `_("Not selected")` with its `# Translators:` comment; the entries of §7's table in seven catalogs; `msgfmt --check` for each. Expected: pass. Commit `feat: translate the entry for no chosen voice`.

### Task 9: `remember` and `restore` (§9)

**Files:** Modify `W/runtime/voiceSettings.py`, `G/rolePresenter.py`; `tests/test_runtime_settings_store.py`, `tests/test_ui_structure.py`.

**Interfaces:** Produces `VoiceSettingsStore.remember(names: Iterable[str]) -> dict[str, dict[str, SettingValue]]` and `restore(record, names: Iterable[str]) -> None`.

- [ ] Step 1: `test_restore_goes_back_to_what_was_remembered`, `test_a_voice_loaded_after_remembering_goes_back_to_its_baseline`, `test_other_settings_are_left_alone` (the variant). Expected: FAIL, no attribute.
- [ ] Step 2: Each voice read and written in one step under its lock. Expected: pass; `test_role_presenter.py` passes unchanged after the presenter uses them.
- [ ] Step 3: Source guard: `G/` calls neither `.state(` nor `.baseline(`. Commit `refactor: let the store undo the parameter preview`.

### Task 10: An edit that is still open at the end (§10, D6)

**Files:** Modify `W/runtime/voiceSettings.py`, `W/voices/manager.py`, `G/panels/role.py`; `tests/test_voice_settings_transaction.py`, `tests/test_profile_voice_writes.py`, `tests/test_role_panel_ui.py`.

**Interfaces:** Produces `VoiceSettingsStore.end_edit() -> None`.

- [ ] Step 1: `test_ending_worldvoice_drops_values_that_were_only_tried`, `test_values_changed_before_the_edit_are_still_stored`, `test_ending_worldvoice_after_apply_keeps_the_applied_values`, `test_a_ring_change_during_an_open_edit_is_kept_by_nvda`; for the panel `test_destroying_an_edited_panel_undoes_the_edit`, `test_destroying_it_after_ok_undoes_nothing`. Expected: FAIL, the tried value is stored.
- [ ] Step 2: `end_edit` discards and closes the open edit; `terminate(commit=True)` calls it before the loop; `_onDestroy` discards when the panel is `_edited` and current. Expected: pass. Commit `fix: store no voice setting that was only tried`.
- [ ] Step 3: Cancel also undoes a wait factor changed meanwhile (§10). `test_cancel_keeps_a_wait_factor_changed_meanwhile`. Expected: FAIL, the old wait factor. The setter of `VoiceManager.waitfactor` also moves the baseline. Expected: pass. Commit `fix: keep a wait factor changed while the Speech Role panel is open`.

### After batch B

- [ ] As after batch A. Stop and report.

---

## Batch C: the rest

### Task 11: The Voice panel uses NVDA's update (§8)

**Files:** Modify `W/ui/voicePanel.py`; `tests/ui_harness.py`, `tests/test_voice_settings_panel.py`, `tests/test_nvda_settings_copy.py` (the comment).

**Interfaces:** `_updateValueForControl(setting, settingsStorage)` stays; it calls `super()`.

- [ ] Step 1: The harness runs NVDA's own `AutoSettingsMixin._updateValueForControl`. `test_nvda_updates_each_kind_of_control` [slider, checkbox, choice]; `test_a_changed_list_is_shown_with_the_right_voice`; `test_a_stored_value_missing_in_the_list_selects_nothing`. Expected: the first FAILs, NVDA's method is not called.
- [ ] Step 2: Renew the options of a choice, call `super()`, then `_applyDependencies()` for a controller. Expected: pass, the fingerprint test unchanged. Commit `refactor: let NVDA update the controls of the Voice panel`.

### Task 12: The Unicode Detection panel (§11, D7)

**Files:** Modify `G/panels/detection.py`; `tests/test_unicode_panel.py`, `tests/test_settings_panels.py`.

**Interfaces:** none new.

- [ ] Step 1: `test_changes_are_stored_while_another_synthesizer_speaks`, `test_saving_without_a_change_writes_nothing` (an unknown stored timing stays), `test_only_the_changed_choice_reaches_the_profile_that_is_active_now`, `test_apply_and_ok_write_once`. The comment at `:229-235` and `test_save_writes_each_enabled_choice` change. Expected: FAIL.
- [ ] Step 2: Remember each selection when shown; pass only changed ones to `detection_settings.update`; after saving, the present ones are the reference. Return early only for `self.disable`. Expected: pass. Commit `fix: store the detection choices the user changed, whatever synthesizer speaks`.

### Task 13: Message boxes and the file dialog of the log (§12.1, D8)

**Files:** Modify `G/pipelineLog.py`; `tests/test_pipeline_log.py`.

**Interfaces:** `exportWithDialog(pipelineLogFile=None) -> None` stays.

- [ ] Step 1: `test_the_result_of_the_export_is_shown_in_nvdas_message_box` [success, failure] with the texts, captions and icons of §12.1; a failure is also in the log with its traceback; `test_a_failing_message_box_is_no_failed_export`; `test_the_file_dialog_is_shown_by_nvda_without_a_parent`. Expected: FAIL, `wx.MessageBox`.
- [ ] Step 2: `gui.messageBox(text, caption, style)` after the `try`, **without a parent**: NVDA 2024.1 calls `prePopup` only then. `displayDialogAsModal` from `gui.message`. Expected: pass. Commit `fix: show the result of the log export as NVDA shows its messages`.

### Task 14: Say-all and the menu (§12.2, §12.3, D9)

**Files:** Modify `W/pipeline/sayAll.py`, `G/__init__.py`; `tests/test_say_all.py`, `tests/ui_harness.py`, `tests/test_global_plugin_menu.py`, `tests/test_nvda_config_guards.py`.

**Interfaces:** `patch()` and `unpatch()` keep their names and work on `sayAll.SayAllHandler._getTextInfoSpeech`.

- [ ] Step 1: `test_patching_leaves_the_handler_of_nvda_in_place` (`initialize` is not called), `test_patching_twice_gives_one_pause`, `test_another_add_ons_wrapper_survives` [it came first, it came last], `test_patching_again_below_another_add_on_gives_one_pause`, `test_a_new_handler_is_patched`, `test_without_a_handler_nothing_happens`; guard: NVDA's handler sets `_getTextInfoSpeech` and say-all calls it at each step. Expected: FAIL.
- [ ] Step 2: Wrap in place (§12.2). Expected: pass. Commit `fix: add the say-all pause without a new say-all`.
- [ ] Step 3: `test_terminating_unbinds_the_menu_items`, `test_a_missing_tray_icon_stops_no_cleanup` (the item is still destroyed). Expected: FAIL, two bindings are left.
- [ ] Step 4: Keep both items and call `sysTrayIcon.Unbind(wx.EVT_MENU, item)` before they are destroyed. Expected: pass. Commit `fix: unbind the WorldVoice menu when the plugin ends`.

### Task 15: Documents and the last look (§13, §14)

**Files:** Modify `addon/doc/zh_TW/readme.md`; the spec, where the code taught something.

**Interfaces:** none.

- [ ] Step 1: The six lines of §13 in the section "WorldVoice 7.2 更新", in its style and beside the lines on the same subject. Read every other line of that section and the body of the readme: change one only where this phase made it untrue, and name it in the report.
- [ ] Step 2: `rg "no-select|sliderEnable|sliderDisable|BaseSettingsPanel|wx.MessageBox|wx.LogError"` over `addon/` and `tests/`: nothing is left but names the tests explain. The manual checks of §14 match what was built. `prek run --files addon/doc/zh_TW/readme.md`: passed. Commit `docs: announce the changes of the settings interface`.

### After batch C

- [ ] As after batch A, and `prek run --all-files`. Report; the orchestrator dispatches the final review.
