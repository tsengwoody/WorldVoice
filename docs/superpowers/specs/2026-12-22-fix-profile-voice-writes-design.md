# Configuration profiles store only the voice settings changed in them

Date: 2026-12-22.
Baseline: `master` `2427bf6`. Branch: `fix/profile-voice-writes`, worktree `/workspace/WorldVoice-profile-voice-writes`.
Flow: normal flow (`DEVELOPMENT_WORKFLOW.md` §3).
Source: `storage/refactor10.md` §3.1 (cases A to D) and §4.4 (duplicate bounds).
Corrects parts of `2026-10-30-keep-other-engine-roles-design.md` and `2026-10-06-phase22-parameter-inheritance-design.md` (§8).

Paths without a prefix are under `addon/synthDrivers/WorldVoice/`; line numbers are those of `2427bf6`. `config:` is `ref/nvda/source/config/__init__.py`, `sdh:` is `ref/nvda/source/synthDriverHandler.py`.

## 1. Decisions

| Item | Decision |
|---|---|
| U1: voice parameters and speech roles that were not specifically changed inside a configuration profile follow the normal configuration; only values that really changed are written | Decided by the user (2026-12-22) |
| U2: no migration of data earlier versions copied into profiles | Decided by the user (2026-12-22) |
| U3: a role removed in a profile is stored there as an empty voice, so it really is removed there | Decided by the user (2026-12-22) |
| D1: loading a configuration (start, profile switch) writes no voice parameter at all, not even the main voice's or those of voices kept consistent with it (§3.3) | Decided by orchestrator with the recommended default; user may override before merge |
| D2: "keep main speech role and locale speech role consistent" still writes the main locale's role into a profile whose main voice differs; no other role (§3.1) | as D1 |
| D3: every role save still removes legacy full-locale roles (`zh_TW`), now as an empty voice, also in a profile (§3.1) | as D1 |
| D4: turning "keep parameters consistent" off keeps, and stores, the values the loaded voices have at that moment, as today (§3.4). Turning it on also stores values for every loaded voice, as today: the main voice's parameters, where a voice's differ | as D1 |
| D5: a value set back to what the normal configuration says is stored in the profile, like NVDA's own settings; this includes the Voice panel's Cancel (§4) | as D1 |

## 2. Problem

NVDA reads the active profiles over the normal configuration and writes to the last activated profile (`config:1179-1241`, `:1443-1463`). Writing one value is skipped when its text equals the current merged value (`:1354-1368`); writing a section is never compared (`:1331-1348`). A section has no way to delete a key: `AggregatedSection` defines no `__delitem__`. The configuration has already switched when handlers run (`:523-535`).

- **A. Every role is copied.** A main voice change calls `follow` (`voices/manager.py:196`) → `assign` → `save`, which replaces the whole `role` section (`voices/roles.py:55-71`). With the default options, one switch to a profile with its own main voice copies all roles into it; later role changes in the normal configuration do not reach it.
- **B. Removing a role in a profile does nothing.** `save` leaves the locale out, and NVDA merges the normal configuration's role back in.
- **C. Loading stores defaults.** `load` writes the six defaults of a voice nobody stored (`voices/settingsRepository.py:49-50`), into whichever profile is active.
- **D. Stale values.** `reload` rereads only voices that have an instance (`voices/manager.py:248-250`), while the wait factor loads every VE and Cerence voice at start (`:201-206`). After a switch such a voice speaks with the old configuration's values, and ending the synth writes them into the new one (`:139-144`).

Reading the paths around A to D showed three more of the same kind:

