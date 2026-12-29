# Phase 63: settings interface

Date: 2026-12-29.
Base: WorldVoice `master` `eabfcb6e`, which holds phase 62 (core and engine fixes). Branch: `phase63-settings-ui`. The plan is `docs/superpowers/plans/2026-12-29-phase63-settings-ui.md`.
Test numbers of the base on Linux: 3204 passed, 1 skipped (a test for Windows only).
Phases 62 to 66 all ship in 7.2, which is packaged once, after phase 66 (user, 2026-12-29).

This spec is meant to be enough for somebody who did not write it. The roadmap and the review it comes from (`storage/refactor11.md`, `storage/review-2026-12-29-ui.md`) are git-ignored and may be missing on another machine; what matters from them is repeated here. "UI I4" and the like are the review's item numbers.

Paths are relative to the repository. Three prefixes shorten them; they are not drive letters:

- `W:` is `addon/synthDrivers/WorldVoice/`
- `G:` is `addon/globalPlugins/WorldVoice/`
- `N:` is `ref/nvda/source/`. `ref/` is git-ignored: it is a checkout of NVDA, here at commit `84756356c` (`release-2026.3-76-g84756356c`). "2024.1" is NVDA's tag `release-2024.1`, the oldest supported version, read with `git -C ref/nvda show release-2024.1:source/...`.

Line numbers are those of `a0a93588`, the master this spec was written on; phase 62 has moved some of them.

## 1. Scope and decisions

The user decided on 2026-12-29:

| | Decision of the user | Section |
|---|---|---|
| U1 | The engine switches and the log switches are global: only the normal configuration counts, whatever profile is active | §3, §4 |
| U2 | WorldVoice's own sliders use NVDA's `EnhancedInputSlider` | §6 |
| U3 | "no-select" becomes translatable, zh_TW for example 「未選擇」 | §7 |
| U4 | The prerequisites, the Voice panel delegation (roadmap item 11), UI R9 and the small defects are done in this phase | §4, §8 to §12 |

What follows from them. D1 to D10 are each: **Decided by orchestrator with the recommended default; user may override before merge.**

| | Decision | Section |
|---|---|---|
| D1 | Switches already stored in a profile are ignored and stay in the file untouched | §3.4 |
| D2 | The dialog title is built as NVDA builds its own: "WorldVoice - Settings: Speech Engine (normal configuration)" | §5 |
| D3 | The word for the normal configuration is NVDA's own translation, so it always matches NVDA's dialog | §5 |
| D4 | A slider key that changes nothing, at the end of the range, does not count as an edit | §6 |
| D5 | The English text is "Not selected", not "no-select" | §7 |
| D6 | When WorldVoice ends while the Speech Role panel is open, values that were only tried are dropped, not stored | §10 |
| D7 | The Unicode Detection panel saves whichever synthesizer is active, and writes only the choices the user changed | §11 |
| D8 | A failed export of the pipeline log is shown in an NVDA message box titled "Speech Pipeline Logging" and is also written to NVDA's log | §12.1 |
| D9 | WorldVoice adds its say-all pause without restarting NVDA's say-all, so other add-ons keep their changes | §12.2 |
| D10 | The changes are announced in the zh_TW readme only, in the list of 7.2 (decided by the user, 2026-12-29: phases 62 to 66 all ship in 7.2); there is no message at start | §13 |

Not in scope: the structure of the pipeline handlers (phase 64), the hidden setting for `forceUnverifiedDrain` (65), test restructuring (66), which voice speaks the main language (postponed by the user), and installation or engine code (62).

Layers touched: the shared core (`W:`, no engine package), the Voice panel (`W:ui/`) and the global plugin (`G:`). No engine package, inner driver (`W:driver/*/driver/`), `W:driver/sonic/` or generated Unicode file changes. All engines are affected alike and each stays installable on its own.

## 2. What the user hears, before and after

| Situation | Before | After |
|---|---|---|
| Opening the settings with a profile "Word" active | "WorldVoice - Settings", then the panel | "WorldVoice - Settings: Speech Pipeline (Word)" |
| Moving to Speech Engine or Log Record in that state | Nothing tells which configuration is changed; it is the profile | The title ends in "(normal configuration)", and that is what is changed |
| Turning the pipeline log on by command while a profile is active | Logging is on only while that profile is active | Logging is on everywhere until it is turned off |
| Up arrow on "Global wait factor" showing 5 | 4 | 6, as in NVDA's Speech panel |
| Page Up, Home on such a slider | Lower; goes to the minimum | Higher; goes to the maximum |
| A language without a chosen voice in the Speech Role panel | "no-select" in every language | "Not selected", 「未選擇」 in zh_TW |
| Trying a rate in the Speech Role panel, then a profile switch that ends WorldVoice | The tried rate is stored | The rate is as before |
| Unicode Detection panel open, another synthesizer becomes active, OK | The dialog closes; the changes are gone without a word | The changes are stored |
| Exporting the log fails | A wx error window, not handled by NVDA's own message box code | NVDA's message box with the same text |

## 3. The engine switches and log switches become global (UI I4, R3 option A)

### 3.1 Present behaviour

