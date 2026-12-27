# Phase 6: RHVoice, VE and Cerence become engine packages

Date: 2026-12-27.
Baseline: `master` `69c0837c`. On Windows 2959 passed, 15 failed, 2 skipped; the 15 fail there without any change (9 in `test_generated_unicode_data.py`, 5 in `test_archive_import.py`, 1 in `test_engine_discovery.py`). Engine repository `27e08f3`. Branch `phase6-engine-packages` in both, worktrees `WorldVoice-phase6` and `WorldVoice-engines-phase6`.
Flow: normal flow (`DEVELOPMENT_WORKFLOW.md` §3).

Paths without a prefix are under `addon/synthDrivers/WorldVoice/`. `G:` is `addon/globalPlugins/WorldVoice/`, `E:` the engine repository, `N:` is `ref/nvda/source/`. "The three" are RHVoice, VE and Cerence. "Workspace" is the folder `WorldVoice-workspace` in the user's NVDA configuration folder. "Phase 5" is `2026-12-26-engine-interface-design.md`.

## 1. Decisions

| Item | Decision |
|---|---|
| P1: no migration. Engines bundled in an older version are not moved to the workspace; the release documents tell users to download them again. No dialog, no step in `installTasks.py`, no message at start | Decided by the user (2026-12-27) |
| P3: 7.2 is a transition: it still brings the three, as the zip files of §5 in `addon/core/`, which `installTasks.py` already unpacks. Everything else of this phase stays (§13). It replaces the texts of §7 and the reminder of P1 for 7.2 | Decided by the user (2026-12-27) |
| P2: where packages are hosted and downloaded is out of scope; another system handles it. No document names a place | Decided by the user (2026-12-27) |
| U1 to U3, D4 to D6 of phase 5 stay as they are. U3 is what this phase carries out | Decided by the user (2026-12-25 and 26) |
| Q1: the rule "a workspace copy replaces the bundled one" and its tests are removed (§4.2) | Decided by orchestrator with the recommended default; user may override before merge |
| Q2: only the three can be packaged; IBM and Neural are refused by name, and go on being copied by hand (§5.3) | as Q1 |
| Q3: `export`, `export --check` and their tests are removed (§5.4) | as Q1 |
| Q4: the manifests stay as they are: `defaultEnabled` false for RHVoice, true for VE and Cerence; `minimumWorldVoiceVersion` `"7.1"`; no new `version` (§6) | as Q1 |
| Q5: zip files are stored, not compressed, so that their bytes can be reproduced (§5.2) | as Q1 |

## 2. Problem, goals and non-goals

The add-on ships engines it does not own. Each change of one is committed twice, in the engine repository and here, and reaches users only with a WorldVoice release. IBM and Neural already come as packages; phase 5 made the interface, the version check and the import safe for that.

Goals:

1. The add-on ships eSpeak, OneCore and SAPI5, and no other engine.
2. One command turns a committed engine into a zip file that File Import accepts, and refuses to make a wrong one.
3. A user who imports the package has the engine back with its stored settings; the documents say plainly what is not kept.

Non-goals: everything P1 and P2 exclude; changes to how an engine speaks, to inner drivers or to File Import; making `drivers.py test` run on Windows; packages with voices or with the VE and Cerence libraries, which users have in the workspace already.

## 3. What users notice

Engines affected: the three only. Layers: engine discovery and documents. No runtime, pipeline or panel code changes.

**Imports the package before updating (the recommended way).** Nothing changes. The workspace lies outside the add-on folder, which NVDA replaces as a whole (`N:addonHandler/__init__.py:646-657`). WorldVoice 7.1 already finds the workspace copy (§6).

**Updates first.** At the next start the engine is absent. NVDA gives no message (P1). Text in the languages whose role belongs to the engine is spoken by the main voice (`voices/manager.py:334-339`). After the import and a restart, the engine is available without setting it up:

