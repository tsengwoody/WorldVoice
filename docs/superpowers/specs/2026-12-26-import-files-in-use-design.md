# File Import: never leave an engine with old and new files mixed

Date: 2026-12-26.
Baseline: `master` `0671baa`, 2760 passed, 0 skipped; engine repository `295d587`, 646 passed. Branch: `fix/import-files-in-use`, worktree `/workspace/WorldVoice-import-in-use`.
Flow: normal flow (`DEVELOPMENT_WORKFLOW.md` §3).

Paths without a prefix are under `addon/synthDrivers/WorldVoice/`. `G:` is `addon/globalPlugins/WorldVoice/`, `E:` is `/workspace/WorldVoice-engines/engines/`, `N:` is `ref/nvda/source/`. "Workspace" is the folder `WorldVoice-workspace` in the user's NVDA configuration folder. "Package" is the folder `<E>/<E>/` in it; "data" is everything else there.

## 1. The problem

File Import extracts straight over the workspace while the engines run (`G:__init__.py:98-99`). A member that cannot be written is skipped, and only the log says so (`G:coreArchive.py:22-34`). The user hears the usual question about a restart (`G:__init__.py:109-123`). The engine then has old and new files, and may fail or crash. `installTasks.py:28-32` uses the same function for archives in the add-on's `core` folder.

Phase 5 lists it as an open risk (`2026-12-26-engine-interface-design.md`, §9). Phase 6 makes updating a loaded engine the normal case.

## 2. Decisions

| Item | Decision |
|---|---|
| D1: an import is unpacked beside the engines and put in place when NVDA starts next, before engines are looked for (§4) | Decided by orchestrator with the recommended default; user may override before merge |
| D2: files in the workspace that an archive does not contain are kept, also inside the package. The one exception: `.py`, `.pyc` and `.pyd` files in the package that the new package lacks are removed (§4.4) | as D1 |
| D3: the replaced files are kept until every new file is in place, then deleted. No older version is kept (§4.3) | as D1 |
| D4: an import that cannot be put in place waits and is tried again at each start (§4.5) | as D1 |
| D5: unpacking runs in the background with NVDA's "please wait" dialog (§4.7) | as D1 |
| D6: the unpacked files are not flushed to the disk; only `files.json` is. A power loss is too unlikely to make every import slower (§4.7, §8) | Decided by the user (2026-12-26) |
| No dialog at NVDA's start; failures are told in the Speech Engine panel and the log | Decided by the user for phase 5 (2026-12-26) |

Goals: after every start each engine is completely old or completely new, or is not loaded in that session (the two exceptions are in §4.5 and §8); nothing the user has is lost; the user is told in words when an import is waiting.

Non-goals: new packages or downloads (phase 6); a way to go back to the previous version; a check that a new engine works; files copied by hand; archives with a wrong folder layout.

## 3. What is loaded and locked

| Engine | Loaded from the workspace | When, and until when |
|---|---|---|
| VE | data: `lib/<arch>/msvcr110.dll`, `ve.dll`, `vplatform.dll`; `common` and the voices are given to the engine as folders (`E:VE/package/driver/ve2/__init__.py:88-97`, `:104-109`) | when its core is made; the DLLs are freed when WorldVoice is terminated (`:148-163`) |
| Cerence | data: `lib/x64` or `x32`, `ve.dll`, `vplatform.dll`; `common`, voices (`E:Cerence/package/driver/ttsapi/__init__.py:85-91`) | as VE (`:142-155`) |
| RHVoice | package: `driver/lib/<arch>/RHVoice.dll` (`E:RHVoice/package/driver/__init__.py:150-155`); data: `RHVoice/voice/*` (`E:RHVoice/package/__init__.py:480-501`) | the DLL is never freed: nothing calls `FreeLibrary` |
| IBM | package: `driver/ibmtts_host32.dll` runs in a helper process, `rundll32.exe` (`E:IBM/package/driver/_ipc.py:96-107`), which loads `eci.dll`; the voices (`*.SYN`) are DLLs too. NVDA rewrites the path in `ECI.INI` when it is wrong (`_ibmeci.py:298-319`) | the helper ends when the core is terminated (`_ibmeci.py:531-532`). In a 32-bit NVDA the DLL is loaded into NVDA itself (`:336-340`) and never freed |
| Neural | package: the Speech SDK DLL, loaded when the module is imported (`E:Neural/package/driver/speechapi/__init__.py:4-5`); data: `Neural/voice/*` (`E:Neural/package/voices.py:27-31`) | from the first import until NVDA ends, even if the engine is off: opening the Speech Engine panel imports every engine (`engineRegistry/__init__.py:50-56`) |