- The Speech Engine panel writes `config.conf["WorldVoice"]["engine"][name]` (`G:panels/base.py:53`). The Log panel and the command write `["log"]` (`G:pipelineLog.py:29`, `:32`, `G:panels/base.py:53`). NVDA sends every write to `profiles[-1]`, the configuration used last (`N:config/__init__.py:1443-1463`).
- The engines are read once, when the synthesizer is built (`W:__init__.py:255`). A profile switch that keeps WorldVoice changes no engine, so a switch stored in a profile works or not depending on which profile was active when WorldVoice started.
- The log switches are read for each stage of each utterance (`W:pipeline/registry.py:91-94`), so logging starts and stops with the profiles.
- The readers are: `W:__init__.py:255`, `G:panels/engine.py:74`, `G:panels/base.py:38`, `W:pipeline/registry.py:91-94`, `G:pipelineLog.py:22-26`.

### 3.2 Facts about NVDA's configuration

Checked by running NVDA's own `AggregatedSection` with ConfigObj and configobj's validator, outside NVDA. `profiles[0]` is the normal configuration, "the base".

1. **Raw writes to the base can be lost.** Conditions: only the base is active, it has no `WorldVoice` section yet, and something has already read `conf["WorldVoice"]`. The aggregate then remembers that the base has no such section. `conf.profiles[0]["WorldVoice"] = {"engine": {"VE": True}}` works at first, but the next write through `conf` (pipeline setting `x`) replaced the section: the base then held only `{"pipeline": {"x": 5}}`. The engine switch was gone.
2. **With a profile active, raw writes to the base are safe.** Writes through the aggregate went to the profile and never reached the base. Each profile switch builds a new aggregate (`N:config/__init__.py:528-543`), which then showed the new value.
3. **Writing through `conf` while only the base is active** stored everything correctly. A log switch written as False when nothing was stored leaves the file empty, because False is the default.
4. **Engine values have no usable default in NVDA.** `AggregatedSection` does not use `__many__` (`W:confspec.py:24-26`), so an engine switch comes back as stored, often as the text "True", and False is always stored.
5. `save()` always writes `profiles[0]` (`:714-738`), so a raw write needs no dirty mark. `reset()` (`:740-752`), used by "revert to saved configuration" and by the factory reset, builds a new `profiles` list. 2024.1 has the same list with the same meaning.

### 3.3 Design

A new core module `W:globalSwitches.py` with one small class and two instances (names are a proposal):

```python
class GlobalSwitches:
	"""Boolean switches of one WorldVoice section, stored in the normal configuration only."""

	def __init__(self, section, conf_provider=lambda: config.conf, logger=log): ...
	def stored(self) -> Mapping[str, Any]: ...          # the base's section, {} when there is none
	def is_on(self, key: str) -> bool: ...              # off when nothing is stored or the value is refused
	def store(self, values: Mapping[str, bool]) -> None: ...

engine_switches = GlobalSwitches("engine")
log_switches = GlobalSwitches("log")
```

- **No cache.** Each call starts at `conf_provider().profiles[0]`. This makes reset, revert and profile switches correct without any event.
- **`store` has two paths.** With `len(conf.profiles) == 1` it writes through `conf["WorldVoice"][section]`, NVDA's own way, because of fact 1. With a profile active it writes into `profiles[0]`, creating the missing sections, which is safe by fact 2. The docstring states both reasons, because a version with one raw path looks right and loses data.
- **`is_on`** converts with `configobj.validate.is_boolean`, the rule NVDA uses (`W:pipeline/settings.py:7` already imports from `configobj.validate`). It accepts True, "True", "false", "on"; it raises for "maybe". A refused value counts as off and is reported once, as `read_stored` does (`W:pipeline/settings.py:384-403`). `read_stored` itself does not help here: it relies on the aggregate to validate, and the base returns raw text. `bool("False")` would be True.
- **Engines:** callers pass `engine_switches.stored()` where they pass `config.conf["WorldVoice"]["engine"]` today: `W:__init__.py:255` and `G:panels/engine.py:74`. `ready_engine_classes` and `get_engine_enabled` already take any mapping (`W:engineRegistry/__init__.py:65`, `:88`); `discovery.get_engine_enabled` (`W:engineRegistry/discovery.py:359-363`) uses the engine's default for a missing name and `coerce_bool` for text. So nothing in `engineRegistry/` changes, which avoids a conflict with phase 62.
- **Log:** `log_switches` is the one owner of the log settings (UI R7). `_run_logged`, `PipelineLogService` and the Log panel use it; nothing else touches the section. `PipelineLogService` keeps `enabled`, `enable`, `disable` and `export`, which the command, the question at start and the panel need.

Rejected: NVDA's `BASE_ONLY_SECTIONS`, because it knows only top-level sections, so the keys would have to move and old settings be converted. Rejected: one raw path, because of fact 1.

### 3.4 Switches already stored in a profile (D1)

They are ignored and not deleted. Deleting would mean opening and rewriting the user's profile files, for no gain; the review named this cost and the user chose the option with it. An older WorldVoice would find its values again. When WorldVoice starts and an active profile holds such switches, one line in NVDA's log (info level) says that they are no longer used. The line appears only when WorldVoice is built while a profile is active. When NVDA starts, it builds the synthesizer before any profile is activated, so most users will never see it; it is the readme that tells them (§13).

What happens after the upgrade if an engine was enabled **only** in a profile:

