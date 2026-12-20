# Shared characters mode "Follow main language" replaces "Use the language assumed for the script"

Date: 2026-12-20.
Baseline: `master` `7192e89`. Branch: `feat/shared-characters-main`, worktree `/workspace/WorldVoice-shared-characters-main` (`ref` symlinked to `/workspace/WorldVoice/ref`).
Status: decided with the user (2026-12-20). Every decision below is the user's unless marked *orchestrator's call*.
Flow: normal flow (`DEVELOPMENT_WORKFLOW.md` §3) — *orchestrator's call*, because the change is in the core detection order; the final review is Opus 5.5 at max effort (user, 2026-12-19).
Supersedes the `assumed` mode of `docs/superpowers/specs/2026-12-19-feat-shared-characters-mode-design.md` (merged `49b6068`, not yet released: it is under 「下一版更新」 in the zh_TW readme).

## 1. Why

With the `assumed` mode, a user whose main voice is Chinese and whose Han assumed language is Korean hears 「我喜歡ドラえもん，他很可愛」 end in Korean: after the kana switch, Han goes straight to the assumed language even though the main language reads it. The user wants the main language first and the assumed language only when the main language cannot read the script — the same idea as the number language's 「跟隨主要語言」.

## 2. The rule

For a character of a script several languages share (Latin, Han, Arabic, Cyrillic, Devanagari: the rows of `DETECTION_SCRIPTS`). Four candidates, defined exactly as today:

- **A. Current language** — the language of the run in progress, including one detection switched to.
- **B. Main language** — the base: the document's declared language, otherwise the main voice role's language (today's step 2; the same "main language" as the number language's `main`, `numberLanguage.py:10`).
- **C. Assumed language** — the script's row on the Unicode Detection panel.
- **D. First available language** — the first candidate of the script with an installed voice.

A step is taken only if its language is written in the script and has an installed voice; otherwise the next step is tried. If none applies, today's last resort (the current language) stays.

| Mode | 1st | 2nd | 3rd | 4th |
|---|---|---|---|---|
| `follow` (default, unchanged) | A | B | C | D |
| `main`, A is a language detection switched to (primary differs from B's) | B | C | A | D |
| `main`, A is B (not switched) | A = B | C | D | |

So `main` only matters when the current language was reached by detection: it moves A from first to third. A character of a script only one language writes (kana, Hangul, …) is unaffected by either mode. With no base language (a direct call without one), nothing counts as switched.

Examples (Chinese, Japanese and Korean voices installed unless said otherwise):

| Main voice | Han assumed | Text | `follow` | `main` |
|---|---|---|---|---|
| zh_TW | ko | 我喜歡ドラえもん，他很可愛 | 他很可愛 Japanese | 他很可愛 Chinese (`zh_TW`) |
| zh_TW | zh | 我喜歡ドラえもん，他很可愛 | 他很可愛 Japanese | 他很可愛 Chinese (`zh_TW`) |
| en_US | ko | ドラえもん，他很可愛 | 他很可愛 Japanese | 他很可愛 Korean (B cannot read Han → C) |
| en_US | zh, no Chinese voice (ja, ko installed) | ドラえもん，他很可愛 | Japanese | Japanese (B, C fail → A) |
| ko_KR | zh | かな漢字 | 漢字 Japanese | 漢字 Korean (B) |
| zh_TW | any | 我用iPhone手機 | 手機 Chinese | 手機 Chinese (A = en cannot read Han; same as follow) |
| document `lang="ja"` | any | Han in it | Japanese | Japanese (A is B) |
| zh_TW | any | 他很可愛 alone | Chinese | Chinese |

The same order applies to spelling (`process_for_spelling`, base = its default language) and to leading punctuation: an item's leading Common characters follow the item's first deciding character, so `_SequenceDetection.keeps` / `stretch_targets` must treat a stretch in a switched language as keeping its language only when the `main` order would keep it (B and C both fail for the script). In-item punctuation still follows the text before it (unchanged).

## 3. Settings and panel

- Values of `sharedCharactersMode`: `follow` (default) and `main`; `assumed` is removed. Constants in `languageDetection/scriptLanguages.py`: `SHARED_FOLLOW`, `SHARED_MAIN`, `SHARED_CHARACTERS_MODES`.
- A stored value this version does not know, including a tester's `assumed`, reads as `follow` and is not rewritten by a panel save (today's tolerant read, unchanged) — *orchestrator's call*: the `assumed` mode was never released.
- Panel (Unicode Detection, first control, always enabled, label unchanged 「自動切換語言後遇到共用字元時：」): choices reuse the number language's existing msgids "Follow surrounding text language" (「跟隨前後文語言」) and "Follow main language" (「跟隨主要語言」), with translator comments for this use. The msgid "Use the language assumed for the script" is no longer used: remove it from the zh_TW po.

## 4. Documentation

zh_TW readme only (other languages are synced later): rewrite the option's description in the Unicode Detection section (`addon/doc/zh_TW/readme.md` ~:84-88) with the order above and examples from §2; drop the advice to set the assumed language first (it now matters only when the main language cannot read the script — say that); update the 「下一版更新」 entry. Mark the superseded parts of the 2026-12-19 spec with strikethrough and "Corrected by `feat/shared-characters-main`".

## 5. Tests

- Settings: `main` round trip, `assumed` and other unknown values read as `follow`, `update()` rejects `assumed`.
- Detector: every row of the §2 table in both modes, reading and spelling; leading punctuation in a new item after kana (「（他很可愛）」 wholly Chinese in `main` with zh main voice); a stretch in a switched language whose B and C fail keeps it; Hangul then Han; a document language command mid-sequence.
- Replace the cross-mode property: `main` equals the `follow` order with A moved to third whenever A is a switched language, and equals `follow` otherwise.
- Panel: the two choices, load and save of `main`.

## 6. Left to the builder

Helper names and structure, as long as §2 holds; the existing `_assumed_after_switch` may be replaced.