- **Windows** refuses to write to or delete a loaded DLL, but lets it be renamed ([Microsoft: Dynamic-Link Library Updates](https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-updates)). Any other open file can be renamed only if it was opened with `FILE_SHARE_DELETE` ([CreateFile](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-createfilew)). How the native engines open their voice data is **unverified**.
- **Python files** are not locked. Overwriting them does not change modules that are loaded, but a module that is imported later comes from the new version.
- **After Cancel** today, the user goes on with this mixture for hours. VE, for example, runs the old Python code. When the synthesizer is changed and changed back, it loads its DLLs again from disk (`N:synthDriverHandler.py:529-537`), and these may be new. The first sign may be a crash in the middle of work.
- **Data-only archives** have the same problem: `VE/lib` and `VE/common` belong together, and the bundled VE reads them as well.
- **User files inside a package**: IBM reads dictionaries (`<language>main.dic`, `root.dic`, `abbr.dic`) and an optional `etidev.dll` from `IBM/IBM/driver/ibmtts/` (`_ibmeci.py:595-613`, `:329`). No IBM archive in `ref` or the engine repository has them, so where they exist, the user put them there. A package folder therefore cannot simply be exchanged as a whole.

## 4. Design

### 4.1 The approaches compared

| | Always all old or all new? | Verdict |
|---|---|---|
| (a) unpack aside, put in place at the next start | Yes. Until the restart nothing has changed, also after Cancel. NVDA has loaded nothing yet at that point, and each step can be repeated or undone | **chosen**. NVDA installs add-ons this way (`N:addonHandler/__init__.py:543-545`, `:646-657`) |
| (b) rename the files in use, write the new ones at once | On disk yes, with the same bookkeeping as (a), but not in the running NVDA: old code in memory with new DLLs and data on disk until the restart (§3). Microsoft gives the same warning for this method. Voice data may not be renamable | rejected |
| (c) refuse while the engine is loaded, or stop it first | It may be the voice the user hears. RHVoice, Neural and 32-bit IBM never free their DLLs, so stopping does not help; loaded Python modules stay too. Refusing means: switch the engine off, restart, import, switch on, restart | rejected |
| (d) only tell the user | No. The mixture is there, and a second import after a restart meets the same locks, because the engine is loaded again | rejected |

(a) uses the rename of (b), at a moment when it is harmless.

### 4.2 At the import

A new module `engineRegistry/archive_import.py` replaces `G:coreArchive.py`. It uses only Python's standard library, because `installTasks.py` loads it by path (`installTasks.py:17-19`).

```
WorldVoice-workspace/_import/
  1/new/VE/VE/...    the unpacked archive
  1/files.json       the archive's name and the list of its files; written last
  1/old/...          only while the import is being put in place: the replaced files
  2/...              the next import
```

1. Unpack every member into `_import/<n>/new`, where `n` is one more than the highest number there.
2. Read the engine manifests **in the unpacked files** and refuse the import if one needs a newer WorldVoice, with today's message. `_import/<n>` is deleted; the workspace is unchanged.
3. Write `files.json` under another name, flush it to the disk, rename it. Only now does the import exist. The flush makes sure that the list, which everything later relies on, is complete when it has its name.
4. Ask about the restart.

If anything fails (corrupt or encrypted archive, full disk, no write access), `_import/<n>` is deleted and the user hears "Import fail" as today. That now means that nothing has changed.