| Stored | After an update without the engine, then the import |
|---|---|
| Engine on or off | Kept: a hidden engine gets no checkbox and its flag is left alone (`G:panels/engine.py:59-68`). A stored flag wins over the manifest (`engineRegistry/discovery.py:368-372`), so RHVoice comes back on for those who had turned it on |
| Rate, pitch, variant and so on of each voice | Kept: keyed by engine and voice id (`driver/__init__.py:13-14`), written only for a voice whose values change (`voices/settingsRepository.py:95-114`) |
| Speech roles | Kept, with the exception below: an unusable role is skipped, not deleted (`voices/roles.py:32-44`), and saving writes only changed locales (`:55-70`) |
| Libraries, voices and dictionaries in the workspace | Kept (§4.3) |
| **Main voice**, if it is of that engine | **Lost** at the first start without the engine: NVDA finds the voice invalid and stores the one in use instead (`N:synthDriverHandler.py:392-399`, `voices/manager.py:185-191`) |
| **Main voice in a configuration profile** | **Lost** when the profile becomes active before the import, for the same reason (`N:synthDriverHandler.py:600`) |
| **Number language** | **Lost** if only that engine has voices for it: it reads as "Follow surrounding text language" and NVDA saves that (`voices/numberLanguageChoice.py:24-38`, `N:autoSettingsUtils/autoSettings.py:173-179`) |

Exception for the role of the main voice's language: "keep the main locale's voice consistent" is on by default (`confspec.py:18`). As soon as a main voice is set that is not the one WorldVoice would pick itself, that language's role follows it (`voices/manager.py:185-191`, `voices/mainLocalePolicy.py:68-70`). So the old role is overwritten when the user picks another main voice meanwhile. It is also overwritten without any action when the imported engine becomes WorldVoice's own first choice instead of the stored substitute. That choice goes by engine name among the voices for the interface language (`voices/catalog.py:39`, `voices/engineFilter.py:26-40`): Cerence comes before all three built-in engines, RHVoice only before SAPI5, VE after all. Where the role survives, choosing the engine under "Engine" in NVDA's Voice panel gives back its old voice for the interface language (`voices/manager.py:300-313`).

Measured with the real `SynthDriver`, `VoiceManager` and NVDA's own `loadSettings` over a scratch copy of `tests/test_profile_voice_writes.py`: the rows on roles, voice settings, the flag and both main voices, and the exception for all three engines with eSpeak as the substitute. The number language is read from the code only.

NVDA writes the changed main voice to disk with the next save, normally on exit (`N:config/configSpec.py:25`). Then the old one cannot be recovered.

**The three were the only engines turned on.** Without a voice WorldVoice fails to start (`voices/manager.py:86-87`) and NVDA falls back to another synthesizer without storing that (`N:synthDriverHandler.py:543-544`). File Import still works, since the global plugin does not need the synth. After the import and a restart, WorldVoice returns with its old main voice.

**New users** see eSpeak, OneCore and SAPI5.

## 4. The add-on

### 4.1 What goes and what stays

Removed: `driver/RHVoice/`, `driver/VE/`, `driver/Cerence/` (4.2 MB, nearly all of it two RHVoice libraries) and the `.gitignore` entry for a local `driver/Neural/` (`.gitignore:25-26`): a developer's copy belongs in the workspace too.

These look like leftovers and stay:

| Stays | Because |
|---|---|
| `driver/sonic/` | SAPI5 uses it (`driver/SAPI5/__init__.py:71`, `:506-507`), and it is public: VE and Cerence import it on NVDA older than 2025 (`E:engines/VE/package/__init__.py:292-298`) |
| `runtime/`, `text/arabic.py`, completion and drain contracts | public interface (`docs/engine-interface.md`); the packages import them |
| exclusions for `driver/*/driver/` in `pyproject.toml:67`, `:162` and `prek.toml:16` | OneCore has an inner `driver/` |
| `installTasks.py:58-96`, which unpacks `core/*.zip` in the add-on | existing function for custom builds; it is no migration step |
| comments that name an engine as the reason for a runtime rule (`runtime/barriers.py:17-27`, `runtime/segmentHost.py:736`) | still true |

### 4.2 Discovery (Q1)

