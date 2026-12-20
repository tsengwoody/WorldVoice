# Shared Characters "Follow Main Language" Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans.
> WorldVoice normal flow: one implementer runs every task in order; the
> orchestrator dispatches the final review, by Opus 5.5 at max effort instead of
> Fable (user decision 2026-12-19; DEVELOPMENT_WORKFLOW.md §3.3).

**Goal:** Replace the unreleased shared characters mode `assumed` with `main` ("Follow main language"): after detection switched the language, a character of a shared script tries the main language, then the assumed language, then the switched language, then the first available one.

**Architecture:** The mode values live in `languageDetection/scriptLanguages.py`; `languageDetection/settings.py` validates and tolerantly reads them. `LanguageDetector.find_language_for_script` builds its candidate order (A B C, or B C A after a switch under `main`) from one helper and then falls back to D and the current language; `_SequenceDetection.keeps` asks that same order whether a stretch keeps its language, so reading, spelling and leading punctuation cannot disagree. The panel reuses the number language's two msgids.

**Tech Stack:** Python 3 (NVDA add-on, tabs, ruff `==0.16.3`), pytest + Hypothesis, prek 0.4.14, gettext, mutmut 3.8.0.

**Spec:** `docs/superpowers/specs/2026-12-20-feat-shared-characters-main-design.md` (§-numbers below refer to it). Background: `docs/superpowers/specs/2026-12-19-feat-shared-characters-mode-design.md` and its review `docs/superpowers/finish/2026-12-19-feat-shared-characters-mode-review.md` (I1, M3, M4).

## Global Constraints

- Baseline `master` `7192e89` + spec commit `26463c7`, in the worktree: `python3 -m pytest -q -p no:cacheprovider tests` → **3764 passed, 0 skipped**; `prek run --all-files` all Passed. Use system Python 3.14, not `uv run pytest`.
- Candidates (§2): A current language (incl. switched), B main/base language, C assumed language (Unicode Detection row), D first installed candidate; a step applies only if its language is a candidate of the script and has an installed voice; last resort the current language.
- Orders (§2): `follow` A B C D (byte-identical output to master for every input); `main` with A switched (B given and `primary(A) != primary(B)`) B C A D; `main` otherwise = `follow`. No base language (`None`) → nothing is switched.
- Settings (§3): values `follow` (default) and `main`; constants `SHARED_FOLLOW`, `SHARED_MAIN`, `SHARED_CHARACTERS_MODES = (SHARED_FOLLOW, SHARED_MAIN)`; `assumed` removed, read as `follow`, rejected by `update()`; an unknown stored value is not rewritten by a panel save of `follow`.
- Panel (§3): label unchanged (`"When a switched language can also read the next characters:"`); choices `"Follow surrounding text language"`, `"Follow main language"` (existing msgids, new `# Translators:` comments); msgid `"Use the language assumed for the script"` removed from the zh_TW po.
- Docs (§4): only `addon/locale/zh_TW/LC_MESSAGES/nvda.po` and `addon/doc/zh_TW/readme.md`; `msgfmt --check`; no `.pot`/`.mo` committed; superseded parts of the 2026-12-19 spec struck through with "Corrected by `feat/shared-characters-main`".
- §8 code: never edit `addon/synthDrivers/WorldVoice/driver/*/driver/*`, `driver/sonic/`, `unicodeScripts/script_data.py`, `unicodeScripts/unspaced_common_data.py`; engine drivers stay independently installable; no Neural; ruff `0.16.3`, tabs.
- §8 git: explicit paths, `git diff --cached --stat` before each commit; English `<type>: <summary>` + why-body; no `Co-Authored-By`; never `--no-verify` (re-stage when a hook rewrites); no `git stash`, no push; never touch `/workspace/WorldVoice`; never stage `ref`; `docs/` needs `git add -f`.
- §8 resources: one pytest process under the scratchpad memory guard (stops pytest when MemAvailable < 3 GB); mutmut `--max-children 3`.

## Review Focus

