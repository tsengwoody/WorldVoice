# Review 1, First Batch Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans.
> WorldVoice normal flow: one implementer runs the tasks in order, in two batches (T1–T5, T6–T10),
> and stops after each batch. The orchestrator dispatches the batch review and the final
> Fable 5.2 xhigh review (DEVELOPMENT_WORKFLOW.md §3.2, §3.3).

**Goal:** Remove the ten defects of the spec, each with a test that fails before the fix.

**Architecture:** The synth refreshes its own filter in `loadSettings`; the global plugin listens to NVDA's two configuration events for the pipeline scope and say-all. A failing pipeline stage is contained in its own handler. The settings panels compare with what is stored now, and the Speech Role panel reloads in place.

**Tech Stack:** Python 3.11 syntax (NVDA 2024.1), wxPython (faked in tests), pytest 9.1.1, ruff 0.16.3 through prek, gettext.

**Spec:** `docs/superpowers/specs/2026-12-29-review1-first-batch-design.md` (section numbers below are the spec's).

## Global Constraints

- Works with NVDA 2024.1 to 2026.3; only NVDA names that exist in 2024.1.
- No settings key, default, stored value or engine interface changes. No existing string changes.
- Never edit `addon/synthDrivers/WorldVoice/driver/<Engine>/driver/`, `driver/sonic/`, `unicodeScripts/script_data.py` or `unicodeScripts/unspaced_common_data.py`. No engine package or wrapper changes; no driver imports another driver. Never add Neural. `site_scons` is not changed.
- Out of scope: the two "Found, not fixed" entries of §13; global engine/log flags; removing the END_INDEX modes; the main-language voice rule; `EnhancedInputSlider`.
- Strings have a `# Translators:` comment; only the zh_TW `nvda.po` and readme change.
- git: this worktree only; stage explicit paths and read `git diff --cached --stat`; `<type>: <summary>` with a body giving the reason; no trailer; `TZ=UTC0`; hooks run; no push, merge or stash; never stage `ref`. New files under `docs/` need `git add -f`.
- prek only with `--files` (Windows checkout with autocrlf). ruff is pinned to `0.16.3`.
- One pytest process.

`PY` is `/d/NVDA/NVDA_development/.venv-worldvoice/Scripts/python`. Baseline: 2972 passed, 2 skipped.

## Review Focus

1. **A reset while another synthesizer runs and the scope it stored differs**: the stages follow the reloaded configuration at once, without WorldVoice starting. Task 2 (`test_a_reset_resyncs_at_once_and_patches_say_all_later`, `test_resync_follows_the_active_configuration`).
2. **A stage fails while its log is recorded, or its settings cannot be read**: the text is still spoken, and a failed log write does not cost the stage's effect. Task 3.
3. **Spelling a text of blanks only**, such as a selected space: spoken once, as before. Task 4.
4. **An engine that is enabled but hidden** (not ready) neither asks again after Apply nor loses its flag. Task 6.
5. **The rebuilt WorldVoice no longer has the selected locale, or has no locale at all**: the panel reloads without an error. Task 8.

---

## Batch 1

### Task 1: Detection follows the configuration

**Files:** Modify `addon/synthDrivers/WorldVoice/__init__.py`, `tests/nvda_profiles.py`, `tests/test_profile_voice_writes.py`, `tests/test_worldvoice_pipeline_settings.py`.

**Interfaces:** Produces `SynthDriver._uwv = False` (class attribute); `loadSettings` ends with `self.refreshLanguageDetection()`. The `start` fixture gives `env.detections() -> int`: how often detection runs for one utterance that passes NVDA's filter and then `speak`.

- [ ] Step 1: Tests. The `start` fixture gets `uwv` as NVDA stores it (`"uwv": "boolean(default=True)"` in `_spec()`, last in `offered`), a filter stub that keeps handlers once and in order, and the timing read from the active configuration.
  - `test_detection_runs_once_after_a_switch_to_another_timing[after-before, before-after]`: `detections() == 1` at start, after `switch("word")` and after `switch()`; `uwv` is equal in both.
  - `test_load_settings_reapplies_waitfactor_without_writing_pipeline`: `recorded == [("reload", []), ("adopt", [0]), ("refresh", [0])]`, also when aborted.
  Expected: after→before fails with 0 detections, before→after with 2; the third without the `refresh` entry.
- [ ] Step 2: Call `self.refreshLanguageDetection()` last in the `finally` of `loadSettings`. Expected: pass.
- [ ] Step 3: Test `test_a_first_load_that_fails_early_keeps_its_own_error`: `start` with the optional `inflection`, for which NVDA has no spec and nothing is stored, raises `KeyError("inflection")`. Expected: fails with `AttributeError: _uwv`.
- [ ] Step 4: Add `_uwv = False`; correct the docstring of `refreshLanguageDetection` (also called when NVDA loads settings). Expected: pass.
- [ ] Step 5: `PY -m pytest -q tests/test_profile_voice_writes.py tests/test_worldvoice_pipeline_settings.py tests/test_driver_ui_hooks.py`: pass (+3). Commit.

### Task 2: Configuration events

**Files:** Modify `addon/synthDrivers/WorldVoice/pipeline/scope.py`, `addon/globalPlugins/WorldVoice/__init__.py`, `tests/ui_harness.py` (`load_global_plugin`), `tests/test_pipeline_scope.py`, `tests/test_global_plugin_menu.py`.

**Interfaces:** Produces `PipelineScope.resync() -> None`; `GlobalPlugin._onProfileSwitch()`, `_onConfigReset()`, `_repatchSayAll()`, `_terminated: bool`. The harness gives `env.config.post_configProfileSwitch` and `.post_configReset`, which are NVDA's own `extensionPoints.Action`, so weak references and argument matching are real.

- [ ] Step 1: Tests in `test_pipeline_scope.py`: `test_resync_follows_the_active_configuration` (settings change without a notification, "WorldVoice"→"all"→"WorldVoice": calls `["register"]`, then `["register", "unregister"]`); `test_resync_changes_nothing_while_worldvoice_runs`. Expected: `AttributeError: resync`.
- [ ] Step 2: Add `resync`. Expected: pass.
- [ ] Step 3: Tests in `test_global_plugin_menu.py`:
  - `test_a_profile_switch_resyncs_the_pipeline_scope`: `notify(prevConf={})` gives `[("resync",)]`.
  - `test_a_reset_resyncs_at_once_and_patches_say_all_later[True, False]`: `notify(factoryDefaults=...)` gives `[("resync",), ("queue", "event queue", plugin._repatchSayAll)]` and no patch; running the queued function gives `("patch",)`.
  - `test_a_patch_queued_before_the_plugin_ended_does_nothing`.
  - `test_terminating_unregisters_the_configuration_events`: no handler left in either action.
  - `test_secure_mode_follows_the_configuration_too`: both are registered with `secure=True`.
  Expected: fail, nothing is registered.
- [ ] Step 4: Implement as §2.3 point 3: register before the secure-mode return; `terminate` sets the flag and unregisters first. Expected: pass.
- [ ] Step 5: `PY -m pytest -q tests/test_pipeline_scope.py tests/test_global_plugin_menu.py`: pass (+8). Commit.

### Task 3: A failing stage is skipped

**Files:** Modify `addon/synthDrivers/WorldVoice/pipeline/registry.py` (`_stage_handler`; the docstring of `_LogWriter`, whose reason changes), `tests/test_pipeline_stages.py`.

**Interfaces:** `_stage_handler(log_key, fn, switches)` keeps its signature; every handler returns a list. The log message is `"WorldVoice: pipeline stage %s failed and was skipped"` with `fn.__name__` and `exc_info=True`.

- [ ] Step 1: Tests; handlers run in a loop with the `try/except` of `Filter.apply`:
  - `test_a_failing_stage_is_skipped[<stage>-<before|after first item>-<worldvoice|other>]` (9 × 2 × 2): the result equals the chain without that stage. The input and settings give every changing stage something to do.
  - `test_a_failing_stage_is_logged_once_per_outage`: two failures, a success, a failure: 2 log entries that name the function and carry `exc_info`.
  - `test_unreadable_settings_leave_the_text_as_it_was`: `effective` raises; a one-pass input comes back as a list.
  - In `test_a_failing_log_write_…`: the comment gives the new reason; its assertions stay.
  Expected: the `worldvoice` cases fail with an empty result; most `other` cases pass already, because there each handler returns a list (§6).
- [ ] Step 2: Implement §6 points 1 to 3. Expected: pass.
- [ ] Step 3: `PY -m pytest -q tests/test_pipeline_stages.py tests/test_worldvoice_speak.py` and every `tests/test_pipeline_*.py`: pass (+38). Commit.

### Task 4: Spelling through both names

**Files:** Modify `addon/synthDrivers/WorldVoice/__init__.py`, `tests/test_worldvoice_lifecycle.py`, `tests/test_spelling_and_context.py`.

**Interfaces:** `speech.speakSpelling` and `speech.speech.speakSpelling` are the same bound `patchedSpeakSpelling`; the one teardown step "spelling function restore" restores both.

- [ ] Step 1: Tests:
  - `test_a_running_driver_replaces_the_panel_and_spelling_until_it_ends` and `test_failed_synth_construction_…` also check the package name.
  - `test_a_package_spelling_function_of_another_add_on_is_left_alone`: the foreign object stays, while running and after the end.
  - `test_a_package_that_refuses_the_spelling_patch_leaves_nothing_patched`: setting the package name raises; `speech.speech` has its original again.
  - `test_empty_text_reaches_nvda_once["", None]`: with both options on, exactly one call `((text, "fr", False), {"priority": 1})`. The stub detector yields nothing for `""` and raises for `None`, as the real one does.
  - `test_a_text_of_blanks_is_still_spelled_once`: the real `LanguageDetector.process_for_spelling`, `" "`.
  Expected: the package name is unpatched; `""` gives no call; `None` raises `TypeError`. The last one passes (a guard).
- [ ] Step 2: Implement §7: register the restore of the first patch before the second; patch the package name only if it is the original object; empty text goes to `_realSpellingFunc`. Expected: pass.
- [ ] Step 3: `PY -m pytest -q tests/test_worldvoice_lifecycle.py tests/test_spelling_and_context.py`: pass (+5). Commit.

### Task 5: Secure mode, and `.pyc` files

**Files:** Modify `addon/globalPlugins/WorldVoice/__init__.py`, `tests/ui_harness.py`, `tests/test_global_plugin_menu.py`, `buildVars.py`; Create `tests/test_addon_bundle.py`.

**Interfaces:** The harness gives `gui.blockAction` with NVDA's own `when` over a stub `Context.SECURE_MODE`, and `ui.delayedMessage` recorded like `ui.message`.

- [ ] Step 1: Test `test_secure_mode_blocks_the_scripts[popupSpeechSettingsDialog, switchLogRecord]`, the log both off and on for the second (3 cases): nothing scheduled, no dialog, the log unchanged, only `("message", "Action unavailable in secure context")`. The existing script tests cover normal mode. Expected: fail, the action is scheduled.
- [ ] Step 2: `@gui.blockAction.when(gui.blockAction.Context.SECURE_MODE)` under `@script` on both. Expected: pass. Commit.
- [ ] Step 3: Test `test_the_package_leaves_out_compiled_python_files`: the real `createAddonBundleFromPath` with `excludedFiles` read from `buildVars.py`; `a.py`, `pkg/b.py` and `manifest.ini` are kept, `a.pyc` and `pkg/sub/__pycache__/b.cpython-311.pyc` are not. Expected: fail, both `.pyc` are in the package.
- [ ] Step 4: `excludedFiles: list[str] = ["*.pyc"]` with a one-line comment. Expected: pass.
- [ ] Step 5: If scons runs here, build a package under a new name in a scratch clone with a planted `.pyc`: no `.pyc` in the list. Commit (+4 in this task).

**End of batch 1:** full suite in one process: 3030 passed, 2 skipped (2972 + 3 + 8 + 38 + 5 + 4). `prek run --files <changed>`, `git diff --check master`, the two protected-path commands of DEVELOPMENT_WORKFLOW.md §7 (no output). Stop and report.

---

## Batch 2

### Task 6: Speech Engine panel

**Files:** Modify `addon/globalPlugins/WorldVoice/panels/engine.py`, `tests/test_settings_panels.py`, `tests/test_settings_panel_save.py`.

**Interfaces:** Produces `_storedEngines() -> set[str]` (replaces `previousActiveEngine`), `_restart: bool = False`, `postSave() -> None`.

- [ ] Step 1: Tests in `test_settings_panels.py`, each driving `isValid`, `onSave`, `postSave` as NVDA does:
  - Apply with "No", then OK: asked once, flags stored, nothing queued.
  - Then untick and Apply: asked, `False` stored.
  - "Yes": after `onSave` nothing is saved or queued; `postSave` saves the configuration, then queues one restart; a second `postSave` does nothing.
  - "Yes", then another panel's `onSave` fails (no `postSave`): the next successful save restarts.
  - "Yes", validation blocked, untick, OK: no restart.
  - A hidden enabled engine: not asked again after Apply, flag kept.
  - `previousActiveEngine` in both files becomes `_storedEngines()` or the stored section; a failed flag write leaves `_restart` False.
  Expected: fail (asked twice; the flag stays enabled; the restart is queued by `onSave`).
- [ ] Step 2: Implement §4. Expected: pass. Commit.

### Task 7: Unicode Detection panel

**Files:** Modify `addon/globalPlugins/WorldVoice/panels/detection.py`, `tests/test_unicode_panel.py` (the stub manager gets `catalog.readable_name`).

**Interfaces:** `_addScriptChoice` keeps its signature and return value `(choice, locales)`.

- [ ] Step 1: Tests: a stored language that is not offered appears in sorted position under `catalog.readable_name(locale)` and is selected; saving with only the timing changed keeps it and reports only `timing`; choosing another language stores that one; with no language offered the choice stays empty, disabled and unsaved. `test_stored_language_not_offered_selects_the_first` is replaced, and the comment in `test_saving_follow_keeps_an_unknown_stored_mode` corrected (an unknown timing is still rewritten). Expected: fail, entry 0 is selected.
- [ ] Step 2: Implement §9. Expected: pass. Commit.

### Task 8: Speech Role panel: reload

**Files:** Modify `addon/globalPlugins/WorldVoice/panels/role.py`, `tests/ui_harness.py` if the fake panel needs `IsShown`, `tests/test_role_panel_ui.py`.

**Interfaces:** Produces `_edited: bool`; `_isCurrent() -> bool`; `_reload() -> bool` (False when there is no WorldVoice or the reload failed; the panel is then emptied and disabled); `_presenter` is None while closed. `makeSettings` builds the controls once; `_reload` fills them.

- [ ] Step 1: Tests: with a new manager `_reload` closes the old presenter before it makes the new one, keeps the selected locale and shows the new values, voices and three options; a locale that is gone selects the first, no locale at all gives empty lists; `_edited` becomes True for voice, variant, the four sliders, rate boost and the three options, and stays False for a locale; it is False after a save, a discard and a reload; a failing reload is logged and leaves the panel emptied; `onDiscard`, `postInit` and `_onDestroy` accept a closed presenter; focus moves to "Locale Name" before the controls are filled if the panel is shown, else not at all. Expected: fail.
- [ ] Step 2: Implement "State", "Reload" and "Focus" of §10.2. Expected: pass. Commit.

### Task 9: Speech Role panel: messages and save

**Files:** Modify `addon/globalPlugins/WorldVoice/panels/role.py`, `addon/globalPlugins/WorldVoice/utils.py`, `tests/test_role_panel_ui.py`, `tests/test_guard_errors.py`.

**Interfaces:** Consumes Task 8. Produces `reportError(error, extra: str | None = None)`; `gotErrorCallback` is gone.

- [ ] Step 1: Tests: each row of the table in §10.2, with exactly one message box or none, its text, the caption "WorldVoice Setting Dialog - Error", and the action not carried out; the three cases of `onSave`; the second OK after a rebuild succeeds; Cancel after another synthesizer took over raises nothing. They replace `test_a_failing_handler_reports_the_error_and_reopens_the_dialog`. Expected: fail.
- [ ] Step 2: Implement "Handlers" and "`onSave`" of §10.2 with the new string and its Translators comment from §11. Expected: pass. Commit.

### Task 10: Strings and documents

**Files:** Modify `addon/locale/zh_TW/LC_MESSAGES/nvda.po`, `addon/doc/zh_TW/readme.md`.

- [ ] Step 1: `scons pot` (the `.pot` is not committed); add the zh_TW entry of §11. `msgfmt --check` reports nothing; `PY -m pytest -q tests/test_translator_comments.py` passes.
- [ ] Step 2: Add the four update notes of §11 to the existing section "WorldVoice 7.2 更新" of the zh_TW readme, in the form of the other entries there. 7.2 is not tagged yet (decided by the orchestrator).
- [ ] Step 3: Commit.

**End of batch 2:** the same checks as after batch 1; the difference in passed tests is accounted for. Stop and report, with the manual checks of §12 listed as not done.
