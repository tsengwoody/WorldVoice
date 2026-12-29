# Review 1, first batch: ten small defect fixes

Date: 2026-12-29.
Baseline: `master` `b169452b`, 2972 passed, 2 skipped (Windows, one process, 274.84 s, run in this worktree). Branch: `fix/review1-first-batch`, worktree `D:\NVDA\NVDA_development\WorldVoice-review1-fixes`.
Flow: normal flow (`DEVELOPMENT_WORKFLOW.md` §3).
Source: `storage/review-2026-12-29-core.md` ("Core") and `storage/review-2026-12-29-ui.md` ("UI"), with the live measurements in their appendices.

`W:` is `addon/synthDrivers/WorldVoice/`, `G:` is `addon/globalPlugins/WorldVoice/`, `N:` is `ref/nvda/source/` (`release-2026.3-76-g84756356c`). "2024.1" is the tag `release-2024.1`, the oldest NVDA supported (`buildVars.py:39`), read with `git show`.

## 1. Decisions

D1 to D8 are each: **Decided by orchestrator with the recommended default; user may override before merge.**

| | Decision | Section |
|---|---|---|
| D1 | Spelling through `speech.speakSpelling` follows the detected language too; empty text still says "blank" | §7 |
| D2 | A failing stage is skipped for that utterance and logged once per outage; the user is not told by speech | §6 |
| D3 | A stored script language that is not in the list is added to the list under its normal name, with no "not installed" remark | §9 |
| D4 | After an error or a rebuild of WorldVoice, the Speech Role panel reloads itself and the dialog stays open; it is no longer closed and reopened | §10 |
| D5 | Unapplied Speech Role changes are not carried over to the rebuilt WorldVoice; the user is told to check and repeat them | §10 |
| D6 | One new string (§11). No existing string tells the user that changes may be lost | §10 |
| D7 | In secure mode both commands are blocked completely, also for turning the log off | §5 |
| D8 | Engine panel: "No" still stores the flags without a restart, as today | §4 |

Goals: each defect below is gone, each with a test that fails before the fix. Settings keys, stored values and the engine interface do not change.

Non-goals:
- One pipeline filter handler, a shared vocalizer, test restructuring, the VE/Cerence drift test.
- Undecided by the user, so neither settled nor prepared here: global engine/log flags, removing the END_INDEX modes, the main-language voice rule, `EnhancedInputSlider`.
- Exceptions in the steps of `speak()` after the filter (`W:__init__.py:351-367`).
- The two findings in §13.

Layers: the shared core (`W:__init__.py`, `W:pipeline/`), the global plugin and its panels (`G:`), and the build settings. No engine package, engine wrapper or inner driver (`driver/*/driver/`), `driver/sonic/` or generated Unicode file changes, so all engines are affected alike and each stays installable on its own.

## 2. Configuration changes (items 1, 2 and 9)

### 2.1 The problems

Three things are registered or patched once from a configuration value, and nothing updates them when NVDA changes the configuration. The add-on subscribes to no configuration event (no match for `post_config` in `addon/`).

- **Item 1, detection.** The filter is registered only when `uwv` is set or the panel changes the timing (`W:__init__.py:513-515`, `:520-534`). On a profile switch NVDA calls `loadSettings(onlyChanged=True)` (`N:synthDriverHandler.py:600`), which skips settings with equal values (`:406-407`). `speak()` reads the timing each time (`W:__init__.py:354`). Going "after" → "before", detection does not run at all; going "before" → "after", the filter stays and detection runs twice. Both filter states were measured live.
- **Item 2, say-all.** The plugin wraps say-all once (`G:__init__.py:30`). A reset runs `speech.terminate()`, `config.conf.reset()`, `speech.initialize()` (`N:core.py:348`, `:367`, `:393`), and the last one gives say-all NVDA's own function (`N:speech/__init__.py:166-171`). The say-all pause is gone until NVDA restarts.
- **Item 9, scope.** `PipelineScope._sync` runs only on a settings update and on the four attach/detach calls (`W:pipeline/scope.py:26`, `:32-46`). With another synthesizer active before and after a switch, no such call happens, so the stages stay registered, or stay absent. Measured live in both directions.

