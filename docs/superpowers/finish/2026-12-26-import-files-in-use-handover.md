# Handover: File Import never leaves an engine with old and new files mixed

Date: 2026-12-26. Spec: `docs/superpowers/specs/2026-12-26-import-files-in-use-design.md`. Plan: `docs/superpowers/plans/2026-12-26-import-files-in-use.md`.
Branch `fix/import-files-in-use`, base `master` `0671baa`, ready for the final review. Nothing is merged or pushed. The engine repository is unchanged.

## What changed

- **File Import** unpacks the archive into `WorldVoice-workspace/_import/<number>` in the background, with NVDA's "please wait" dialog. No engine changes until NVDA starts the next time, also after Cancel.
- **At the start**, before any engine is looked for, `engineRegistry/archive_import.py` puts it in place by renames. If one fails, all are undone and the import waits for the next start. If NVDA or Windows stops in between, the next start goes on. An engine that is half in place is not loaded in that session; eSpeak, OneCore and SAPI5 always are.
- **Kept**: every file the archive does not contain. The one exception: `.py`, `.pyc` and `.pyd` files of the package that the new package lacks.
- **Told**: the Speech Engine panel names imports that are not in use yet; the log gives the reason. No dialog at the start.
- **Archives in the add-on's `core` folder** go the same way. `coreArchive.py` is gone.

## Results

| Check | Result |
|---|---|
| WorldVoice suite | 2835 passed, 0 skipped (baseline 2760). +74 for the new module, +6 registry, +2 panel, +1 menu; −3 install tasks, −5 reading a zip file |
| Engine suite against this branch | 646 passed, 0 skipped |
| `export --check` of RHVoice, VE, Cerence | matches |
| `prek run --all-files`, `git diff --check`, `msgfmt --check` | clean |
| mutmut on `archive_import.py` | 466 mutants, 10 left, all without an effect (`"UTF-8"`, `None` for `False`, a comparison of equal parts) |
| Every interruption, full search | 71 states of the disk, 6596 interrupted starts, 66 s; in the suite a smaller search of about 3 s |
| Tests of the module, the registry and the install tasks on Python 3.11.18 and 3.13.18 | 95 passed on each |
| End to end with real packages of IBM and VE, first and current version, stand-ins for the DLLs, one process for each start | import, Cancel: nothing changed; start with a locked DLL: old engine complete, import waits; next start: new engine complete, the user's dictionary and voice kept, `_import` gone |

Everything ran on Linux. Refused operations are patched `os` functions.

## Deviations from the plan

- Ruling: names with drives, backslashes and dots at the end of a folder's name are no longer tested, because `ZipFile.extract` treats them only on Windows. The check now reads the paths that were really written, so it needs no imitation of these rules. Cost if wrong: an engine that is too new is imported, and discovery refuses it after the restart.
- Ruling: the suite's search uses two of the four kinds of trouble (power loss, files in use), to stay at about 3 s. `ARCHIVE_IMPORT_SEARCH=full` runs all. Cost if wrong: a mistake after a single other error is found only by the full run.
- Ruling: an engine that is too new in a `core` archive is tested in two halves, installation and next start. Cost if wrong: none seen; both use the same files on the disk.

## To check on Windows

1. IBM and Neural speaking: import a newer package, choose Cancel, go on working, change the synthesizer and back: the old engine works. Restart: the new one. After the start that follows, no `_import` folder is left.
2. The same with VE data (`lib`, `common`, a voice) while VE speaks.
3. Hold one file open without sharing deletion, for example with a small PowerShell script, and restart: the old engine speaks, the panel names the file. Release it and restart: the new engine.
4. End NVDA in the task manager right after the restart begins, start again: the engine is complete.
5. A large voice archive: the time, whether "Please wait" is heard, File Import chosen again meanwhile, and how much longer the start takes.
6. The same archive, and NVDA told to exit or restart while it is unpacked. After exit the import is complete; after a restart within a few seconds it may be lost, with nothing changed.
7. Copy the settings to the secure screens while an import waits; WorldVoice speaks at the UAC prompt.
8. IBM after NVDA was ended in the task manager: does its helper process hinder the import?