- **Inside the workspace**, so that every later move is a rename on one volume, also when the whole workspace is a link to another drive. Discovery finds no engine in `_import` (`engineRegistry/discovery.py:106-117`), and older versions of WorldVoice ignore it.
- **Why unpack and not keep the zip file**: unpacking takes the time and can fail for lack of space or because of a bad archive. Both belong to the moment when the user is there.
- **Member names**: `ZipFile.extract` drops drives, roots and `..`, and replaces characters Windows forbids, so nothing leaves `new`. The list holds the paths that were really written. It also makes the check in step 2 exact: `_extracted_parts` and the reading of the zip file (`discovery.py:256-292`), which only imitate extraction and miss the replaced characters, are removed.
- **Members below `_import/`** are left out and deleted at once, as in a zip file of somebody's whole workspace. Only files that will be put in place may be in `new`: §4.5 relies on it.
- **No second pass**: `testzip` (`G:coreArchive.py:17`) reads the whole archive once more, before extraction. It is not needed, because extraction checks each checksum and a failure harms nothing.
- **Two imports before one restart** are put in place in their order, which gives the same result as today. When a new import covers every file of an older waiting one, the older one is dropped. A file counts as covered when the new archive contains it, or when it is a `.py`, `.pyc` or `.pyd` file of a package that the new archive also contains, because the update would remove it anyway. A dictionary or voice inside the package counts only when the new archive contains it. So importing the same archive twice, or a newer version with the same data, leaves one import. Two are never dropped: an import that has an `old` folder, and a sound one that an import of the same top folder waits behind, unless that one is dropped too. Otherwise the data behind it would come before the package it belongs to.
- **Leftovers**: a folder without `files.json` is never an import, and it is deleted at the next start; if Windows refuses, at a later one. Its number is not used again while it exists. When unpacking was interrupted, the log says so.
- **`installTasks.py`** uses the same unpacking for `core/*.zip`. NVDA asks for a restart after installing an add-on anyway. The new version's code unpacks while the old WorldVoice still runs, so no version is compared at that moment. The comparison is made at the start that puts the files in place, with the version of the WorldVoice that starts then, which is the new one. An engine that is too new even for that one waits like any other: the installation goes on, each start logs a warning, and the panel names the engine.

### 4.3 At the start

`engineRegistry/__init__.py` puts waiting imports in place just before `discover_engine_specs` (`:33`). This runs once per NVDA process, when WorldVoice is first imported: with speech (`N:core.py:804`) if WorldVoice is the synthesizer, or else with the global plugin (`N:core.py:928`), and always before any engine module or DLL is loaded. Reloading plugins does not repeat it (`N:globalPluginHandler.py:47-60` removes only `globalPlugins`).

For each import, in order of the numbers:

1. No `files.json`: an unfinished unpacking, or remains of a finished import. Delete the folder. The exception is a folder with files in both `new` and `old`; see "A damaged import" in §4.5.
2. A manifest in it needs a newer WorldVoice than this one: leave it waiting. This happens when WorldVoice was downgraded after the import, or with an archive from the `core` folder. An import that has `old` was begun already and is finished; discovery then refuses the engine and says why, as in phase 5.
3. Check that all listed files are there, then create `old`.
4. Move aside into `old` the Python files that go (§4.4). Then, for each listed file: move the present file to `old`, move the new one to its place.
5. Delete `files.json`. This is the moment the import is complete. Then delete the folder.

Every move is one rename (`os.replace`) and is retried for up to about a second when it is refused. NVDA does the same for its own files, with longer waits (`N:installer.py:785`).

- **A move fails**: all moves are undone, also those of an earlier start that was interrupted: new files go back to `new`, whether they replaced something or not, and the old ones to their places. Then the folders that are empty now are removed, but never a link to another folder. `old` disappears, the old engine is complete again, and the import waits.
- **NVDA or Windows ends in between**: the next start finds `files.json` and `old` and goes on. A file no longer in `new` has been moved already. If it is not in its place either, it is lost, and all moves are undone.
- **Undoing fails as well**: `old` stays, and the engines whose folders the import touches are **not loaded** in this session, neither the bundled nor the workspace copy. The next start goes on. eSpeak, OneCore and SAPI5 are never affected.
- **A folder where a file belongs** is never moved or deleted; it counts as a failed move.
- **Nothing raises**: every import has its own `except Exception`, which logs the error and leaves the import waiting.

**Tried out.** What a start does depends only on the files on the disk. So a search takes every state of the disk that an interrupted start can leave, and in each one interrupts a start at every file operation with a power loss, a lasting refusal, one error and lasting errors, until no new state turns up. This covers any number of interrupted starts after each other. With a package, data and two imports there were 71 states and 6596 starts (`tests/test_archive_import_interruptions.py`). After each start the files were all old, or all new, or the engine was marked as not to be loaded; a read-only start in each state changed nothing. No user file was lost, and one undisturbed start always completed the import. With one file locked for a whole start, each file in turn, the old state came back every time.

### 4.4 What is deleted