- **E. A profile that uses another synthesizer.** The switch ends WorldVoice (`sdh:592-599`, `:529-531`) after the configuration changed, without `loadSettings`. `terminate` then commits every voice's old values into the new profile, or a profile's values into the normal configuration. Rereading in `reload` cannot help here.
- **F. NVDA's load loop.** `loadSettings` sets the parameters one by one (`sdh:402-408`) and each setter saves all six values of the voice (`__init__.py:399-404`), five of them still from the previous configuration. With parameter consistency on it does so for every voice, including each voice's variant, which no later step corrects.
- **G. The Speech Role panel's OK** writes `inflection` and `rateBoost` to NVDA's speech section also when the main voice's engine has no such setting (`addon/globalPlugins/WorldVoice/rolePresenter.py:138-150`). NVDA stores no value and has no default for such a key, so nothing is compared and the profile gets its own copy.

## 3. Design

### 3.1 Roles (`voices/roles.py`)

`save(assignments)` compares each locale with the stored role and writes `{"voice": voice}` only where it differs. A stored role missing from `assignments`, or stored under a full locale, is written as `{"voice": ""}`; both readers already treat that as unassigned (`:42`, `:51`). A value that is not a section stays, and its locale is not written, as today.

A switch to a profile with another main voice is such a save (D2). If the normal configuration still has a legacy full-locale role, the switch therefore also writes, for example, `zh_TW` with an empty voice into the profile (D3).

The full-locale cleanup keeps its rule (every save) because the Speech Role panel can neither show nor remove such a role. In a profile the empty voice hides a normal-configuration role the lookup should not use either; the normal configuration's own next save empties it there.

### 3.2 Voice parameters (`voices/settingsRepository.py`, `runtime/voiceSettings.py`)

- `load` never writes.
- `VoiceState` remembers the values last loaded or saved, beside the cancel baseline. `VoiceSettingsStore.commit(key, everything=False)` passes the repository only the values that differ from them. A failed save leaves them unsaved.
- `save(spec, values)` accepts any subset of the six parameters. It skips a parameter nobody stored whose value is its default, because NVDA has nothing to compare it with, and creates no empty section.
- The int bounds are stated once (`_INT_MIN`, `_INT_MAX`) and used by the confspec text and by `load`.

`terminate` keeps its commit; it now only saves edits not saved yet, normally none, which settles D's second half and E.

An invalid stored value ("abc", 150) is no longer replaced when the synth ends; it stays, reads as the default, and is replaced when that parameter is changed.

### 3.3 Loading a configuration (`voices/manager.py`, `__init__.py`)

NVDA keeps the main voice's parameters twice: in its speech section, which wins, and WorldVoice keeps them per voice. The order becomes:

1. `VoiceManager.reload()` rereads every loaded voice from the now active configuration, the main voice first. The main voice reads its stored values; it no longer inherits from itself. The others take the main voice's parameters if they are kept consistent.
2. NVDA's `loadSettings` runs. Its comparison (`onlyChanged`) and the voice change therefore see this configuration's values, not the previous one's. The setters change the voice but save nothing.
3. The pipeline's wait factor is applied, as today.
4. `VoiceManager.adopt_loaded_parameters()` lets the other voices follow the main voice (if kept consistent) and marks all values as loaded, so a later commit does not write them.

Steps 3 and 4 also run when NVDA aborts step 2 with an error. NVDA hands over a setting its spec lacks as stored text ("70", "False"): it has the spec of the engine WorldVoice started with. The voice's setters (`bridge/voiceFacade.py`) now convert the six parameters; until now the later reload did.

The Voice panel's Cancel also calls `loadSettings()` (`ref/nvda/source/gui/settingsDialogs.py:1628`). Values tried in the panel were saved as they were tried, so there step 2 must save. NVDA has three callers: start (no voice set yet, `sdh:384`), profile switch (`onlyChanged=True`, `sdh:600`) and Cancel (neither). `loadSettings` saves only in the third case.

*Corrected after review (2026-12-22), I1:* Cancel skips steps 1 and 4.

- Step 1 would set the main voice back to its own values. Where NVDA's differ, step 2 would then save the difference though nobody tried a value. Without step 1 the state holds the loaded values plus the tried ones, and only the tried ones change.
- Step 4 would mark every current value as loaded. NVDA's and WorldVoice's settings are two dialogs that can be open together, so values pending in the Speech Role panel would count as loaded: its OK would not save them, and its Cancel would not undo them. Known limit: while values are pending there, Cancel in the Voice panel puts back NVDA's values for the voices it restores and stores them, so the pending values are lost (review R1).

