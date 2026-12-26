# Phase 5: a public interface for engines, a minimum WorldVoice version, one listing per engine

Date: 2026-12-26.
Baseline: `master` `d192b9a`, 2646 passed, 0 skipped; engine repository `3f25cfe`, 631 passed. Branch: `feat/engine-interface`, worktree `/workspace/WorldVoice-engine-interface`.
Flow: normal flow (`DEVELOPMENT_WORKFLOW.md` §3).

Paths without a prefix are under `addon/synthDrivers/WorldVoice/`. `G:` is `addon/globalPlugins/WorldVoice/`, `E:` the engine repository `/workspace/WorldVoice-engines/`, `N:` is `ref/nvda/source/`. "The five" are RHVoice, VE, Cerence, IBM and Neural. "Workspace" is the folder `WorldVoice-workspace` in the user's NVDA configuration folder.

## 1. Decisions

| Item | Decision |
|---|---|
| U1: the parts of WorldVoice that engines need are a public interface that is not changed lightly; an engine names the minimum WorldVoice version it needs, and a clear message appears when that is not met | Decided by the user (2026-12-25) |
| U2: an engine in both the add-on and the workspace is listed once; the workspace copy is always used, and the log says so | Decided by the user (2026-12-25) |
| U3: users download and import engine packages themselves; the packages, and removing the three from the add-on, are phase 6 | Decided by the user (2026-12-25) |
| D1: today's modules are the interface; no new facade module (§3.1) | Decided by orchestrator with the recommended default; user may override before merge |
| D2: the manifest field is `minimumWorldVoiceVersion`; the five get `"7.1"` (§3.3) | as D1 |
| D3: a missing or malformed field refuses nothing (§3.3) | as D1 |
| D4: File Import refuses an archive with an engine that needs a newer WorldVoice, before it extracts anything (§3.4) | as D1 |
| D5: after NVDA starts, a dialog says why an enabled engine is missing, once for each distinct state (§3.4) | as D1 |
| D6: eSpeak, OneCore and SAPI5 cannot be replaced from the workspace (§3.5) | as D1 |

## 2. Goals and non-goals

Goals:

1. Engine authors know what they may use, and WorldVoice's own test suite fails when somebody breaks it.
2. A user whose engine needs a newer WorldVoice is told so in words, by speech, instead of an engine that is silently missing.
3. Importing a newer copy of an engine that also ships in the add-on uses that copy, always.

The three still ship in the add-on, and the phase can be released by itself.

Non-goals:

- Everything of phase 6 (U3).
- A facade module, an interface number, or a maximum version (§3.1, §3.2).
- A message for an engine that is broken for another reason: hidden and logged, as decided for `feat/hide-unavailable-engines`.
- Changes to inner drivers, to the runtime or to how engines speak.
- Engine files that are in use during an import: they are skipped and only logged (`G:coreArchive.py:26-34`). See §9.

## 3. Design

### 3.1 The interface

**What it is.** The public names are those the five use, read from their packages by a syntax-tree inventory; appendix A lists them with their signatures. They include some that look private: engines override `LeasedPlayer._callback`, `_feed_admitted` and `_stop_failed`, read its `_host` and `_player`, and must set `_segmentHost` for `SegmentHostSpeaker`. What WorldVoice asks of an engine is the other half (appendix B). Everything else may change at any time.

**Where it is (D1).** Two ways were weighed:

| | (a) today's modules, documented | (b) one new module that re-exports everything |
|---|---|---|
| Installed IBM, Neural and `ref/Aisound` | work unchanged | need the old paths, so these stay public anyway |
| Freedom to move internals | an old module can become a re-export when code moves | the same, plus the new module |
| The five | no code change, run on WorldVoice 7.1 | must change their imports and then need the release that has the new module |
| Cost | a table, a test, a document | the same, plus a second set of paths |

(a) is chosen: (b) adds a second path and frees nothing. Only `driver` is called public today (`driver/__init__.py:3-6`); that docstring will name the document below, and the other public modules (`runtime/segmentHost.py`, `engineControl.py`, `playbackWork.py`, `barriers.py`, `text/arabic.py`, `workspace.py`, and `driver/sonic/`, documented in its `__init__.py`) get one docstring sentence each that says the same.

