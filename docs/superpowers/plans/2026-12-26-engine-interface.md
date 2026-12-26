# Engine Interface (phase 5) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans.
> WorldVoice normal flow: one implementer runs every task in order; the
> orchestrator dispatches the final review (DEVELOPMENT_WORKFLOW.md §3.3).

**Goal:** Declare what engines may use from WorldVoice, let an engine name the WorldVoice version it needs, and use a workspace engine in place of the bundled one of the same name.

**Architecture:** The interface is today's modules, held by a table in `tests/` that a test compares with the real modules. Version check and name rule live in `engineRegistry/discovery.py`; the sentence for the user in `globalPlugins/WorldVoice/utils.py`, shown by File Import and the Speech Engine panel.

**Tech Stack:** Python 3.11 syntax (NVDA 2024.1), pytest, Hypothesis, mutmut 3.8.0, ruff 0.16.3 through prek, gettext.

**Spec:** `docs/superpowers/specs/2026-12-26-engine-interface-design.md`.

## Global Constraints

- Never edit `addon/synthDrivers/WorldVoice/driver/*/driver/*`, `driver/sonic/` or the generated Unicode data. Bundled engines change only through `export`. IBM and Neural never enter a WorldVoice commit. Never stage `ref`.
- No configuration change, no message at NVDA's start.
- Strings have `# Translators:` comments; only the zh_TW `nvda.po` and readme change.
- Comments and docstrings say why, in plain English.
- git: only the task worktrees; explicit paths; `<type>: <summary>`; no trailer; no push, merge or stash; hooks run.
- At most 3 pytest processes; stop below 3 GB MemAvailable. Faults and mutants run in a scratch copy.
- The engine repository's 631 tests pass after every WorldVoice task that touches `addon/` or a shared helper.

## Review Focus

1. **An ordinary VE user's data folder is taken for an engine**, and VE disappears. Task 3.
2. **A typing mistake or an odd version number takes away a voice.** Task 2.
3. **A refused import has already changed the workspace**, or a good archive is refused. Tasks 4 and 5.
4. **The interface table does not catch a break**: planted breaks in Task 8.
5. **A merge step in between is red**: engine `master` against both WorldVoice branches, Task 8.

---

### Task 1: The interface: table, test, document

**Files:** Create `tests/engine_interface.py`, `tests/test_engine_interface.py`, `docs/engine-interface.md`; Modify `tests/shared_helpers.py`, `docs/README.md`, the module docstrings of `driver/__init__.py`, `runtime/segmentHost.py`, `runtime/engineControl.py`, `runtime/playbackWork.py`, `runtime/barriers.py` (also its old file name), `text/arabic.py`, `workspace.py`, and `pyproject.toml` (mutmut copies the document).

**Interfaces:** Produces `INTERFACE: dict[module, dict[name, signature | None | PublicClass]]`, `PublicClass(signature, members: dict[str, signature | None])` with `None` for a property or attribute; `RECORD_FIELDS`, `OUTCOME_FIELDS`, `SNAPSHOT_FIELDS`. Module names are relative to `synthDrivers.WorldVoice`.

- [ ] Step 1: Tests: every name exists with its signature and members; record, outcome and snapshot have the fields; `plugin_engine.py` imports only listed names; the document names every listed name. Expected: the document test fails (no document).
- [ ] Step 2: Write the document and the docstrings. Expected: pass.
- [ ] Step 3: Commit.

### Task 2: The minimum version

**Files:** Modify `engineRegistry/discovery.py`, `tests/test_engine_discovery.py`; Create `tests/test_engine_versions.py` (table and Hypothesis).

**Interfaces:** Produces `MINIMUM_VERSION_KEY = "minimumWorldVoiceVersion"`; `missing_version(manifest, name, worldvoice_version, logger) -> str | None`; `EngineSpec.needs_worldvoice: str | None = None`; `discover_engine_specs(..., logger=None, worldvoice_version="")`.