| What | Rule |
|---|---|
| Data the archive does not contain: voices, `common`, `lib`, anything else | kept, never touched |
| Files the archive contains | replaced, as today. This includes `ECI.INI` in the IBM package; the engine corrects its path when it loads (§3) |
| In the package, not in the new one: `.py`, `.pyc`, `.pyd` | removed when the archive contains that package's `__init__.py` |
| In the package, not in the new one: all else, such as dictionaries, `etidev.dll`, extra voices, old DLLs | kept |

Python files must go because they can take the place of new ones: an old folder `languageDetection/` with an `__init__.py` wins over a new `languageDetection.py`. WorldVoice cannot tell an outdated data file or DLL from one the user added, so it keeps them. An outdated DLL that no code asks for does no harm.

The old version is deleted once the new one is in place (D3). If the new engine turns out to be broken, the user imports the older archive again.

### 4.5 When an import has to wait

It is tried again at every start. Later imports that touch the same top folder wait too, so that an older file never overwrites a newer one; imports for other engines go on.

The Speech Engine panel names each waiting archive in the place phase 5 made for notices (`G:panels/engine.py:39-48`): static text, read when the focus enters the panel, no new tab stop. The sentence gives no reason, so it is also true for an import that only waits for an earlier one. For step 2 above, the panel shows phase 5's sentence about the needed version instead. The log gives the reason: the file that failed and the error, or that an earlier import comes first. Nothing else is told, because there is no dialog at the start.

The way out for the user: restart Windows, which ends whatever holds the file, or import the archive again, or a newer one, which replaces the waiting import.

**A damaged import** can never be put in place. Either its list cannot be parsed (empty, zeros, cut off, wrong types), or an unpacked file is gone. This is different from a list that Windows does not let us read now: that one is only tried again later. A damaged import waits like any other, the log says that it has to be imported again, and the panel names it. When its list is damaged, the archive's name is lost with it, and the panel shows the names of its folders, such as "VE".

- **Importing again** deletes it, but only when it has no `old`, so nothing in the workspace has been touched. The new import must contain all its files as above, or, because it could never be finished, the packages of all engines in it. So a newer archive works too, even without some of the data.
- **What already waited behind it goes on waiting.** A search over all states of the disk showed why: without the damaged package, the data that was imported after it would go in over the old package, which is the mixture again.
- **With `old`**, its list damaged or missing: the start first moves every file in `old` back to its place and the new ones that took their places to `new`. All files of the user and of the old engine are there again, and the engine is loaded. If a move fails, `old` stays, the engine is not loaded, and the next start tries again. After that the import has no `old`, and importing the file again replaces it. An import made while `old` was still there does not; the file has to be imported once more.
- **What this cannot do**: new files that had already been put in place and replaced nothing stay there, because only the list named them. Mostly they do no harm. A new folder with an `__init__.py` could take the place of an old module of the same name; then the old engine may fail until the file is imported again, which removes everything outdated. The list is written once, flushed and never changed, so this needs a fault of the disk or a hand in the folder, exactly between two starts.

### 4.6 Special starts

- **Secure screens** use a copy of the configuration (`N:nvda.pyw:264-269`), made when the user copies the settings; it includes `_import` (`N:config/__init__.py:346-383`). **The NVDA launcher** works on the user's configuration before the user has decided to install. NVDA's rule for both is not to write (`N:NVDAState.py:336-343`, the same in 2024.1), and WorldVoice follows it: when `shouldWriteToDisk()` is false it changes nothing, uses the old files, and still leaves out an engine that is half in place.
- **Portable copies** work the same way. A portable copy made while an import waits includes it (`N:installer.py:1118-1119`) and puts it in place at its own first start.
- **NVDA started twice**: the second one ends the first (`N:nvda.pyw:147-159`) and waits for its mutex, or gives up (`:187-256`). Two NVDAs on one configuration are possible only in two Windows sessions, for example with a shared portable copy. This is not guarded against.
- **The old NVDA is still ending**: the mutex is released shortly before the process ends (`N:nvda.pyw:316`). DLLs it still holds can be renamed; deleting them may fail, and the next start does it.
- **Phase 5**: discovery runs afterwards and sees finished folders, so "always the workspace copy" is unchanged. On Windows, a file is found whatever its case; folders keep the spelling they have on disk, as today.

### 4.7 Time and space

