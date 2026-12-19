# Shared Characters Mode Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans.
> WorldVoice normal flow: one implementer runs every task in order; the
> orchestrator dispatches the final review, by Opus 5.5 at max effort instead of
> Fable for this task (user decision 2026-12-19; DEVELOPMENT_WORKFLOW.md §3.3).

**Goal:** A detection setting `sharedCharactersMode` (`follow` default = today, `assumed`) that, after detection switched the language, sends characters of a shared script to the language assumed for that script.

**Architecture:** The mode values live in the standard-library table module `languageDetection/scriptLanguages.py`; `languageDetection/settings.py` stores and validates the mode. `LanguageDetector.find_language_for_script` gets one branch before step 1, through a helper that `_SequenceDetection.stretch_targets` also uses, so a stretch in a switched language gives way the same way; spelling inherits it through `_script_language`. The Unicode Detection panel gets a first `wx.Choice`.

**Tech Stack:** Python 3 (NVDA add-on, tabs, ruff `==0.16.3`), pytest + Hypothesis, prek, gettext.

**Spec:** `docs/superpowers/specs/2026-12-19-feat-shared-characters-mode-design.md` (§-numbers below refer to it).

## Global Constraints

- Baseline `master` `f8b23b1` (+ spec commits) in the worktree: `python3 -m pytest -q -p no:cacheprovider tests` → 3690 passed, 0 skipped; `prek run --all-files` all Passed.
- Config key `sharedCharactersMode` in `config["WorldVoice"]["autoLanguageSwitching"]`, `string(default=follow)`, values `follow` and `assumed` (§5). The confspec entry is a string literal: `tests/nvda_stubs.py` reads literal entries with `ast.literal_eval`.
- `DetectionSettings.shared_characters_mode`; changed-field name `"shared_characters_mode"`; `update()` raises `ValueError` for an unknown mode before any write; a stored value that is neither mode reads as `follow` (§5).
- Mode `follow` output byte-identical to today for every input (anti-goal §2); phase 33 order kept.
- Panel strings (§6), exact: `"When a switched language can also read the next characters:"`, choices `"Follow surrounding text language"` (existing msgid, reused) and `"Use the language assumed for the script"`; zh_TW 「自動切換語言後遇到共用字元時：」, 「跟隨前後文語言」, 「使用字元集假設的語言」. Each string has a `# Translators:` comment. The choice is the panel's first control and always enabled.
- Docs: only `addon/locale/zh_TW/LC_MESSAGES/nvda.po` and `addon/doc/zh_TW/readme.md`; never the root readme or other languages. `.pot`/`.mo` never committed; `msgfmt --check` on the zh_TW po.
- §8 fixed constraints: never edit `addon/synthDrivers/WorldVoice/driver/*/driver/*`, `driver/sonic/`, `unicodeScripts/script_data.py`, `unicodeScripts/unspaced_common_data.py`; engine drivers stay independently installable; no Neural; ruff `0.16.3`, tabs; languageDetection keeps its existing naming (snake_case functions, camelCase module names already there).
- §8 git: stage explicit paths, `git diff --cached --stat` before every commit; English `<type>: <summary>` with a why-body; no `Co-Authored-By`; never `--no-verify`, never `git stash`, no push; never touch `/workspace/WorldVoice`; never stage `ref`. `docs/` files need `git add -f`.
- §8 resources: one pytest process (no xdist), under the scratchpad memory guard (stops pytest when MemAvailable < 3 GB); mutmut with at most 3 workers.

## Review Focus

1. **Assumed language of the base's primary but another region** (main voice `zh_TW`, Han assumed `zh`): after kana the Han must go back to the main voice's own form `zh_TW`, not to `zh`, which the voice manager could map to another Chinese voice. Covered by Task 2 (`kana-then-han` row expects `("lang", "zh_TW")`; `test_find_language_for_script_gives_way_only_after_a_switch`).
2. **Assumed language equal to the switched one** (Han assumed `ja` after kana, the shipped default): no extra switch, the current language string kept. Covered by Task 2 (`assumed-is-current` row, `("ja_JP", "ja", ...)` case).
3. **A document language command between the switch and the Han** (`L("ja_JP")` makes Japanese the base, `L("zh_TW")` makes it Chinese again): only a language detection switched to gives way. Covered by Task 2 (`command-makes-base`, `command-back` rows) and Task 3 (`across-a-document-language` row).
4. **The option changed while a sequence is being spoken:** one sequence uses one mode. Covered by Task 2 (`test_the_mode_is_read_once_per_sequence`).
5. **A stored mode from a newer or broken config** (`"nearest"`, `""`): reads as `follow`, the panel selects follow, saving the panel writes a valid value. Covered by Task 1 (`test_an_unknown_stored_mode_reads_as_follow`) and Task 4 (`test_shared_characters_choice_loads_the_stored_mode`).