`driver.sonic._sonic` is NVDA's own sonic module, copied for NVDA 2024, and VE and Cerence import it only on NVDA older than 2025 (`E:engines/VE/package/__init__.py:292-298`). It is public as long as WorldVoice supports such an NVDA (`buildVars.py:39`: 2024.1).

**The document.** `docs/engine-interface.md`, one or two pages for engine authors: folder layout, manifest fields, appendices A and B as tables, the rules of §3.2, and what an engine sees when a rule is broken. `docs/README.md` links it as the one document there that is kept current. Nothing about it goes into the user readme.

### 3.2 How it may change

- **Add** freely: a new name, a new optional argument, a new hook with a working default. The document says since which version it exists. An engine that uses it raises its minimum version. A new member of a class that engines subclass must not take a name the five already use for their own; the engine repository's rules report that (`source_rules.Index`).
- **Deprecate**: the old form keeps working for at least one release and logs a warning that names the engine and the new form, as `synth_driver_class` does (`engineRegistry/discovery.py:190-202`).
- **Remove** only in a new major version (8.0), after a deprecation, and named in the readme.

An engine that still uses something removed fails its import or the check for old names, is logged as an error and is hidden (`engineRegistry/discovery.py:203-219`). No maximum version is added: an engine cannot know which later version will break it.

### 3.3 The minimum version

**In the engine**, optional, in `manifest.json` next to `label` and `defaultEnabled`:

```json
"minimumWorldVoiceVersion": "7.1"
```

`version` is taken: RHVoice and IBM use it for their own version, which WorldVoice does not read.

**WorldVoice's own version** is `addonHandler.getCodeAddon().manifest["version"]`, read once in `engineRegistry/__init__.py`. That module already calls `initTranslation()` (`:22`), which itself starts with `getCodeAddon()` and raises outside an add-on (`N:addonHandler/__init__.py:959-967`), so nothing new can fail, and a developer copy without a manifest does not run today either. NVDA requires the field (`N:addonHandler/__init__.py:1117`) but calls it "not necessarily semantic" (`:587`).

**Comparison.** The engine's value must be numbers with dots and nothing else (`[0-9]{1,9}(\.[0-9]{1,9})*`). Of WorldVoice's own version only the numbers at its start count. Numbers compare as numbers; zeros at the end do not matter.

| Engine asks | WorldVoice is | Result |
|---|---|---|
| `7.2` | `7.2`, `7.2.0`, `7.10`, `8.0` | used |
| `7.2` | `7.1`, `7.1.9`, `7.1-test-1` | refused |
| `7.2` | `7.2-test-round10-1-9999`, `6.2-master-…` | used; refused (a test build counts as its number) |
| `7.2` | `2026.11.5` (date builds) | used |
| `7.2` | `dev` (no number at the start) | used |
| no field | any | used, as today |
| `7.2` as a number, `"v7.2"`, `"7.2-beta"`, `""`, a list | any | used; a warning in the log says the value is ignored (D3) |

D3 errs towards the engine working: a typing mistake must not take away somebody's voice.

Only workspace packages are compared. A bundled engine is part of this WorldVoice, so its field is not read; a build from `master`, whose `buildVars.py:26` still names the last release, can therefore never refuse its own engines.

**The five get `"7.1"`.** Measured: with the `addon/` of tag 7.1 under today's tests, the five pass all 631 tests, after one keyword was taken out of the scratch test harness that 7.1's voice manager does not know. With 7.0 they pass 625; the other 6 call a discovery function that 7.0 lacks. 7.0 may work too, but it is not claimed. Rule from now on: when an engine starts to use a newer name, `buildVars.py` must name that version before the engine's minimum does.

**What cannot be helped.** WorldVoice 7.1 and older ignore the field. An engine that needs more then either works or disappears with a line in the log, as today.

**In the code.** `EngineSpec` gets a last, optional field `needs_worldvoice` (the version asked for, when not met). `discover_engine_specs` gets an optional keyword `worldvoice_version`; the engine repository's calls without it stay valid (`E:engine_tests/layout/test_addon_layout.py:24`, `test_workspace_layout.py:57`). `load_engine_class` returns `None` for such a spec before it imports anything. So the engine is absent from voices, engine lists and the panel's checkboxes, and its stored settings are not touched.

### 3.4 The message

One sentence for each engine, the same everywhere:

