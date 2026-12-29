# Phase 66: what the tests cost to maintain

Date: 2026-12-29. Base: `phase66-test-maintenance` at `1b4dc979` (tip of phase 65); rebased onto `465afc7a`, which changes only a document. Roadmap 11, row 66 (`storage/refactor11.md`): item 7, and shared reading and writing for the three consistency options. Sources: UI review R6 (a) to (d) and R8 (`storage/review-2026-12-29-ui.md`), `storage/refactor10.md` §4.4. Ships in 7.2 with phases 62 to 65.

Paths: `W:` is `addon/synthDrivers/WorldVoice/`, `G:` is `addon/globalPlugins/WorldVoice/`, `T:` is `tests/`, `N:` is `ref/nvda/source/` at `84756356c`. Line numbers are those of the base.

## 1. Summary and recommendation

A change of one pipeline setting, one stage or one panel makes tests fail that have nothing to say about it. They repeat the list of settings, rebuild the settings a stage reads, or build a panel by hand. This phase gives each of these one place. NVDA users notice nothing.

Everything below was tried in a prototype on a copy of the branch, and the numbers in this section are measured on it. The scope is parts A, B, C, D and F. Part E, panel tests that find a control by its label, was proposed too and is left out (§8).

| Part | What | Net lines | Recommendation |
|---|---|---|---|
| A | The tests' configuration comes from the real `installConfspec`, not from matching its source text (§4) | −127 | **Do it.** It must come before F |
| B | One list of the settings (§5) | −104 | **Do it.** The largest gain for the next setting |
| C | One stand-in for the settings a stage reads (§6) | +9 | **Do it.** Saves no lines, but a new stage no longer touches five files |
| D | One way to open a panel (§7) | −317 | **Do it** |
| F | The three consistency options share reading and writing (§9) | −4 (product) | **Do it.** Small, no urgency |

The prototype had together about 540 lines fewer in `T:` (48,889 to 48,347), 4 fewer in `addon/`, and 13 collected tests fewer (3,365 to 3,352). The result is in §10.3.

What it is worth, measured by adding a made-up setting `sentence_wait_factor` to the product and running the 20 test files about settings and panels:

| | Failing tests | Test files to edit |
|---|---|---|
| Today | 26 in 6 files | 5, with about ten lists, and the zh_TW catalog |
| Prototype | 23 in 5 files before the edit | 1, one new row in the list, and the zh_TW catalog |

**Not recommended: rewriting every test that uses a private name.** There are 785 such uses in 73 files (§3.4). Most are in the drain and runtime tests, which check races that have no public view.

**Kept against the review:** `test_panels_apply_dependencies_through_one_path` (`T:test_ui_structure.py:56`) pins two private method names, and the review wants it gone. The user decided to keep it in an earlier cleanup (`storage/test-clean3.md:951`, which adds that it is not to be proposed again). It stays unchanged.

Nothing else depends on this phase. Leaving it out of 7.2 costs users nothing.

## 2. Goals, non-goals, decisions

Goals:

- a new setting is written into the tests once;
- a test fails because of what the add-on does, not because of how a line is written;
- a panel is opened in tests the way NVDA opens it, through one function;
- the tests catch at least what they catch today (§10).

Non-goals: no change of behaviour, stored value, string, label or log text; no new test tool; no faster suite as such.

Affected: `T:`, `W:voices/mainLocalePolicy.py`, `W:confspec.py`. No engine package, inner driver, `runtime/` module or name in `docs/engine-interface.md` changes, so all engines are affected alike and each stays installable on its own. The names in `T:shared_helpers.py` keep their meaning and signature; none of them is touched.

Each of these is: **Decided by orchestrator with the recommended default; user may override before merge.**

| | Decision | Section |
|---|---|---|
| D1 | The tests hold one list of the settings by hand. It is not derived from the product, so that a wrong key, default, label or order still fails | §5 |
| D2 | `test_panels_apply_dependencies_through_one_path` stays as it is, by the user's earlier decision | §1 |
| D3 | `test_confspec_receives_conf` keeps its check of the imports, a guard kept in two cleanups, and loses only the check of the function and argument name | §4.3 |
| D4 | Part E is left out. It adds lines, and it only moves the cost from a renamed control to a changed label | §8 |
| D5 | A damaged stored value of a consistency option raises on read, as today | §9.3 |
| D6 | Two tests of states that practically never happen go without a replacement: a checkbox that fails when read, and Ctrl+C while a panel saves | §7.3 |
| D7 | No readme line, as nothing changes for users | §12 |