- **Space**: the new files exist once and are moved, not copied. During an update the old and the new version of the replaced files exist together, until the next start is over.
- **At the start**: only renames, whatever the size. Measured in this container: 400 files of 1 MB in 0.08 s, over existing files 0.16 s; 3 files of 200 MB over existing ones 0.10 s. Without a waiting import, one folder is looked up. When a file is locked, about a second is added for each import. Windows: unverified, §7.
- **At the import**: about as long as before the fix. Three runs each in this container: 60 files of 0.4 MB 0.04–0.07 s before, 0.07–0.09 s now; 400 files of 1 MB 1.0 s before, 0.5 s now; 3 files of 200 MB 0.9 s before, 1.4 s now. Flushing every file to the disk as well took 2–3 s, 18–24 s and 4–5 s; the user decided against it (D6).
- **In the background**: today NVDA is frozen and silent while it unpacks, which is long for large voices. So unpacking moves to a background thread with `gui.IndeterminateProgressDialog` and `systemUtils.ExecAndPump`, as NVDA does when it copies its settings (`N:gui/settingsDialogs.py:1013-1023`; both exist in 2024.1). NVDA keeps speaking and beeps or says "Please wait". Phase 6 needs it for large voices, too.
- **In the thread** only files are touched and the log is written; paths and the version are read beforehand, and translations and dialogs come afterwards. `ExecAndPump` raises an error of the thread again in the GUI thread. In 2024.1 it does not hand back a result (`funcRes` came later), so the function stores it itself. Choosing File Import again meanwhile only says "Please wait while the file is imported."
- **NVDA is asked to exit meanwhile**: it closes its windows, and the process ends when the unpacking is done, because `ExecAndPump` waits for it. The import is then complete, and no question is asked (`N:gui/message.py:136-140`). On a **restart** the new NVDA is started before the old one has ended (`N:core.py:479-483`) and ends it by force after four seconds (`N:nvda.pyw:110-140`). An unpacking that needs longer is lost: nothing has changed, the remains are deleted, and only the log tells it.

### 4.8 In the code

- `engineRegistry/archive_import.py` (new): `unpack(archive_path, workspace, refusal)` and `place_imports(workspace, refusal, logger, writable)`. `refusal` is a function that names the engines that are too new.
- `engineRegistry/discovery.py`: `archive_engines_too_new` and `_extracted_parts` give way to one function that reads the manifests of an unpacked import.
- `engineRegistry/__init__.py`: `import_archive(path)`, which replaces `engines_too_new`; `WAITING_IMPORTS` for the panel; engines that are half in place are left out of `ENGINE_SPECS`.
- `G:__init__.py`, `G:panels/engine.py`, `G:utils.py`, `installTasks.py`: use it. `G:coreArchive.py` is deleted.

## 5. What users hear

| Step | Today | New |
|---|---|---|
| Choosing the file | silence while it is unpacked | "Import File", "Please wait while the file is imported.", then beeps or "Please wait", as set in NVDA |
| The archive is broken, the disk is full | "Import fail" | the same, and nothing has changed |
| The engine needs a newer WorldVoice | the message of phase 5 | the same |
| Unpacked | the restart question, also when files were skipped | the restart question, new wording |
| OK | NVDA restarts, perhaps with a mixed engine | NVDA restarts with the new engine; no message |
| Cancel | mixed files from now on | nothing changes; the new files are used after the next start of NVDA |
| It could not be put in place | nothing | the old engine speaks; the Speech Engine panel and the log tell it |
| It could not be undone either (very rare) | – | the engine is missing until a later start, as in phase 5 §3.5; panel and log tell it |

### Strings

| English | zh_TW (proposed) |
|---|---|
| `Please wait while the file is imported.` | `正在匯入檔案，請稍候。` |
| `The file has been imported. The new files will be used after NVDA restarts; until then, nothing changes. Do you want to restart NVDA now?` | `檔案已匯入，重新啟動 NVDA 後才會使用新的檔案，在此之前不會有任何改變。要立即重新啟動 NVDA 嗎？` |
| `The imported file {file} is not in use yet. WorldVoice tries again each time NVDA starts. If you keep seeing this message, restart Windows or import the file again.` | `匯入的檔案 {file} 尚未生效。每次啟動 NVDA 時，WorldVoice 都會再試一次。如果一直看到這則訊息，請重新啟動 Windows，或重新匯入這個檔案。` |

The second replaces "For the new file to import, NVDA must be restarted. Are you want to restart NVDA now ?", which is wrong now: the file has been imported. Each gets a `# Translators:` comment. The buttons and the titles stay.