1. The engine is not loaded. An engine whose switch is not in the normal configuration follows its manifest's `defaultEnabled`; without that, engines inside the add-on are on and imported ones off (`W:engineRegistry/discovery.py:187-189`).
2. If the main voice belongs to that engine, WorldVoice starts with another voice. NVDA logs "Invalid voice" and at once writes the new voice over the stored one, in the active configuration (`N:synthDriverHandler.py:386-414`). Languages with a voice of that engine show "Not selected"; their stored voices stay.
3. If the normal configuration has every engine turned off, WorldVoice cannot start (`W:voices/manager.py:87`) and NVDA uses another synthesizer.
4. The user enables the engine once in the Speech Engine panel, restarts, and chooses the voice again.

Step 2 loses a setting. **Decided by the user (2026-12-29):** this is accepted, nothing is carried over (§15, Q1). The readme line in §13 tells these users to enable the engine again.

For the log the effect is small: a log switched on only in a profile is off after the upgrade.

### 3.5 Tests that must fail first

In a new `tests/test_global_switches.py`, with NVDA's real `AggregatedSection`:

- With a profile active, `store` changes the base and leaves the profile as it was; the new value is read at once and after the profile ends.
- A value in a profile changes neither `is_on` nor `stored()`.
- Fact 1 as a test: base without the section, read through the aggregate, `store`, then a pipeline write through the aggregate; both values must be there. It must fail with a raw write.
- After `profiles` is replaced, as a reset does, the new values are read.
- "maybe" reads as off and is reported once; the text "False" reads as off.

In the existing files: the synthesizer loads an engine that the base enables while a profile says no, and the opposite; a stage is logged by the base's switch only; the panels and the command write to the base with a profile active.

Guards: no other module reads the "engine" or "log" part of the WorldVoice section (source guard); and in `tests/test_nvda_config_guards.py`, that NVDA writes to `profiles[-1]`, that `save` writes `profiles[0]` and that a profile switch builds a new root.

### 3.6 Risks and traps

- `conf.profiles` is a public attribute, but writing into `profiles[0]` is not an official interface; the guards report a change in a new NVDA.
- In `tests/nvda_profiles.py`, `ProfiledConf.profiles` is today a dictionary of **named** profiles, not NVDA's list, and `activate` builds the list itself (`:81-105`). It needs NVDA's `profiles`, and its users must be renamed. Its `_Validator` (`:22-41`) reads any text but "true" as False and refuses nothing.
- `worldvoice_conf` in `tests/nvda_stubs.py:39` returns a plain dictionary without `profiles`. It is called from about 39 places, so give it a small dictionary class with `profiles = [itself]` rather than change the callers. Note that the harness in `tests/pipeline_harness.py:144` copies it into another dictionary with `**`.
- The new module needs an entry in `CORE` of `tests/source_rules.py:69-83`, or `tests/test_naming_layers.py` fails. Core modules use snake_case names inside.

## 4. `BaseSettingsPanel` goes away (UI R2 rest, R7)

`G:panels/base.py:23-58` serves two panels through a dictionary of dictionaries, a `field` name and attributes made with `setattr(self, k + "CheckBox")`. After §3 its reading and writing are wrong for both.

- Each panel owns `self._checkBoxes`, a dictionary from key to checkbox, and builds it in a loop. The Engine panel shows `get_engine_enabled(name, engine_switches.stored())`, the Log panel `log_switches.is_on(key)`.
- Saving stays as careful as today: all boxes are read before anything is written, and a failure is logged as "WorldVoice: failed to save %s settings" with NVDA's error beep (`:45-58`). This is one function in `base.py`, `storeSwitches(switches, checkBoxes) -> bool`. It takes the checkboxes and not their values, so that a box that cannot be read is handled as a failed write is: logged, with the beep, and without a restart.
- The Engine panel (`G:panels/engine.py`) keeps: an engine that cannot load gets no checkbox and its stored switch is left alone (`:61-65`); the comparison in `isValid` reads the configuration at that moment, since Apply may have changed it (`:69-75`); it restarts only if storing succeeded, and only in `postSave`, when all panels have written (`:109-118`).
- The Log panel writes "enable" and the stage switches in one `store`. The order in `onSave`: confirmed in `isValid`, all switches stored, then the question about the export (`G:panels/log.py:68-93`), which is asked only if storing succeeded.
- `_asBool` goes. `notWorldVoiceText` and `notWorldVoiceNotice` stay.
- `sliderEnable`/`sliderDisable` enable checkboxes in the Log panel. They become `_enableStages(enabled)` there and `_enableParameters(voiceName)` in the Speech Role panel (UI M8).

Labels, order, focus and messages do not change.

Tests: `tests/test_settings_panel_save.py` loads `BaseSettingsPanel` by name (`:41`, `:117`), `tests/test_pipeline_log.py:97-98` replaces `sliderEnable`/`sliderDisable`, and `tests/test_settings_panels.py` uses the `...CheckBox` attributes. They are rewritten for the panels themselves; every behaviour they check today is still checked. New: with a profile active each panel shows and stores the base's values.

## 5. The dialog title (D2, D3)

Present: `G:dialog.py:37` sets "WorldVoice - Settings" once, after `super().__init__`. It names neither the category nor the profile.

NVDA (`N:gui/settingsDialogs.py:6708-6744`, 2024.1 `:4434-4464`) sets `"{title}: {category} ({profile})"` in `makeSettings`, after `super()`, and in `onCategoryChange`, unless the event was skipped. The profile is `config.conf.profiles[-1].name`, or "normal configuration" when that is empty and for the categories that are global.