With only `OWN_ENGINES` in `driver/`, which the workspace cannot replace (`engineRegistry/discovery.py:21`, `:146-155`), the replacement rule (`:220-228`) can never apply in a release. It is removed: `discover_engine_specs` lists the bundled engines, then those of the workspace. U2 still holds, since no engine is in both places. The docstring and the sentence at `docs/engine-interface.md:31` go too; "`Espeak`, `OneCore` and `SAPI5` … cannot be replaced" (`:32`) stays.

Not chosen: keeping the rule for developers who copy an engine into `driver/`. It costs a rule and about nine tests for a layout nobody ships, and the new guard test (§8) reports such a copy.

Everything about workspace packages stays: the case rule (`:104-115`), the version check (`:239-246`), the refusal in File Import (`:254-279`).

### 4.3 The import keeps data

Nothing has to change. Checked with real `archive_import` and `discovery` code and zip files made as in §5, for each of the three:

- workspace without a folder for the engine: the package is created;
- workspace with `VE/lib/…` or `RHVoice/voice/…` but no inner package folder, which is what an updating user has: missing folders are made (`engineRegistry/archive_import.py:363-365`) and the data is unchanged;
- the same with a folder called `ve`: the package lands in it and is found.

An import removes only old `.py`, `.pyc` and `.pyd` files inside the package (`:315-331`), never data next to it.

## 5. The engine repository

### 5.1 The command

```
python tools/drivers.py package ENGINE --to FOLDER
```

It writes `FOLDER/<Engine>.zip` (`VE.zip`; File Import and its notices show this name) in one step (`files.write_file`), replacing an older one, and prints path, size, SHA-256 and the commit. The person who publishes the file records these. Exit code 1 when refused; nothing is written then.

It refuses when:

- the engine is not one of the three (§5.3);
- a sync is not finished (`sync.unfinished`, `E:tools/enginesync/sync.py:96-111`);
- the engine has uncommitted changes, or `engine.json` problems. `sync._check_ready` (`:126-130`) checks both and becomes public.

### 5.2 What is in the file

Built from what is known, not by leaving things out:

1. every file git has under `engines/<Engine>/package/` at `HEAD`, read from git, so an editor's line endings cannot get in;
2. every binary `engine.json` lists for the engine, read from `package/driver/`; `problems()` has just compared its SHA-256 (`E:tools/enginesync/records.py:153-166`).

Bytecode, ignored files and anything private is in neither list. Paths are `<Engine>/<Engine>/…` with forward slashes, as `docs/engine-interface.md:14-26` asks.

Reproducible: names sorted, date 1980-01-01, fixed system and mode bits, `ZIP_STORED` (Q5). Compressed bytes depend on the zlib version (Python 3.14 on Windows has zlib-ng), so the same commit would give other files on another machine. The price is small:

| Package | Files | Stored | Compressed |
|---|---|---|---|
| RHVoice | 6 | 4.0 MB | 1.5 MB |
| VE | 9 | 91 KB | 30 KB |
| Cerence | 9 | 91 KB | 30 KB |

**License.** `driver/gpl-3.0.txt` is a tracked file of RHVoice's package, so it is in the zip; a test names it. For VE and Cerence see §12.

### 5.3 IBM and Neural (Q2)

`package` accepts the names `RHVoice`, `VE` and `Cerence` only. IBM's `driver/ibmtts/` holds the user's own engine and voices, which must never be handed out. A second guard does not depend on the name: `package` refuses an engine with a binary whose `origin` is not `"upstream"`. All of `ibmtts/` is `"user-supplied"` in `E:engines/IBM/engine.json`, and git ignores it.

Not chosen: an IBM package without voices. It would be useless to anybody without them, and a mistake there cannot be undone. Neural could be packaged technically (22 MB, all binaries `upstream`), but handing out Microsoft's Speech SDK libraries is a decision of its own. Their README paragraph about copying the package by hand stays.

### 5.4 What `package` replaces (Q3)