Consequence of D1: where NVDA's speech section and the voice's own values differ, the main voice speaks with NVDA's value, as today, but the difference is no longer copied into the voice's own values. Example: a profile only selects voice Y; the normal configuration's rate goes from 50 to 60, then back to 50. Y speaks at 60, then 50. Before, the first visit stored 60 for Y in the profile and the second visit spoke at 60.

### 3.4 Speech Role panel (`rolePresenter.py`)

- When OK turns parameter consistency off, all current values are saved (`commit(..., everything=True)`): the voices then keep what they inherited, which was never stored. Otherwise a restart would bring back each voice's older own values. In every other case only changed values are saved.
- The main voice's variant goes to NVDA's speech section too (*Corrected after review (2026-12-22), I2*). NVDA's value wins on the next load, so without it the old variant, or the previous main voice's, came back after a restart or a profile switch. The synth offers NVDA the variant for every engine, so an engine without variants writes `default`.
- `inflection` and `rateBoost` go to NVDA's speech section only if the main voice's engine has them, matching the settings the synth offers NVDA (`__init__.py:145-153`).

### 3.5 The three consistency options on a profile switch

- **Roles:** the setter runs with the new profile's option and roles; only the main locale's role can be written, and only if it differs (D2), besides emptying legacy full-locale roles (D3; *Corrected after review (2026-12-22), M4*).
- **Parameters:** read again on every load. On → values follow the main voice in memory only. Off → each voice reads its own values.
- **Engine:** only filters which role speaks; it writes nothing (`voices/mainLocalePolicy.py:41-43`).

## 4. Edge cases

- **Set back to the default in a profile** where the normal configuration says 80: 50 differs from 80, so 50 is stored in the profile and stays there.
- **Set back to the normal configuration's value in a profile that has its own:** stored in the profile (D5). NVDA offers no way to remove a key, and its own settings behave the same.
- **Cancel in the Voice panel inside a profile:** values and main-locale roles tried in the panel were written live, and Cancel writes the old values back. They are right, but the profile now has its own copy (D5). With parameter consistency on, that is a copy for every loaded voice. A value nobody tried is not written (§3.3). Avoiding this needs the panel to hold its writes until OK; not done here. Also unchanged: Cancel does not restore the parameters of a voice tried and left, or another language's role that followed a voice tried.
- **Repeated save without a change:** no write; the profile is not marked for saving.
- **Other engines' roles:** kept and skipped at lookup as before; no longer copied.
- **Removed role in the normal configuration:** leaves `voice = ""` there; harmless.
- **Data already copied into profiles** stays (U2). To make a profile follow again, the user can recreate it.
- **Role removed in a profile, later changed in the normal configuration:** stays removed in the profile.
- **Parameter consistency on, main voice's engine without `inflection`:** a reload now takes the main voice's stored `inflection` instead of keeping the previous one. ~~That engine does not use it.~~ *Corrected after review (2026-12-22), M2:* a role voice of another engine may use it. The other voices inherit during `reload()`, from a main voice that still is the previous configuration's, and NVDA then sets no `inflection` for an engine without it. So such a role voice's `inflection` depends on which configuration was active before. Example: main voice eSpeak NG with 70 in the normal configuration, VE in Word and Excel; an eSpeak NG role voice has 70 after normal → Word and 50 after Excel → Word. It needs parameter consistency on and engine consistency off, both not the default. Accepted; nothing is stored.
- **Main voice changed where its values were NVDA's, not its own (review M1):** the voice left behind keeps NVDA's values in memory until the next profile switch or restart; nothing is stored. Rereading it at the change is not a safe fix. Going back to it in the settings ring would then speak with other values than before, and Cancel after trying another voice would store NVDA's values again (I1). Until then the Speech Role panel shows NVDA's values for that voice, and changing one and setting it back to the shown value stores nothing, so the voice returns to its own value at the next switch (review R2).
- **Another voice chosen inside a profile:** NVDA saves all its settings with the voice, so the voice's rate, pitch and others that differ from the normal configuration are stored in the profile's speech section and stay there. This is NVDA's behaviour, unchanged.