Design: `WorldVoiceSettingsDialog` overrides `makeSettings` and `onCategoryChange` in the same way and calls one `_showTitle`; the call at `:37` goes. The text is `_("WorldVoice - %s") % f"{dialogTitle}: {category} ({profile})"`, with `self.currentCategory.title`. The format string exists in all catalogs; `ru` has "%s - WorldVoice", which still reads well. A panel class with `isGlobal = True` (Speech Engine, Log Record) always shows the normal configuration.

The word comes from NVDA's catalog through `builtins._`, because `addonHandler.initTranslation()` replaces `_` in the module by the add-on's own function, which knows only the add-on's catalog. NVDA has: zh_TW 一般組態, zh_CN 通用, `ru` "по умолчанию", `uk` "нормальна конфігурація", `tr` "normal konfigürasyon", `ar` "الوضع العام". A comment says that this is on purpose. **Trap:** `tests/test_translator_comments.py` also counts calls of the form `x._()` as add-on strings and would ask for a zh_TW entry, so the function is first bound to another name.

As in NVDA, the title does not change by itself if the user switches the profile by a command while the dialog is open; it is right again after the next category change. Profiles that follow an application are paused while the dialog is open (`shouldSuspendConfigProfileTriggers`).

Tests first: title after opening, after a category change, with and without a profile, for a global panel, after a skipped change. The fake dialog (`tests/ui_harness.py`, `class MultiCategorySettingsDialog`) gets `currentCategory`, `makeSettings` and `onCategoryChange`. Risk: NVDA may read the new title at a category change, as in its own dialog. Manual check 6.

## 6. Sliders (UI I6, R5)

### 6.1 Verified behaviour

- WorldVoice makes plain `wx.Slider` in `W:ui/controls.py:48-56` and `G:panels/role.py:102-147`. The review measured the live add-on: on "Global wait factor", Up went from 10 down to 0, Page Up lowered, Home went to 0 and End to the maximum. The Speech Role sliders are the same kind of control and were not measured.
- `EnhancedInputSlider` (`N:gui/nvdaControls.py:382-419`, the same logic in 2024.1 `:343-376`): Up and Page Up raise, Down and Page Down lower, Home goes to the maximum, End to the minimum. Left and Right are left to Windows.
- `EnhancedInputSlider` was run on real wx (Windows, Python 3.13) in a window that was never shown, with `NotifyWinEvent` replaced:

| Action | Slider events | Value |
|---|---|---|
| Constructor with `value=50` | 0 | 50 |
| `slider.SetValue(60)` | 1, and its `GetEventObject()` is None | 60 |
| `slider.SetValue(65)` while disabled | 1 | 65 |
| `wx.Slider.SetValue(slider, 70)` | 0 | 70 |
| Up, Down, Page Up, Page Down with line 1, page 10 | 1 each | +1, −1, +10, −10 |
| Home, then Up at 100 | 1 each | 100, 100 |
| End, then Down at 0 | 1 each | 0, 0 |

So a value that is only shown would look like an edit, also on a disabled slider, and a key at the end of the range sends an event without a change. Because the event has no event object, no handler may use `event.GetEventObject()` to find the slider.

### 6.2 Design

- `W:ui/controls.py` gets `addSlider(helper, label, *, value, minimum, maximum, lineStep, pageStep)`, which makes the `EnhancedInputSlider` and sets both steps, and `showSliderValue(slider, value)`, which calls `wx.Slider.SetValue(slider, value)`. Its docstring says why: NVDA's own `SetValue` reports the change as if the user had made it. This module may import only `wx`, `gui` and `panelLayout` (`tests/test_ui_structure.py`); `nvdaControls` is already imported (`:14`).
- Steps follow NVDA's `_setSliderStepSizes` (`N:gui/settingsDialogs.py:1414-1417`): the line step is the smallest step, the page step the large one; NVDA's defaults are 1 and 10 (`N:autoSettingsUtils/driverSetting.py:81-119`). Rate, pitch, volume and inflection: 1 and 10. Pipeline sliders: `toDisplay(min_step)` and `toDisplay(max(10, min_step))`. Only `global_wait_factor` has `min_step=10` and `panel_scale=10`; shown as 0 to 10, it moves by 1 with either key, as today.
- **Speech Role panel:** `_showVoice` (`:337-347`) uses `showSliderValue`. The four almost equal blocks that make the sliders and their four handlers (`:425-439`) become one table and one loop. The order of creation stays: rate, rate boost, pitch, inflection, volume. Tab order and object navigation follow from it.
- **D4:** `_setParameter` (`:419-423`) returns when the voice already has the value. A key at the end of the range then leaves `_edited` false, so a later reload does not warn about lost changes. Both protections are needed: the handlers are wrapped by `onRunningWorldVoice` (`:29-53`), which can reload the panel, so an event sent while the panel is being filled could start a reload inside a reload, before any comparison.
- **Speech Pipeline panel:** it binds only checkbox and choice events (`CHANGE_EVENTS`, `W:ui/controls.py:28`) and sets values through the constructor, so there is nothing else to change.
- NVDA's Voice panel sliders (`W:ui/voicePanel.py`) are made by NVDA and are already `EnhancedInputSlider`; WorldVoice's own rows there come from `makeControl` and change with it.

Settings keys, stored values and ranges do not change. What does change is a habit: users who learned the reversed keys must learn NVDA's. The readme entry says it plainly (§13).

