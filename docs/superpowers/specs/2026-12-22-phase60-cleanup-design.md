# Phase 60: detector names, unused code and the `generics` folder

Date: 2026-12-22.
Baseline: `master` `133c211`, 3934 passed, 0 skipped. Branch: `phase60-cleanup`, worktree `/workspace/WorldVoice-phase60`.
Flow: normal flow (`DEVELOPMENT_WORKFLOW.md` §3), with the proof for renames and moves of §3.2.
Source: `storage/refactor10.md` §4.1 (P60), §4.2 (P61), §4.3 (P62), §4.4.

Paths without a prefix are under `addon/synthDrivers/WorldVoice/`; line numbers are those of `133c211`. `ah:` is `ref/nvda/source/addonHandler/__init__.py`.

## 1. Decisions

| Item | Decision |
|---|---|
| U1: P60, P61 and P62 are one phase, in three groups of commits, with one final review of the whole branch | Decided by the user (2026-12-22) |
| U2: comments and docstrings describe current behaviour and its reason; a document is cited by file name; no bare decision codes, branch names or decision dates | Decided by the user (2026-12-22) |
| D1: the loop variable `base_language` of `stretch_targets` becomes `stretch_base` before the detector rename, so the renamed parameter is not shadowed (§3.1) | Decided by orchestrator with the recommended default; user may override before merge |
| D2: the test oracle `tests/detector_harness.py` `master_detection` is renamed with the detector, so the two confusing names are gone from the repository | as D1 |
| D3: `extraCapabilities` may still name `"variant"`; nothing reads it any more (§3.2) | as D1 |
| D4: the check `operation not in self._operations` of `admit_producer` stays, although only the removed `parent` argument could reach it (§3.2) | as D1 |

## 2. Goal and non-goals

Goal: code that is easier to change without mistakes. **NVDA users hear and see no difference**: no setting, string, stored key, log message or engine behaviour changes. No translation changes. Nothing for the readme.

Non-goals: P46 and P48 (not touched, not closed); the items `refactor10.md` §7 advises against; the test-only names it keeps (`SegmentOperation.is_valid`, `completion` of `VoiceClassAdapter`, `PipelineScope.registered`, `DEFAULT_PIPELINE_SETTINGS`); inner drivers; generated Unicode data; comments in `tests/` and `tools/`.

## 3. Changes

### 3.1 Group 1: names, the number stage, comments (P60)

