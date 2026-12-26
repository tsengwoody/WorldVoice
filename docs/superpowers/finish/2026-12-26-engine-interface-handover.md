# Phase 5 handover: engine interface, minimum version, one listing per name

Date: 2026-12-26. Spec: `docs/superpowers/specs/2026-12-26-engine-interface-design.md`. Plan: `docs/superpowers/plans/2026-12-26-engine-interface.md`.

| Step | Repository, branch | Base | State |
|---|---|---|---|
| 1 | WorldVoice `feat/engine-interface` | `master` `d192b9a` | ready for review |
| 2 | WorldVoice-engines `phase5-engine-interface`, `295d587` | `master` `3f25cfe` | ready for review |
| 3 | WorldVoice `feat/engine-interface-export`, one commit on top of step 1 | step 1 | made with `export` from `cca27c9`; no `package/` has changed since |

Nothing is merged, pushed or packaged.

## What changed

- **Interface.** `docs/engine-interface.md` tells engine authors what they may use. `tests/engine_interface.py` holds the same as a table, and `tests/test_engine_interface.py` compares it with the code. The engines import nothing else; their repository checks that against the same table.
- **Minimum version.** `minimumWorldVoiceVersion` in an engine's manifest; the five have `"7.1"`. An engine in the workspace that needs a newer WorldVoice is not imported, and the log says why.
- **Message.** File Import refuses such an archive before it writes anything. The Speech Engine panel names such engines that are already in the workspace. No dialog at NVDA's start and no change of the configuration (user, 2026-12-26).
- **Same names.** An engine package in the workspace takes the place of the bundled one, whatever its state, with a line in the log. Data folders do not count, names are compared without case, and Espeak, OneCore and SAPI5 cannot be replaced.

## Results

| Check | Result |
|---|---|
| WorldVoice suite, both branches | 2760 passed, 0 skipped (baseline 2646, +114) |
| Engine suite of the branch, against each WorldVoice branch | 646 passed, 0 skipped (baseline 631, +15) |
| Engine suite of today's `master`, against each WorldVoice branch | 631 passed, 0 skipped |
| Tool tests of the engine repository | 317 passed; `status` exits with 0; ruff check and format clean |
| `export --check` of RHVoice, VE, Cerence on the export branch | matches |
| `prek run --all-files`, `git diff --check`, `msgfmt --check`, protected paths | clean |
| mutmut on `engineRegistry/discovery.py` | 483 of 494 caught. Three survivors are in new code and change nothing (the sort key of paths, `"UTF-8"` for `"utf-8"`); the others are in code that was there before |

Planted breaks, each caught by WorldVoice's own suite: a renamed function, method, class, record field, snapshot field and `LeasedPlayer._host`; a new argument of `SegmentHost.reach` and of `LeasedPlayer._feed_admitted`; a new abstract hook. `_segmentHost`, which engines set for `SegmentHostSpeaker`, has a test of its own.

The `ruff` failure of the prototype came from a scratch helper of mine (`tests/print_interface.py`: unsorted imports, an unused one). It was never in a branch.

## Final review and its fixes

The review said "merge after fixes". Nothing was rejected.

1. `Voice.core` and `Voice.id`, which VE and Cerence read, are public now. The engine repository also checks what a class reads from `self`, `cls` or `super()` when its first base is a class of WorldVoice.
2. `_segmentHost` is pinned by a test in WorldVoice.
3. and 4. What discovery cannot read, in the workspace or the add-on, is one warning in the log; the other engines are found. A plain file in the workspace is passed over silently.
5. `docs/engine-interface.md` says what a voice, a variant, the settings and an archive must look like, and what a removed member does to an engine.
6. The check before an import uses the path that extraction on Windows writes.
7. Tests for very long versions and for a folder with a manifest but no `__init__.py`.
8. The zh_TW readme names the exceptions, says that an unusable workspace copy hides the bundled engine, and gives the way back.
9. The spec no longer says that nobody has two copies.

Known limits, left as they are:

- The engine repository's check of subclasses does not see that an engine overrides or writes a private member of its base.
- The check of an archive does not copy how extraction on Windows replaces the characters `:<>|"?*` in names.

## Deviations from the plan

- `pyproject.toml` is unchanged: mutmut cannot copy a single file into a new folder. The test of the document is skipped under mutmut instead, as the source guards are.
- The version tests are in `tests/test_engine_discovery.py`, not in a file of their own.

## To check on Windows

The five items of spec §7: a refused import, the same engine copied by hand, the notice in the Speech Engine panel, a VE package in the workspace (also in a folder named `ve`), and VE data without a package.

## Open

- Importing an update while the workspace copy is loaded skips the files in use and only logs it (`coreArchive.py`). This should be solved in phase 6, before engines are offered for download.
- `DEVELOPMENT_WORKFLOW.md`: a change to a listed name follows `docs/engine-interface.md`; an engine that uses a newer name raises its minimum; new baselines 2760 and 646.
- Other translations follow once the zh_TW text is final.