### 6.3 Tests first

The fake `EnhancedInputSlider` in `tests/ui_harness.py` must send the event from `SetValue`, as the real one does, while the plain `Slider` (`:159`) does not, and `Slider.SetValue(slider, v)` must bypass it. A guard test compares NVDA's class with what the fake assumes: `SetValue` sends the event, `__init__` does not call it.

- Opening the panel, choosing a language, choosing a voice, changing the consistency options and a reload cause no `setParameter`; showing alone leaves `_edited` false.
- A user's change calls `setParameter` once. A key at the end of the range calls nothing.
- Type and both step sizes of all four role sliders and of each pipeline slider.
- A source guard: no plain `wx.Slider` is made in `G:` and `W:ui/`, and no role slider gets a direct `.SetValue(`.

Existing tests that change: `tests/test_role_panel_ui.py` and `tests/test_role_panel.py` set a slider with `SetValue` and then call `fire(...)` (for example `:124-125`, `:256`, `:274`, `:341`; `test_role_panel.py:99-100`, `:131`). With the new fake this would send two events. A helper `moveSlider(slider, value)` that sets the value the way a user does replaces the pair. `tests/test_ui_controls.py` expects `type(control) is Slider`.

The fakes cannot show key directions or what is spoken: manual checks 1 to 4.

## 7. "no-select" (U3, D5)

`G:panels/role.py:64` has the constant; `:328` puts it first in the list. Nothing compares the text: the voice comes from `_voiceNamesByChoiceIndex` (`:308-314`), where the first entry is "". No `.po` file has it.

New string `_("Not selected")`, with a `# Translators:` comment that it is the first entry in the list of voices for a language and means that no voice is chosen for it. "no-select" is not normal English, and the zh_TW readme (`addon/doc/zh_TW/readme.md:27`) already says 未選擇.

| Catalog | Text | From | Native check |
|---|---|---|---|
| zh_TW | 未選擇 | the user | no |
| zh_HK | 未選擇 | the catalog uses 選擇 (NVDA itself says 沒選取) | no |
| zh_CN | 未选择 | NVDA's own "not selected" | no |
| ar | غير محدد | NVDA's own; the catalog uses "حدد" | yes |
| ru | Не выбран | the catalog uses "Выберите"; agrees with its label "Голос" | yes |
| uk | Не вибрано | the catalog uses "Виберіть" | yes |
| tr | Seçilmedi | the catalog uses "seçin" | yes |

The four to check were chosen from the wording of the catalogs, not by a speaker of the language.

Tests: three expectations in `tests/test_role_panel_ui.py` (`:189`, `:204`, `:642`) change; a new test translates the text and checks that choosing the first entry still gives an empty voice name.

## 8. The Voice panel uses NVDA's own update (roadmap item 11, UI R4)

`W:ui/voicePanel.py:253-289` is a copy of NVDA's `_updateValueForControl` (`N:gui/settingsDialogs.py:1601-1619`) with two additions: the options are read again, and dependent rows follow. The method is the same in all 19 final releases from 2024.1 to 2026.3 (compared as syntax trees) and equals the stored fingerprint.

Design: for a setting that is neither numeric nor boolean, renew `_<id>s` and call `SetItems`; then `super()._updateValueForControl(setting, settingsStorage)`; then `_applyDependencies()` when the setting is one of `_controllerDriverIds()`. The options come first because NVDA's method selects by position in `_<id>s`. NVDA's method calls `SetValue` on its sliders as the copy does today, so the events stay the same.

`tests/ui_harness.py` runs NVDA's own method, loaded with `load_definitions` (`tests/addon_loader.py:57`), instead of a hand-written one; its call is at `:546`. Without `ref/nvda` such tests skip, as others do; if that is not wanted for the Voice panel tests, a hand-written stand-in is used. In both cases the fingerprint test (`tests/test_nvda_settings_copy.py:15-18`, `:59-62`) stays, and its comment changes: it then guards what the override and the stand-in assume, not a copy in the product.

Tests first: the panel calls NVDA's method for each kind of control; a changed list of voices is shown and the right one selected; a stored value that is not in the list selects nothing and raises nothing.

## 9. Two store methods for the presenter (UI R9)

`G:rolePresenter.py:95-115` walks `settings.names()` and calls `state(key).get`, `.baseline` and `.update`. Two methods on `VoiceSettingsStore` (`W:runtime/voiceSettings.py:114-197`) replace this:

```python
def remember(self, names) -> dict[str, dict[str, SettingValue]]: ...   # the current values of every voice
def restore(self, record, names) -> None: ...                          # back to them; a voice missing in record goes to its baseline
```

Each voice is read and written in one step under its own lock. No behaviour changes; the present tests of the parameter preview must pass unchanged, and the store gets tests of its own, with a voice first loaded between the two calls. A source guard: `G:` calls neither `.state(` nor `.baseline(`.

## 10. Values only tried in the Speech Role panel (D6)

Present: moving a slider changes the shared state at once, so the user hears it. `VoiceManager.terminate` then stores every value that differs from the stored one (`W:voices/manager.py:135-140`), with no regard for an open edit. Another synthesizer, a profile with another synthesizer or output device, or another output device in NVDA's audio settings therefore stores values the user never confirmed, if the panel is open meanwhile.