### 2.2 The order during a reset

`ConfigManager.reset` notifies `post_configReset` as its last step (`N:config/__init__.py:752`), inside `N:core.py:367`, so **before** `speech.initialize()` at `:393`. A handler that patches at once is undone. `post_configProfileSwitch` is not sent during a reset: `rootSection` is `None`, so `_handleProfileSwitch` returns early (`N:config/__init__.py:750`, `:528-533`). Both events are therefore needed.

Every caller in NVDA queues the reset on `queueHandler.eventQueue`: revert (`N:gui/__init__.py:210`), factory defaults by keyboard (`:228`), factory defaults from the menu (`N:gui/configManagement.py:80`) and its undo (`:60-61`). They all run the same function; only `factoryDefaults` differs. 2024.1 queues its two resets the same way (`gui/__init__.py:197`, `:202`), and has both events (`config/__init__.py:67`, `:77`) and the same order (`core.py:282`, `:296`, `:316`).

The queue is emptied by the core pump, which does not re-enter (`N:core.py:1006-1007`, `:1027`; 2024.1 has the same guard, `core.py:806`). So a function that the event handler puts on `eventQueue` cannot run before `resetConfiguration` has returned. This is why the design uses `queueHandler.queueFunction` and not `wx.CallAfter`, which the UI report suggests: a `CallAfter` could run early if anything in the reset opened a nested event loop.

### 2.3 Design

The synth refreshes what the synth owns; the plugin refreshes what the plugin owns.

1. `SynthDriver.loadSettings`: as the last step of the existing `finally` (`W:__init__.py:339-344`), call `self.refreshLanguageDetection()`, in all three uses of `loadSettings`. The call repeats safely: registering a known handler keeps its place (`N:extensionPoints/util.py:133-136`), unregistering an unknown one returns False (`:162-167`), and the stages are moved to the front in the same order (`W:pipeline/registry.py:174-177`).
   - Give the class `_uwv = False`. Today `_uwv` exists only after `_set_uwv` (`W:__init__.py:510-515`), so a base `loadSettings` that fails early would have its error replaced by an `AttributeError`.
   - Correct the docstring at `W:__init__.py:528`.
2. `PipelineScope`: add a public `resync()` that calls `_sync()`.
3. `GlobalPlugin.__init__`, before the secure-mode return (`G:__init__.py:33-34`), registers:
   - `config.post_configProfileSwitch` → `_onProfileSwitch(self)`: `pipeline_scope.resync()`.
   - `config.post_configReset` → `_onConfigReset(self)`: `pipeline_scope.resync()`, then `queueHandler.queueFunction(queueHandler.eventQueue, self._repatchSayAll)`.
   - `_repatchSayAll` calls `patch()` unless the plugin has terminated in the meantime (a flag set in `terminate`), so a plugin reload never leaves a patch behind.
   - `terminate` unregisters both. The handlers are bound methods: NVDA holds them weakly (`N:extensionPoints/util.py:129-130`) and passes only the arguments they accept (`:184-230`).

The order of NVDA's own profile handler and ours does not matter. If NVDA changes the synthesizer after us, WorldVoice's start or end calls `_sync` again (`W:pipeline/scope.py:32-38`).

Say-all profiles are covered: the reader enters its trigger directly (`N:speech/sayAll.py:246`) and that notifies (`N:config/__init__.py:905`, `:1492`). Not covered: another add-on that puts a `ConfigProfileTriggerCommand` into speech. NVDA sends no event for it (`N:speech/commands.py:485`) and never enters a profile that way itself. Item 1 works even then, because the speech manager calls the synth's handler (`N:speech/manager.py:750`).

This overrides one non-goal of `2026-10-04-phase5h-6-settings-design.md:66` (scope on a profile switch).

**What the user hears:** each profile keeps its own detection timing and pipeline scope as soon as it becomes active. The say-all pause survives "Revert to saved configuration". ~~After a reset to factory defaults the pause is 0, and it works again as soon as the user sets it, without a restart.~~ After a reset to factory defaults the pause is the default one, also without a restart.