1. **Main voice with a region, assumed language its bare primary** (main `zh_TW`, Han assumed `zh`): after kana the Han goes back to the main voice's own form `zh_TW`, never `zh` (another Chinese voice could be mapped). Task 2: `kana-then-han-assumed-zh` row expects `("lang", "zh_TW")`.
2. **Assumed language of the switched language's primary in another form, main language cannot read the script** (main `en_US`, switched `ja_JP`, Han assumed `ja`): no extra switch and the switched string `ja_JP` is kept. Task 2: `test_a_switched_language_assumed_for_the_script_keeps_its_own_form` expects `"ja_JP"`.
3. **A switched language that cannot read the script** (`我用iPhone手機`, `Bonjour привет monde`): `main` must equal `follow` (B), never jump to C. Task 2: `test_a_switched_language_that_cannot_read_the_script_gives_the_base` parametrized `follow`/`main` with unchanged expectations.
4. **Spelling with a locale other than the synth language** (synth `en_US`, `process_for_spelling(..., "zh_TW")`): the base is the locale, so `他` goes `zh_TW`, not C. Task 2: `test_spelling_follows_the_main_language_order` rows with locale `zh_TW` under synth `en_US`.
5. **A tester's stored `assumed`**: reads as `follow`, the panel selects follow, saving the panel keeps `assumed` stored (no rewrite) and notifies nothing. Task 1: `test_an_unknown_stored_mode_reads_as_follow["assumed"]`; Task 4: `test_shared_characters_choice_loads_the_stored_mode` (`"assumed"` → 0) and `test_saving_follow_keeps_an_unknown_stored_mode["assumed"]`.

---

### Task 1: The mode value `main` replaces `assumed`

A rename of the stored value only; the detector keeps today's `assumed` branch, keyed on `SHARED_MAIN`, until Task 2 changes the rule.

**Files:**
- Modify: `addon/synthDrivers/WorldVoice/languageDetection/scriptLanguages.py:122-128`
- Modify: `addon/synthDrivers/WorldVoice/languageDetection/detector.py:7`, `:61` (import and comparison only)
- Test: `tests/test_detection_settings.py`, `tests/test_unicode_panel.py`, `tests/test_language_detector.py` (every `"assumed"` mode string → `"main"`; the `assumed` column/parameter names stay until Task 2)

**Interfaces:**
- Produces: `SHARED_FOLLOW = "follow"`, `SHARED_MAIN = "main"`, `SHARED_CHARACTERS_MODES = (SHARED_FOLLOW, SHARED_MAIN)`; `SHARED_ASSUMED` no longer exists.

- [ ] **Step 1: Write the failing tests** in `tests/test_detection_settings.py`

```python
assert modes == ("follow", "main")                                   # test_shared_characters_modes_and_their_default
assert env.service.update(shared_characters_mode="main").shared_characters_mode == "main"  # test_update_stores_...
@pytest.mark.parametrize("mode", ["nearest", "assumed"])             # test_unknown_shared_characters_mode_is_rejected_before_any_write
@pytest.mark.parametrize("stored", ["nearest", "", "Assumed", "assumed", "Main"])  # test_an_unknown_stored_mode_reads_as_follow
"sharedCharactersMode": "main" ... == "main"                         # test_the_shared_service_reads_nvda_config
```

`tests/test_unicode_panel.py`: load params `[("follow", 0), ("main", 1), ("assumed", 0), ("nearest", 0)]`; save params `[(1, "main", True), (0, "follow", False)]`; `test_saving_follow_keeps_an_unknown_stored_mode` parametrized `stored` over `["nearest", "assumed"]`. `tests/test_language_detector.py`: `"assumed"` → `"main"` in every `mode` parametrize and `sharedCharactersMode` assignment (expectations unchanged).

- [ ] **Step 2: Run to verify red**

Run: `python3 -m pytest -q -p no:cacheprovider tests/test_detection_settings.py tests/test_unicode_panel.py tests/test_language_detector.py`
Expected: FAIL — the settings tests on `("follow", "main")`, `update("main")` (ValueError) and the stored `"main"`; the panel `"main"` rows; every detector `main` case that differs from `follow` (read as `follow`).

- [ ] **Step 3: Implement** the three constants in `scriptLanguages.py` (comment: `main` = the main language first, then the assumed language, then the switched one, spec feat/shared-characters-main §2) and switch `detector.py` to `SHARED_MAIN`.

- [ ] **Step 4: Run to verify green**

Run: the same three files, then the full suite.
Expected: PASS; full suite **3768 passed, 0 skipped** (+1 rejected `assumed`, +2 stored `assumed`/`Main`, +1 panel load `assumed`, +1 panel keep `assumed`, −1: the old panel `("assumed", 1)` row becomes `("main", 1)` — net +4).

