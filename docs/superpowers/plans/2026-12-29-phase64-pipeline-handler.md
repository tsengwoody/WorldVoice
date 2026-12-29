# Phase 64: One Handler for the Speech Pipeline, Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans.
> WorldVoice normal flow: one implementer runs every task in order; the
> orchestrator dispatches the final Fable 5.2 (xhigh effort) review (DEVELOPMENT_WORKFLOW.md §3.3).

**Goal:** Run the nine pipeline stages in one handler of NVDA's speech filter, with one reading of the settings per utterance, keep language detection registered while WorldVoice runs, and raise the minimum NVDA version to 2024.2.

**Architecture:** `pipeline/registry.py` keeps its stage table. `pipeline_filter` reads the context and settings once and hands them to `run_stages`, the loop. The driver registers one bound method for detection when it is constructed, and that method decides at each call. The change events of the detection settings, left without a listener, go.

**Tech Stack:** Python 3.11 syntax (NVDA 2024.2), pytest over NVDA's own `Filter` and `AggregatedSection` run from `ref/nvda`, ruff 0.16.3 through prek 0.4.14, mutmut.

**Spec:** `docs/superpowers/specs/2026-12-29-phase64-pipeline-handler-design.md`. Section numbers below are the spec's. Its task numbers are used here; task 0 is §15.

## Global Constraints

- Output, CSV rows and log lines stay equal to those of the base `d8501259`, but for D1 (order of detection) and D2 (one entry when the settings cannot be read).
- One stage that fails is skipped alone and named in the log; another synthesizer gets only plain breaks; the original text is spoken if the settings cannot be read; `speech_viewer` keeps its row and switch; nothing is cached between utterances.
- Product code uses only NVDA names that exist in 2024.2. Tabs, 110 columns, ruff `0.16.3`.
- Never edit `driver/<Engine>/driver/`, `driver/sonic/` or `unicodeScripts/*_data.py`. No engine package, name of `docs/engine-interface.md`, stored setting or string changes; each engine stays installable alone.
- `buildVars.py`: only `addon_minimumNVDAVersion`. One readme line, in the section "WorldVoice 7.2 更新" of `addon/doc/zh_TW/readme.md`.
- Comments and docs: plain English, what the code does now and why.
- Nothing in files or messages names contents of the private engine repository.
- git: this worktree only; explicit paths; `git diff --cached --stat` before each commit; `<type>: <summary>` with the reason in the body; no trailer; `TZ=UTC0`; hooks run; no push, merge or stash; never stage `ref`. Files below `docs/` need `git add -f`.
- At most 3 test processes; none while less than 3 GB of memory is available.

`W/` is `addon/synthDrivers/WorldVoice/`, `G/` is `addon/globalPlugins/WorldVoice/`. "The suite" is all of `tests/`.
Baseline on Linux at `d8501259`: 3329 passed, 1 skipped (Windows only). The engine tests against this worktree: 743 passed.

## Review Focus

1. **Scope "all" with OneCore or eSpeak while a stage fails:** the rest of the utterance is still spoken, so every pause is a plain `BreakCommand`. Task 2 (`test_a_failing_stage_leaves_another_synth_only_plain_breaks`).
2. **The configuration cannot be read for some utterances:** the text is spoken as NVDA sent it, the log has one entry per outage, and a stage that fails right afterwards is still named. Task 2 (`test_unreadable_settings_are_logged_once_per_outage`).
3. **A setting changed in the settings ring or by a profile switch:** the very next utterance uses it. Task 2 (`test_one_utterance_reads_the_context_and_settings_once`, its second utterance).
4. **Something is spoken after NVDA has switched the profile and before the synthesizer reloads its settings:** language detection runs exactly once. Task 3 (`test_detection_runs_once_before_the_synth_learns_of_a_switch`).
5. **WorldVoice cannot start and NVDA falls back to another synthesizer:** none of its filters stays behind. Task 3 (`test_a_construction_that_fails_later_removes_the_detection_filter`).

---

### Task 0: Minimum NVDA version 2024.2 (§15)

**Files:**
- Modify: `buildVars.py:39`, `pyproject.toml:135`, `G/__init__.py:161`, `addon/doc/zh_TW/readme.md`
- Test: `tests/nvda_releases.py`, `tests/test_nvda_release_names.py`, `tests/test_sapi5_old_nvda.py`, `tests/test_nvda_ready.py`, `tests/test_nvda_settings_copy.py`, `tests/test_pipeline_log.py`, `tests/ui_harness.py`

**Interfaces:**
- Produces: `nvda_releases.nvda_file(version: str, path: str) -> str | None`, the text of a file of NVDA's `source/` in a release or the working tree, `None` when it has none; `nvda_releases.binds(version: str, module: str, name: str | None) -> bool`.