*Correction (2026-12-29, Ruling of T10): the default factor is 10, not 0 (`W:pipeline/settings.py`), so say-all pauses for 110 ms (10 + 100, `W:pipeline/sayAll.py`).*

## 3. Order of work inside the settings dialog

Items 3 and 10 depend on how NVDA saves: `isValid` of every opened panel, then `onSave` of every panel, then `postSave` of every panel (`N:gui/settingsDialogs.py:759-778`). Panels run in the order they were first opened. Only `ValueError` stops a save and keeps the dialog open (`:780-801`). 2024.1 has `postSave` too (`gui/settingsDialogs.py:416`, `:710-717`).

## 4. Speech Engine panel (item 3)

**Problem.** `previousActiveEngine` is computed once, when the panel is built (`G:panels/engine.py:68-70`). After Apply and "No" the flags are stored, but the panel still compares with the old set: it asks again (`:89`), and unticking the engine makes the sets equal, so nothing is written (`:106-109`) and the engine stays enabled. All measured live. In addition, `onSave` saves the configuration and queues the restart (`:111-112`) before later panels have saved.

**Design.**
- `_storedEngines()` reads the enabled engines among `self.settings` from `config.conf` with `get_engine_enabled`. It replaces `previousActiveEngine`. Hidden engines are still left out.
- `isValid`: the "no engine" warning is unchanged. It asks only when the ticked set differs from `_storedEngines()`. Cancel still returns False.
- `onSave`: when the sets differ and `_writeSettings()` succeeds, set `self._restart = (self.confirm == wx.YES)`. Nothing else.
- `postSave`: if `_restart`, clear it, save the configuration and queue `core.restart`.
- `_restart` starts as False and is set **only** after a successful write. If another panel's `onSave` fails after the engine panel's, the flags are stored and `_restart` stays True; the next successful OK or Apply then restarts, as the user agreed. If validation stops before `onSave`, nothing was stored and the question is asked again.

`BaseSettingsPanel` stays, and the flags are still written where they are today. Whether they become global is not touched.

**What the user hears:** the same question, but only when something really changed. After "Yes", all panels are stored before NVDA restarts.

## 5. Secure mode (item 4)

**Problem.** In secure mode the plugin leaves out the menu (`G:__init__.py:33-34`), but the two scripts work if the user has assigned gestures (`:149-164`). One opens the settings dialog, the other can lead to a file dialog (`G:pipelineLog.py:44-52`).

**Design.** Put `@gui.blockAction.when(gui.blockAction.Context.SECURE_MODE)` under `@script` on both, in the order NVDA uses (`N:globalCommands.py:3252-3261`). `funcWrapper` is a function that keeps the `script_` name through `wraps` (`N:gui/blockAction.py:96-108`), which `@script` requires (`N:scriptHandler.py:372-384`). 2024.1 has the same decorator and context.

**What the user hears** on a secure screen: NVDA's own, already translated "Action unavailable in secure context" (`N:gui/blockAction.py:50-54`). The export dialog has no other way in: its remaining callers are the menu, the start question and the Log panel, none of which exists there.

## 6. A failing pipeline stage (item 5)

**Problem.** For WorldVoice a handler returns the stage's generator unread (`W:pipeline/registry.py:112-118`); only the last stage reads the chain (`:50-51`). An exception therefore surfaces in the last handler. `Filter.apply` logs it and keeps the previous value (`N:extensionPoints/__init__.py:112-117`), which is a dead generator, and `speech.speak` finds nothing to say (`N:speech/speech.py:1183`, `:1204-1207`). Other synthesizers are safe because `_plain_breaks` returns a list (`W:pipeline/breaks.py:105-114`). No real input that raises is known: this limits the damage of a future bug.

**Design**, in `_stage_handler` only:

1. Read the input into a list, outside the `try`.
2. In the `try`: get the context and settings, run the stage through `_run_logged`, read the result into a list (or pass it through `_plain_breaks` for another synthesizer), and return it.
3. On `Exception`: report it and return the input list.