- [ ] Step 1: Tests: the table of spec §3.3; the warning for a malformed value; properties (agrees with number lists, trailing zeros, suffix, never raises); a refused engine is one warning, keeps its place in the specs and is not imported; a bundled manifest is not compared. Expected: fail.
- [ ] Step 2: Implement. Expected: pass. Commit.

### Task 3: One listing per name

**Files:** Modify `engineRegistry/discovery.py`, `tests/test_engine_discovery.py`.

**Interfaces:** Produces `OWN_ENGINES = frozenset({"Espeak", "OneCore", "SAPI5"})`.

- [ ] Step 1: Tests: replaced engine listed once with the INFO line, for a good, too new, broken-manifest and unready copy, the bundled module never imported; data-only folder and package without manifest leave the bundled one; `ve/VE`; own engines ignored with a warning; `OWN_ENGINES` equals the folders of `driver/` with a manifest minus `ENGINES_KEPT_ELSEWHERE`; an unreadable folder. Expected: fail.
- [ ] Step 2: Implement. Expected: pass. Commit.

### Task 4: The registry

**Files:** Modify `engineRegistry/discovery.py`, `engineRegistry/__init__.py`, `tests/test_engine_registry.py`, `tests/test_engine_discovery.py`.

**Interfaces:** Produces `archive_engines_too_new(archive_path, worldvoice_version, logger) -> list[tuple[label, needed]]`; in the package `WORLDVOICE_VERSION`, `engines_too_new(archive_path)`.

- [ ] Step 1: Tests: version from the add-on's manifest reaches discovery; archives with a good, a too new, both, a broken, a non-object manifest, data only, other depths. Expected: fail.
- [ ] Step 2: Implement. Expected: pass. Commit.

### Task 5: The message

**Files:** Modify `globalPlugins/WorldVoice/utils.py`, `__init__.py`, `panels/engine.py`, `tests/ui_harness.py`, `tests/test_global_plugin_menu.py`, `tests/test_settings_panels.py`, the test of `utils.py`, `addon/locale/zh_TW/LC_MESSAGES/nvda.po`, `addon/doc/zh_TW/readme.md`.

**Interfaces:** Produces `engineNotice(engines: Iterable[tuple[str, str]], installed: str) -> str`, one line per engine, `""` for none.

- [ ] Step 1: Tests: import refused, nothing extracted, folder not created, exact text and title, no restart question; a good archive as before; panel with notice (description, text, position, checkboxes) and without. Expected: fail.
- [ ] Step 2: Implement, translate, `msgfmt --check`. Expected: pass. Full suite, engine suite, prek. Commit code and readme.

### Task 6: Engine repository

**Files (`/workspace/WorldVoice-engines`, branch `phase5-engine-interface`):** Modify the five `package/manifest.json`, the comments `engines/VE/package/__init__.py:76` and `engines/Cerence/package/__init__.py:77`, `engine_tests/contract/test_worldvoice_names.py`, `README.md`.

- [ ] Step 1: Tests: imports only of names in `INTERFACE`; members used on `host`, `_segmentHost`, `_host`, records and outcomes are listed; every manifest has a well-formed `minimumWorldVoiceVersion`. Expected: the manifest test fails.
- [ ] Step 2: Manifests `"7.1"`, comments, README. Expected: pass against `feat/engine-interface`. Commit.

### Task 7: Export

- [ ] Step 1: Worktree on `feat/engine-interface-export` from `feat/engine-interface`; `export` for RHVoice, VE, Cerence; commit naming the engine commit; `export --check` matches.

### Task 8: Verification and handover

- [ ] Step 1: Full suite on both branches, prek, `git diff --check`, protected paths.
- [ ] Step 2: Engine suite: engine `master` and the branch, each against both WorldVoice branches; tool tests; `status`; ruff; `export --check`.
- [ ] Step 3: mutmut on `discovery.py`; planted breaks (renamed name, changed signature, removed record field) in a scratch copy, each caught by WorldVoice's suite alone.
- [ ] Step 4: `docs/superpowers/finish/2026-12-26-engine-interface-handover.md`; commit.