---

### Task 1: The mode setting

**Files:**
- Modify: `addon/synthDrivers/WorldVoice/languageDetection/scriptLanguages.py` (constants after `DETECTION_SCRIPTS`; docstring)
- Modify: `addon/synthDrivers/WorldVoice/languageDetection/settings.py`
- Test: `tests/test_detection_settings.py`; `tests/test_unicode_panel.py` (`build()` stored dict gains `"sharedCharactersMode": "follow"`, no assertion change)

**Interfaces:**
- Produces: `scriptLanguages.SHARED_FOLLOW = "follow"`, `SHARED_ASSUMED = "assumed"`, `SHARED_CHARACTERS_MODES = (SHARED_FOLLOW, SHARED_ASSUMED)` (panel order); `DETECTION_CONFSPEC["sharedCharactersMode"] = "string(default=follow)"` after `detectLanguageTiming`; `DetectionSettings.shared_characters_mode: str` (always one of the modes); `DetectionSettingsService.update(*, script_language=None, timing=None, shared_characters_mode: str | None = None)`, changed field `"shared_characters_mode"`.

- [ ] **Step 1: Write the failing tests** (fixture `env` section gains `sharedCharactersMode="follow"`; `test_the_shared_service_reads_nvda_config` conf gains `"sharedCharactersMode": "assumed"` and asserts `module.detection_settings.get().shared_characters_mode == "assumed"`)

```python
def test_get_reads_the_detection_keys(env):  # renamed from ..._six_...
	...
	assert settings.shared_characters_mode == "follow"

def test_shared_characters_modes_and_their_default(env):
	modes = env.module.SHARED_CHARACTERS_MODES  # re-exported by settings via import
	assert modes == ("follow", "assumed")
	assert env.module.DETECTION_CONFSPEC["sharedCharactersMode"] == f"string(default={modes[0]})"

def test_update_stores_the_shared_characters_mode_and_names_its_field(env):
	seen = []
	env.service.subscribe(lambda settings, changed: seen.append(changed))
	assert env.service.update(shared_characters_mode="assumed").shared_characters_mode == "assumed"
	assert env.section.writes == ["sharedCharactersMode"]
	assert seen == [frozenset({"shared_characters_mode"})]

def test_unknown_shared_characters_mode_is_rejected_before_any_write(env):
	with pytest.raises(ValueError):
		env.service.update(timing="before", shared_characters_mode="nearest")
	assert env.section.writes == []

@pytest.mark.parametrize("stored", ["nearest", "", "Assumed"])
def test_an_unknown_stored_mode_reads_as_follow(env, stored):
	env.section["sharedCharactersMode"] = stored
	assert env.service.get().shared_characters_mode == "follow"
```

Also: `test_update_with_stored_values_writes_and_notifies_nothing` passes `shared_characters_mode="follow"`; the confspec test's dict gains `"sharedCharactersMode": "string(default=follow)"`; the table-derivation test expects `[..., "detectLanguageTiming", "sharedCharactersMode"]`.

- [ ] **Step 2: Run to verify red**

Run: `python3 -m pytest -q -p no:cacheprovider tests/test_detection_settings.py`
Expected: FAIL — `AttributeError` (`shared_characters_mode`, `SHARED_CHARACTERS_MODES`), `TypeError` (unexpected keyword), confspec dict mismatch.

- [ ] **Step 3: Implement** the constants in `scriptLanguages.py`; in `settings.py` import them, add `_SHARED_CHARACTERS_KEY = "sharedCharactersMode"`, the confspec entry, the dataclass field, the tolerant read in `get()`, and in `update()` validate the mode with the script check (before `self.get()`), write and report it like the timing.

- [ ] **Step 4: Run to verify green**

Run: `python3 -m pytest -q -p no:cacheprovider tests/test_detection_settings.py tests/test_unicode_panel.py`, then the full suite under the guard.
Expected: PASS; full suite 3696 passed, 0 skipped (+6).

- [ ] **Step 5: Commit** `feat: store the shared characters mode of language detection` (settings, scriptLanguages, both test files).

### Task 2: The rule in `find_language_for_script`

**Files:**
- Modify: `addon/synthDrivers/WorldVoice/languageDetection/detector.py:37-60`
- Test: `tests/test_language_detector.py` (`PREFERENCE_KEYS` gains `"shared": "sharedCharactersMode"`, so `detect(..., shared="assumed")` sets the mode)

