# Import Files in Use Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans.
> WorldVoice normal flow: one implementer runs every task in order; the
> orchestrator dispatches the final Opus 5.6 (max effort) review (DEVELOPMENT_WORKFLOW.md §3.3).

**Goal:** File Import never leaves an engine with old and new files mixed, and never loses a file of the user.

**Architecture:** `engineRegistry/archive_import.py` unpacks an archive into `WorldVoice-workspace/_import/<n>` while NVDA runs, and puts it in place at the next start by renames that can be undone or continued. `engineRegistry/__init__.py` calls it before discovery. File Import unpacks in the background; the Speech Engine panel names imports that wait.

**Tech Stack:** Python 3.11 syntax and library (NVDA 2024.1), pytest, mutmut 3.8.0, ruff 0.16.3 through prek, gettext.

**Spec:** `docs/superpowers/specs/2026-12-26-import-files-in-use-design.md`.

## Global Constraints

- A file the archive does not contain is never deleted, except `.py`, `.pyc`, `.pyd` in a package that the archive contains.
- `archive_import.py` imports only the standard library: `installTasks.py` loads it by path, without `sys.modules` (so no dataclass).
- Nothing in it, and nothing it calls in the background thread, touches wx, the config or translations.
- No dialog at NVDA's start; no exception leaves `place_imports`.
- Nothing is written when `NVDAState.shouldWriteToDisk()` is false.
- Strings have `# Translators:` comments; only the zh_TW `nvda.po` and readme change.
- Never edit `driver/*/driver/*`, `driver/sonic/` or the generated Unicode data. Never stage `ref`. Drivers stay independently installable; ruff stays 0.16.3.
- git: this worktree only; explicit paths; `<type>: <summary>`; no trailer; no push, merge or stash; hooks run.
- At most 3 pytest processes; stop below 3 GB MemAvailable.

## Review Focus

1. **A user's voice, dictionary or folder is gone after an update**: kept files in Task 2, also after a second start that resumes and then meets a locked file.
2. **A power loss or a locked file at any step**: the search over all steps in Task 2.
3. **NVDA starts without WorldVoice, because putting in place raised**: Tasks 2 and 3.
4. **A second import before the restart**: same archive, newer package, data and package, an earlier one that cannot be put in place: Tasks 1 and 2.
5. **The import seems done but is not, or the other way round**: errors in the background, exit during unpacking, a second File Import: Task 4.

---

### Task 1: Unpack aside

**Files:** Create `engineRegistry/archive_import.py`, `tests/test_archive_import.py`.

**Interfaces:** Produces
- `FOLDER = "_import"`, `LIST = "files.json"`
- `Refusal = Callable[[Path, list[Path]], list[tuple[str, str]]]`: label and needed version of the engines that are too new, from the unpacked folder and its files
- `unpack(archive_path, workspace, refusal=<refuses nothing>) -> list[tuple[str, str]]`: what `refusal` returned; empty when the import was accepted

- [x] Step 1: Tests: the workspace outside `_import` is unchanged and `files.json` has the archive's name and the list; only the list is flushed, before it gets its name (user, 2026-12-26); `..`, drive, root and `_import/` members; directories are not listed; corrupt, encrypted, not a zip, `ENOSPC` while writing: the error comes out, no folder is left, an earlier import stays; refused: returns the list, no folder left; numbers: one above the highest, also above a leftover; the same archive twice and a newer package leave one import; package plus data leaves two; an import with `old` is not dropped; an earlier import that cannot be read or deleted does not make the new one fail. Expected: fail (no module).
- [x] Step 2: Implement. Expected: pass. Commit.

### Task 2: Put in place

**Files:** Modify `engineRegistry/archive_import.py`, `tests/test_archive_import.py`; Create `tests/test_archive_import_interruptions.py`.

**Interfaces:** Produces
- `class Waiting(NamedTuple)`: `archive: str`, `too_new: list[tuple[str, str]]`
- `place_imports(workspace, refusal, logger, writable=True) -> tuple[list[Waiting], set[str]]`: the imports that still wait, and the casefolded names of the top folders that are half in place
- `ATTEMPTS = 5`, `WAIT = 0.2` seconds for a refused rename