- [ ] **Step 5: Commit** `refactor: store the shared characters mode as main instead of assumed` (paths: the two source files, three test files).

### Task 2: The order B C A D after a switch, for reading, spelling and leading punctuation

**Files:**
- Modify: `addon/synthDrivers/WorldVoice/languageDetection/detector.py` (`_assumed_after_switch` replaced; `find_language_for_script`; `_SequenceDetection.keeps`; docstrings)
- Test: `tests/test_language_detector.py`

**Interfaces:**
- Consumes: `SHARED_MAIN` (Task 1).
- Produces: `LanguageDetector._candidate_order(self, script: str, current_language: str, base_language: str | None, settings) -> tuple[str, ...]` — A B C (or B C A under `main` when `base_language is not None and primary(A) != primary(B)`), `None` entries dropped, C = `settings.script_language.get(script)`. `find_language_for_script(script, current_language, settings=None, base_language=None) -> str` unchanged signature. `_SequenceDetection.keeps(language, base_language, script) -> bool` unchanged signature.

- [ ] **Step 1: Write the failing tests.** Replace `SHARED_CASES` by a table with columns `(sequence, languages, base, cjk, follow, main)`, `ZJK = ("zh_TW", "ja_JP", "ko_KR")`, test `test_shared_characters_by_mode` over `mode in ["follow", "main"]`. Rows (id: sequence, languages, base, cjk → follow | main):

| id | sequence | languages | base | cjk | follow | main |
|---|---|---|---|---|---|---|
| kana-then-han-assumed-ko | 我喜歡ドラえもん，他很可愛 | ZJK | zh_TW | ko | 我喜歡 L(ja) ドラえもん，他很可愛 | 我喜歡 L(ja) ドラえもん， L(zh_TW) 他很可愛 |
| kana-then-han-assumed-zh | same | ZJK | zh_TW | zh | same as above | same as above |
| english-main-assumed-ko | ドラえもん，他很可愛 | en_US+ZJK | en_US | ko | L(ja) ドラえもん，他很可愛 | L(ja) ドラえもん， L(ko) 他很可愛 |
| no-zh-voice | ドラえもん，他很可愛 | en_US, ja_JP, ko_KR | en_US | zh | L(ja) all | L(ja) all (A before D) |
| korean-main | かな漢字 | ZJK | ko_KR | zh | L(ja) かな漢字 | L(ja) かな L(ko_KR) 漢字 |
| han-after-latin | 我用iPhone手機 | en_US+ZJK | zh_TW | ko | 我用 L(en) iPhone L(zh_TW) 手機 | same |
| declared-ja | L(ja_JP) 東京に | ZJK | zh_TW | zh | L(ja_JP) 東京に | same |
| han-alone | 他很可愛 | ZJK | zh_TW | ko | 他很可愛 | same |
| starts-with-han | 東京に行きます | ZJK | zh_TW | zh | 東京 L(ja) に行きます | 東京 L(ja) に L(zh_TW) 行 L(ja) きます |
| starts-with-kana | ここは東京です | ZJK | zh_TW | zh | L(ja) all | L(ja) ここは L(zh_TW) 東京 L(ja) です |
| hangul-then-han | 한국漢字 | zh_TW, ko_KR | zh_TW | ja | L(ko) 한국漢字 | L(ko) 한국 L(zh_TW) 漢字 |
| assumed-is-the-switched-language | 我ドラ他 | ZJK | zh_TW | ja | 我 L(ja) ドラ他 | 我 L(ja) ドラ L(zh_TW) 他 |
| command-makes-base | ドラ L(ja_JP) 他 | ZJK | zh_TW | zh | L(ja) ドラ L(ja_JP) 他 | same |
| command-back | L(ja_JP) 東京 L(zh_TW) ドラ他 | ZJK | zh_TW | zh | L(ja_JP) 東京 L(zh_TW) L(ja) ドラ他 | … L(ja) ドラ L(zh_TW) 他 |