NVDA's exit and a configuration reset store nothing of this kind, today and in 2024.1. On exit NVDA saves its configuration (`N:core.py:1101`) before it ends the speech (`:1128`), so what WorldVoice writes then reaches no file. On a reset it ends the speech (`:348`) and then loads the configuration again (`:367`). So `_onDestroy`, which closes the edit without undoing it, needs no change.

Design:

- `VoiceSettingsStore.end_edit()` discards an open edit and closes it; without one it does nothing. `VoiceManager.terminate(commit=True)` calls it before the loop. `begin_edit` takes the values of that moment as the baseline (`W:runtime/voiceSettings.py:190-197`), so values not yet stored before the edit are kept and stored as before.
- The panel must handle an edit that has ended. `close` does nothing for a closed edit (`:222-225`), but `discard` raises `RuntimeError` (`:206-210`). A reload discards only while `_isCurrent()`; `onDiscard`, which NVDA calls on Cancel, did not ask, and would now have reported an error after WorldVoice had ended. It asks too.
- Not changed (decided): a value changed through NVDA is saved together with every value of the main voice that is not saved yet, so also with one that was tried for this voice in the open panel; Cancel then does not undo it. This goes for everything that passes `_setVoiceParameter`: rate, pitch, volume, inflection, rate boost and variant, in the settings ring and in NVDA's Voice panel. With "keep parameters consistent" stored as on, it saves the unsaved values of every voice.

The message of the panel that changes may be lost becomes fully true; today they can be stored in spite of it.

Tests first: terminate with an open edit stores nothing of it and still stores what was pending before; terminate after Apply keeps the applied values.

**The wait factor (found while planning, fixed here).** Cancel also undid a wait factor changed meanwhile. The baseline of an edit holds every value of a voice, `waitfactor` too, and the setter of `VoiceManager.waitfactor` changed only the value. The way to it is ordinary use: open the panel, change the global wait factor in the settings ring, press Cancel. The voice then kept the old wait factor, while the configuration and the ring showed the new one, until the pipeline settings were applied again. Only voices of an engine that declares the capability `waitfactor` are affected (`docs/engine-interface.md`). The setter now also moves the baseline, `state.checkpoint({"waitfactor": value})`: the wait factor is no part of such an edit.

## 11. The Unicode Detection panel (D7)

Present: `onSave` returns when no WorldVoice is running (`G:panels/detection.py:125-126`), and the changes are gone silently. Otherwise it writes every choice, so after a profile switch it can copy values shown for one profile into another.

Design: `onSave` returns only for `self.disable` (the panel opened without WorldVoice and shows a notice). `detection_settings.update` takes any part of its three arguments and needs no running synthesizer (`W:languageDetection/settings.py:72-109`). The panel remembers the selection of each choice when it is shown and passes only the changed ones; after saving, the present selections become the new reference.

A stored timing that WorldVoice does not know is today rewritten by any save, and an unknown stored mode is not. With this design neither is touched unless the user changes the choice. An unknown timing stops the detection while the panel shows the first choice, and OK no longer repairs that; accepted, since only a damaged or hand-edited configuration gets there. `tests/test_unicode_panel.py:229-235` states the present rule in a comment, and `test_save_writes_each_enabled_choice` expects the unchanged Arabic choice to be written; both change.

Tests first: save with another synthesizer active stores the change; saving without a change writes nothing; after a profile switch only the changed choice reaches the new profile; Apply followed by OK writes once.

## 12. Small defects (UI M8)

### 12.1 Message boxes of the pipeline log

`G:pipelineLog.py:59-67` uses `wx.MessageBox` and `wx.LogError`. Both go around `gui.messageBox`, which brings NVDA to the front, gives the focus back and tells NVDA that a question is open. `MessageBox` is also inside the `try`, so an error of the box itself would be reported as a failed export.

Design: `gui.messageBox(text, caption, style)` for both results, after the `try`. No parent is passed: NVDA 2024.1 calls `prePopup` and `postPopup` only then, and uses its main window as the parent anyway. The error also goes to `log.error` with its traceback. No new string: the texts stay, the captions are "Success" and "Speech Pipeline Logging". The file dialog is shown with `displayDialogAsModal`, imported from `gui.message`: 2024.1 has it there but does not export it from `gui`. It calls `prePopup` and `postPopup` only for a dialog **without** a parent, so the file dialog is made without one. `tests/test_pipeline_log.py:171-172` replaces the two wx functions and changes.

The three questions of the same file (turn the log on, export it, turn it off at the start) lose their parent for the same reason. This matters before NVDA 2025.1; since then NVDA's message boxes make no difference.

Because NVDA now knows that the export's dialogs are open, it refuses a restart meanwhile, and only its log says so. One OK can ask for both: the Speech Engine panel queues the restart, and the export opens first. So the panel queues `restartOnceDialogsClose`, which asks `isModalMessageBoxActive` (`gui.message`, also in 2024.1) and tries again 200 ms later until nothing is open.

### 12.2 Say-all

`W:pipeline/sayAll.py:34-49`: `patch()` and `unpatch()` call `sayAll.initialize` with NVDA's own functions. This makes a new `SayAllHandler`, so wrappers of other add-ons are lost, and so is the state of a say-all that is running.