## 3. Present state

### 3.1 Lists of the settings

The product has one table, `PIPELINE_SETTINGS` (`W:pipeline/settings.py`): 15 entries, 14 of them stored in the pipeline section. The tests repeat it by hand:

| Where | What | Entries |
|---|---|---|
| `T:test_pipeline_settings_service.py:10` | `OLD_DEFAULTS` | 14 |
| same, `:27` | `STORED_KEYS` | 14 |
| same, `:57`, `:76`, `:131` | driver ids; stored keys in order; keys in order | 11, 14, 15 |
| `T:test_settings_order.py:19`, `:102`, `:184` | driver ids; ring names; Voice panel keys | 11, 11, 14 |
| `T:test_worldvoice_pipeline_settings.py:23` | nine NVDA settings and the driver ids | 20 |
| `T:test_settings_panels.py:44`, `:63` | a stored value for each; panel labels | 14, 14 |
| `T:test_pipeline_panels.py:30`, `:61` | log switch labels; one saved value for each | 9, 14 |
| `T:test_pipeline_pause_properties.py:575` | the `scaled_*` method of each pause | 6 |

`ORDER` and `LOG_SWITCH_ORDER` (`T:pipeline_harness.py:275`, `:287`) list the stages, once. They stay.

### 3.2 Stand-ins for the settings a stage reads

A stage reads a settings object with 7 values and 5 `scaled_*` methods. Six functions build a `SimpleNamespace` with all twelve names: `T:pipeline_harness.py:256`, `T:test_pipeline_number_edge_properties.py:30`, `T:test_pipeline_number_edges.py:25`, `T:test_pipeline_number_groups.py:125`, `T:test_pipeline_unspaced_space.py:143`, `T:test_worldvoice_speak.py:353`. When the segment pause was added (`15381a03`), all six got the same two lines.

### 3.3 Tests that compare how code is written

- `T:nvda_stubs.py:77-218` computes the defaults of the configuration by matching the syntax trees of four product files: that `installConfspec` assigns one dict literal, that a detection entry is an f-string of `row.<field>`, that the third argument of `PipelineSettingSpec` is the default. Any other way to write the same thing raises `ValueError` or `LookupError` in every test that needs a configuration. Two tests exist only to check this copy against the original: `T:test_config_stub.py:8` and `T:test_detection_settings.py:142`.
- `T:nvda_profiles.py:60-70` runs `installConfspec` with invented tables, so its stand-in for NVDA's configuration knows neither the pipeline nor the detection keys.
- `T:test_confspec.py:21` runs `installConfspec` with invented tables too, and `:65` pins its name and the name of its argument.

Guards that read source on purpose stay: import limits, `._voiceManager`, slider calls, translator comments, naming, the checks on NVDA's own source.

### 3.4 Ways to open a panel, and private names

`T:ui_harness.py:956` (`load_settings_dialog`) loads the real dialog and panels over a fake wx. Most panel tests use it, each with its own few lines to open a panel (`T:test_settings_panels.py:28`, `T:test_role_panel_ui.py:98`). Five files also build a panel by hand. They execute the class in a namespace that lists every name it needs, or call `object.__new__` and set its attributes:

| File | Hand-built |
|---|---|
| `T:test_unicode_panel.py:47` | the detection panel, 10 names |
| `T:test_role_panel.py:35`, `:57` | the role panel, twice; the larger namespace has 16 names |
| `T:test_settings_panel_save.py` | the engine panel, 12 names; the whole file |
| `T:test_pipeline_log.py:105` | the log panel |
| `T:test_pipeline_panels.py:43`, `:81`, `:116` | the pipeline panel, and the Voice panel twice |

The harness has a gap that explains part of this: the detection settings are `None` there (`T:ui_harness.py:1010`).

A script counted private names of the product used in tests, other than on `self`: 785 uses of 229 names in 73 files. The panels' share is 203 in `test_role_panel_ui.py`, 43 in `test_settings_panels.py` (another 25 or so are built from the table with `setattr` and not counted) and 20 in `test_role_panel.py`.

### 3.5 What real changes touched

