# Phase 5 handover: engine interface, minimum version, one listing per name

Date: 2026-12-26. Spec: `docs/superpowers/specs/2026-12-26-engine-interface-design.md`. Plan: `docs/superpowers/plans/2026-12-26-engine-interface.md`.

| Step | Repository, branch | Base | State |
|---|---|---|---|
| 1 | WorldVoice `feat/engine-interface` | `master` `d192b9a` | ready for review |
| 2 | WorldVoice-engines `phase5-engine-interface`, `cca27c9` | `master` `3f25cfe` | ready for review |
| 3 | WorldVoice `feat/engine-interface-export`, one commit on top of step 1 | step 1 | made with `export` from `cca27c9` |

Nothing is merged, pushed or packaged.

## What changed

- **Interface.** `docs/engine-interface.md` tells engine authors what they may use. `tests/engine_interface.py` holds the same as a table, and `tests/test_engine_interface.py` compares it with the code. The engines import nothing else; their repository checks that against the same table.
- **Minimum version.** `minimumWorldVoiceVersion` in an engine's manifest; the five have `"7.1"`. An engine in the workspace that needs a newer WorldVoice is not imported, and the log says why.
- **Message.** File Import refuses such an archive before it writes anything. The Speech Engine panel names such engines that are already in the workspace. No dialog at NVDA's start and no change of the configuration (user, 2026-12-26).
- **Same names.** An engine package in the workspace takes the place of the bundled one, whatever its state, with a line in the log. Data folders do not count, names are compared without case, and Espeak, OneCore and SAPI5 cannot be replaced.

## Results

| Check | Result |
|---|---|
| WorldVoice suite, both branches | 2740 passed, 0 skipped (baseline 2646, +94) |
| Engine suite of the branch, against each WorldVoice branch | 641 passed, 0 skipped (baseline 631, +10) |
| Engine suite of today's `master`, against each WorldVoice branch | 631 passed, 0 skipped |
| Tool tests of the engine repository | 317 passed; `status` exits with 0; ruff check and format clean |
| `export --check` of RHVoice, VE, Cerence on the export branch | matches |
| `prek run --all-files`, `git diff --check`, `msgfmt --check`, protected paths | clean |
| mutmut on `engineRegistry/discovery.py` | 449 of 464 caught. Three survivors are in new code and change nothing (the sort key of paths, `"UTF-8"` for `"utf-8"`); 12 are in code that was there before |

Planted breaks, each caught by WorldVoice's own suite: a renamed function, method, class, record field, snapshot field and `LeasedPlayer._host`; a new argument of `SegmentHost.reach` and of `LeasedPlayer._feed_admitted`; a new abstract hook. A renamed `_segmentHost` in `SegmentHostSpeaker` is not in the table, as engines set it themselves; the full suite catches it, for example the drain tests of OneCore.

The `ruff` failure of the prototype came from a scratch helper of mine (`tests/print_interface.py`: unsorted imports, an unused one). It was never in a branch.

## Deviations from the plan

- `pyproject.toml` is unchanged: mutmut cannot copy a single file into a new folder. The test of the document is skipped under mutmut instead, as the source guards are.
- The version tests are in `tests/test_engine_discovery.py`, not in a file of their own.

## To check on Windows

The five items of spec §7: a refused import, the same engine copied by hand, the notice in the Speech Engine panel, a VE package in the workspace (also in a folder named `ve`), and VE data without a package.

## Open

- Importing an update while the workspace copy is loaded skips the files in use and only logs it (`coreArchive.py`). This should be solved in phase 6, before engines are offered for download.
- `DEVELOPMENT_WORKFLOW.md`: a change to a listed name follows `docs/engine-interface.md`; an engine that uses a newer name raises its minimum; new baselines 2740 and 641.
- Other translations follow once the zh_TW text is final.