1. **Detector names.** `cur_lang` holds the base language and `tmp_lang` the language of the run in progress (`languageDetection/detector.py:151-163`), while `_language_for_character` calls the same two values `base_language` and `current_language` (`:89`, passed in that order at `:285-291`). Rename them to the parameter names, everywhere they appear: `detector.py` and `tests/detector_harness.py:81-102`. In `stretch_targets` the loop already binds a local `base_language` (`:243`) after the last use of the parameter `cur_lang` (`:236`); D1 renames that local first.
2. **One `_is_spoken`.** "Text that is not blank" is written three times: `pipeline/numberStages.py:309-310`, `pipeline/punctuation.py:151-152` (nested), `pipeline/breaks.py:87` (inline). It moves to `pipeline/sequence.py`, which all three already import.
3. **`_NumberPauses`.** `inject_numbers` passes a tuple of three breaks or `None`, whose first element may be `None` too (`pipeline/numberStages.py:299-305`, unpacked at `:352`). A frozen dataclass names them: `edge` (between a number and the text next to it; `None` without groups), `gap` (in place of the whitespace between two numbers), `item_edge` (at the start or end of the number's item). No pauses at all stays `None`. Its property `between_numbers_only` names what `edge is None` means.
4. **Leftovers.** `number_re` of `_split_numbers_for_language` is never passed (`pipeline/numberStages.py:44`; its three callers at `:182`, `:315`, `:436` give one argument). `_split_by` has one caller (`pipeline/punctuation.py:25`, `:65`), which only maps its result; the loop moves into it.
5. **Comments.** A scan of the owned Python files under `addon/` (inner drivers and generated data left out) finds 114 comment and docstring lines that match a code, branch, date or phase pattern; about 100 are real, in 21 files. Each is rewritten to state the behaviour and reason. Two dates stay, as they are not decision dates: the version date in `voices/roles.py:20`, which says what old stored data holds, and the document name in `voices/engineFilter.py:3`.

### 3.2 Group 2: unused code (P61)

Rechecked by search in `addon/`, `ref/Neural`, `ref/IBM` and `ref/Aisound` (the plugins import only `synthDrivers.WorldVoice.driver`):

| Code | Users at the baseline |
|---|---|
| `TaskManager.cancel_current` (`runtime/scheduler.py:451-460`) | `tests/test_runtime_scheduler.py:532` |
| `still_wanted`, `token` and the `bool` result of `SegmentLifecycle.wait_idle` (`runtime/_segmentLifecycle.py:192-214`), and the lock-order text on them (`:18-20`) | tests; the one caller passes nothing and ignores the result (`runtime/segmentHost.py:218`) |
| `parent` of `admit_producer` (`runtime/_segmentLifecycle.py:351-363`) | tests; the one caller does not pass it (`runtime/segmentHost.py:298`) |
| the first of two reads of `stop_done` in `_run_owned` (`runtime/_segmentLifecycle.py:336`), overwritten at `:339` before any use | none |
| `get_engine_label`, `get_engine_default_enabled` (`engineRegistry/__init__.py:63-74`) | `tests/test_engine_registry.py:94-99`; the engine panel reads `EngineSpec` (`addon/globalPlugins/WorldVoice/panels/engine.py:41`) |
| `EngineCapabilities.supports_variants` (`runtime/models.py:90`, set at `bridge/engineAdapter.py:135`) | two test assertions |
| the alias `VoiceKey` (`runtime/models.py:7`) | none (`tests/test_naming_layers.py:538` has it in a sample source text) |
| the commented-out Aisound menu (`addon/globalPlugins/WorldVoice/__init__.py:60-62`) | none |
| `if item != ""` in `rolePresenter.variants` (`addon/globalPlugins/WorldVoice/rolePresenter.py:61`) | always true: the items are mappings (`voices/manager.py:178`), and the same expression reads `item["id"]` |

`wait_idle` keeps its meaning: wait until no operation owns the resource, woken by `notify_all` on release. Without `supports_variants`, the `"variant"` trait of `extraCapabilities` has no reader; the VE and Cerence wrappers keep naming it, and the comment at `driver/__init__.py:26-29` says so.

`admit_producer` keeps its last check. An operation leaves `_operations` only after admission closed or its work became invalid, so without `parent` the first condition refuses it already. Removing the check is a change of the hardest code in the repository for two lines; it stays as a guard.

### 3.3 Group 3: `generics/` and `sys.path` (P62)

`addon/generics/` holds one 35-line file. For it, importing the synth package puts the add-on root first on `sys.path` for the whole NVDA process (`__init__.py:70-73`), and the global plugin must import in a fixed order (`addon/globalPlugins/WorldVoice/__init__.py:12-19`).

1. `coreArchive.py` moves to `addon/globalPlugins/WorldVoice/`, unchanged, and is imported as `.coreArchive`. `addon/installTasks.py:17-19` keeps loading it by path.
2. The synth package no longer changes `sys.path`; its `os` and `sys` imports go, as nothing else there uses them.
3. `engineRegistry/discovery.py:110-117` adds an engine's import root to `sys.path`; for a bundled engine that is the same add-on root. A bundled engine is a subpackage of the already imported `synthDrivers.WorldVoice`, so it needs none: its `import_root` is `None` and `_get_internal_import_root` goes. Workspace engines keep theirs.
4. `buildVars.py:61-62` loses the two `generics` patterns; `addon/globalPlugins/*/*.py` (`:63`) covers the new place. The bundle itself holds every file under `addon/` (`site_scons/site_tools/NVDATool/addon.py:19-26`).

**Installing over an older version.** NVDA extracts the new version into its own `.pendingInstall` folder and runs `installTasks` from there while the old version is still loaded (`ah:544-554`). The file is loaded by path under a private module name, so an old `generics` or `globalPlugins.WorldVoice` in `sys.modules` is not used, and the plugin's `__init__` does not run. At the next start the old folder is removed as a whole and the new one renamed into its place (`ah:646-657`, `:675-701`), so no old `generics` folder stays.

### 3.4 Small items of `refactor10.md` §4.4

Only items whose files the groups change already:

- **Guard for `effective()`**: a test that every `*_wait_factor` field but the global one is 0 for another synthesizer (`pipeline/settings.py:379-390`), found by field name, so a new setting cannot be forgotten.
- **`__init__.py:356`** computes `global_wait_factor // 10` itself; it reads `global_factor_units` (`pipeline/settings.py:350-351`) instead.

Not done: the bounds in `voices/settingsRepository.py` are already single constants (`:10-11`, done in `fix/profile-voice-writes`); `voices/mainLocalePolicy.py` and `tests/pipeline_harness.py` are not changed by this phase.

## 4. Proof and tests

- **Comment commits:** the AST with docstrings removed is equal, and the comments tools read (`noqa`, `Translators:`, `isort:`, `pragma`, `type:`) are the same, in order.
- **Rename commits:** an ordered token comparison against an explicit `old=new` list, plus an equal AST after applying the list to the old tree. No old name is left.
- **Move commit:** the moved file is byte-identical, an ordered line comparison of it against the old one, and a listing of every other changed line.
- The scripts live in `/tmp/claude-0/s/832529589680/scratchpad/phase60/`; commands and results are in the progress ledger.
- **Behaviour comparison** for the number and punctuation code: the baseline and the branch are run on the same generated sequences and settings and must give the same output, command by command.
- **Group 2:** the code is deleted first; the failing tests must all be tests of the deleted code; then those tests are adjusted.
- **New tests:** importing the synth package leaves `sys.path` as it was; loading a bundled engine adds nothing to `sys.path`; the `effective()` guard.
- **Bundle:** a bundle built from the branch has `globalPlugins/WorldVoice/coreArchive.py` and no `generics/`; its `onInstall` extracts a core archive while stand-ins for an older `generics` and `globalPlugins.WorldVoice` are in `sys.modules`.
- Full suite, `prek run --all-files`, `git diff --check` and the protected-path checks at the end of each group.

**Manual, on Windows (not verified here):** install the add-on over 7.1 and restart NVDA; the bundled engines load and speak; import a core archive with NVDA menu → WorldVoice → File Import; a workspace plugin (Neural, IBM or Aisound) still loads.

## 5. Open questions

None that change what a user hears or sees.
