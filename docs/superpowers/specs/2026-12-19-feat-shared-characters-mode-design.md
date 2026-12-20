# Shared characters mode: the assumed language after an automatic switch

Date: 2026-12-19.
Baseline: `master` `f8b23b1`. Branch: `feat/shared-characters-mode`, worktree `/workspace/WorldVoice-shared-characters-mode` (`ref` symlinked to `/workspace/WorldVoice/ref`).
Status: short design from the brainstorming with the user (2026-12-19). Every decision below was made by the user unless marked *orchestrator's call*.
**The `assumed` mode below was replaced, before any release, by `main` ("Follow main language")** — *Corrected by `feat/shared-characters-main` (spec `2026-12-20-feat-shared-characters-main-design.md`, 2026-12-20): the struck-through parts no longer hold.*
Approved by the user (2026-12-19). Flow: normal flow (`DEVELOPMENT_WORKFLOW.md` §3); the final review is by Opus 5.5 at max effort instead of Fable (user, 2026-12-19).

## 1. Intent

A user with both a Chinese and a Japanese voice reads Chinese text with a Japanese word in it, such as 「我喜歡ドラえもん，他很可愛」. The kana switch detection to Japanese, and every Han character after them stays Japanese ("他很可愛" is read by the Japanese voice) until the speech sequence ends or NVDA sends a language command. ~~The user wants to choose that, after such a switch, characters the switched language can read go to the language assumed for their script instead.~~ *Corrected by `feat/shared-characters-main` (spec `2026-12-20-feat-shared-characters-main-design.md`, 2026-12-20): after such a switch, the characters try the main language, then the language assumed for their script, then the switched language.*

Today's rule (`addon/synthDrivers/WorldVoice/languageDetection/detector.py:42-60`, `find_language_for_script`; documented in `addon/doc/zh_TW/readme.md:79-83`), for a character of a script several languages share:

1. the current language (the language of the run in progress, including one detection switched to) if it is written in the script and has a voice;
2. the base language (the document's declared language, otherwise the main voice's) under the same condition;
3. the language assumed for the script (Unicode Detection panel);
4. the first installed candidate of the script.

Step 1 is what keeps Han characters in Japanese after kana.

## 2. Goals, non-goals, anti-goals

- Goal: one option that decides, when the current language was reached by automatic detection and can also read the next character, whether to keep it (today) ~~or use the language assumed for the script~~ or try it only after the main and the assumed language. *Corrected by `feat/shared-characters-main` (spec `2026-12-20-feat-shared-characters-main-design.md`, 2026-12-20).*
- Goal: it applies to every script several languages share (Latin, Han, Arabic, Cyrillic, Devanagari: the rows of `DETECTION_SCRIPTS`, `scriptLanguages.py:113-120`). In practice it matters for Han after kana, Hangul or Bopomofo, and a few rare pairs such as Cyrillic after Mongolian.
- Non-goal: a configurable order of the four steps. The user rejected it as too broad.
- Non-goal: per-script modes. One global option.
- Anti-goal: any change for users who keep the default. The default mode is today's behavior.
- Anti-goal: undoing phase 33 (`c1a6852`): in the default mode step 2 stays before step 3.
- Anti-goal: overriding a language the document declares or the main voice's language. Only a language detection switched to gives way.

## 3. The rule

Mode `follow` (default): today's rule, unchanged.

~~Mode `assumed`: before step 1, if all of these hold, the character takes the assumed language:~~ *Corrected by `feat/shared-characters-main` (spec `2026-12-20-feat-shared-characters-main-design.md`, 2026-12-20): mode `main` tries the base language, the assumed language, then the current language, then the first installed one, when the current language is one detection switched to; the replaced `assumed` mode skipped step 2, so a Chinese main voice with Han assumed Korean read 他很可愛 in Korean. The conditions below no longer apply.*

- ~~the current language's primary language differs from the base language's (detection switched to it);~~
- ~~the current language can also read the character: it is a candidate of the script and has an installed voice (step 1 would keep it).~~ *Corrected after review (2026-12-19), I1: the user's rule always had this condition ("can also read the next character", §2); this list omitted it, so a switched language that cannot read the character let the assumed language override the base language of step 2;*
- ~~the assumed language of the script is a candidate of the script and has an installed voice (the same check as step 3 today).~~

Otherwise today's rule applies. A character of a script with no assumed-language row, or of no script (Common, Inherited), is unaffected.

Examples, main voice Chinese, Han assumed Chinese, Japanese and Chinese voices installed:

| Text | `follow` (today) | ~~`assumed`~~ |
|---|---|---|
| 我喜歡ドラえもん，他很可愛 | 他很可愛 in Japanese | 他很可愛 in Chinese |
| Han at the start, before any switch | Chinese | Chinese (unchanged) |
| Han inside a document declared `lang="ja"` | Japanese | Japanese (unchanged: Japanese is the base, not a switch) |
| Undeclared 東京に行きます | ~~all Japanese~~ 東京 Chinese, に行きます Japanese (東京 comes before any switch) *Corrected after review (2026-12-19), Ruling 3* | 東京 Chinese, に Japanese, 行 Chinese, きます Japanese (the cost the user accepts by choosing the mode) |
| Undeclared ここは東京です *(added after review, 2026-12-19, Ruling 3)* | all Japanese | ここは Japanese, 東京 Chinese, です Japanese |
| Han assumed Chinese but no Chinese voice | Japanese | Japanese (falls back to today) |
| 我用iPhone手機, Han assumed Japanese, English voice installed *(added after review, 2026-12-19, I1)* | 手機 Chinese | 手機 Chinese (English cannot read Han: no give-way, step 2) |

