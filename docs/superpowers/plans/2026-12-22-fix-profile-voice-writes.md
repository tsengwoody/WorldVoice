# Profile Voice Writes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans.
> WorldVoice normal flow: one implementer runs every task in order; the
> orchestrator dispatches the final Opus 5.6 (max effort) review (DEVELOPMENT_WORKFLOW.md §3.3).

**Goal:** A configuration profile stores only the voice parameters and speech roles that were changed in it; everything else follows the normal configuration.

**Architecture:** The role repository writes per locale. The settings store knows which values are unsaved and hands only those to the voice repository, which never writes on load. The synth rereads every loaded voice before NVDA applies a configuration, and saves nothing while loading.

**Tech Stack:** Python 3 (NVDA add-on, tabs, ruff `==0.16.3`), pytest + Hypothesis, prek 0.4.14.

**Spec:** `docs/superpowers/specs/2026-12-22-fix-profile-voice-writes-design.md` (§ numbers below refer to it).

## Global Constraints

- Baseline `master` `2427bf6`: 3795 passed, 0 skipped. Full run only with `python3 /tmp/claude-0/s/832529589680/scratchpad/tools/fulltest.py /workspace/WorldVoice-profile-voice-writes` (`FULL` below); targeted pytest runs are direct, with `-q -p no:cacheprovider`.
- A removed role is `{"voice": ""}`. No confspec, key or string change. No migration.
- Existing tests change only where they assert stored keys no longer written, or the old reload order; the reason goes into the commit message.
- Never edit `driver/*/driver/*`, `driver/sonic/`, `unicodeScripts/script_data.py`, `unicodeScripts/unspaced_common_data.py`; engine drivers stay independently installable; no Neural.
- Comments state current behaviour and its reason; documents are cited by file name; no bare decision codes, branch names or dates.
- Git: explicit paths, `git diff --cached --stat` before each commit; English `<type>: <summary>` plus a why-body; no `Co-Authored-By`; never `--no-verify`; no `git stash`, push or merge; never stage `ref`; new files under `docs/` need `git add -f`.

## Review Focus

1. **Two profiles after another without the normal configuration between them** (Word → Excel by Alt+Tab): Excel must not receive Word's values. Task 4, `test_switching_writes_no_voice_parameter` (property over random profile sequences).
2. **The profile uses another synthesizer:** WorldVoice ends after the configuration changed; the new profile and the normal configuration stay as they were. Task 3, `test_ending_the_synth_after_a_switch_writes_nothing`.
3. **Cancel in the Voice panel inside a profile, with parameter consistency on:** every voice gets its old value back, stored too. Task 4, `test_cancel_restores_the_values_tried_in_the_voice_panel`.
4. **Parameter consistency on in one configuration and off in the other:** variants and other voices' values do not cross. Task 4, the property test draws the flag per profile.
5. **A role removed in a profile, then the main locale follows another main voice:** the removed role stays removed, the main locale's is written. Task 1, `test_a_role_removed_in_a_profile_stays_removed_there`.

---

### Task 1: Roles are written per locale (A, B)

**Files:**
- Create: `tests/nvda_profiles.py`, `tests/test_profile_voice_writes.py`
- Modify: `addon/synthDrivers/WorldVoice/voices/roles.py`
- Test: `tests/test_role_repository.py`, `tests/test_role_presenter.py`, `tests/test_voice_manager_roles.py`, `tests/test_runtime_composition.py`

**Interfaces:**
- Produces: `nvda_profiles.ProfiledConf(base: dict, **profiles: dict)` with `activate(*names)` (none = normal configuration only), `conf` (reads the current root like `config.conf`), `profiles: dict[str, dict]`, `base`, `dirty: set[str]`; NVDA's real `AggregatedSection` from `ref/nvda`, skipping if absent. `nvda_profiles.nvda_load_settings(change_voice, conf)` returns NVDA's own `SynthDriver.loadSettings`.
- Produces: `ConfigRoleRepository.save(assignments)` unchanged in signature.

- [ ] **Step 1: Harness and failing tests** in `tests/test_profile_voice_writes.py` (real manager from the `composition` fixture, one engine `VE` with voices `a` en, `b` zh; base roles `en=VE:a`, `ja=VE:b`)