| Commit | Change | Product files | Test files |
|---|---|---|---|
| `3e4af65f` | the log panel gets its own checkboxes | 2 | 6 (+164 −92) |
| `43287766` | the role panel's sliders move with NVDA's keys | 1 | 3 (+201 −43) |
| `c3b9fcc0` | the detection filter stays registered | 2 | 7 (+95 −109) |
| `aa0f8fff` | the hidden `legacyDone` setting | 4 | 7 (+106 −22) |
| `59a71ea9` | two new settings (older) | 1 | 8 (+88 −6) |
| `15381a03` | a new stage (older) | 1 | 10 (+84 −3) |

Not all of this is waste: new behaviour needs new tests. Waste is, for example, that `43287766` had to add three names to a hand-made namespace and drop two, and that five of the ten files of `15381a03` only got the two lines of §3.2.

### 3.6 Examples of the review that are already solved

`previousActiveEngine` is gone from code and tests. `_rateSlider` and its siblings became `_sliders` in `43287766`. `BaseSettingsPanel` no longer exists. No task remains for these.

## 4. Part A: the real confspec in the tests

### 4.1 Design

In `T:nvda_stubs.py`, lines 77 to 218 are replaced by:

```python
@functools.cache
def _pristine_modules():
	"""confspec.py and every add-on module it imports, as written (not mutmut's copy), loaded once."""

def worldvoice_spec() -> dict:
	"""The [WorldVoice] section installConfspec gives NVDA."""

def pristine_module(name) -> ModuleType:
	"""The add-on's module called name, such as "pipeline.settings", as written."""
```

`_pristine_modules` loads the package from `PRISTINE_WORLDVOICE` (`T:addon_loader.py:25`) under the alias `worldvoice_as_written`, with stand-ins for the NVDA modules it imports, and removes all of them from `sys.modules` again. The stand-ins give a class for any name asked for. Nothing in these modules calls NVDA while they are imported, so that is enough.

- `worldvoice_conf(**sections)` keeps its signature and its refusal of unknown keys. Its defaults are `_confspec_default` (kept) applied to `worldvoice_spec()`.
- `pristine_stored_key_for()` goes; its one user, `T:pipeline_harness.py:235`, takes `pristine_module("pipeline.settings").stored_key_for`.
- `T:nvda_profiles.py` uses `worldvoice_spec()` for its WorldVoice section. Its validator must then strip the quotes of a string default (`string(default="")`).

A new NVDA import in a pipeline module needs one more name in the list of stand-ins. Without it the tests stop with `ModuleNotFoundError` and the module's name.

Implementation note: remove only the names this function added. The prototype restored the whole of `sys.modules`, which also dropped `csv` and `_csv`; that did no harm but is untidy.

### 4.2 Checked in the prototype

The defaults equal today's: same sections, keys, order, values and types. Loading takes 20 ms once per process (today 10 ms); each further `worldvoice_conf()` takes 0.07 ms (today 0.02 ms). In a folder named `mutants` holding a changed copy, the function still reads the original.

### 4.3 Tests

- `T:test_confspec.py:21` runs over the real specification and pins the sections, the consistency options, `role`, `engine`, `log`, `completion` and `voices`. That the tables are copied is still checked.
- `T:test_confspec.py:57` keeps the check of the imports; the last two lines go (D3). A wrong name fails in every test that needs a configuration.
- `T:test_config_stub.py:8` and `T:test_detection_settings.py:142` go: there is no second computation left to compare. `test_the_stub_refuses_a_key_its_section_lacks` stays (kept by the user).

## 5. Part B: one list of the settings

New file `T:settings_list.py`:

```python
class Setting(NamedTuple):
	key: str
	stored_key: str | None      # None: NVDA stores it as a driver setting
	default: Any
	label: str                  # in the panels, without the colon
	driver_id: str | None = None   # None: not in the settings ring
	ring_name: str | None = None   # None: the ring says the label
	other: Any = None           # another valid value, for a test that changes the setting

SETTINGS = (Setting("scope", "scope", "WorldVoice", "Effect scope", other="all"), ...)  # 15 rows
```