## 5. Compatibility

- No confspec, key or format change.
- Going back to 7.1: a voice section with only some keys loads, the rest as defaults (7.1 `load` uses `.get(name)`); an empty role voice counts as unassigned (7.1 `voice_for`, `assignments`). 7.1 then copies as before, and its next role save drops the empty roles from the profile, so a removed role comes back.
- Users of the normal configuration only: same sound. The file gets fewer entries.

## 6. Tests

Real two-layer configuration: `tests/nvda_profiles.py` runs NVDA's own `AggregatedSection` (from `ref/nvda`) over plain dicts, with the real WorldVoice spec shape, and NVDA's own `SynthDriver.loadSettings`. On it, `tests/test_profile_voice_writes.py` covers A to G, the round trips of §4, both consistency options, Cancel (nothing tried, one parameter, another voice, with edits pending in the Speech Role panel), the Speech Role panel's OK, ending the synth after a switch, repeated saves, and a Hypothesis property: whatever the profiles contain, switching, or cancelling the Voice panel untouched, writes no voice parameter and leaves each voice with the values the merged configuration gives.

Unit tests: store (only changed values, everything, failed save), repository (no write on load, subset, unstored default), roles (only changed, empty voice, scalars), presenter (consistency turned off, unsupported parameters).

Existing tests change only where they assert stored keys that are no longer written, or the old reload order.

Mutation: `voices/roles.py` and the changed functions of the other modules, on a scratch copy.

### Windows / NVDA manual checklist (not verifiable on Linux)

1. Normal configuration plus a Word profile with its own main voice. Switch to Word and back, save the configuration (NVDA+Ctrl+C). `profiles/<name>.ini` has under `[WorldVoice][[role]]` only the main locale. Change the Japanese role in the normal configuration: Word uses the new voice.
2. In Word: Speech Role panel, Japanese → "no-select", OK. Japanese is read by the main voice in Word, by the role voice elsewhere; also after a restart.
3. Use a voice for the first time in Word, then set its rate to 80 in the normal configuration: 80 in Word too.
4. A VE or Cerence role voice with rate 80 in Word and 50 in the normal configuration: 80 right after switching to Word. Change the synthesizer there and back: still 80.
5. A profile that uses eSpeak NG as the synthesizer: switch between it and Word a few times; no `[[voices]]` entries appear in it.
6. In Word: Voice panel, change the rate, Cancel: the old rate is back, also after a restart.
7. Word has its own main voice, whose own rate differs from NVDA's. In Word, open NVDA's voice settings and press Escape: `profiles/word.ini` is unchanged after NVDA+Ctrl+C.
8. Speech Role panel: change the main voice's variant, OK. Switch to a profile and back, then restart: the new variant stays. The same after choosing another voice for the main language: it keeps its own variant.

## 7. Strings and documentation

No UI string. One entry in 「下一版更新」 of `addon/doc/zh_TW/readme.md`.

## 8. Corrections to older specs

- `2026-10-30-keep-other-engine-roles-design.md`: "no role write any more" on a profile switch (§4); roles removed, and legacy keys dropped, by leaving them out (D4, §3.5).
- `2026-10-06-phase22-parameter-inheritance-design.md`: the order NVDA first, reload second; commits while loading; the main voice inheriting from itself; "only voices with an instance are reloaded".

## 9. Constraints

`DEVELOPMENT_WORKFLOW.md` §8. No driver is touched; the change is core (`voices/`, `runtime/`), the synth and the global plugin.

## 10. Open questions

None that block. D1 to D5 are listed for the user.