zh_TW readme, "下一版更新", proposed:

- `**匯入檔案不再留下新舊混合的語音引擎：** 匯入的檔案現在會先放在一旁，下次啟動 NVDA 時才一次換上。以前更新正在使用的語音引擎時，使用中的檔案會被略過，留下新舊混合、可能無法使用的語音引擎。匯入後選擇取消時，原本的語音引擎會維持不變，直到 NVDA 重新啟動。無法更新檔案時（例如檔案被其他程式使用），會繼續使用原本的語音引擎，下次啟動 NVDA 時再試，語音引擎面板會說明。壓縮檔裡沒有的檔案，例如您自行加入的語音資料與字典，都會保留。`

`docs/engine-interface.md` gets two sentences: an import takes effect when NVDA starts, and which files of an older package are removed.

## 6. Effects

- **Engine repository**: none. No public name changes; `engine_tests` do not use the import. Its suite is run before the merge.
- **Configuration**: no change.
- **Engines that are mixed today**: importing the archive again repairs them.
- **An engine whose files were missing** used to appear right after an import, without a restart, when the Speech Engine panel was opened. Now it appears after the restart.

## 7. Tests

- **A locked file on Linux**: `os.replace` is patched to raise `PermissionError` for chosen source paths (Python maps both access denied and sharing violation to it), and the waiting time is set to zero. A loaded DLL, which can be renamed but not deleted, is a patched `shutil.rmtree`. File permissions are no use, because the tests may run as root.
- **Every interruption**: the search of §4.3 is a test. The suite runs it with a small package, power losses and lasting refusals, in about three seconds; with `ARCHIVE_IMPORT_SEARCH=full` it runs completely, in about a minute.
- **Any order of imports and starts**: a random test with fixed seeds, in about five seconds. Four to eight steps, each an import, often of an archive imported before, or a start with a file in use or other trouble. After each step an engine that is loaded must be as after its first imports, one after the other, and in the end as after all of them, so every imported file that no later archive replaces is there. The search above has at most two archives, all imported before the first start, so it could not find a fault in dropping an earlier import.
- **Damaged imports**: in every state of the disk that the search reaches, each list is damaged and removed. No user file may be lost, all files of one version must be there, and importing again must give the complete new engine.
- **Import**: corrupt, encrypted and full disk leave no trace and keep an earlier waiting import; names with `..`, drives, roots and `_import/`; the phase 5 cases of engines that are too new, now on unpacked files; the same archive twice; a newer package; package and data in two archives, in both orders.
- **Start**: package, data only, both; removed Python files; IBM dictionaries and `etidev.dll` kept; a folder in place of a file; a missing unpacked file; too new after a downgrade; a waiting import holds back the same folder only; read-only start; an engine that is half in place is not loaded, the own engines are.
- **Registry**: imports are put in place before discovery; no error leaves the module. **Panel, menu, installTasks**: notices, the background call, the archive in `core`.
- mutmut on `archive_import.py`. Tests of `coreArchive.py` and of reading the zip file are rewritten.

**On Windows, by hand** (everything about Windows here comes from documentation, not from a test):

1. IBM and Neural speaking: import a newer package, choose Cancel, go on working, change the synthesizer and back: the old engine works. Restart: the new one. No `_import` folder is left after the start that follows.
2. The same with VE data (`lib`, `common`, a voice) while VE speaks.
3. Hold one file open without sharing deletion, for example with a small PowerShell script, and restart: the old engine speaks, the panel tells it. Release it and restart: the new engine.
4. End NVDA in the task manager right after the restart begins, start again: the engine is complete.
5. The time for a large voice archive, whether "Please wait" is heard, and how much longer the start takes.
6. Copy the settings to the secure screens while an import waits; WorldVoice speaks at the UAC prompt.
7. IBM after NVDA was ended in the task manager: does its helper process hinder the import?
8. Import a zip file with a dictionary in the package folder, then `IBM.zip`, and restart once: the dictionary is there.

## 8. What can still go wrong