Reporting follows `_LogWriter` (`W:pipeline/registry.py:62-85`): one state per `Stage`; the first failure is logged with `log.error(..., exc_info=True)` and names the stage; the next success ends the outage. Two stages share the log key `number_mode` (`W:pipeline/registry.py:151-152`), so the message uses the function name.

Stages must not change their input list. None does today (search for `insert`, `pop` and item assignment in `W:pipeline/`), and with other synthesizers they already receive lists.

If `apply_speech_dictionaries` is the failing stage, that utterance gets no dictionary entries, because the pipeline turns off NVDA's own dictionary step (`W:pipeline/speechDictionary.py:20-29`).

**What the user hears:** nothing new in normal use. If a stage fails, the text is spoken without that stage's effect, instead of silence.

## 7. Spelling (item 6)

**Problem.** Only `speech.speech.speakSpelling` is patched (`W:__init__.py:274-279`). NVDA re-exports the function in the package (`N:speech/__init__.py:58`), and that name keeps the original. Commands that call `speech.speakSpelling` never see the patch: selection (`N:globalCommands.py:454`), copying the navigator object (`:1555`), focus (`:2979`), status bar (`:3064`), title (`:3228`), clipboard (`:4116`), Backspace (`N:editableText.py:320`), input help (`N:inputCore.py:734`). Reading a line or word twice goes through `spellTextInfo` in the patched module (`N:speech/speech.py:335`, `:340`), as do typed characters (`:1491`).

**Nothing is processed twice.** The patched function calls the saved original, which only calls `getSpellingSpeech` and `speak` (`N:speech/speech.py:350-364`). No NVDA function calls one name from the other.

**Design.**
- Patch both names with `self.patchedSpeakSpelling` and restore both in the existing teardown step "spelling function restore". Register the restore of the first before the second is patched, so a failure in between is cleaned up.
- Patch the package name only if it is the same object as `speech.speech.speakSpelling` at that moment. If another add-on has replaced it, leave it alone, as today; otherwise its wrapper would be bypassed, or could call into ours and be processed twice.
- **Empty text goes straight to the original.** NVDA says "blank" for it (`N:speech/speech.py:479-482`), but `process_for_spelling` yields nothing for `""` and raises for `None` (`W:languageDetection/detector.py:118-145`). The new callers do pass these: `focusObject.name` can be `None` (`N:globalCommands.py:2979`), and `delChunk` can be `""` (`N:editableText.py:311`, `:320`). Without this check the fix would replace "blank" with silence or an error.
- Do not treat `processText` the same way; Core M1 explains why.

**What the user hears** with "Detect language based on Unicode characters" and NVDA's "Trust voice's language when processing characters and symbols" on:
- Spelling the title, focus, selection, status bar or clipboard now works like spelling the current line. In mixed text each run of characters gets the symbol names and character descriptions of its own language. For example, with a Chinese main voice, the Latin letters of a title are described in the language assumed for Latin letters, no longer in Chinese.
- Digits follow the number language setting there too.
- A character deleted with Backspace is named in its own language.
- Each language run is a separate utterance, as when spelling a line.
- Spelling an empty line already goes through the patch, so where NVDA passes empty text, "blank" is spoken again.

With either option off, nothing changes (`W:__init__.py:379-383`).

## 8. `.pyc` files in a local build (item 7)

**Problem.** `WorldVoice-7.2.nvda-addon`, built locally, has 230 entries; 92 are `.pyc` (counted again for this spec). `buildVars.excludedFiles` is empty (`buildVars.py:74`). `sconstruct:85` passes it as `excludePatterns`, and `createAddonBundleFromPath` applies it with `Path.match` to every file under `addon/` (`site_scons/site_tools/NVDATool/addon.py:6-8`, `:17-22`).

**Design.** `excludedFiles: list[str] = ["*.pyc"]`, with a one-line comment. A pattern without a folder matches at any depth. `site_scons` comes from the add-on template and is not changed.

**Open check:** SCons may not rebuild an existing package when only this list changed. Test with a package name that does not exist yet.