Design: `patch()` wraps `sayAll.SayAllHandler._getTextInfoSpeech`, the function the present handler uses (`N:speech/sayAll.py:78`, `:342`; 2024.1 `:77`, `:291`), in place. It does nothing if there is no handler or if our present wrapper is already on top. `unpatch()` puts the former function back only when ours is still there. Otherwise another add-on has wrapped ours; ours then stays and only passes the speech through, without a pause. If the plugin starts again after that ("Reload plugins"), `patch()` puts a new wrapper on top, and only this one pauses. After a configuration reset NVDA makes a new handler, and the present `_repatchSayAll` (`G:__init__.py:62-73`) patches it.

`patch_attribute` in `W:bringup.py:49-62` is not enough: its restore function always writes the original back. The handler must be read as `sayAll.SayAllHandler` at each call, since NVDA replaces the module variable.

`_getTextInfoSpeech` is private; a guard test checks that the handler sets it and calls it at each step. Tests first: another add-on's wrapper survives patch and unpatch in both orders; patching twice gives one pause; `initialize` is not called; a new handler is patched. `tests/test_say_all.py` records `initialize` calls today (`:28-49`, `speak_say_all`, `test_unpatch_...` at `:101`); it gets a handler instead.

### 12.3 Menu

`G:__init__.py:79` and `:81` bind two menu items to NVDA's tray icon; `removeMenu` (`:90-98`) does not undo it. After "reload plugins" the old plugin object stays alive.

Design: keep the two items and call `sysTrayIcon.Unbind(wx.EVT_MENU, item)` before they are destroyed. The second argument is `source`. On real wx this was tried on a frame, not on the tray icon: it returned True and the handler no longer ran. While NVDA closes, the tray icon or its menu may be gone; plugins end before the windows do, but the present `AttributeError` handling must cover this step too, and the item must still be destroyed. Test first: after `terminate` the tray stub of `tests/ui_harness.py` (near `:964`; it needs an `Unbind`) has no binding, and a missing tray icon raises nothing.

## 13. Strings and documents

| String | Kind | zh_TW |
|---|---|---|
| `Not selected` | new, replaces the fixed "no-select" | 未選擇 |
| `WorldVoice - %s` | same string, now filled with "Settings: category (profile)" | WorldVoice - %s, for example 「WorldVoice - 設定: 語音引擎 (一般組態)」 |
| `Speech Pipeline Logging` | existing, now also the caption of the export error | 語音流程日誌 |
| `Success` | existing, unchanged | 成功 |
| `Log exported to:\n{}`, `Cannot export log to {}:\n{}` | existing, unchanged | as in the catalog |

"normal configuration" is NVDA's own string and is not added to our catalogs. New strings need `_()` with a `# Translators:` comment directly above, and the zh_TW catalog must hold exactly the strings of the source (`tests/test_translator_comments.py`).

`addon/doc/zh_TW/readme.md` gets these lines in its section "## WorldVoice 7.2 更新", in the style of that section (a bold sentence, then the details) and beside the lines on the same subject. There is no new version section, and `buildVars.py` stays as it is. An existing line of the section changes only where this phase makes it untrue.

* **滑桿的按鍵方向與 NVDA 相同：** 語音流程面板與語音角色面板的滑桿，按鍵方向現在和 NVDA 語音設定面板的滑桿一樣：向上鍵與 Page Up 增加，向下鍵與 Page Down 減少，Home 到最大值，End 到最小值。這和以前的方向相反，請重新適應。
* **語音引擎與日誌的開關不再隨組態設定檔改變：** 語音引擎的啟用狀態，以及語音流程日誌的開關與要記錄的項目，現在一律存在一般組態，在每個組態設定檔中都相同。先前只在某個組態設定檔中啟用的語音引擎，現在是停用的，請到語音引擎面板重新啟用並重新啟動 NVDA；主要語音角色或地區語音角色原本使用該語音引擎時，也請重新選擇語音。
* **設定對話框的標題顯示正在修改的組態：** WorldVoice 設定對話框的標題，現在會顯示目前的面板，以及正在修改的是一般組態還是哪一個組態設定檔。語音引擎面板與日誌紀錄面板一律顯示一般組態。
* **「未選擇」以介面語言顯示：** 在語音角色面板中，還沒有選擇語音的地區，以前固定顯示英文「no-select」，現在會以 NVDA 的介面語言顯示，例如「未選擇」。
* **切換合成器時不再存入試聽中的參數：** 在語音角色面板調整語音參數試聽，還沒有按確定或套用時，如果改用其他合成器、更換音訊輸出裝置，或切換到使用其他合成器的組態設定檔，這些參數現在不會存入設定，語音會恢復原本的參數。
* **使用其他合成器時也儲存 Unicode 偵測面板的變更：** 面板開啟後改用其他合成器時，按下確定現在仍會儲存變更，不再沒有提示就略過。面板只儲存您更動過的選項；開啟面板後切換組態設定檔時，不會再把其他選項存進新的組態設定檔。

The voice has to be chosen again because of §3.4, step 2; engines are not carried over (§15, Q1).

## 14. What can be checked where

**On Linux:** all tests of §3 to §12, since they use the fake wx and extracted NVDA code. They need `ref/nvda` at the commit above; without it the guards and all tests with NVDA's own code **skip**, so a run without `ref/nvda` proves nothing for §3, §5 and §8. The tag `release-2024.1` must be in that checkout to compare versions. The Linux numbers of the base are at the head of this file.

**Windows with wxPython, without NVDA:** the table in §6.1 and `Unbind` in §12.3. Both are done and need repeating only if NVDA's slider changes.