| Risk | Answer |
|---|---|
| A power loss or a crash of Windows shortly after an import, before Windows has written the unpacked files to the disk | They may be there with their size, but with zeros in them, and nothing notices it. The next start puts them in place, and the engine may fail. **Importing the archive again repairs it**, as with the version before this fix. An ordinary restart or shutdown of NVDA or Windows is not affected, nor is NVDA ending or crashing at any moment, also while files are put in place: Windows still writes them. Accepted by the user (D6) |
| Power loss on FAT or exFAT, as on many USB sticks with portable copies | These have no journal; nothing can be promised. NTFS records its changes in a log ([NTFS overview](https://learn.microsoft.com/en-us/windows-server/storage/file-server/ntfs-overview)); that renames survive in their order is expected but unverified |
| Two archives that belong together, and only one is put in place | Each import is complete in itself. The same top folder keeps the order, so a later part never arrives without the earlier one |
| One engine folder, not the whole workspace, is a link to another drive | The rename fails, the import waits, the old engine stays. Copying between drives would need steps of its own for a crash; left out because it is rare |
| The user never opens the Speech Engine panel and does not notice that an update is waiting | Follows from the rule against dialogs at the start. The old engine works |
| An import waits because its engine needs a newer WorldVoice, which only happens after a downgrade or with an archive from the `core` folder, and the user then imports an older version of that engine | It replaces the waiting one, unless that one also has files other than Python files that the older archive lacks, inside the package or beside it, or something else waits behind it; then both wait until WorldVoice is updated. The panel names both |
| A damaged import is replaced while data waits behind it | The data now comes before the new package. If a file of that package is in use at the next start, the engine is loaded once with the old package and the new data, until a later start puts the package in place. This needs a damaged import, data behind it and a file in use together. Keeping the damaged one would hold everything back for ever |
| A damaged import had dictionaries or voices that the new archive with the same engine lacks | They go with the damaged import, since it can never be put in place. Import their archive again. Files already in the workspace are not touched |
| Windows does not let WorldVoice list the folder of one import | It waits, and so do later imports for every engine that is installed. If it is half in place, no engine of the workspace is loaded. A later import for an engine that is not installed yet is put in place, and the older one would come over it once it can be read |
| Windows does not let WorldVoice list `_import` itself, or look into the folder of an import at all | Nothing that cannot be read is put in place, and the log says so. If an engine is half in place there, it might be loaded so. Not solved: a start would have to leave out every engine, also when there is nothing to import |
| Long paths | Files are unpacked below `_import\<n>\new`, so their paths are 14 characters longer than in their place. An archive that just fitted into Windows' 260 characters now gives "Import fail", with nothing changed |
| A package folder is a link to a folder on the same drive, as a developer may have it | The import works through the link: it changes the files in the linked folder, and removes Python files there that the archive lacks |
| WorldVoice is downgraded to 7.1 or older while an import waits | It is ignored, and put in place after the next upgrade |
| A read-only file among the replaced ones cannot be deleted | It stays in `_import` and does no harm; each start tries again |
| Files that vanish from `_import` between two starts, for instance through antivirus software | Before the first move all files are checked; if one is missing, nothing is touched, and the import counts as damaged (§4.5). A start that goes on with an interrupted import notices one that is neither in `new` nor in its place, and brings the old files back. A file that had already been put in its place and is replaced by something else there is not noticed |

**When importing the file again does not help**, although the panel suggests it. In each case the old engine stays complete, or is not loaded while files are half in place, and the log names the cause:

| State | What helps |
|---|---|
| A folder is where a file belongs, or a file where a folder belongs | remove it by hand |
| A file is refused at every start: missing rights, or a program that starts with Windows and holds it | close the program or correct the rights |
| The engine's folder is a link to another drive | none; copy the files by hand |
| An import waits for one of these, and does not contain all its files | what helps the first one |
| An import waits for one with an engine that needs a newer WorldVoice, and does not contain all its files | update WorldVoice; the panel says so in the other line |
| Damaged data without a package: a different archive does not replace it, since nobody knows what belongs together | import the same archive again |
| The import was made while a half placed one with a damaged list still had `old` | import once more after the next start |

Removing the import's folder in `WorldVoice-workspace\_import` by hand ends each of them, as long as it has no `old` folder.

Left out: keeping the previous version, a message after success, progress in percent, a button to cancel a waiting import, copying between drives, a lock between two Windows sessions.

## 9. Size

`archive_import.py` has 336 lines without the blank ones, more than the 190 expected from the prototype: folders that become empty, links, errors that must not be hidden, damaged imports, the order of waiting imports, and the log came on top. `coreArchive.py` (35 lines) and the reading of the zip file in `discovery.py` are gone.

There are no open questions for the user.