> The VE speech engine needs WorldVoice 7.3 or later, but this is version 7.2. Update WorldVoice to use this engine.

1. **Log**, once per NVDA start, as a warning: `Skipping VE engine candidate: it needs WorldVoice 7.3 or later, and this is 7.2`.

2. **File Import (D4).** Before extracting, WorldVoice reads the `<E>/<E>/manifest.json` entries of the archive. If one asks for a newer WorldVoice, nothing is extracted, and a dialog with title "Import File" and an OK button shows the sentence and "Nothing was imported. Import the file again after updating WorldVoice." An engine that works today thus goes on working; after extraction it would be gone, as its files are overwritten. Such an archive is refused as a whole. An unreadable archive ends in "Import fail" as today (`G:__init__.py:87-95`).

3. **Speech Engine panel.** The sentence is shown as static text between the introduction (`G:panels/engine.py:24-30`) and the group of checkboxes (`:32-36`), and is set as the panel's `panelDescription`. NVDA gives that to its own panels' accessible description (`N:gui/settingsDialogs.py:493-505`, `:682`) and speaks it when the focus moves from the category list into the panel, unless the user turned off reporting of object descriptions (`N:config/configSpec.py:143`). No new tab stop and no change of the focus order. All such engines are named, enabled or not. They get no checkbox, as with other engines that cannot be used. Without such an engine the panel is exactly as today.

4. **Dialog after NVDA starts (D5).** Title "WorldVoice", OK button, the sentence for each *enabled* engine. It reaches those whom item 2 cannot: files copied by hand, a configuration moved to an NVDA with an older WorldVoice, WorldVoice downgraded.
   - Once per state: the state (`VE 7.3 > 7.2`) is stored in a new key `[WorldVoice] [[notice]] engines` before the dialog opens, and the dialog comes back only when an engine, its minimum or WorldVoice's version changes. When NVDA does not save its configuration on exit (`N:config/configSpec.py:25`) it comes back at each start.
   - It follows the existing question about the log (`G:__init__.py:36`), in the same call, so that two dialogs never lie on top of each other.
   - Not on secure screens, where the plugin stops earlier (`G:__init__.py:31-32`).
   - It is spoken even when WorldVoice cannot start for lack of voices: NVDA then loads another synthesizer (`N:synthDriverHandler.py:504-559`).

The text lives in a new `G:engineNotice.py`; reading the archive in `engineRegistry/`.

### 3.5 One listing per name

**Today**, both copies are found (`engineRegistry/discovery.py:134-150`), both are imported, and the later one wins (`:229-234`). The panel joins them by name (`G:panels/engine.py:40-42`), so the user already sees one checkbox. The fault is the silent fallback, reproduced in a scratch copy: if the workspace copy is not ready, the bundled one is used and nothing says so.

**Rule.** A workspace folder is an engine package when `<E>/<E>/` holds `__init__.py` and `manifest.json`, as today (`:64-73`, `:144`). A package claims its name, and the bundled engine of that name is neither listed nor imported. The log says so at the normal level:

`Using the VE engine in C:\…\WorldVoice-workspace\VE\VE, not the one in the add-on`

- **Data folders are no package.** Every VE user has `WorldVoice-workspace/VE/common` and `lib`, but no `VE/VE/__init__.py`; the bundled engine stays in use.
- **No fallback (U2).** The workspace copy counts whatever its state:

| Workspace copy | Log | What the user notices |
|---|---|---|
| works | the line above | nothing; one checkbox, the same settings |
| needs a newer WorldVoice | + the warning of §3.4 | the engine is missing; dialog and panel say why |
| broken manifest, fails to import, or not ready | + today's warning or error; for "not ready" what the engine logs itself | the engine is missing, as with any engine that cannot load |

  Deleting the folder `WorldVoice-workspace\VE\VE` and restarting NVDA brings the bundled engine back.