- [x] Step 1: Tests: package, data, both; Python files that go, all others that stay (`user.dic`, `etidev.dll`, `x.dll`, a voice); emptied folders go; another spelling of the folder; a locked file, each in turn: old state, import waits, next start completes; a lock that ends within the attempts; a folder in place of a file; a missing unpacked file: nothing touched; interrupted, then locked: new files that replaced nothing are back in `_import`, folders made by the import are gone, one with a user's file stays, a link stays; undoing fails: folder reported; a second import of the same folder waits, of another folder goes on; too new: waits with label and version, a warning each start; `writable=False` changes nothing and reports half-placed folders; leftovers are deleted, or stay harmless when that fails; an unreadable list and an unreadable `_import` raise nothing. Expected: fail.
- [x] Step 2: The search: for every operation (rename, delete of the list, each deletion in a tree) a power loss, a lasting refusal, one error and lasting errors; two starts; then an undisturbed one. After each: all old, all new, or reported as half placed; no user file lost; at the end all new and no `_import`. The suite runs a covering part in at most 3 s; the environment variable `ARCHIVE_IMPORT_SEARCH=full` runs all pairs.
- [x] Step 3: Implement. Expected: pass. Commit.

### Task 3: The registry

**Files:** Modify `engineRegistry/discovery.py`, `engineRegistry/__init__.py`, `tests/test_engine_discovery.py`, `tests/test_engine_registry.py`.

**Interfaces:** Produces `discovery.unpacked_engines_too_new(root, files, worldvoice_version, logger) -> list[tuple[str, str]]`; in the package `import_archive(archive_path) -> list[tuple[str, str]]` and `WAITING_IMPORTS: list[Waiting]`. `archive_engines_too_new`, `_extracted_parts` and `engines_too_new` go in Task 4, with their last user.

- [x] Step 1: Tests: phase 5's cases of `archive_engines_too_new`, through `unpack`; an import is in place before discovery, with its new manifest; a half-placed folder hides the bundled and the workspace engine but no own engine; no write in secure mode; too new after a downgrade; an exception in `place_imports` is impossible to provoke through the registry (broken list). Expected: fail.
- [x] Step 2: Implement. Expected: pass. Commit.

### Task 4: File Import and the panel

**Files:** Modify `globalPlugins/WorldVoice/__init__.py`, `utils.py`, `panels/engine.py`, `engineRegistry/discovery.py`, `engineRegistry/__init__.py`, `tests/ui_harness.py`, `tests/test_global_plugin_menu.py`, `tests/test_settings_panels.py`, `tests/test_engine_discovery.py`, `tests/test_engine_registry.py`, `nvda.po` (zh_TW).

**Interfaces:** Consumes `import_archive`, `WAITING_IMPORTS`. Produces `utils.waitingNotice(imports, installed) -> str`.

- [x] Step 1: Tests: the dialog opens before and closes after the unpacking, which runs through `ExecAndPump`, also when it fails; refused, failed, accepted with OK and Cancel; a second File Import during the first only speaks the sentence; a progress dialog destroyed by NVDA's exit does no harm; the real `ExecAndPump` of 2024.1 hands back nothing, so the test's does not either; panel: one line per waiting import, the too-new sentence instead of it, both together with phase 5's notices, no notice without. Exact strings of spec §5. Expected: fail.
- [x] Step 2: Implement; translate. Expected: pass; `msgfmt --check` silent. Commit.

### Task 5: Archives in the add-on

**Files:** Modify `installTasks.py`; Delete `globalPlugins/WorldVoice/coreArchive.py`; Rewrite `tests/test_core_install.py`.

**Interfaces:** Consumes `unpack`.

- [x] Step 1: Tests: archives become imports in their order and are removed; corrupt and unexpected failures as today; the module is loaded from the new add-on's folder; a too-new engine: `onInstall` succeeds, the start logs a warning and the engine in place stays. Expected: fail.
- [x] Step 2: Implement. Expected: pass. Commit.

### Task 6: Documents

**Files:** Modify `docs/engine-interface.md`, `addon/doc/zh_TW/readme.md`.

- [x] Step 1: Two sentences for engine authors, the readme entry of spec §5. Commit.

### Task 7: Proof

- [x] Step 1: End to end in the scratch directory: real packages of the engine repository in a scratch configuration, the real registry in one process for each start; import a newer version, Cancel, start; one locked file.
- [x] Step 2: `archive_import.py` joins mutmut's `source_paths` in `pyproject.toml`; run mutmut on it; test or explain each survivor.
- [x] Step 3: The module's tests on Python 3.11 and 3.13; the full search once.
- [x] Step 4: Full verification (DEVELOPMENT_WORKFLOW.md §7), handover `docs/superpowers/finish/2026-12-26-import-files-in-use-handover.md`. Commit.