```python
test_a_profile_with_its_own_main_voice_gets_only_the_main_locales_role
	# main voice VE:b set while Word is active
	word["WorldVoice"]["role"] == {"zh": {"voice": "VE:b"}}
	# ja changed to VE:a in the normal configuration, Word active again
	roles.voice_for("ja") == "VE:a"
test_a_role_removed_in_a_profile_stays_removed_there
	word["WorldVoice"]["role"]["ja"] == {"voice": ""}; roles.voice_for("ja") is None
	# after main voice VE:b in Word, still None; after activate(): "VE:b"
test_saving_the_same_roles_writes_nothing      # conf.dirty == set(), word == {}
test_a_legacy_full_locale_role_is_emptied_in_a_profile
	# base zh_TW=VE:a, zh=VE:b; Word: assign("zh", "VE:a") -> word role {"zh": .., "zh_TW": {"voice": ""}}
```

- [ ] **Step 2: Red.** `python3 -m pytest -q -p no:cacheprovider tests/test_profile_voice_writes.py` → 4 failed, on the role assertions (not on the harness).
- [ ] **Step 3: Implement `save`** per §3.1; scalars stay and win.
- [ ] **Step 4: Update the existing tests** that expect a removed or legacy key to be absent: they now expect `{"voice": ""}` for a key that was stored. The property test's model: a stored section not saved, or under a full locale, becomes `{"voice": ""}`; a full-locale key never stored stays absent; scalars unchanged.
- [ ] **Step 5: Green** on the five test files; commit `fix: write only the speech roles that changed`.

### Task 2: Loading a voice writes nothing (C)

**Files:**
- Modify: `addon/synthDrivers/WorldVoice/voices/settingsRepository.py`
- Test: `tests/test_voice_settings_repository.py`, `tests/test_profile_voice_writes.py`, `tests/test_role_presenter.py`, `tests/test_runtime_composition.py`

**Interfaces:**
- Produces: `ConfigVoiceSettingsRepository.save(spec, values)` accepts any subset of the six parameters (plus ignored names such as `waitfactor`).

- [ ] **Step 1: Failing tests**

```python
test_a_voice_first_used_in_a_profile_follows_the_normal_configuration
	# resolve VE:b in Word: "voices" not in word.get("WorldVoice", {}); rate 80 stored in base -> Word loads 80
test_load_writes_nothing                        # conf voices == {} after load
test_save_stores_only_the_given_parameters      # save(spec, {"rate": "72", "waitfactor": 8}) -> {"rate": 72}
test_save_skips_a_default_nobody_stored         # save(spec, DEFAULTS) -> "Fake:a" not in voices
test_save_stores_a_default_over_a_stored_value  # {"rate": "80"}, save rate=50 -> {"rate": 50}
test_the_confspec_states_the_bounds_load_uses   # monkeypatch-free: VOICE_CONFSPEC["rate"] == f"integer(default=50,min={_INT_MIN},max={_INT_MAX})"
```

- [ ] **Step 2: Red** (the bounds test passes already; it pins the text while the duplicate goes).
- [ ] **Step 3: Implement** per §3.2; convert every given value before the first write.
- [ ] **Step 4: Update existing tests** that expect all six keys: only changed keys are stored.
- [ ] **Step 5: Green**; commit `fix: load a voice without storing its defaults`.

### Task 3: Commit only unsaved values (D's second half, E)

**Files:**
- Modify: `addon/synthDrivers/WorldVoice/runtime/voiceSettings.py`
- Test: `tests/test_runtime_settings_store.py`, `tests/test_profile_voice_writes.py`; `tests/runtime_harness.py` (`MemoryRepository.save` merges, as the real one does)

**Interfaces:**
- Produces: `VoiceState.unsaved() -> dict[str, SettingValue]`, `VoiceState.mark_saved(values: Mapping | None = None) -> None` (also moves the cancel baseline); `VoiceSettingsStore.commit(key, *, everything: bool = False)`; `VoiceSettingsStore.mark_saved(key)`; `VoiceEditSession.apply(*, everything: bool = False)`.

- [ ] **Step 1: Failing tests**

```python
test_commit_saves_only_the_values_changed_since_the_last_save   # saves[-1] == ("Fake:a", {"rate": 72}); a second commit saves {}
test_a_failed_save_is_saved_by_the_next_commit
test_a_value_pending_before_an_edit_is_still_saved_by_apply      # begin_edit() moves only the cancel baseline
test_commit_everything_saves_the_inherited_values_too
test_ending_the_synth_after_a_switch_writes_nothing              # parametrized normal->profile and profile->normal; both dicts unchanged
```

