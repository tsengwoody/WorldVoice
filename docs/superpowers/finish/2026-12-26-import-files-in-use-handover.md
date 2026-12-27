# Handover: File Import never leaves an engine with old and new files mixed

Date: 2026-12-26. Spec: `docs/superpowers/specs/2026-12-26-import-files-in-use-design.md`. Plan: `docs/superpowers/plans/2026-12-26-import-files-in-use.md`.
Branch `fix/import-files-in-use`, base `master` `0671baa`, final review done ("merge after fixes"), its findings fixed. Nothing is merged or pushed. The engine repository is unchanged.

## What changed

- **File Import** unpacks the archive into `WorldVoice-workspace/_import/<number>` in the background, with NVDA's "please wait" dialog. No engine changes until NVDA starts the next time, also after Cancel.
- **At the start**, before any engine is looked for, `engineRegistry/archive_import.py` puts it in place by renames. If one fails, all are undone and the import waits for the next start. If NVDA or Windows stops in between, the next start goes on. An engine that is half in place is not loaded in that session; eSpeak, OneCore and SAPI5 always are.
- **Kept**: every file the archive does not contain. The one exception: `.py`, `.pyc` and `.pyd` files of the package that the new package lacks.
- **Not flushed** (user, 2026-12-26): only the list of an import is flushed to the disk, not each file. After a power loss or a crash of Windows shortly after an import, the engine may have damaged files; importing the archive again repairs it, as with the version before this fix. Restarting NVDA or Windows, and NVDA crashing at any moment, are not affected.
- **A damaged import** (list or unpacked file broken) waits and is named in the panel. Importing the file again, or a newer one with the same engines, replaces it. If it was half in place, the next start first puts the old files back. Spec §4.5.
- **Told**: the Speech Engine panel names imports that are not in use yet; the log gives the reason. No dialog at the start.
- **Archives in the add-on's `core` folder** go the same way. `coreArchive.py` is gone.

## Results

| Check | Result |
|---|---|
| WorldVoice suite | 2959 passed, 0 skipped, before two additions and their two tests were taken back (see "Final review"); 2957 tests now, to be run in full after the merge. Baseline 2760: +195 for the new module, 100 of them the seeds of one random test, +6 registry, +2 panel, +1 menu; −2 install tasks, −5 reading a zip file |
| Engine suite against this branch, before the same | 646 passed, 0 skipped |
| `export --check` of RHVoice, VE, Cerence | matches |
| `prek run --all-files`, `git diff --check`, `msgfmt --check` | clean |
| mutmut on `archive_import.py`, before the same | 583 mutants, 13 left: 10 without an effect (`"UTF-8"`, `None` for `False`, equal parts), 3 change the inner text of one log line |
| Every interruption, full search | 71 states of the disk, 6596 interrupted starts, and in each state every list damaged and removed; 69 s. In the suite a smaller search of about 3 s, and 100 random orders of imports and disturbed starts, about 5 s |
| Time of an import (3 runs each: before the fix; with a flush of each file; now) | 60 × 0.4 MB: 0.04–0.07 s; 1.8–3.0 s; 0.07–0.09 s. 400 × 1 MB: 1.0 s; 18–24 s; 0.5 s. 3 × 200 MB: 0.9 s; 4–5 s; 1.4 s |
| Tests of the module, the registry and the install tasks on Python 3.11.18 and 3.13.18 | 109 passed on each, before the fixes of the final review; not repeated after them, only checked that the module parses as Python 3.11 |
| End to end, repeated on the final code, with real packages of IBM and VE, first and current version, stand-ins for the DLLs, one process for each start | import, Cancel: nothing changed; start with a locked DLL: old engine complete, import waits; next start: new engine complete, the user's dictionary and voice kept, `_import` gone |

Everything ran on Linux. Refused operations are patched `os` functions.

## Deviations from the plan

- Ruling: names with drives, backslashes and dots at the end of a folder's name are no longer tested, because `ZipFile.extract` treats them only on Windows. The check now reads the paths that were really written, so it needs no imitation of these rules. Cost if wrong: an engine that is too new is imported, and discovery refuses it after the restart.
- Ruling: the suite's search uses two of the four kinds of trouble (power loss, files in use), to stay at about 3 s. `ARCHIVE_IMPORT_SEARCH=full` runs all. Cost if wrong: a mistake after a single other error is found only by the full run.
- Ruling: an engine that is too new in a `core` archive is tested in two halves, installation and next start. Cost if wrong: none seen; both use the same files on the disk.

## Final review

"Merge after fixes" at `417d740b`. All findings were right; they are fixed or named in spec §8:

- **A waiting import was dropped although the new archive lacked its dictionaries or voices** inside the package. Only Python files count as replaced by a package now.
- **Importing a package again put it behind its own data**, which then could go over the old package. An import that another one waits behind keeps its place now.
- **The search could not find these two.** A random test of several imports with disturbed starts in between now does: without the first fix 7 of its 100 seeds fail, without the second 3.
- Smaller: the readme's sentence on what is kept, a sentence for engine authors, a comment on wx that claimed too much, two missing tests, rows in spec §8, Windows check 9.

The review of these fixes confirmed them. Two additions for very rare states were taken back, because they did more harm than good; spec §8 names both states instead:

- Undoing an interrupted import when a file is in neither place. That state cannot be told from one where the old file is still there, so old files could move into the import and get lost.
- Counting an import that cannot be listed for every engine. The remains of a finished import could then switch off all of them.

## Known limits

Spec §8 lists the states in which importing the file again does not help, and what does: something else lies where a file belongs, a file is refused at every start, a link to another drive, imports that wait behind such a one or behind one that needs a newer WorldVoice, and damaged data without a package. It also names what a damaged import still loses, and folders that Windows does not let WorldVoice read. The old engine works in all states of that list, unless files are half in place.

## To check on Windows

1. IBM and Neural speaking: import a newer package, choose Cancel, go on working, change the synthesizer and back: the old engine works. Restart: the new one. After the start that follows, no `_import` folder is left.
2. The same with VE data (`lib`, `common`, a voice) while VE speaks.
3. Hold one file open without sharing deletion, for example with a small PowerShell script, and restart: the old engine speaks, the panel names the file. Release it and restart: the new engine.
4. End NVDA in the task manager right after the restart begins, start again: the engine is complete.
5. A large voice archive: the time, whether "Please wait" is heard, File Import chosen again meanwhile, and how much longer the start takes.
6. The same archive, and NVDA told to exit or restart while it is unpacked. After exit the import is complete; after a restart within a few seconds it may be lost, with nothing changed.
7. Copy the settings to the secure screens while an import waits; WorldVoice speaks at the UAC prompt.
8. IBM after NVDA was ended in the task manager: does its helper process hinder the import?
9. Import a zip file with a dictionary in the package folder, then `IBM.zip`, and restart once: the dictionary is there.