- **When the missing engine spoke the main voice**, WorldVoice starts with another engine's voice for the interface language, and NVDA stores that one (`N:synthDriverHandler.py:386-399`), so the user has to choose the old voice again later. If it was the only enabled engine, WorldVoice cannot start (`voices/manager.py:86-87`) and NVDA uses another synthesizer. Both are today's behaviour for an engine that cannot load.
- **Case.** Windows ignores case in file names: an archive with `VE/VE/` unpacked over an older data folder `ve` gives `ve\VE`. Names are compared without case, and the engine's name is that of the inner folder as spelled on disk, because Python's import does tell case apart. A name spelled wrongly there fails the check against `Voice.engine` as today (`engineRegistry/discovery.py:175-182`).
- **WorldVoice's own engines (D6).** A workspace package named `Espeak`, `OneCore` or `SAPI5` is ignored with a warning. They are not kept as packages, and they are what still speaks when everything else is broken.
- **Order.** Bundled engines first, then the workspace, each sorted by name, as today; a replaced engine moves to the second group, where it will also be after phase 6. This changes its place in the panel and the lists only.

**Settings.** The on/off flag (`confspec.py:24-26`), voice settings and voice roles are keyed by the engine's name (`driver/__init__.py:13-14`), not by where it lies, so they are kept. Without a stored flag the workspace copy's `defaultEnabled` counts; the five give the same value in both places.

**Import side effects.** A workspace package is imported as a top-level module after its folder was put first on `sys.path` (`engineRegistry/discovery.py:117-120`). This stays: IBM, Neural and Aisound depend on it. `common` and `lib` beside the package hold no `__init__.py`, so a real module of that name elsewhere still wins. The replaced bundled copy is no longer imported, so one engine no longer loads twice.

## 4. Strings

| English | zh_TW (proposed) |
|---|---|
| `The {engine} speech engine needs WorldVoice {needed} or later, but this is version {installed}. Update WorldVoice to use this engine.` | `語音引擎 {engine} 需要 WorldVoice {needed} 以上版本，目前的版本是 {installed}。更新 WorldVoice 後即可使用這個語音引擎。` |
| `Nothing was imported. Import the file again after updating WorldVoice.` | `檔案沒有匯入，請在更新 WorldVoice 後重新匯入。` |

Both get a `# Translators:` comment. The titles "Import File" and "WorldVoice" exist already.

zh_TW readme, "下一版更新" (`addon/doc/zh_TW/readme.md:110`), proposed:

- `**語音引擎需要較新的 WorldVoice 時會提示：** 另外下載的語音引擎現在可以註明需要的 WorldVoice 版本。目前的 WorldVoice 太舊時，匯入檔案會顯示提示，而且不會匯入，原本的語音引擎不受影響。如果這樣的語音引擎已經在「WorldVoice-workspace」中，啟動 NVDA 後會提示一次，語音引擎面板也會說明原因。`
- `**可以單獨更新語音引擎：** 「WorldVoice-workspace」中有和附加元件相同的語音引擎（例如 VE）時，一律使用「WorldVoice-workspace」中的那一份，原本的啟用狀態與語音設定都會保留。`

Other languages follow later, as usual.

## 5. Effects

- **The five**: one manifest line each; two comments in VE and Cerence (§7). No behaviour changes. IBM and Neural copies that users have installed have no field and work as before.
- **Third-party engines** such as Aisound: unchanged, still with the warning for `synth_driver_class`.
- **Panels**: only the Speech Engine panel, and only while such an engine is installed.
- **Configuration**: one new key; no migration. An older WorldVoice ignores it.
- **Users today**: releases 6.0 to 7.1 never offered VE, Cerence or RHVoice as workspace packages, so no ordinary user has two copies yet.

## 6. Error handling

- Discovery must not raise: a folder that cannot be listed is no package, and a bad version is a warning.
- A manifest in an archive that is not JSON or not an object is passed over at import; discovery reports it after the restart.
- The check at start only reads what discovery found. It neither imports engines nor touches the disk.

## 7. Tests

**WorldVoice**