- [ ] **Step 2: Red. Step 3: Implement. Step 4: Green**, then commit `fix: save only the voice parameters that changed`.

### Task 4: Reread every voice before NVDA applies a configuration (D, F)

**Files:**
- Modify: `addon/synthDrivers/WorldVoice/voices/manager.py`, `addon/synthDrivers/WorldVoice/__init__.py`
- Test: `tests/test_profile_voice_writes.py`, `tests/test_runtime_composition.py`, `tests/test_worldvoice_pipeline_settings.py`

**Interfaces:**
- Consumes: `VoiceSettingsStore.mark_saved(key)` (Task 3), `ProfiledConf`, `nvda_load_settings` (Task 1).
- Produces: `VoiceManager.reload()` (every loaded voice, the main one first), `VoiceManager.adopt_loaded_parameters() -> None`; `SynthDriver.loadSettings(self, onlyChanged=False)`.

- [ ] **Step 1: Failing tests**, driving the real `SynthDriver` over NVDA's own `loadSettings`:

```python
test_a_voice_loaded_but_not_used_follows_the_profile             # VE:b 50 / Word 80 -> snapshot 80 after the switch, 50 after switching back
test_switching_between_profiles_keeps_no_value_of_the_previous_one
	# Word: speech pitch 60, voices VE:a pitch 60; Excel: speech rate 70 -> Excel's voices section absent
test_the_main_voice_speaks_with_nvdas_value_without_storing_it   # §3.3 example: 60, then 50; word unchanged
test_parameter_consistency_follows_the_main_voice_without_storing_it
test_cancel_restores_the_values_tried_in_the_voice_panel         # consistency off and on
test_a_change_after_a_switch_stores_only_that_parameter
test_switching_writes_no_voice_parameter                         # Hypothesis, see Review Focus 1 and 4
```

The property draws stored voices, speech values and flags for the normal configuration and two profiles, and a sequence of activations. After each switch: no `voices` section changed; every parameter of the main voice equals the merged speech value; every other voice's equals the main voice's (flag on) or its own merged value (flag off); its variant equals its own merged value.

- [ ] **Step 2: Red. Step 3: Implement** per §3.3; `_inherited_parameters` returns `{}` for the main voice itself.
- [ ] **Step 4: Update** `test_load_settings_reapplies_waitfactor_without_writing_pipeline` (order: reload, NVDA, wait factor, adopt) and `test_reload_takes_the_main_voice_parameters_while_they_are_kept_consistent` (the main voice reloads its stored values; the others follow it).
- [ ] **Step 5: Green**, then `FULL`; commit `fix: reload every voice before NVDA applies a configuration`.

### Task 5: Speech Role panel (G, D4)

**Files:**
- Modify: `addon/globalPlugins/WorldVoice/rolePresenter.py`
- Test: `tests/test_role_presenter.py`

**Interfaces:**
- Consumes: `VoiceEditSession.apply(everything=...)` (Task 3).

- [ ] **Step 1: Failing tests**

```python
test_turning_parameter_consistency_off_stores_the_values_the_voices_have
	# saved flag on, late voice inherited rate 72, never stored; untick, apply -> its stored rate == 72
test_apply_leaves_parameters_the_main_engine_lacks_out_of_nvdas_section
	# capabilities {"rate", "pitch", "volume"}: no "inflection" / "rateBoost" key; with both: both present
```

The fixture gains `get_voice_capabilities`, which the presenter now asks for on apply.

- [ ] **Step 2: Red. Step 3: Implement. Step 4: Green**, commit `fix: keep the Speech Role panel from storing unchanged parameters`.

### Task 6: Documentation and verification

- [ ] **Step 1:** one entry in 「下一版更新」 of `addon/doc/zh_TW/readme.md`.
- [ ] **Step 2:** strike through and correct the statements listed in §8, marked "Corrected by `fix/profile-voice-writes`".
- [ ] **Step 3:** hand-made mutants of the changed functions on a scratch copy; each must fail a test, or be recorded as equivalent.
- [ ] **Step 4:** `FULL` → 0 failed, 0 skipped, count = 3795 + the added tests; `prek run --all-files` all Passed; `git diff --check` and the protected-path checks silent. Commit `docs: describe how profiles store voice settings`.