- [ ] **Step 1: Write the failing guard** `test_the_oldest_release_has_every_nvda_name_imported_at_load` in `test_nvda_release_names.py`: collect `(module, name)` of each absolute import outside functions in every `addon/**/*.py`, leave out the add-on's own packages, the standard library, `wx` and `configobj`; assert that `binds(RELEASES[0], module, name)` holds for all, reporting `file:line module.name`. Assert that the collection holds `("speech.extensions", "filter_speechSequence")` and `("gui.message", "displayDialogAsModal")`, so an empty collection cannot pass.
- [ ] **Step 2: Run it.** Expected: FAIL, naming `speech.extensions.filter_speechSequence` for `W/__init__.py` and `W/pipeline/registry.py` and nothing else.
- [ ] **Step 3:** `addon_minimumNVDAVersion="2024.2"`; `RELEASES` starts at "2024.2"; `FIRST_COMPLETE` for Espeak and OneCore, the first row of `test_sapi5_names_missing_before_2025_3_are_exact`, and the version of `test_sapi5_imports_and_uses_nvdas_driver_without_audio_stream_class` become 2024.2; `SAPI5_RELEASES` leaves out "2026.2" and, instead of "2024.2", the releases whose `sapi5.py` equals the one before.
- [ ] **Step 4:** Correct the comments that name 2024.1, after checking each in the source of `release-2024.2` (`ExecAndPump`, `displayDialogAsModal`, the fingerprint of `_updateValueForControl`, Python 3.11).
- [ ] **Step 5:** Run `test_nvda_release_names.py test_sapi5_old_nvda.py test_nvda_ready.py test_nvda_settings_copy.py test_pipeline_log.py test_naming_layers.py` and the tests of the global plugin. Expected: all pass.
- [ ] **Step 6:** Run the scratch script over all 95 files against 2024.2, attributes of imported modules included. Expected: missing are only SAPI5 names its wrapper asks for before use.
- [ ] **Step 7:** Commit `fix: require NVDA 2024.2`; then the readme line as `docs:` in a commit of its own.

### Task 1: Tests through NVDA's filter (§9.2 item 1)

**Files:**
- Modify: `tests/nvda_stubs.py`, `tests/ui_harness.py`, `tests/pipeline_harness.py`
- Test: `tests/test_pipeline_stages.py`, `test_pipeline_filters.py`, `test_pipeline_number_edges.py`, `test_pipeline_nvda_ssml.py`, `test_pipeline_segment_pause.py`, `test_driver_ui_hooks.py`

**Interfaces:**
- Produces: `nvda_stubs.nvda_extension_points(monkeypatch, stubs)`, still importable from `ui_harness`; `pipeline_harness.registered_pipeline(monkeypatch, module, stages=None)`, which puts one of NVDA's own `Filter` in place of `registry.filter_speechSequence`, replaces `registry.STAGES` when *stages* is given, calls `register_stages()` and returns the filter.

- [ ] **Step 1:** Move `nvda_extension_points`; add `registered_pipeline`.
- [ ] **Step 2:** Replace every loop over `stage.handler` with `registered_pipeline(...).apply(sequence)`; expected values stay. `test_register_puts_stages_first_in_order_and_unregister_removes_them` stays for Task 2; `test_stage_handlers_bind_like_nvda_filter_dispatch` goes, as NVDA's `Filter` binds in every one of these tests. The fixture of `test_driver_ui_hooks.py` reads the pipeline's handlers from the filter.
- [ ] **Step 3:** Run the six files. Expected: all pass, on the unchanged product code. Break the product once (reverse the order of registration) to see the tests fail.
- [ ] **Step 4:** Commit `test: run the pipeline tests through NVDA's filter`.

### Task 2: One handler (§5.1, §5.2, §6)

**Files:**
- Modify: `W/pipeline/registry.py`
- Test: `tests/test_pipeline_stages.py`, `tests/pipeline_harness.py` (docstring)

**Interfaces:**
- Consumes: `registered_pipeline`.
- Produces: `_Outage.begins() -> bool`, `_Outage.ends() -> None`; `Stage.switches`, `Stage.outage`, no `Stage.handler`; `run_stages(speech_sequence, settings, ctx, stages) -> list[SpeechCmd]`; `pipeline_filter(speech_sequence) -> list[SpeechCmd]`; `register_stages()`, `unregister_stages()` unchanged in name. `order_move_to_start_register` and `_stage_handler` go.

- [ ] **Step 1: Write the failing tests:**
  - `test_one_handler_in_front_of_another_add_ons` (replaces the register test): after a foreign `register` and `register_stages()`, `list(filter.handlers) == [registry.pipeline_filter, other]`; after `unregister_stages()`, `[other]`; the dictionary step is installed and uninstalled once.
  - `test_one_utterance_reads_the_context_and_settings_once[worldvoice|other]`: `current_context` once, `effective` once with `ctx.supports_roles`; nine recording stages got the same two objects; the second utterance reads again and passes the new objects.
  - `test_unreadable_settings_are_logged_once_per_outage[settings|context]`: output equals input, one entry "WorldVoice: the speech pipeline could not read its settings and was skipped" with `exc_info=True` for two utterances, a second entry after a success; a stage failing right after the outage is logged by name.