- `export`, `--check`, `EXPORTED`, `compare` and `E:tests/test_export.py` go: there is no copy in WorldVoice to keep equal. `SHARED_TESTS` (`E:tools/enginesync/export.py:11-19`) moves to `suite.py`, its other user being `run_tests` (`E:tools/drivers.py:69`).
- `E:engine_tests/layout/test_addon_layout.py` goes; `test_workspace_layout.py` stays and is extended (§8).
- `_outer_problems` stays; its docstring (`records.py:140`) names `package` instead of `export`.
- README: the `export` row and example, the layout line for `engine_tests/layout/`, "because `export` would copy it", the paragraph "RHVoice, VE and Cerence are committed in WorldVoice too", and "IBM and Neural are not part of WorldVoice" (now none of the five is). New: how to make and check a package, and that a change reaches users only through a new package.

### 5.5 The tool on Windows

`store/` and the binaries are on the user's Windows machine, and there every command of `drivers.py` ends with `AttributeError: module 'signal' has no attribute 'SIGHUP'` (`E:tools/drivers.py:39`). `clean_up_when_ended` will use only the signals that exist. That is enough for `package`; `test` also needs process groups (`E:tools/enginesync/suite.py:76`) and stays for Linux.

## 6. Versions and older WorldVoice

`minimumWorldVoiceVersion` stays `"7.1"` for the three. WorldVoice 7.1 ignores that field and `version` alike. It lists the bundled and the workspace copy separately and loads both, and the later one, the workspace's, is used (`git show 7.1:…/engineRegistry/discovery.py:132-150`, `:222-235`). The panel shows one checkbox, since it joins them by name (`git show 7.1:addon/globalPlugins/WorldVoice/panels/engine.py`, `:40-42`). Its File Import unpacks the same layout directly. WorldVoice older than 7.1 was not checked in this phase.

Measured with the add-on of tag 7.1 under today's tests, after one keyword 7.1 does not know was taken out of the scratch harness: 578 engine tests pass, 9 fail. The 9 are the tests of a resume after an ignored pause, whose fix is in WorldVoice (`LeasedPlayer.pause`, `af3c5580`) and which 7.1's own engines lack too. The packages are therefore no worse on 7.1 than what 7.1 ships.

`defaultEnabled` stays (Q4). Not chosen: true for RHVoice, because somebody who imports it wants it. It would change the engine list of users who never chose, and one checkbox in the Speech Engine panel is enough. The readme names that step.

No package gets a new `version`: WorldVoice reads none, and SHA-256 and commit identify a file.

## 7. Documents and strings

No location is named anywhere (P2). English and zh_TW are changed here; the other languages are left to their translators and keep the old text until then.

| File | Change |
|---|---|
| `readme.md:3`, `addon/doc/zh_TW/readme.md:3` | without RHVoice in the list of engines |
| `readme.md:95`, zh_TW `:106` | see below |
| "Next Update" in both | a new first entry, see below |
| zh_TW `:121` "可以單獨更新語音引擎" | removed: it describes the bundled copy and how to get back to it, which is no longer possible, and it was never released |
| zh_TW `:120`, `:122` | stay; still true |
| `buildVars.py:24` and `nvda.po:546-550` (zh_TW) | see below |
| `docs/engine-interface.md:31` | the replacement sentence goes (§4.2) |
| history entries (`readme.md:122`, zh_TW `:141`) | stay |

Note on engines (`readme.md:95`):

> * WorldVoice comes with eSpeak, OneCore and SAPI5. Any other speech engine, such as RHVoice, VE or Cerence, is a separate download: import its zip file with "File Import" in the WorldVoice submenu of the NVDA menu, and restart NVDA. If its voices do not appear, check in the WorldVoice speech engine panel that the engine is turned on; RHVoice is off at first.

> * WorldVoice 內建 eSpeak、OneCore 與 SAPI5。其他語音引擎（例如 RHVoice、VE、Cerence）需另外下載：在 NVDA 功能表的 WorldVoice 子功能表中選擇「檔案匯入」，匯入下載的 zip 檔，再重新啟動 NVDA。如果沒有出現它的語音，請在 WorldVoice 語音引擎面板中確認已勾選該語音引擎；RHVoice 預設不啟用。

Changelog entry:

> * **RHVoice, VE and Cerence must be downloaded again:** WorldVoice no longer includes these three speech engines. If you use one of them, download it again and import it with "File Import". It is best to do this before you update WorldVoice: then all settings stay as they are. If you update first, the engine is missing until you import it. Its voices, voice settings and on/off state are kept, but you may have to choose the main voice, the speech role of its language and the number language again, also in configuration profiles.

