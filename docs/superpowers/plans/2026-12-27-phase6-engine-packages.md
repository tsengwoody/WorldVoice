# Phase 6 Engine Packages Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans.
> WorldVoice normal flow: one implementer runs every task in order; the
> orchestrator dispatches the final review (DEVELOPMENT_WORKFLOW.md §3.3).

**Goal:** RHVoice, VE and Cerence leave the add-on, and one command of the engine repository builds the zip files that File Import takes instead.

**Architecture:** `tools/enginesync/package.py` collects a package from git at `HEAD` and from the checked binaries, and writes a stored zip whose bytes depend on nothing else. In WorldVoice the three folders and the replacement rule of `discovery.py` go; nothing takes their place. Then `export`, which kept both copies equal, goes from the engine repository.

**Tech Stack:** Python 3.11 syntax, standard library only; pytest, ruff 0.16.3, prek, gettext.

**Spec:** `docs/superpowers/specs/2026-12-27-phase6-engine-packages-design.md`. `E:` is the worktree `WorldVoice-engines-phase6`; paths without a prefix are in this worktree.

## Global Constraints

- No migration, dialog, startup message or download location (P1, P2). `addon_version` and `addon_changelog` in `buildVars.py` stay.
- Only `RHVoice`, `VE`, `Cerence` can be packaged; never IBM or Neural, and never a binary whose `origin` is not `"upstream"`.
- Never edit `driver/<Engine>/driver/`, `E:engines/*/package/`, `driver/sonic/` or the generated Unicode data. Deleting `driver/RHVoice`, `driver/VE` and `driver/Cerence` is the one exception.
- `E:tools/` imports the standard library only. No third-party binary in git. No test needs a third-party binary.
- Drivers stay installable on their own; the public interface (`docs/engine-interface.md`) is unchanged.
- Strings: only zh_TW `nvda.po` and the English and zh_TW readmes change. Line endings and encodings stay.
- git: both worktrees on `phase6-engine-packages`; explicit paths; `<type>: <summary>` with a reason; no trailer; dates +0000; hooks run; no stash, push or merge; never stage `ref`.
- At most 3 pytest processes and one alone while less than 3 GB of memory is available.

## Review Focus

1. **An update without the package damages settings**: roles, voice values and the engine flag, normal configuration and profile, also after WorldVoice ends; and they work again when the engine is back. Task 4.
2. **The import goes over a workspace with the user's libraries, voices or dictionaries**, also under a folder spelled `ve`, or over an older package with a module that is gone. Task 3.
3. **A wrong or private file gets into a zip**: Python caches, an editor's line endings, an uncommitted or ignored file, a changed DLL, anything of IBM. Task 2.
4. **A refused or failed command leaves a damaged or newer-looking zip**: the old file is unchanged. Task 2.
5. **A developer's or an old copy of an engine comes back into `driver/`** and would be loaded beside the workspace's: the guards. Task 5.

---

### Task 1: The tool starts on Windows

**Files:** Modify `E:tools/drivers.py` (`clean_up_when_ended`), `E:tests/test_drivers.py`.

- [x] Step 1: `test_the_tool_starts_without_the_signals_windows_lacks(monkeypatch)`: remove `SIGHUP` and `SIGQUIT` from `signal`, record `signal.signal`; `clean_up_when_ended()` sets a handler for exactly `{SIGTERM, SIGINT}`. Expected on Windows and Linux: FAIL, `AttributeError: ... 'SIGHUP'`.
- [x] Step 2: Take only the signals `signal` has. Expected: PASS; `python tools/drivers.py status VE` prints the status on Windows.
- [x] Step 3: Commit.

### Task 2: `package`

**Files:** Create `E:tools/enginesync/package.py`, `E:tests/test_package.py`. Modify `E:tools/enginesync/sync.py` (`_check_ready` becomes `check_ready`), `E:tools/drivers.py`, `E:tests/test_drivers.py`.

**Interfaces:** Produces
- `package.PACKAGED = ("RHVoice", "VE", "Cerence")`
- `check_allowed(engine: Engine) -> None`: raises `EngineError` for another name, and for a binary whose origin is not `"upstream"`
- `build_zip(name: str, content: Mapping[str, bytes]) -> bytes`: content by path in the package, to `<name>/<name>/<path>`; sorted, 1980-01-01, system 3, mode `0o100644`, `ZIP_STORED`
- `package(engine: Engine, folder: Path) -> Path`: refuses (allowed, `sync.unfinished`, `sync.check_ready`), then writes `folder/<name>.zip` with `files.write_file`
- command `package ENGINE --to FOLDER`: prints path, size in bytes, SHA-256 and `WorldVoice-engines <commit>`; exit 1 when refused, 2 without `--to`

- [x] Step 1: `test_package.py` on a fixture engine named `VE` with a DLL:
  - contents are exactly the tracked files plus the DLL, below `VE/VE/`, with a `__pycache__` in the package and in `driver/`; every entry stored, dated 1980-01-01, names sorted
  - two runs give equal bytes, the second after `os.utime` on every file
  - a file rewritten with CRLF under `* text=auto eol=lf` is packed with LF
  - refused, with an older zip left as it is, and nothing left in an empty folder: changed file, untracked file, ignored file outside `driver/`, missing DLL, changed DLL, stopped sync, `user-supplied` binary, engine named `IBM`, `Neural` and `Other`
  - on the real records: `check_allowed` accepts the three and refuses IBM and Neural; with `PACKAGED` widened to all five it still refuses IBM, by its origin
  Expected: collection error, `cannot import name 'package'`.