`test_find_language_for_script_gives_way_only_after_a_switch` (default detector languages `en_US, zh_TW, ja`, Han assumed `zh`): `("ja","zh_TW","main")→"zh_TW"`, `("ja","en_US","main")→"zh"`, `("ja",None,"main")→"ja"`, `("ja","zh_TW","follow")→"ja"`, `("ja_JP","ja","main")→"ja_JP"`, `("en_US","zh_TW","main")→"zh_TW"`.
`test_a_switched_language_assumed_for_the_script_keeps_its_own_form`: `main`, Han assumed `ja`, `find_language_for_script("Han", "ja_JP", base_language="en_US") == "ja_JP"`.
New `test_spelling_follows_the_main_language_order(env, locale, cjk, mode, expected)`, languages `en_US`+ZJK, synth language `en_US`, text `"ドラえもん他很可愛"`: `("zh_TW","ko","follow",[(…all…,"ja")])`, `("zh_TW","ko","main",[("ドラえもん","ja"),("他很可愛","zh_TW")])`, `("en_US","ko","main",[("ドラえもん","ja"),("他很可愛","ko")])`, `("en_US","ko","follow",[(…all…,"ja")])`.
`test_spelling_follows_the_shared_characters_mode`: params `follow`/`main`, expectations unchanged.
`test_leading_punctuation_by_mode`: columns renamed `follow`/`main`, expectations unchanged. New `test_leading_punctuation_follows_the_main_language_order(env, mode, …)` with columns `follow`/`main`:
- `new-item-after-kana-assumed-ko`: `["ドラえもん", BREAK, "（他很可愛）"]`, ZJK, `zh_TW`, cjk `ko` → follow `[L(ja), "ドラえもん", BREAK, "（他很可愛）"]`; main `[L(ja), "ドラえもん", BREAK, L(zh_TW), "（他很可愛）"]`.
- `switched-run-whose-main-and-assumed-fail-keeps-it`: `["ドラ", END, "（", L("ko_KR"), "漢"]`, `en_US, ja_JP, ko_KR`, `en_US`, cjk `zh` → both `[L(ja), "ドラ", END, "（", L(ko_KR), "漢"]`.
- `switched-run-gives-way-to-the-assumed-language`: same sequence, `en_US`+ZJK, `en_US`, cjk `zh` → follow as above; main `[L(ja), "ドラ", END, L(ko_KR), "（", L(ko_KR), "漢"]`.

- [ ] **Step 2: Run to verify red**

Run: `python3 -m pytest -q -p no:cacheprovider tests/test_language_detector.py`
Expected: 6 failed, exactly the `main` cases where the old `assumed` rule (still in force under the name `main`) differs: `test_shared_characters_by_mode[main-kana-then-han-assumed-ko]`, `[main-korean-main]`, `[main-hangul-then-han]`, `[main-assumed-is-the-switched-language]`, `test_spelling_follows_the_main_language_order[zh_TW-ko-main-…]`, `test_leading_punctuation_follows_the_main_language_order[main-new-item-after-kana-assumed-ko]`. The other new rows pass already (the old rule agrees there) and guard the change.

- [ ] **Step 3: Implement** `_candidate_order` and make `find_language_for_script` take the first covering language of it, then D (first `SCRIPT_LANGUAGES[script]` entry with a voice), then `current_language`; when the chosen language shares A's primary language return `current_language` (A's own form, Review Focus 2). Remove `_assumed_after_switch`. `keeps(language, base_language, script)` = `language` covers the script and `find_language_for_script(script, language, self.settings, base_language)` has `language`'s primary language. Update docstrings (spec feat/shared-characters-main §2).

- [ ] **Step 4: Run to verify green**

Run: the detector tests, then the full suite.
Expected: PASS; full suite **3785 passed, 0 skipped** (table 22→28, find +1, new spelling +4, new leading +6).

- [ ] **Step 5: Commit** `feat: follow the main language for shared characters after a switch` (paths: `detector.py`, `tests/test_language_detector.py`).

### Task 3: Cross-mode property

**Files:**
- Test: `tests/test_language_detector.py` (replace `test_property_the_modes_differ_only_where_a_reading_switched_language_gives_way`)

**Interfaces:**
- Consumes: `find_language_for_script`, `_covers` (Task 2).

- [ ] **Step 1: Write** `test_property_main_moves_a_switched_language_to_third(env, installed, script, current, base, assumed)` with the same strategies and both existing `@example`s, plus `@example(installed=["en_US","ja_JP","ko_KR"], script="Han", current="ja_JP", base="en_US", assumed="zh")`. Oracle in the test: `pick(order)` = first of `order` (dropping `None`) that `_covers` the script, else the first `SCRIPT_LANGUAGES[script]` entry in `detector.available_languages`, else `current`; result is `current` when it shares `current`'s primary. Assertions: `results["follow"] == pick((current, base, C))`; `results["main"] == pick((base, C, current))` when `base is not None and primary(current) != primary(base)`, else `results["main"] == results["follow"]`. C is `assumed` for a `DETECTION_SCRIPTS` row, else `None`.