- [ ] **Step 2:** Run them. Expected: FAIL (nine handlers; nine reads; nine entries).
- [ ] **Step 3:** Implement as in §5.1 and §5.2. The `log.error(..., exc_info=True)` calls stay inside their `except` blocks.
- [ ] **Step 4:** `test_a_failing_stage_leaves_another_synth_only_plain_breaks` (all nine stages; passes before and after, as D3 keeps it). Prove it by making the breaks plain only after the loop: Expected: FAIL.
- [ ] **Step 5:** Run the six files of Task 1 and `test_pipeline_scope.py test_pipeline_log.py test_hygiene_guards.py test_confspec*.py`. Expected: all pass, with the tests rewritten in Task 1 untouched (`git diff` of the five other files is empty).
- [ ] **Step 6:** The comparison (§9.1), old code from a scratch clone at `d8501259`: two seeds, then the five deliberate errors. Expected: all equal; each error found. Record in the ledger.
- [ ] **Step 7:** Commit `refactor: run the pipeline stages in one filter handler`.

### Task 3: Detection registered while WorldVoice runs (§5.3, §7)

**Files:**
- Modify: `W/__init__.py`, `W/pipeline/registry.py` (`listable` goes)
- Test: `tests/test_driver_ui_hooks.py`, `test_profile_voice_writes.py`, `test_worldvoice_lifecycle.py`, `test_worldvoice_pipeline_settings.py`, `test_worldvoice_speak.py`, `test_runtime_composition.py`, `test_unicode_panel.py`

**Interfaces:**
- Produces: `SynthDriver._detectBeforeNvda(self, speechSequence)`; `_detectLanguages(self, speechSequence) -> list`. `refreshLanguageDetection`, `_onDetectionSettings`, `addDetectedLanguageCommands` and the teardown step "detection settings unsubscribe" go.

- [ ] **Step 1: Write the failing tests:**
  - `test_detection_runs_once_before_the_synth_learns_of_a_switch[after-before|before-after]` in `test_profile_voice_writes.py`: `env.conf.activate("word")` without `loadSettings`, then `env.detections() == 1`.
  - `test_the_detection_filter_lives_from_construction_to_terminate[before|after]` in `test_worldvoice_lifecycle.py`: one `register` during construction, before "pipeline started", nothing while running, one `unregister` of the same handler in `terminate`.
  - `test_a_construction_that_fails_later_removes_the_detection_filter`: failure "pipeline"; registered and unregistered once.
  - `test_detection_before_nvda_reads_uwv_and_the_timing_at_each_call` in `test_driver_ui_hooks.py`: the four combinations in turn on one driver; the sequence object itself comes back unless both hold.
  - `test_without_uwv_the_detection_filter_changes_nothing`: the object itself comes back and `"_uwv" not in vars(synth)`.
- [ ] **Step 2:** Run them. Expected: FAIL (two or no detections; no `register` call; no `_detectBeforeNvda`).
- [ ] **Step 3:** Implement as in §5.3; the cleanup is added to the teardown before the filter is registered. Replace or remove the tests §10 names.
- [ ] **Step 4:** Run the seven files and `test_language_detector.py test_hygiene_guards.py`. Expected: all pass.
- [ ] **Step 5:** The detection comparison (§9.1), both drivers through NVDA's `Filter` and `loadSettings`: three seeds of 6,000 steps. Expected: equal, one detection per utterance when `uwv` is on, none when off; two deliberate errors found.
- [ ] **Step 6:** Commit `refactor: keep the detection filter registered while WorldVoice runs`.

### Task 4: The change events of the detection settings go (§5.5, D5)

**Files:**
- Modify: `W/languageDetection/settings.py`, `G/panels/detection.py:147`
- Test: `tests/test_detection_settings.py`, `tests/test_unicode_panel.py`

**Interfaces:**
- Produces: `DetectionSettingsService` with `get` and `update` only.

- [ ] **Step 1:** Change the tests: what was notified becomes which keys were written; the two listener tests go. Run them on the present code. Expected: pass, as the writes do not change.
- [ ] **Step 2:** Remove `subscribe`, `unsubscribe`, `DetectionListener` and the notification; correct the panel's comment. Run the two files and `test_hygiene_guards.py`. Expected: pass.
- [ ] **Step 3:** Commit `refactor: drop the unused change events of the detection settings`.

### Task 5: Verification

- [ ] **Step 1:** Comments and docs that still speak of nine handlers or of refreshing detection: `grep -rniE "stage handler|handlers|listable|refreshLanguage" addon tests docs/*.md`; correct them (`docs:` or `test:` commit when there are any).
- [ ] **Step 2:** mutmut on `registry.py`; manual mutations of `_detectBeforeNvda` and its registration, as `W/__init__.py` is not in the mutmut list. Record survivors with reasons; kill those that matter.
- [ ] **Step 3:** Both comparisons on the final code with new seeds.
- [ ] **Step 4:** The suite. Expected: 0 failed, 1 skipped; the passed count explained against 3329. The engine tests: 743 passed. `prek run --files` on the changed files: Passed. `git diff --check` and the protected paths of §7: no output.