- `tests/engine_interface.py` (new): appendix A as a table of module, name, signature, members and fields. `tests/test_engine_interface.py` (new) loads the real modules and fails when a listed name is gone or a signature differs, with a message that states the rules of §3.2; it also checks that `tests/plugin_engine.py` imports only listed names and that the document names every listed one. This makes WorldVoice's own suite fail on a break without the engine repository. `plugin_engine.py` and `engine_contract.py` go on testing the behaviour behind the names.
- `tests/shared_helpers.py`: the table is added to `SHARED_WITH_ENGINES`.
- Discovery: replaced engine listed once and never imported, in each state of §3.5; data-only folder; package without manifest; names that differ in case; own names, with the constant checked against the folders in `driver/` minus `ENGINES_KEPT_ELSEWHERE` (`tests/source_rules.py:18`); the table of §3.3.
- Hypothesis for the comparison: it agrees with comparing number lists, trailing zeros and a suffix change nothing, and no text makes it raise. mutmut on the new discovery code.
- Registry, import dialog (refused archive leaves the workspace unchanged, mixed archive, bad manifest), panel with and without a notice, start dialog (once; again after a change; disabled engine; secure screen; after the log question), `confspec`.
- Existing tests that must change, found with a prototype in a scratch copy: the section list in `test_confspec.py` and one in `test_runtime_composition.py`, the start call in `test_global_plugin_menu.py`, the `addonHandler` stub of `test_engine_registry.py`, and stubs in `ui_harness.py`.

**Engine repository**

- `engine_tests/contract/test_worldvoice_names.py`: the packages import only listed names, and use only listed members of hosts and records.
- Every engine's manifest has a valid `minimumWorldVoiceVersion`.
- With the prototype, all 631 tests pass.

**Old comments.** `runtime/barriers.py:8` names `tests/test_native_strategy_guards.py`; the constant is in `tests/engine_source_contract.py`. `E:engines/VE/package/__init__.py:76` and `E:engines/Cerence/package/__init__.py:77` name the same file; the lists are checked in `engine_tests/vocalizer/test_vocalizer_source.py`.

**On Windows, by hand**

1. Import a test archive of IBM with minimum 99.0: the dialog is read, and IBM still speaks after a restart.
2. Put the same package into the workspace by hand and restart: one dialog, read by speech; none at the next start.
3. Speech Engine panel: Tab from the category list; NVDA reads the notice once, and Tab stops are as before.
4. Step 2 with IBM as the only enabled engine: another synthesizer reads the dialog.
5. A copy of the VE package in `WorldVoice-workspace\VE\VE`: one checkbox, the same voice and settings, the line in the log. The same with the outer folder named `ve`.
6. Existing VE data without a package: nothing changes.
7. Lock screen: no dialog.

## 8. Order of work

Every step leaves both suites green.

1. **WorldVoice** `feat/engine-interface`: interface table, test and document; discovery; notice; strings and zh_TW readme. Before the merge, `python3 tools/drivers.py test all --worldvoice <worktree>` in the engine repository.
2. **Engine repository**: manifest fields, the two comments, tests, one paragraph in `README.md`.
3. **Export** of RHVoice, VE and Cerence to WorldVoice, then `export --check`. Until then the bundled manifests lack the field, which nothing reads there (§3.3).

`DEVELOPMENT_WORKFLOW.md` should then say: a change to a listed name follows §3.2, and an engine that uses a newer name raises its minimum.

Size, from the prototype: about 200 lines in `addon/`, two thirds of them in `engineRegistry/`, plus docstrings, the document and tests. In the engine repository, five manifest lines, two comments and about 40 lines of tests.

## 9. Risks

| Risk | Answer |
|---|---|
| The interface freezes some internals (`_segmentHost`, the hooks of `LeasedPlayer`) | They are frozen in fact already: installed IBM and Neural copies use them. The table makes it visible. |
| Signatures can stay the same while behaviour changes | The contract tests cover behaviour, and the workflow requires the run of the five. |
| A user forgets a workspace copy, and a later add-on ships a newer bundled one | It follows from U2. The log line shows it; phase 6 ends the case. |
| Importing an update while the workspace copy is loaded: files in use are skipped, leaving a mixed copy, and only the log says so (`G:coreArchive.py:23-34`) | Exists today for IBM and Neural. U2 makes such updates more common, so phase 6 should solve it before engines are offered for download. |

## 10. Questions for the user

Both have a default, so work can go on.

1. **The dialog after NVDA starts (D5).** (a) Once per state: recommended. (b) At every start while an enabled engine cannot be used: impossible to miss, but one more dialog each time. (c) None: only File Import, the panel and the log; a user who copied files by hand hears another voice without a reason.
2. **Importing an engine that needs a newer WorldVoice (D4).** (a) Refuse and explain: recommended; the present engine goes on working, and the user imports again after the update. (b) Import and explain: no second import, but the engine is gone until WorldVoice is updated.

## Appendix A: what engines may use

Below `synthDrivers.WorldVoice`. Annotations are left out.