- [ ] **Step 2: Verify it bites** in a scratch copy: with the `main` order reverted to A B C the property fails; with `keeps` reverted to `_covers` only, the Task 2 `switched-run-gives-way…`/`new-item-after-kana-assumed-ko` rows fail. Record in the ledger.

- [ ] **Step 3: Run** `python3 -m pytest -q -p no:cacheprovider tests/test_language_detector.py -k property` → PASS; also once with `--hypothesis-profile=deep` if the profile exists. Full suite **3785 passed, 0 skipped** (one property replaced by one).

- [ ] **Step 4: Commit** `test: pin the main order as follow with a switched language moved to third`.

### Task 4: Panel choices and zh_TW po

**Files:**
- Modify: `addon/globalPlugins/WorldVoice/panels/detection.py:40-51`
- Modify: `addon/locale/zh_TW/LC_MESSAGES/nvda.po` (drop the `"Use the language assumed for the script"` entry; add the panel's `#.` comments and `#:` reference to the two reused entries)
- Test: `tests/test_unicode_panel.py`

- [ ] **Step 1: Failing test**: `test_shared_characters_choice_loads_the_stored_mode` asserts `choice.choices == ["Follow surrounding text language", "Follow main language"]`.
- [ ] **Step 2: Red**: `python3 -m pytest -q -p no:cacheprovider tests/test_unicode_panel.py` → the 4 load rows FAIL on the choices.
- [ ] **Step 3: Implement**: second label `_("Follow main language")` with a `# Translators:` comment (the main language — the document's language or the main voice's — first, the language assumed for the script when the main language cannot read it); first comment reworded for this use. po edits; `msgfmt --check -o /dev/null addon/locale/zh_TW/LC_MESSAGES/nvda.po`.
- [ ] **Step 4: Green**: panel tests + `tests/test_translator_comments.py` PASS; full suite **3785 passed, 0 skipped**.
- [ ] **Step 5: Commit** `feat: offer Follow main language in the Unicode Detection panel`.

### Task 5: zh_TW readme and the superseded spec

**Files:**
- Modify: `addon/doc/zh_TW/readme.md` (Unicode Detection option, ~:84-87; 「下一版更新」 entry ~:108)
- Modify: `docs/superpowers/specs/2026-12-19-feat-shared-characters-mode-design.md` (strike through §2 goal/anti-goal wording on the assumed language, §3 mode `assumed` rule and its table column, §5 values, §6 third string, §7 assumed-language note; each with "Corrected by `feat/shared-characters-main`")

- [ ] **Step 1: Readme**: describe 「跟隨前後文語言」（預設，A B C D）and 「跟隨主要語言」 (only after an automatic switch: main language, then the assumed language — which now matters only when the main language cannot read the script — then the switched language, then any installed one), with §2 examples (「我喜歡ドラえもん，他很可愛」 with Han assumed Korean → Chinese; English main voice + Korean assumed → Korean; 「我用iPhone手機」 unchanged; document-declared language unaffected; leading punctuation 「（他很可愛）」). Drop the "set the assumed language first" paragraph. Rewrite the 「下一版更新」 entry.
- [ ] **Step 2: Spec strikethrough** as listed.
- [ ] **Step 3: Verify**: `prek run --all-files` Passed; full suite **3785 passed, 0 skipped** (docs only).
- [ ] **Step 4: Commit** `docs: describe Follow main language for shared characters` (`git add -f` for the spec).

### Final verification (DEVELOPMENT_WORKFLOW.md §7)

- [ ] Full suite vs baseline (3764 → 3785, 0 skipped); `prek run --all-files`; `git diff --check master`; the two protected-path commands print nothing.
- [ ] mutmut 3.8.0 in a scratch copy (`source_paths` + `languageDetection/settings.py`): `mutmut run --max-children 3 "addon.synthDrivers.WorldVoice.languageDetection.*"` under the memory guard; kill survivors in the new code with tests; record the rest with reasons in the ledger.