**A real NVDA on Windows, by the user:** key directions, focus and everything spoken. Once with the newest NVDA and, if possible, once with 2024.1:

The two most important are 1 and 2: no test on Linux can show them, and the Speech Role panel depends on both.

1. **A Speech Role slider changes the voice.** There, choose a language and a voice, then press Up once on each of the four sliders: the voice must change at once. The event of a key comes from the program and has no event object; it reaches the panel's handler by its id only.
2. **Showing a value sends no event**, above all with the wx of NVDA 2024.1, where it was not tried. In Speech Role choose only languages that have a voice, press OK and open again: nothing has changed. Change one rate by one step, press OK and open again: only that has changed.
3. In Speech Pipeline, on "Global wait factor" (spoken as 0 to 10) and one slider from 0 to 100, and in Speech Role on "Rate": Up, Down, Page Up, Page Down, Home, End, Left, Right, mouse and wheel. Each key changes the value once. Compare with "Rate" in NVDA's Speech panel, also for what is spoken at both ends.
4. In Speech Role, Tab through the sliders after choosing a voice: the values are spoken once and are those of the voice. The order is unchanged, and Alt+R, Alt+P, Alt+N and Alt+O reach their sliders.
5. "Not selected" is spoken in the interface language. Once with the Arabic interface, which runs from right to left.
6. With a profile active, open the settings and move through all categories with Control+Tab. The title (NVDA+T) must name the category and the profile, and "normal configuration" for Speech Engine and Log Record. Listen whether the title is read too often.
7. Change a rate in Speech Role without OK, switch the synthesizer with NVDA+Control+S and back: the old rate is there. Cancel then shows no error; OK says that the changes may not have been saved, and the dialog stays open. The same with another audio output device in NVDA's audio settings instead of another synthesizer.
8. With a rate changed there and not confirmed, exit NVDA: no error in the log.
9. With a voice whose engine has its own wait factor (`waitfactor`): open Speech Role, change the global wait factor in the settings ring, press Cancel: the new factor stays.
10. With a profile active, turn an engine off and restart: it is off with and without the profile. Turn the pipeline log on by command and end the profile: it is still on.
11. Turn the log off and export it, once to a normal folder and once to a place without write access: the focus goes into the file dialog and into the message, and afterwards back to the program used before. The failure is in NVDA's log too. Then turn the log off and export it while changing an engine and agreeing to the restart, all with one OK: NVDA restarts after the last message of the export is closed. In NVDA 2024.x, turn the log on and off by command in another program: each question comes to the front, and the focus goes back afterwards.
12. Reload the plugins (NVDA+Control+F3): the WorldVoice menu is there once and both entries work. Say-all still works and pauses once after each part, also after NVDA has gone back to its saved configuration. If an add-on that changes say-all is at hand, it still does so.
13. In Unicode Detection change a choice, switch to another synthesizer, press OK, switch back: the change is there.
14. In NVDA's Speech panel choose another engine and another voice: the lists, the variants and the values follow.

## 15. Open questions

**Q1. Carry engines over that were enabled only in a profile? Decided by the user (2026-12-29): no.** A one-time carry-over at the first start was offered and declined. Do not build it, and do not add a mark for it to the configuration.

**Q2. The entry "default" in the Variant list.** `G:rolePresenter.py:61` shows and stores the fixed English word "default". It has the same defect as "no-select", but here the shown text **is** the stored value (`G:panels/role.py:380`), so the two must be separated first. Recommendation: not in this phase; add it to the roadmap.

## 16. Left out, and why

- No event and no cache for the global switches: they are read when needed.
- No cleaning of profile files (§3.4).
- No title change while the dialog stays on one category and the profile is switched: NVDA does not do it either.
- No shared base class for the two switch panels: after §4 they share one function.

## 17. Tasks

15 tasks in three batches. Each starts with the failing tests of its section and ends with the focused tests and `prek run --files <changed files>`. Full suite, `msgfmt --check` of the zh_TW catalog and a review at the end of each batch. The code must stay valid for Python 3.11 and NVDA 2024.1.

| Batch | Task | Section |
|---|---|---|
| A, global switches | 1. `globalSwitches.py`, its tests, the NVDA guards, `profiles` in the test configuration | §3 |
| | 2. The synthesizer and the Speech Engine panel use the engine switches; the panel owns its checkboxes | §3, §4 |
| | 3. `_run_logged` and `PipelineLogService` use the log switches | §3 |
| | 4. The Log panel owns its checkboxes; `BaseSettingsPanel` goes | §4 |
| | 5. Dialog title | §5 |
| B, sliders and the Speech Role panel | 6. Slider functions, the fake slider with its guard, the Speech Pipeline panel | §6 |
| | 7. Speech Role sliders | §6 |
| | 8. "Not selected" and the seven catalogs | §7 |
| | 9. `remember` and `restore` | §9 |
| | 10. Open edit when WorldVoice or the panel ends | §10 |
| C, the rest | 11. The Voice panel uses NVDA's update | §8 |
| | 12. Unicode Detection panel | §11 |
| | 13. Message boxes and file dialog of the log | §12.1 |
| | 14. Say-all patch and menu bindings | §12.2, §12.3 |
| | 15. zh_TW readme, manual check list, last look for leftovers | §13, §14 |

Order: 1 before 2 to 4, 2 and 3 before the removal in 4, 6 before 7, 9 before 10. Batches B and C do not need batch A, apart from the shared test harness.