| Module | Name | Public part |
|---|---|---|
| `driver` | `Voice` | appendix B |
| | `getVoiceKey(engine, voiceId)` | |
| `driver.sonic._sonic` | `initialize()`, `SonicStream` | `writeShort`, `readShort`, `flush`, `speed`; while NVDA older than 2025 is supported |
| `runtime.barriers` | `AUDIO_FED`, `ENGINE_DONE`, `PLAYED_OUT` | the names, not their values |
| `runtime.engineControl` | `ControlFaultPolicy(host, condition, drop=None, *, after=None)` | `fail(error)` |
| | `StopGate(condition)` | `enter()`, `leave()`, `hold()`, property `clear` |
| | `QueuedRecords()` | `add(key, record)`, `pop(key)`, `take_all()` |
| | `release_newest_first(releases, *, logger, message)` | |
| `runtime.playbackWork` | `DrainProfile(wasapi_dependent=False)` | |
| | `DrainSupport(supported, profile, reason)` | |
| | `runtime_profile(engine, nvda_version, audio_mode)` | |
| | `unverified_drain_support(profile, unverified)` | |
| `runtime.segmentHost` | `NativeStrategy()`, to subclass | `barriers`; `submit(host, record, commands)`, `stop_native(host, record)`, `stop_player(host)`; optional `prepare(host, commands, operation)`, `admission_error(host)`, `drain(host, record)` |
| | `SegmentHostSpeaker`, a mixin for the core | reads `_segmentHost`; `speak_segment(commands, token, *, context, on_event)`; to implement: `get_segment_drain_support(*, nvda_version, audio_mode)` |
| | `SegmentHost(engine, strategy)` | `enqueue(commands, operation=None, *, barriers=None, native=None)`, `begin(record)`, `reach(record, barrier)`, `record_error(record, error)`, `close(record)`, `retire(record, *, finish=None)`, `abandon(record)`, `forget(record)`, `consumer(record=None, *, audio=False)`, `bound_callback(record)`, `current()`, `callback_record()`, `admission()`, `cancel()`, `terminate()`, `wait_consumers(record)`, `wait_settled(record)`, `wait_idle()`; properties `terminated`, `control_error` |
| | `LeasedPlayer(host, player, *, idle_barrier=PLAYED_OUT)` | `feed(data, size=None, onDone=None)`, `idle()`, `stop()`; to override: `_feed_admitted(record, data, size, on_done)`, `_callback(record, on_done)`, `_stop_failed(error)`; to read: `_host`, `_player` |
| `text.arabic` | `break_repeated_runs(text)` | |
| `workspace` | `workspace_path()` | |

Objects engines receive and do not make:

| Object | Fields |
|---|---|
| a record | `native`, `barriers`, `error`, `cancelled`, `closed`, `abandoned`, `is_valid()`; `operation` (only whether it is `None`), `work` (only `is_valid()`) |
| the result of `retire` | `cancelled`; or `None` |
| the snapshot given to `applyEngineSettings` | `voice_id`, `variant`, `waitfactor` |

## Appendix B: what WorldVoice asks of an engine

- **Package**: `WorldVoice-workspace/<E>/<E>/` with `__init__.py` and `manifest.json`; the module has a class `Voice` that subclasses `driver.Voice`.
- **Manifest**: `label` (default: the name), `defaultEnabled` (default in the workspace: false), `minimumWorldVoiceVersion` (optional). Other keys are ignored.
- **`Voice`**: `engine` (equal to the folder name) and `synthDriverClass`; optional `extraCapabilities`, `drainProfile`, `ready()`, `createCore()`, `destroyCore(core)`, `voices(core)`, `voiceInfoToMetadata(voice)`, `supportedSettings()`, `variants`, `applyEngineSettings(core, snapshot)` (`driver/__init__.py:24-95`).
- **The core**, an NVDA synthesizer driver: `voice` and the settings it supports, `availableVoices`, `speak`, `cancel`, `pause`, `terminate`, and NVDA's `synthIndexReached` and `synthDoneSpeaking` with the core as `synth`. With a `drainProfile` also `get_segment_drain_support` and `speak_segment` (`bridge/completionPolicies.py:58-122`), and `useWasapi` if the profile is `wasapi_dependent`. Optional `needsVoiceReload()` (`bridge/engineAdapter.py:45-61`).