**Interfaces:**
- Consumes: `SHARED_ASSUMED` from `.scriptLanguages`; `settings.shared_characters_mode` (Task 1).
- Produces: `LanguageDetector._assumed_language(self, script, settings) -> str | None` (step 3's check: the configured language when its primary is a candidate of script with an installed voice, else None) and `LanguageDetector._assumed_after_switch(self, script, current_language, base_language, settings) -> str | None`: None unless mode is `assumed`, `base_language` is not None, `primary(current) != primary(base)`, `_assumed_language` is not None and its primary differs from current's; then `base_language` when the assumed language shares the base's primary (Review Focus 1), else the assumed language. `find_language_for_script` returns it, when not None, right after the no-candidates check (settings are read there when not given).

- [ ] **Step 1: Write the failing tests**

`test_shared_characters_by_mode(env, mode, sequence, languages, base, cjk, follow, assumed)`: `assert detect(env, sequence, languages=languages, base=base, cjk=cjk, shared=mode) == (follow if mode == "follow" else assumed)`, `mode` parametrized over `["follow", "assumed"]`, rows (`ZJ = ("zh_TW", "ja_JP")`, base `"zh_TW"`, `cjk="zh"` unless given):

| id | sequence | follow | assumed |
|---|---|---|---|
| kana-then-han | `["我喜歡ドラえもん，他很可愛"]` | `["我喜歡", ("lang","ja"), "ドラえもん，他很可愛"]` | `["我喜歡", ("lang","ja"), "ドラえもん，", ("lang","zh_TW"), "他很可愛"]` |
| han-alone | `["他很可愛"]` | same as input | same |
| declared-ja | `[L("ja_JP"), "東京に"]` | `[("lang","ja_JP"), "東京に"]` | same |
| starts-with-han | `["東京に行きます"]` | `["東京", ("lang","ja"), "に行きます"]` | `["東京", ("lang","ja"), "に", ("lang","zh_TW"), "行", ("lang","ja"), "きます"]` |
| starts-with-kana | `["ここは東京です"]` | `[("lang","ja"), "ここは東京です"]` | `[("lang","ja"), "ここは", ("lang","zh_TW"), "東京", ("lang","ja"), "です"]` |
| no-zh-voice (`("en_US","ja_JP")`, base `en_US`) | `["ドラ他"]` | `[("lang","ja"), "ドラ他"]` | same |
| english-main (`("en_US","zh_TW","ja_JP")`, base `en_US`) | `["ドラ他"]` | `[("lang","ja"), "ドラ他"]` | `[("lang","ja"), "ドラ", ("lang","zh"), "他"]` |
| hangul-then-han (`("zh_TW","ko_KR")`) | `["한국漢字"]` | `[("lang","ko"), "한국漢字"]` | `[("lang","ko"), "한국", ("lang","zh_TW"), "漢字"]` |
| assumed-is-current (`cjk="ja"`) | `["我ドラ他"]` | `["我", ("lang","ja"), "ドラ他"]` | same |
| command-makes-base | `["ドラ", L("ja_JP"), "他"]` | `[("lang","ja"), "ドラ", ("lang","ja_JP"), "他"]` | same |
| command-back | `[L("ja_JP"), "東京", L("zh_TW"), "ドラ他"]` | `[("lang","ja_JP"), "東京", ("lang","zh_TW"), ("lang","ja"), "ドラ他"]` | `[..., ("lang","ja"), "ドラ", ("lang","zh_TW"), "他"]` |

```python
@pytest.mark.parametrize("current,base,mode,expected", [
	("ja", "zh_TW", "assumed", "zh_TW"), ("ja", "en_US", "assumed", "zh"),
	("ja", None, "assumed", "ja"), ("ja", "zh_TW", "follow", "ja"), ("ja_JP", "ja", "assumed", "ja_JP"),
])
def test_find_language_for_script_gives_way_only_after_a_switch(env, current, base, mode, expected):
	# default detector languages ("en_US", "zh_TW", "ja"); Han assumed "zh"
	switching(env)["sharedCharactersMode"] = mode
	assert make_detector(env).find_language_for_script("Han", current, base_language=base) == expected

@pytest.mark.parametrize("mode,expected", [("follow", [("ドラ他", "ja")]), ("assumed", [("ドラ", "ja"), ("他", "zh_TW")])])
def test_spelling_follows_the_shared_characters_mode(env, mode, expected):
	switching(env)["sharedCharactersMode"] = mode
	assert list(make_detector(env).process_for_spelling("ドラ他", "zh_TW")) == expected

def test_the_mode_is_read_once_per_sequence(env):
	# Base en_US (the harness default): the first next() reads the settings; switching to assumed
	# afterwards would send 他 to zh, and changes nothing.
	result = make_detector(env).add_detected_language_commands(["ドラ", BREAK, "他"])
	first = next(result)
	switching(env)["sharedCharactersMode"] = "assumed"
	assert shape(env, [first, *result]) == [("lang", "ja"), "ドラ", BREAK, "他"]
```

- [ ] **Step 2: Run to verify red**

Run: `python3 -m pytest -q -p no:cacheprovider tests/test_language_detector.py -k "shared_characters or gives_way or read_once"`
Expected: FAIL — every `assumed` row of kana-then-han, starts-with-han, starts-with-kana, english-main, hangul-then-han, command-back, the `("ja","zh_TW","assumed")` and `("ja","en_US","assumed")` cases and assumed spelling; the follow rows and the read-once test already pass.

- [ ] **Step 3: Implement** `_assumed_language` (step 3 now calls it), `_assumed_after_switch`, and the branch in `find_language_for_script`; update its docstring.

- [ ] **Step 4: Run to verify green**

Run: the Step 2 command, then `tests/test_language_detector.py` whole, then the full suite.
Expected: PASS; full suite 3726 passed, 0 skipped (+30).

- [ ] **Step 5: Commit** `feat: send shared characters to the assumed language after a switch`.

### Task 3: Leading punctuation in a switched stretch

**Files:**
- Modify: `addon/synthDrivers/WorldVoice/languageDetection/detector.py` (`_SequenceDetection.plan`, `stretch_targets`)
- Test: `tests/test_language_detector.py`

**Interfaces:**
- Consumes: `LanguageDetector._assumed_after_switch` (Task 2).
- Produces: `plan()` records each stretch's state as a `(language, base)` pair (`(self.tmp_lang, self.cur_lang)` first, `(tmp_lang, cur_lang)` after each language command); in `stretch_targets` a stretch keeps its language only when that language covers the script and `_assumed_after_switch(script, language, base, self.settings)` is None. Otherwise the loop and the D6 break are unchanged.

- [ ] **Step 1: Write the failing tests**

`test_leading_punctuation_by_mode(env, mode, sequence, languages, base, follow, assumed)`, base `"zh_TW"`, `cjk="zh"`, rows:

| id | languages | sequence | follow | assumed |
|---|---|---|---|---|
| new-item-after-kana | `ZJ` | `["ドラえもん", BREAK, "（他很可愛）"]` | `[("lang","ja"), "ドラえもん", BREAK, "（他很可愛）"]` | `[("lang","ja"), "ドラえもん", BREAK, ("lang","zh_TW"), "（他很可愛）"]` |
| across-a-document-language | `ZJ` | `["ドラ", BREAK, "（", L("zh_TW"), "他"]` | `[("lang","ja"), "ドラ", BREAK, "（", ("lang","zh_TW"), "他"]` | `[("lang","ja"), "ドラ", BREAK, ("lang","zh_TW"), "（", ("lang","zh_TW"), "他"]` |
| no-zh-voice | `("en_US","ja_JP")`, base `en_US` | `["ドラ", BREAK, "（他）"]` | `[("lang","ja"), "ドラ", BREAK, "（他）"]` | same |

Guards (green on arrival, they hold the per-character oracle to the run rule in both modes): add `@pytest.mark.parametrize("mode", ["follow", "assumed"])` to `test_property_detection_only_inserts_language_changes`, `test_property_letters_go_to_installed_languages` and `test_property_never_more_language_changes_than_today`, each setting `switching(env)["sharedCharactersMode"] = mode` before building the detector (`master_detection` reads the same settings, so its oracle follows the mode).

- [ ] **Step 2: Run to verify red**

Run: `python3 -m pytest -q -p no:cacheprovider tests/test_language_detector.py -k "leading_punctuation_by_mode"`
Expected: FAIL — the `assumed` rows of new-item-after-kana and across-a-document-language (「（」 stays Japanese).

- [ ] **Step 3: Implement** the `(language, base)` stretch states and the keep check.

- [ ] **Step 4: Run to verify green**

Run: `tests/test_language_detector.py` whole, then the full suite.
Expected: PASS; full suite 3735 passed, 0 skipped (+9).

- [ ] **Step 5: Commit** `feat: let leading punctuation leave a switched language too`.

### Task 4: The panel choice

**Files:**
- Modify: `addon/globalPlugins/WorldVoice/panels/detection.py`
- Test: `tests/test_unicode_panel.py`

**Interfaces:**
- Consumes: `SHARED_CHARACTERS_MODES` from `synthDrivers.WorldVoice.languageDetection.scriptLanguages`; `DetectionSettings.shared_characters_mode`, `update(shared_characters_mode=...)` (Task 1).
- Produces: `self._sharedCharactersChoice` (`wx.Choice`), added first in `makeSettings`, choices in `SHARED_CHARACTERS_MODES` order, selected from the stored mode, never disabled; `onSave` passes `shared_characters_mode=SHARED_CHARACTERS_MODES[selection]`. The test environment dict gains `"SHARED_CHARACTERS_MODES"`.

- [ ] **Step 1: Write the failing tests** (constants `MODE = 0`, script controls at `1..5`, `TIMING = 6`; existing index uses shift by one; `test_controls_choices_and_selections` expects the new label first)

```python
@pytest.mark.parametrize("stored,selection", [("follow", 0), ("assumed", 1), ("nearest", 0)])
def test_shared_characters_choice_loads_the_stored_mode(env, stored, selection):
	built = build(env, LANGUAGES, {"sharedCharactersMode": stored})
	choice = built.added[MODE]
	assert choice.label == "When a switched language can also read the next characters:"
	assert choice.choices == ["Follow surrounding text language", "Use the language assumed for the script"]
	assert choice.selection == selection

@pytest.mark.parametrize("selection,stored,notified", [(1, "assumed", True), (0, "follow", False)])
def test_saving_the_shared_characters_choice(env, selection, stored, notified):
	built = build(env, LANGUAGES, {})
	built.added[MODE].Select(selection)
	built.panel.onSave()
	assert built.switching["sharedCharactersMode"] == stored
	assert any("shared_characters_mode" in changed for changed in built.notified) is notified

def test_shared_characters_choice_is_enabled_without_shared_voices(env):
	built = build(env, ["en"], {})
	assert built.added[MODE].enabled is True
```

- [ ] **Step 2: Run to verify red**

Run: `python3 -m pytest -q -p no:cacheprovider tests/test_unicode_panel.py`
Expected: FAIL — labels start with the Latin choice; `KeyError`/selection mismatches.

- [ ] **Step 3: Implement** the choice with `# Translators:` comments on the label and the new choice (the reused msgid gets its own comment here too).

- [ ] **Step 4: Run to verify green**

Run: `tests/test_unicode_panel.py tests/test_translator_comments.py`, then the full suite.
Expected: PASS; full suite 3741 passed, 0 skipped (+6).

- [ ] **Step 5: Commit** `feat: add the shared characters choice to the Unicode Detection panel`.

### Task 5: zh_TW translation and readme

**Files:**
- Modify: `addon/locale/zh_TW/LC_MESSAGES/nvda.po`, `addon/doc/zh_TW/readme.md` (Unicode 偵測 section lines 74–90; 「下一版更新」 lines 99–103)

**Interfaces:**
- Consumes: the three msgids of Task 4.

- [ ] **Step 1:** Add the two new entries to the po (`msgstr` 「自動切換語言後遇到共用字元時：」, 「使用字元集假設的語言」) with their translator comments and the panel reference beside the existing 「跟隨前後文語言」 entry; run `msgfmt --check -o /dev/null addon/locale/zh_TW/LC_MESSAGES/nvda.po` → no output, exit 0.
- [ ] **Step 2:** Readme: a bullet 「自動切換語言後遇到共用字元時」 after the four-step list, saying that 「跟隨前後文語言」 (default) is the list above, and 「使用字元集假設的語言」 skips step 1 for a language detection switched to (not one the document marks, not the main language) when the script's assumed language has a voice, with the kana example (「我喜歡ドラえもん，他很可愛」 → 他很可愛 in Chinese), the cost (undeclared Japanese text with kanji switches back and forth), the leading-punctuation effect and the note to check 漢字字元假設的語言 first; plus a 「下一版更新」 entry.
- [ ] **Step 3:** Full suite 3741 passed, 0 skipped; `prek run --all-files` all Passed.
- [ ] **Step 4: Commit** `docs: describe the shared characters option in zh_TW`.

### Final verification (§7)

- [ ] Full suite vs baseline (3690 → 3741 passed, 0 skipped), `prek run --all-files`, `git diff --check master`, the two protected-path commands (no output).
- [ ] mutmut on `languageDetection/detector.py` (already in `source_paths`) — add `languageDetection/settings.py` only in a scratch copy of the config if feasible; record surviving mutants of the changed functions and reasons in the ledger.