*Corrected by `feat/shared-characters-main` (spec `2026-12-20-feat-shared-characters-main-design.md`, 2026-12-20): the `assumed` column is superseded; see that spec's §2 table for `main`.*

The same rule applies to spelling (`process_for_spelling`, `detector.py:99-124`, base = its `default_language`) — *orchestrator's call*: one text should be split the same way when read and when spelled.

Leading punctuation (spec `fix/leading-punctuation-language`; `_SequenceDetection.stretch_targets`, `detector.py:188-218`): leading Common characters of an item follow the item's first deciding character. `stretch_targets` keeps a stretch's language when that language covers the script, which is step 1. ~~In mode `assumed` a stretch whose language is one detection switched to does not keep it, so 「（他很可愛）」 after kana is read wholly in Chinese, as the readme promises for leading punctuation (`readme.md:84-85`).~~ *Corrected by `feat/shared-characters-main` (spec `2026-12-20-feat-shared-characters-main-design.md`, 2026-12-20): in mode `main` a stretch in a switched language keeps it only when the base and the assumed language cannot read the script.* The builder adjusts the "keeps its language" check to follow the mode.

## 4. Approaches

- **A. A branch in `find_language_for_script` (chosen by the user).** Both reading and spelling resolve scripts through this function, and it already receives the current and the base language, so no detection state is added. `stretch_targets` needs the adjustment of §3.
- B. A configurable order of the steps. Rejected: too broad, many combinations, not what users need.
- C. Track "switched by detection" in `_SequenceDetection`. Rejected: spelling does not go through it, and comparing the current and the base language gives the same answer.

## 5. Settings

- New key `sharedCharactersMode` in `config["WorldVoice"]["autoLanguageSwitching"]`, `string(default=follow)`, values `follow` and ~~`assumed`~~ `main` (*Corrected by `feat/shared-characters-main` (spec `2026-12-20-feat-shared-characters-main-design.md`, 2026-12-20)*). A string, not a boolean, so a third mode needs no migration (as the number language).
- Added to `DETECTION_CONFSPEC` (`languageDetection/settings.py:19-22`), to `DetectionSettings` as `shared_characters_mode` (`settings.py:28-36`), and to `DetectionSettingsService.get()` / `update()` (`settings.py:57-94`) with its own changed-field name. `update()` rejects an unknown value.
- A stored value that is neither `follow` nor ~~`assumed`~~ `main` (a tester's `assumed` included, *Corrected by `feat/shared-characters-main` (spec `2026-12-20-feat-shared-characters-main-design.md`, 2026-12-20)*) is read as `follow` — *orchestrator's call*, as with the tolerant voice settings load.
- The detector reads the mode from the settings it already reads once per sequence (`detector.py:80-90`), so one sequence uses one mode.

## 6. Panel

Unicode Detection panel (`addon/globalPlugins/WorldVoice/panels/detection.py`), first control, before the script choices; always enabled, even when one script has a single voice (*orchestrator's call*: its place and state do not depend on installed voices).

```
自動切換語言後遇到共用字元時：  [跟隨前後文語言 ▼]
拉丁字元假設的語言：            [英文 ▼]
漢字字元假設的語言：            [中文 ▼]
...
語言偵測時間點：                [NVDA 處理語音指令之後 ▼]
```

Strings (msgid → zh_TW):

- "When a switched language can also read the next characters:" → 「自動切換語言後遇到共用字元時：」
- "Follow surrounding text language" → 「跟隨前後文語言」 (the number language's existing msgid, reused)
- ~~"Use the language assumed for the script" → 「使用字元集假設的語言」~~ "Follow main language" → 「跟隨主要語言」 (the number language's existing msgid, reused) — *Corrected by `feat/shared-characters-main` (spec `2026-12-20-feat-shared-characters-main-design.md`, 2026-12-20).*

`onSave` passes the mode to `detection_settings.update()`.

## 7. Documentation

Only zh_TW `nvda.po` and zh_TW readme on this branch; the other languages are synced later. In the readme's Unicode Detection section, describe the option and how it changes step 1 of the list at `readme.md:79-83`, ~~with the note to check the assumed language when choosing `assumed`~~ (*Corrected by `feat/shared-characters-main` (spec `2026-12-20-feat-shared-characters-main-design.md`, 2026-12-20)*); add an entry to 「下一版更新」.

## 8. Tests

- Settings: default, round trip, unknown value rejected by `update()`, tolerant read, listener notified with the new field name.
- Detector: every row of the §3 table, both modes; spelling; leading punctuation in a new item after kana; Hangul followed by Han; a sequence whose language command changes the base mid-sequence.
- Panel: the choice exists first, loads the stored value, saves the selection.
- Guard tests that list config keys or panel controls are updated as needed.

## 9. Left to the builder

Helper names, where the mode check sits inside `find_language_for_script`, and the exact shape of the `stretch_targets` adjustment, as long as §3 holds.