**For the user:** a smaller package; no change in behaviour.

## 9. Unicode Detection panel (item 8)

**Problem.** If the stored language is not in the list, the panel selects entry 0 (`G:panels/detection.py:112-116`), and `onSave` writes every enabled choice (`:125-130`). Opening the panel and pressing OK changes the setting. Measured live: Basque became German. The list follows "Keep main engine and locale engine consistent" (`W:voices/manager.py:319-324`), so the language can be missing although another engine has a voice for it.

**Design.** In `_addScriptChoice`: when at least one language is offered and the stored one is not among them, add it, in sorted position, and select it. `update` skips equal values (`W:languageDetection/settings.py:92-95`), so an untouched choice writes nothing. If no language is offered, the choice stays empty and disabled and is not saved, as today.

The name comes from `self._manager.catalog.readable_name(locale)`, the function behind the other names (`W:voices/manager.py:330-332`, `W:voices/catalog.py:53-55`): description and code, or only the code.

**What the user hears:** "Language assumed for CJK characters: combo box Japanese - ja", the value that is really stored. There is no "not installed" remark, because it would be wrong when another engine has the voice (`W:__init__.py:283` gives detection all engines' languages). The entry disappears the next time the panel is opened after the user has chosen another language.

`tests/test_unicode_panel.py:130` expects entry 0 for a stored `xx`, and the comment at `:207-208` says unknown script values are rewritten. Both change for scripts. An unknown stored timing is still rewritten: only the panel writes that key, and only with its two values.

## 10. Speech Role panel after a rebuild (item 10)

### 10.1 What happens today

NVDA builds a new WorldVoice while the panel is open, for example when the user switches to a profile with another synthesizer and back. The panel still holds the old `VoiceManager`.

- **(a)** The next voice choice asks the terminated manager and raises. `guardErrors` shows the error, then `gotErrorCallback` calls `dialog.onCancel(None)` and `wx.CallAfter(popupSettingsDialog, type(dialog))` (`G:panels/role.py:20-23`).
- **Why it does not reopen.** `onCancel` calls `DestroyLater()` (`N:gui/settingsDialogs.py:326`), which only hides the window and schedules its destruction. wx runs pending `CallAfter` calls first. The old dialog is therefore still `CREATED`, `SettingsDialog.__new__` raises `MultiInstanceErrorWithDialog` (`:170-174`), and `popupSettingsDialog` catches it and calls `SetFocus()` on the hidden dialog (`N:gui/__init__.py:267-270`). Then the dialog is destroyed. No error is logged, which matches the measurement. The wx order was confirmed with a small script on hidden windows, using the wxPython 4.3.1 of NVDA's own environment: in the `CallAfter` the dialog was still alive, and it was destroyed afterwards. So the reopening fails after **every** error, not only after a rebuild. `onCancel` also discards the changes of all other panels (`N:gui/settingsDialogs.py:789-792`).
- **(b)** `onSave` finds another manager, logs a warning and returns (`G:panels/role.py:309-312`). If another synthesizer is active it returns without even a log entry (`:306-308`). The dialog closes normally.

What is lost are the role choices and the consistency options. Voice parameters moved in the panel are different: the old WorldVoice stores them when it ends (`W:voices/manager.py:135-138`). The message therefore says "may not have been saved".

### 10.2 Design

The dialog is not closed and reopened any more. The panel reloads itself in place, so other panels keep their changes. `gotErrorCallback` is removed.

**State.** `_edited` is True from the start of a handler that changes something (voice, variant, the four sliders, rate boost, the three consistency options) until a successful save, a discard or a reload. Choosing a locale is navigation, not an edit. "Current" means: `worldvoice_synth()` is not None and its `voiceManager` is `self._manager`.

**Handlers.** Each handler except `onDiscard` first checks "current":

| Situation | Reload | Message |
|---|---|---|
| WorldVoice was rebuilt, nothing edited, the user chooses a locale | yes, and show the chosen locale's voices | none, nothing was lost |
| WorldVoice was rebuilt, any other case | yes; the action just made is not carried out | "changes" (new, §11) |
| Another synthesizer is active | close the presenter, empty the lists, disable the voice controls | "Your current speech synthesizer is not WorldVoice." and, if something was edited, "changes" |
| The handler raises while current | yes, after `presenter.discard()` | the existing error message, with "changes" added if something was edited |

There is always one message box, with existing or new text joined by an empty line and the existing title "WorldVoice Setting Dialog - Error". `reportError` gets an optional second text for this.

**Reload.** Discard or close the old presenter first: only one edit per store may be open (`W:runtime/voiceSettings.py:190-197`). Then build a presenter for the current manager and fill the same controls: locales, voices, parameters and the three options. Keep the selected locale if it still exists. If the reload itself fails, log it and treat the panel like "another synthesizer is active"; OK and Cancel still work.

**`onSave`.**
- Current: as today. A failing `apply` keeps the edits and the dialog.
- Not current and nothing edited: reload silently and return. Nothing is lost, and the panel is right after Apply.
- Not current and edited: reload, show the message, raise `ValueError`. NVDA keeps the dialog open. Panels saved before this one stay saved, as with a failing `apply` today. The next OK succeeds.

`onDiscard`, `postInit` and `_onDestroy` must accept a panel whose presenter is already closed.

**Focus.** If the panel is shown, focus moves to "Locale Name" before the controls are filled again, because a control that is being disabled must not hold the focus. When the message box closes, NVDA reads "Locale Name" with the kept locale. If another category is shown, focus is not moved.

**Not chosen:** reopening after `EVT_WINDOW_DESTROY`. It would lose the other panels' changes, start again at the first category, and fail with `RuntimeError` if anything still referred to the old dialog (`N:gui/settingsDialogs.py:175-180`).

## 11. Strings and documents

One new string, in `G:panels/role.py`:

| English | zh_TW |
|---|---|
| Changes made in the Speech Role panel since they were last applied may not have been saved. Check the settings, and make the changes again if needed. | 上次套用之後在「語音角色」面板所做的變更，可能沒有儲存。請檢查設定，需要時請重新變更。 |

Translators comment: "Shown when WorldVoice was restarted or an error occurred while the Speech Role panel was open, so the panel was loaded again." Other languages show English until they are translated. No string changes; none is removed. Update `nvda.po` for zh_TW as in `DEVELOPMENT_WORKFLOW.md` §6.

`addon/doc/zh_TW/readme.md`, in the update list of the next version (the coordinator names the section). Suggested text:

- **切換設定檔後立即套用語言偵測時間點與語音流程的作用範圍**
- **還原組態後保留全文朗讀停頓**
- **拼讀標題、焦點、選取文字、狀態列與剪貼簿時，也依字元的語言唸出符號名稱與字元描述**
- **設定面板：** 語音引擎面板不再重複詢問重新啟動，取消勾選後會正確儲存；Unicode 偵測面板不再改掉未更動的語言；語音角色面板在 WorldVoice 重新載入後會提醒檢查設定，對話框保持開啟。

`readme.md` follows when the readmes are synchronized for the release, as for 7.2 (`c85b69c3`).

## 12. Tests, tasks and batches

Every test is seen to fail first. No property or mutation tests: no decision module changes.

| Task | Item | Tests (main cases) |
|---|---|---|
| **Batch 1** | | |
| T1 detection refresh | 1 | `test_profile_voice_writes.py` with NVDA's own `loadSettings`: both directions with equal `uwv`, detection runs exactly once; a base `loadSettings` that raises early keeps its own error. The `start` fixture needs a filter stub |
| T2 configuration events | 2, 9 | `test_pipeline_scope.py`: `resync` in both directions, and no change while WorldVoice runs. `test_global_plugin_menu.py`: a reset (both values of `factoryDefaults`) resyncs at once and only **queues** the patch; a queued patch after `terminate` does nothing; `terminate` unregisters both; both are registered in secure mode |
| T3 stage isolation | 5 | `test_pipeline_stages.py`: all handlers in a loop with the `try/except` of `Filter.apply`; each stage failing in turn, before and after its first item, for WorldVoice and another synthesizer: the output equals the chain without that stage; one log entry per outage; a one-pass input survives |
| T4 spelling | 6 | `test_worldvoice_lifecycle.py`: both names patched and restored; a foreign package function left alone. `test_spelling_and_context.py`: `""` and `None` reach the original once; the original is called once per part |
| T5 secure mode, `.pyc` | 4, 7 | `test_global_plugin_menu.py` with a `blockAction` stub: both scripts do nothing in secure mode and work otherwise. New `test_addon_bundle.py`: the real `createAddonBundleFromPath` with the list read from `buildVars.py` leaves out nested `.pyc` files and keeps `.py` |
| **Batch 2** | | |
| T6 Speech Engine panel | 3 | `test_settings_panels.py`: Apply, "No", OK asks once; untick and Apply asks and stores False; `onSave` queues nothing, `postSave` restarts once; another panel fails after "Yes": restart after the next save; "Yes", blocked validation, untick, OK: no restart. Adapt the uses of `previousActiveEngine` there and in `test_settings_panel_save.py` |
| T7 Unicode Detection panel | 8 | `test_unicode_panel.py`: the unlisted value is shown, selected and survives a save that changes only the timing; another choice is stored; a disabled choice is unchanged |
| T8 Speech Role reload | 10 | `test_role_panel_ui.py`: reload with a new manager closes the old presenter, keeps the locale and shows the new values; `_edited` for each control |
| T9 Speech Role messages and save | 10 | each row of the table in §10.2; the three `onSave` cases; the second OK succeeds; Cancel after another synthesizer took over. Replaces `test_a_failing_handler_reports_the_error_and_reopens_the_dialog` |
| T10 strings and documents | 10 | zh_TW, readme, `msgfmt --check`, `test_translator_comments.py` |

T9 needs T8, and T10 needs T9; the others are independent. After each batch: the full suite, and `prek run --files` on the changed files.

**Manual checks in NVDA** (the tests use fake wx and a fake NVDA):
1. Two profiles, both with detection on, timing "after" and "before": mixed text is split after switching in each direction.
2. Another synthesizer, two profiles with different scopes: "12345" follows the scope in both directions.
3. Say-all wait factor 50: the pause is there after NVDA+Ctrl+R~~, and after a factory reset (from the menu and by keyboard) once the factor is set again~~. After a factory reset (from the menu and by keyboard) the default, shorter pause is there at once, without setting the factor (corrected 2026-12-29, see §2.3). Undo the reset at the end.
4. Speech Engine panel: the sequences of item 3, and "Yes" with a change in a panel opened later.
5. Spell a mixed title, selection and clipboard; NVDA+Tab twice on a control without a name says "blank".
6. A gesture for each of the two commands, on a secure screen.
7. Speech Role panel open, switch to a profile with another synthesizer and back: choose a voice; change an option and press OK; press OK with nothing changed. Listen to the message and to where the focus goes.
8. Store a language without a voice, open the panel, press OK, open it again.
9. Build a package and list its contents.

## 13. Data, risks and findings outside this batch

- **Data and compatibility:** no key, default or format changes; no migration. All NVDA names used exist in 2024.1.
- **Filter order:** when the timing changes to "before" while NVDA runs, detection is registered behind NVDA's own language filter; at start it is in front of it (`N:speech/__init__.py:164`, `:172`). This is so today when the panel changes the timing; now a profile switch does it too. Detection inserts `WVLangChangeCommand`, which that filter ignores (`W:speechCommands.py:4-7`, `N:speech/languageHandling.py:26-33`), so no difference is expected.
- **Found, not fixed (1):** when WorldVoice ends while the Speech Role panel is open, voice parameters that were only tried in the panel are stored (`W:voices/manager.py:135-138`), into whatever configuration is active then. Cancel no longer undoes them. From reading the code, not reproduced.
- **Found, not fixed (2):** the Unicode Detection panel also discards its changes silently when another synthesizer is active at OK (`G:panels/detection.py:122-123`).

## 14. Open questions

None that block the work. D1 to D8 can be overridden before the merge.