`DEFAULTS`, `STORED_KEYS`, `DRIVER_IDS` and `STANDARD_IDS` (NVDA's nine settings) are derived from it or stand beside it. The file is a hand-written statement of what the user decided: the order (2026-10-21), the stored keys and the defaults (D1).

- One test, `test_the_table_is_the_list_of_settings` in `T:test_pipeline_settings_service.py`, compares it with the product's table: key, stored key, default, label, driver id, ring name, order; that the fields of `PipelineSettings` match; and the four confspec strings pinned today. It replaces `:46`, `:73` and `:128`.
- Every list of §3.1 is derived from it. The ring names, the Voice panel's order in four situations, and the driver settings are still compared with the real driver and panels.
- `T:test_settings_order.py:44` goes. `T:test_worldvoice_pipeline_settings.py:47` compares the same list, and that a driver setting is shown in the Voice panel is a check of the table guard (`T:test_settings_table_guard.py:76`).
- The Speech Pipeline panel gets one test that stores `other` for every row and reads what each control shows, and one that sets every control and compares the stored section. A new setting is covered by its row.
- `T:test_pipeline_panels.py:27` goes. `test_log_labels_come_from_the_table` proves that the labels come from the table, the list pins those, and the two labels of stages without a setting are pinned there.
- `SCALED_WAITS` is derived from the keys that end in `_wait_factor`.

`T:test_settings_table_guard.py` is not touched.

## 6. Part C: one stand-in for a stage's settings

In `T:pipeline_harness.py`:

```python
def stage_settings(**given) -> SimpleNamespace:
	"""What the stages read: every setting but the factors at its default, every pause 0, except what is given.

	A pause is given by its method's name and its length: scaled_number_wait=10. Tests change the
	result; the real PipelineSettings is frozen.
	"""
```

The names come from `pristine_module("pipeline.settings")`: the defaults without the factors, which no stage may read, and every method of `PipelineSettings` that starts with `scaled_`. An unknown name fails. A new pause is therefore known without an edit.

The six functions of §3.2 stay as short local functions, because each has its own defaults (a pause of 10, 50 or 250) and about 30 further places replace single methods. Each only names what it sets. The three local functions now called `stage_settings` become `make_settings`. `seg` in `T:test_pipeline_segment_pause.py:41` uses the helper too.

Checked: 46 calls of the old and new functions, each parameter changed once, give the same values for the twelve names the old functions had.

## 7. Part D: one way to open a panel

### 7.1 Design

In `T:ui_harness.py`:

```python
def build_panel(env, name) -> tuple[panel, Sizer]:
	"""The panel class called name of env.module, opened as NVDA opens it; return (panel, sizer)."""
```

`load_settings_dialog` loads the real `languageDetection/settings.py` over `env.conf` and gives it as `env.detection_settings`. The role presenter stays a stand-in by default. `T:test_role_panel.py` puts the real one on `env.panels.role`, as the docstring of `load_settings_dialog` already says.

The Voice panel keeps `load_voice_panel` and `open_panel` (`T:test_voice_settings_panel.py`): NVDA builds it from the driver, not from the dialog.

### 7.2 Files

- `T:test_unicode_panel.py`: only `build` changes; its 22 tests keep their text, except where they take the synthesizer away or check that it was left alone. What goes is the stand-in configuration that fails when the panel reads it directly. That the panel does not import `config` becomes a test of its own, `test_the_panel_reads_no_configuration_itself`. The synthesizer that records every write stays.
- `T:test_role_panel.py`: the fixture opens the panel through the dialog, with the real presenter, voice manager and store. The namespace of 16 names goes.
- `T:test_settings_panel_save.py` is deleted.
- In the test at `T:test_settings_panels.py:886` the comment "detection_settings is None" goes. The test fails if anything reaches the detection settings.

### 7.3 Tests that go, and what shows the same

Those of parts A and B are in §4.3 and §5.

| Test | Replacement |
|---|---|
| `test_settings_panel_save.py:76` engine change saves, then restarts | `test_engine_panel_change_confirmed_restarts_after_every_panel_has_saved` |
| `:87` without restart | `test_engine_panel_asks_once_when_the_restart_is_declined` |
| `:97` `[write]` failed store | **new** `test_engine_panel_does_not_restart_when_the_switches_were_not_stored` |
| `:97` `[read]` a checkbox fails when read | none (D6). A panel being saved has its controls |
| `:115` Ctrl+C during a save | none (D6). NVDA raises no `KeyboardInterrupt` inside a panel's save. No lint rule covers it: ruff does not report an `except BaseException:` that logs the error |
| `test_pipeline_log.py:105` declined logging unticks the box | `test_log_panel_declined_enable_never_stores_logging_on`, which gains: box unticked, stage boxes disabled |
| `test_pipeline_panels.py:43` one update with every value | **new** `test_pipeline_panel_stores_every_edited_control_in_one_update`, which also replaces `test_settings_panels.py:313` |
| `:81`, `:128` cancel restores, also after Apply | **new** `test_cancel_restores_what_the_settings_ring_changed_since_the_last_save` (`T:test_voice_settings_panel.py`) |
| `:151` characters and group size in one update before NVDA saves | **new** `test_saving_stores_the_characters_and_the_sizes_in_one_update_before_nvda_saves`, which adds the segment length |
| `test_role_panel.py:35` only the panel's own end closes the presenter | **new** `test_only_the_end_of_the_panel_itself_closes_the_presenter` (`T:test_role_panel_ui.py`) |

None of them is on the list of tests that must not be deleted (`storage/test-clean4.md`).

## 8. Part E, left out: a control by its label

The proposal was a function `labelled(panel, name)` in `T:ui_harness.py`, which finds a control by its label, in place of 203 uses of private control names in three panel test files. It worked in the prototype and cost 38 lines.

It is left out (D4). A renamed control would then touch no test, but a changed label would touch many. In the 60 commits of phases 63 to 65, two renamed controls and none changed a label.

So the panel tests go on reading the panels' own attributes. About 780 of the 785 private uses stay, among them:

- the drain, runtime and scheduler tests: they check races and releases that have no public view. Their convention, one small function per private name in the harness (for example `voice_manager(synth)` in `T:worldvoice_harness.py`), already limits a rename to one place. `c613201a` renamed four methods with 17 changed lines in four test files;
- `T:test_native_strategy_guards.py`: guards on NVDA's private names, by the user's decision.

## 9. Part F: the three consistency options

### 9.1 Present code

`W:voices/mainLocalePolicy.py` has three classes, each with a `_KEY` and the same seven lines for `enabled` (`:28-34`, `:57-63`, `:81-87`). The keys and defaults are written again in `W:confspec.py:18-20`.

### 9.2 New code

```python
# Where the options are stored, beside the detection settings; confspec.py registers them.
CONSISTENCY_CONFSPEC = {
	"keepMainLocaleVoiceConsistent": "boolean(default=true)",
	"keepMainLocaleParameterConsistent": "boolean(default=false)",
	"keepMainLocaleEngineConsistent": "boolean(default=true)",
}


class _Consistency:
	"""One option; enabled is read from and written to the configuration that is active now."""

	_KEY: str

	def __init__(self, conf_provider): ...
	def _section(self): return self._conf_provider()["WorldVoice"]["autoLanguageSwitching"]
	enabled = property(...)  # reads bool(section[_KEY]), writes section[_KEY]
```

`EngineConsistency`, `VoiceConsistency` and `ParameterConsistency` derive from it; `_flags` goes. `confspec.py` spreads `**CONSISTENCY_CONFSPEC` after `**DETECTION_CONFSPEC`, so the order of the keys stays. The module imports only `..locales` and `..runtime.voiceSettings`, so no import cycle arises.

A base class rather than a descriptor `_Flag(key)`, as the review sketched: every class needs the same `__init__` line and has exactly one option, so a base class is shorter. `refactor10.md` §4.4 asks for the same.

### 9.3 Behaviour, which stays the same

| Case | Today and after |
|---|---|
| Key not stored | the confspec default: voice on, parameters off, engine on |
| Another profile becomes active | the next read or write uses it, as `conf_provider()` is called each time |
| Writing the value in force | nothing is written and no profile is marked, by NVDA's own rule (`N:config/__init__.py:1354-1372`) |
| Writing another value | goes to the profile activated last |
| Damaged value, such as `maybe` | the read raises configobj's error; a write replaces it (D5) |

`nvda.ini` keeps the same keys, values and places. A script ran old and new code through NVDA's own `AggregatedSection` with all rows of this table and printed the same lines.

The pipeline settings read a damaged value as the default (`read_stored`). Giving the three options the same treatment would change behaviour for a state only a hand-edited file produces, so it is left out.

The role presenter (`G:rolePresenter.py:31-33`, `:116`, `:126-129`) and the voice manager (`W:voices/manager.py:74-76`) use the same attributes and need no edit. The five tests of `T:test_main_locale_policy.py`, each kept because it alone catches a mistake, are not touched. A sixth, `test_an_option_is_stored_in_the_profile_that_is_active_now`, holds this table for each option.

## 10. Proof that the tests are not weaker

### 10.1 Mutations

30 faults were put into the product by hand, one at a time, and the related tests were run on the base and on the prototype. **Both found all 30.** (The prototype included part E, which changes no assertion.)

| Where | Faults |
|---|---|
| `G:panels/engine.py`, `log.py` | restart though storing failed; configuration not saved before the restart; declined logging stays ticked |
| `G:panels/pipeline.py` | one setting never saved; one update per setting |
| `G:panels/role.py` | presenter closed by the end of a child; never closed; slider sends another value |
| `G:panels/detection.py` | saves while disabled; writes the timing always; hides a stored language that is not offered |
| `W:ui/voicePanel.py` | Cancel restores nothing; Apply does not renew the values to restore; update after NVDA saved |
| `W:ui/panelLayout.py` | colon missing; colon on a checkbox |
| `W:pipeline/settings.py` | wrong default, driver id, label, ring name, stored word, largest value, scale; a setting off the ring; a pause with another setting's factor |
| `W:confspec.py`, `languageDetection/settings.py` | wrong default of an option; table shared instead of copied; detection keys missing; one script left out |
| `W:voices/mainLocalePolicy.py` | wrong key |

The panels, `confspec.py` and `languageDetection/settings.py` are not in mutmut's list (`pyproject.toml`), so faults by hand are the only way there.

### 10.2 What the implementation repeats

1. The 30 faults on the base and on the final tip, and at least ten more that were not in mind when the helpers were built, in the panels, the stored settings and the detection settings. A fault the base finds and the tip does not is a defect of this phase.
2. mutmut on `W:voices/mainLocalePolicy.py`, `W:pipeline/settings.py`, `W:ui/panelLayout.py` and `W:ui/controls.py`, before and after. The list of survivors may not grow. The prototype did not run this.
3. The comparison of §6, old stand-ins against new.
4. The list of collected test ids before and after. Only those of §4.3, §5 and §7.3 may differ.
5. A configuration file written by the old code is read by the new code, and the other way round, over NVDA's own classes, with and without a profile.
6. The made-up setting of §1: after one new row, only the missing translation may fail.

The scripts are run once. None is kept as a test.

### 10.3 Results of the implementation

| | Before | After |
|---|---|---|
| Lines in `T:` | 48,889 | 48,459 (−430) |
| Lines in `addon/` | | −5 |
| Collected tests | 3,365 | 3,356 |
| The 30 faults of §10.1 found | 30 | 30 |
| 33 further faults found, chosen after the helpers were built | 30 | 32 |
| mutmut on the four modules: mutants, survivors | 387, 2 | 387, the same 2 |
| 49 faults of the final review found | 43 | 41; 46 with its fixes |
| Private names of the product in tests | 785 uses, 73 files | 782 uses, 71 files |
| Made-up setting of §1: failing tests | 26 in 6 files | 23 in 5 files; 1 after its row, the missing translation |

Fewer lines go than in the prototype because this result has the new tests of §7.3, the sixth policy test and the recording synthesizer of §7.2, which the prototype lacked, and not part E, which the prototype had.

- The 33 further faults are in the panels, the stored settings, the detection settings, the global switches and the policies. Two that the base misses are found now: the segment length not saved by the Voice panel, and the voice option of the role panel sent with the state of the parameter option. The one both miss lets the detection panel offer languages with a region; it changes nothing, as all candidates are languages without one.
- The 49 faults of the final review showed what the author's lists had not: seven that the base finds were missed.
  - Four are found again, by tests or a helper corrected after the review: `installConfspec` replacing NVDA's whole specification (W1), the detection panel reading the configuration through `from config import conf` (W5), the parameter option of the role panel sent with the state of the voice box (W6), and a stage that applies the global factor a second time (W7). A fifth, the engine option sent with the state of the voice box (W6b), the base missed too.
  - Two stay missed on purpose (D6): the checkboxes read outside the guarded store (W3), and a store that swallows `KeyboardInterrupt` (W4).
  - One stays missed: the segment stage taking the group size when the segment length is 0 (W9). The base found it only because its stand-in for that stage had two names. A stand-in with only the given names would find it, but 288 tests rely on the defaults.
- `test_terminated_driver_is_collected_while_late_native_callback_stays_callable` (`T:test_onecore_segment_drain.py`) failed now and then under load, on the base too. The cause was the test, and nothing in the add-on: it collected garbage once, right after `terminate()`, while a thread that delivers segment events could still be ending, and that thread holds the driver. `terminate()` joins that thread, but a segment that ends later starts it again. It now collects until the driver is gone.
- The two mutmut survivors change nothing: `min_value < result` instead of `<=` for settings whose default is their smallest value, and a spin control without `min`, which is 0 by default in wx.
- mutmut ran in a scratch copy with the 47 (after: 46) test files about settings, panels, policies and stages. With its settings in `pyproject.toml` it stops at once, on the base too: `test_nvda_release_names.py` and `test_ui_structure.py` read the rewritten source.
- The 46 calls of §6 gave the same values. The collected ids differ only by the tests of §4.3, §5 and §7.3, the import test of §7.2 and the three cases of the sixth policy test.
- Configuration files: NVDA's own `ConfigManager` and `AggregatedSection`, with configobj, wrote and read `nvda.ini` and the file of a profile. A file of the old code read by the new, and the other way round, gives the same values and the same bytes, with and without the profile, at the defaults and with all three options turned around. A damaged value, tried without a profile, raises the same error on both sides and is replaced by a write.

## 11. Tasks

Seven tasks, no batches; one final review.

| | Task | Part |
|---|---|---|
| 1 | Real confspec in `nvda_stubs.py` and `nvda_profiles.py`; the tests of §4.3 | A |
| 2 | `settings_list.py` and the tests that use it | B |
| 3 | `stage_settings` and the local functions | C |
| 4 | `build_panel`, real detection settings in the harness, `test_unicode_panel.py`, `test_role_panel.py` | D |
| 5 | The new tests of §7.3 first, each shown to fail on its fault; then the removals | D |
| 6 | `mainLocalePolicy.py` and `confspec.py` | F |
| 7 | The proof of §10.2 | all |

Task 6 needs task 1: today the stand-in cannot read a spread it does not know. Tasks 2 and 3 need task 1.

Each task ends with the test files it changed; the full suite and `prek run --all-files` run at the end (`DEVELOPMENT_WORKFLOW.md` §7).

## 12. Compatibility, documents, Windows

- Python 3.11 and 3.13, NVDA 2024.2 and later: part F uses nothing new. 32-bit and 64-bit do not differ.
- No string or label changes, so no catalog changes. No readme line (D7). `docs/engine-interface.md` does not change.
- The docstring of `W:languageDetection/settings.py:3-4` stays true.
- Windows: nothing is known that only Windows can show. The fake wx is as good as before. One quick look for part F, together with the other checks of 7.2: open Speech Role, change the three options at the bottom, press OK, open it again, and see that they are kept; then the same with a configuration profile active.

## 13. Left out

| What | Why |
|---|---|
| Part E and the other uses of private names | §8 |
| Replacing the fake wx, parallel test runs, fixtures shared over the session, wider shared contracts | rejected before (`refactor6.md` §10, `refactor7.md` §8) |
| `scaled(key)` in place of the six methods, fields generated from the table | rejected before (`refactor10.md` §7) |
| `test_settings_table_guard.py`, guards on NVDA's source, translator comments | kept by the user |
| CI changes, R6 (f) and (g) | not part of row 66 |
| `ORDER`, `LOG_SWITCH_ORDER` | already one list each, for the stages |

## 14. What was run and what was only read

This is about the design; §10.3 has the implementation.

Run, on a copy of the branch, one process and single test files at a time, on Linux with the interpreter there (Python 3.14):

- the prototype of all six parts, E included; every test file that uses a changed helper; ruff on the tests;
- 30 faults, each on the base and on the prototype;
- the made-up setting before and after; the comparisons of §4.2, §6 and §9.3; the count of private names; the count of collected tests.

Not run: the full suite in one go, `prek`, mutmut, anything on Windows.

Only read: the numbers of §3.5, taken from `git log`; the earlier decisions in `storage/`.