> * **RHVoice、VE 與 Cerence 需要重新下載：** WorldVoice 不再內建這三個語音引擎。如果您使用其中任何一個，請重新下載，並以「檔案匯入」匯入。建議在更新 WorldVoice 之前先匯入，這樣所有設定都會維持原樣。如果先更新，匯入之前無法使用該語音引擎；它的語音、語音參數與啟用狀態都會保留，但可能需要重新選擇主要語音角色、該語言的地區語音角色與數字語言，組態設定檔中也一樣。

`addon_description`:

> Multilingual synthesizer add-on: auto-switches voices across eSpeak, OneCore, SAPI5 and separately downloaded engines based on text language.

> 多語系語音合成器附加元件：根據文字語言自動切換語音角色，跨 eSpeak、OneCore、SAPI5 與另外下載的語音引擎。

The new msgid leaves six other languages with the English description until they are translated (ar, ru, tr, uk, zh_CN, zh_HK).

`addon_changelog` (`buildVars.py:29`) is what the Add-on Store shows under "What's new" (`N:gui/addonStoreGui/viewModels/store.py:297-314`), so users can read it in time to import first. The user writes it with the version; proposed: "RHVoice, VE and Cerence are no longer included: download and import them before you update."

**Merge conflict.** The user's main checkout has an uncommitted `addon_version` 7.1 to 7.2 in `buildVars.py:26`, two lines below the description. This phase does not touch the version. Git will refuse to merge into the changed file until that edit is committed or set aside, and may then report a conflict in these lines; keep both changes.

## 8. Tests

**WorldVoice**

| Test | Change |
|---|---|
| `test_engine_discovery.py:632-634` | becomes the guard: folders in `driver/` with a manifest are exactly `OWN_ENGINES`, with nothing subtracted |
| `test_native_strategy_guards.py:46-49` | the packages in `driver/` are the engines in `SOURCES` and `sonic`, with nothing subtracted |
| `test_engine_discovery.py:519-630` | the replacement tests go. Kept without a bundled VE: the folder that differs in case (`:603`), own engines are not replaced (`:620`), a data folder is no package (`:584`), and a broken manifest is reported (`:576`) |
| `test_engine_discovery.py:640-710` | the table of unreadable folders keeps its cases. Its VE is in both places today; it will be in the workspace only, so it is absent where its folder cannot be read |
| `source_rules.py:16-18` `ENGINES_KEPT_ELSEWHERE` | goes, with its uses in four test files; `without_engines` stays, the engine repository imports it (`tests/shared_helpers.py:50`) |
| `test_profile_voice_writes.py` | new: start without the engine of the main voice; roles, voice values and engine flag are unchanged in the normal configuration and in a profile. This is the promise of the changelog entry |

**Engine repository**

| Test | Proves |
|---|---|
| `tests/test_package.py`, on the fixture engine | refusals: unknown or excluded name, uncommitted change, untracked file, `engine.json` problem, unfinished sync, a binary that is not `upstream`; an old zip survives a refusal; two runs give equal bytes, also with other file dates; no `__pycache__` |
| the same, on the records of the five | the three are accepted; IBM and Neural are refused, and IBM by its origin alone too |
| `engine_tests/layout/test_workspace_layout.py` | its fixture builds the zip and puts it into the workspace with WorldVoice's real `archive_import` (`unpack`, `place_imports`) instead of `copytree`; the existing tests then show that it loads, names missing files, is ready and speaks. New cases: data already there is unchanged, a folder in other case, an older package with a module that is gone. RHVoice's has `gpl-3.0.txt` |
| `tests/test_drivers.py` | `package` in place of `export`; the tool starts without `SIGHUP` and `SIGQUIT` |

The layout tests must not need the third-party binaries, which a fresh clone lacks; the function that writes the zip therefore takes a mapping of paths to bytes. The command fills it from git and the checked binaries, the layout tests from the working files, with stand-ins for missing binaries.

`load_source` is already shared with the engine repository, so the layout tests need no new shared helper.