- [x] Step 2: Implement; Expected: PASS.
- [x] Step 3: `test_drivers.py`: `test_package_prints_what_identifies_the_file` (path, size, SHA-256, commit; exit 0), a refusal is one `error:` line and exit 1, `["package", "VE"]` exits 2. Expected: FAIL (`invalid choice: 'package'`, exit 2), then PASS with `_package` in `drivers.py`.
- [x] Step 4: `pytest tests`: all pass but the 2 skips; `export` still works. Commit.

### Task 3: The zip, imported and loaded

**Files:** Modify `E:engine_tests/layout/test_workspace_layout.py`.

**Interfaces:** Consumes `package.build_zip`; WorldVoice's `archive_import.unpack` and `place_imports`, `discovery.unpacked_engines_too_new`.

- [x] Step 1: The fixture builds the zip from the working files, with a stand-in for each binary of `engine.json` that is absent, and imports it with WorldVoice's real code for version 7.1. Existing tests (load, missing files, ready, speak) run on that. A second fixture prepares the workspace first; new tests for each engine: data beside the package is unchanged; a folder in lower case; an older package loses `gone.py`, `driver/gone/__init__.py`, and keeps `user.dic`. One for RHVoice: `driver/gpl-3.0.txt` is installed.
- [x] Step 2: Each must be able to fail: with a wrong folder in `build_zip`, all fail; without `_outdated_python` (in a scratch copy of WorldVoice) the older-package test fails. Commit.

### Task 4: An update without the engine keeps the settings

**Files:** Modify `tests/test_profile_voice_writes.py` (`build` and `start` take the engine that is installed).

- [x] Step 1: `test_settings_of_an_engine_that_is_missing_are_kept_for_its_return`: normal configuration with main voice, roles, voice values and flag of VE, profile `word` with its own; WorldVoice starts with eSpeak only, switches to `word` and back, ends. The `WorldVoice` section of both is unchanged, and NVDA has stored another main voice in each it used (what the changelog entry says). Then a start with VE: roles and values are used.
- [x] Step 2: It passes at once, since this is what the spec measured; prove that it can fail by making `ConfigRoleRepository.save` drop unusable roles, and the settings store commit defaults, in a scratch copy. Commit.

### Task 5: The three engines and the replacement rule go

**Files:** Delete `addon/synthDrivers/WorldVoice/driver/{RHVoice,VE,Cerence}/`. Modify `addon/synthDrivers/WorldVoice/engineRegistry/discovery.py`, `.gitignore`, `tests/source_rules.py`, `tests/test_engine_discovery.py`, `tests/test_native_strategy_guards.py`, `tests/test_engine_interface_guards.py`, `tests/test_hygiene_guards.py`, `tests/test_naming_layers.py`, `docs/engine-interface.md`.

- [x] Step 1: Before the deletion: `E:store/` has every binary of RHVoice with the recorded SHA-256.
- [x] Step 2: Guards: `test_the_add_on_has_only_its_own_engines` (`driver/*/manifest.json` is `OWN_ENGINES`), `test_every_driver_package_is_an_engine_or_listed` (packages are `SOURCES` plus `sonic`), and the other four uses of `ENGINES_KEPT_ELSEWHERE` read all add-on files. Expected: the two guards FAIL and name `Cerence`, `RHVoice`, `VE`.
- [x] Step 3: Delete the folders and the `.gitignore` entry. Expected: PASS. Commit, naming the engine repository's commit.
- [x] Step 4: Discovery tests per spec §8; remove the rule and the sentence in `docs/engine-interface.md`. Expected: PASS; five tests fewer. Commit.

### Task 6: Documents and strings

**Files:** Modify `readme.md`, `addon/doc/zh_TW/readme.md`, `buildVars.py`, `addon/locale/zh_TW/LC_MESSAGES/nvda.po`.

- [x] Step 1: The texts of spec §7, exactly. `msgfmt --check` of `nvda.po`: exit 0; the new msgid equals the string in `buildVars.py`. Line endings unchanged. Commit.

### Task 7: `export` goes

**Files:** Delete `E:tools/enginesync/export.py`, `E:tests/test_export.py`, `E:engine_tests/layout/test_addon_layout.py`. Modify `E:tools/enginesync/suite.py` (gets `SHARED_TESTS`), `E:tools/enginesync/records.py` (docstring), `E:tools/drivers.py`, `E:tests/test_suite.py`, `E:tests/test_drivers.py`, `E:README.md`, `E:engine_tests/contract/test_source_rules.py` (docstring).

- [x] Step 1: `test_suite.py` reads `suite.SHARED_TESTS`; `["export", "VE", "--to", "x"]` is wrong usage. Expected: FAIL (`no attribute 'SHARED_TESTS'`; exit 1, not 2).
- [x] Step 2: Move and delete. Expected: PASS. README per spec §5.4. Commit.

### Task 8: Whole check

- [x] Both suites. WorldVoice: the 15 known failures and no other, 2 skipped, passed as the tasks explain (baseline 2959). Engine repository: 2 skipped, no failure (baseline 678 passed). On Windows, where this was done, `test_suite.py`, `test_a_link_in_a_branch_is_refused` and, with `core.autocrlf` on, 13 tests of `test_sync.py` cannot pass, before the change either.
- [x] ruff 0.16.3 on both, the prek hooks, `git diff --check`, protected paths (only the three deletions), search for leftovers in both.
- [x] `package` twice for each of the three from the last commit: equal SHA-256; each through WorldVoice's real import and discovery in a scratch workspace.
- [x] The add-on built from a scratch copy: no `driver/RHVoice`, `driver/VE`, `driver/Cerence`.