**By hand, on Windows with NVDA** (a real library and the sound cannot be tested otherwise)

1. `package` for each of the three; twice, with equal SHA-256.
2. Released 7.1 with VE as main voice: import, restart, update, restart. Main voice, roles, rates, a profile and the number language are unchanged.
3. The same, but update first: what §3 says is kept and lost, for VE and for Cerence. The log has no error.
4. Import each package over a workspace that has only data. Speak, cancel, pause, change voice and rate.
5. RHVoice in 32-bit and 64-bit NVDA; with voices from voice add-ons and from `RHVoice/voice`; it is off for a new configuration.
6. Only VE turned on, then update: NVDA speaks with another synthesizer, File Import works, WorldVoice comes back after the restart.
7. A second import while the engine is in use; the Speech Engine panel; a secure screen after "Use currently saved settings".

## 9. Effects

| Area | Effect |
|---|---|
| Configuration format | none; no new key, nothing is migrated |
| Workspace | none, except by an import |
| Public interface (U1) | unchanged; the replacement rule was no interface for engines |
| Installed IBM, Neural and other packages | none |
| Performance | start: three folders fewer to look at |
| Braille, secure screens | none |

## 10. Error handling

No new path at run time. An absent engine is the state "engine turned off", which exists today. A broken, too new or half-placed import is handled as since phase 5 and `2026-12-26-import-files-in-use-design.md`. The command reports a refusal as one `EngineError` line with what to do.

## 11. Order of work

1. Engine repository: start on Windows, `package`, tests over the zip. `export` still works.
2. WorldVoice: remove the three and the rule, tests, documents. The engine tests pass against this branch (`drivers.py test all --worldvoice …`, on Linux).
3. Engine repository: remove `export`, `test_addon_layout.py`, README.
4. Checks by hand (§8), with packages built from the final commit.
5. Release: the packages must be available before the WorldVoice version that lacks the engines.

Risks: users who update without reading lose their main voice (§12, question 1). A later WorldVoice change can break an engine that is no longer in the same release; the public interface and `test all` before a merge guard against that.

## 12. Questions

1. **The main voice after an update without the engine.** (a) Accept the loss and say so in the documents, as written here. (b) WorldVoice remembers a main voice that is missing and returns to it when it is back. That needs a new configuration value for each profile, since NVDA overwrites its own, and rules for when to forget it; it would also help in other cases, such as a voice add-on that was removed for a while. Recommended: (a). It fits P1, and importing first avoids the loss. **(a): Decided by orchestrator with the recommended default; user may override before merge.** It follows from the user's decision P1.
2. **License text in the VE and Cerence packages.** Neither upstream driver contains a license file, and `engine.json` records none. In the add-on they were covered by its manifest, which names GPL v2 (`buildVars.py:47`); a separate zip says nothing. (a) Add WorldVoice's `COPYING.txt` to both packages for WorldVoice's own outer layer. (b) Leave them without. Recommended: (a), if the user confirms that the inner drivers may be handed out under those terms. That could not be determined from the repositories. **(b): Decided by the user (2026-12-27).** The packages of VE and Cerence carry no license text; RHVoice's `gpl-3.0.txt` stays in its package.

## 13. The transition in 7.2 (P3)

`addon/core/` holds `RHVoice.zip`, `VE.zip` and `Cerence.zip`, made by `package`. When the add-on is installed, `onInstall` unpacks them as imports, and the next start puts them in place before it looks for engines. So the engine of the main voice is there at the first start with the new version, and nothing in the table of §3 is lost.

- The files are committed: the release is built from the repository (`.github/workflows/build_addon.yml`).
- Each installation replaces the program files of the three in the workspace, also newer ones. Voices, libraries and dictionaries are kept (§4.3).
- VE's and Cerence's zip files hold no library and no voice; RHVoice's holds its own two libraries. A test names them.
- `addon_description` and the first paragraph of the readme go on naming RHVoice.
- The change after 7.2: delete `addon/core/`, its two tests in `tests/test_core_install.py`, and the sentences on 7.2 in the readmes. Users who skip 7.2 then need the reminder and the texts of §7.
