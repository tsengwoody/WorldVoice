# Phase 68: test cleanup, round 5

Date: 2026-12-30. Base: `master` `4b2a2cdf`, 130 test files, 3483 tests collected (3482 pass, 1 needs Windows). Branch: `phase68-test-clean5`.

## 1. Goal

The user asked for every test case to be looked at again: remove those of low value, tidy or merge others, without less coverage. Rounds 1 to 4 did the same; the last one ended at 2993 tests on 2026-12-22 (`2026-12-22-phase61-test-clean4-design.md`). Since then phases 62 to 67 and several fixes added about 490. Most of the gain is expected there, but every file is read.

Only `tests/` changes. No add-on code, setting or string changes. Code that only tests reach is reported, not deleted.

## 2. What may go

A test may be removed or folded into another when one of these holds:

- **Covered:** a named remaining test takes the same path and asserts at least as much.
- **Duplicate:** it does the same as another, also in another layer when the lower layer adds no rule of its own.
- **Too narrow:** its rows take no other branch and state no rule of their own, or it only tests a stand-in.
- **Leftover:** it only shows that something moved, was renamed or is gone, and nothing could bring it back unnoticed.

Tests of the same rule with different values become one parametrized test, or lose the rows that add nothing. Tests that share long setup and differ in one assertion become one test when a failure still says what broke. A merge that only makes the count smaller and the test harder to read is not made.

Fewer tests is not a goal in itself. A test that is the only one to catch a realistic fault stays, however small.

## 3. What stays

- The checks for each NVDA release (`test_engines_on_nvda_releases.py`, the use of `WORLDVOICE_NVDA_RELEASE`): the user asked for them on 2026-12-30. Rows of the release name check stay as well.
- The guards the user kept earlier: `test_native_strategy_guards.py` and `test_hygiene_guards.py`, except where a guard is an exact duplicate.
- The seven property tests `storage/test-clean4.md` names as the only ones left to catch some faults.
- Gap tests added on purpose by phase 61 and by the reviews of phases 62 to 67, unless a mutant shows another test catches the same fault.
- Modules other test suites use: `engine_contract.py`, `engine_source_contract.py`, `engine_contract_harness.py`, `runtime_drain_contract.py`, `runtime_drain_integration_harness.py`, `runtime_harness.py`, `init_cleanup_harness.py`, `source_rules.py`, `engine_interface.py`, `waiting.py`, `addon_loader.py`, `shared_helpers.py`. Their names and behaviour do not change, and no test in them is removed.

## 4. How it is shown

- Coverage: every arc that ran in both recorded rounds of the base still runs. No arc may be lost, apart from ones shown to depend on thread timing or random data.
- Faults: coverage says that a line ran, not that a test would notice it breaking. For each removal that is not an exact duplicate, a fault the test catches is put into a scratch copy, and a remaining test has to fail. Where none does, the test stays.
- Ids: after each commit the collected ids are the ones before, minus the removed and plus the added ones, all listed in the record.
- At the end: full suite, `prek`, `git diff --check`, the engine packages' tests, and one independent review that draws its own sample.

## 5. Work

Three groups with separate files, each worked by one agent on its own branch, then joined:

| Group | Files |
|---|---|
| A | runtime, bridge, engines, NVDA releases |
| B | speech pipeline, language detection, text, `test_worldvoice_speak.py` |
| C | settings, panels, voices and roles, engine registry and import, guards, tools |

Each group writes `docs/superpowers/finish/2026-12-30-phase68-test-clean5-<group>.md`: every removed or merged id with its reason and the test that covers it.

## 6. Results

| Group | Before | After | Record |
|---|---|---|---|
| A | 1144 | 1132 | `2026-12-30-phase68-test-clean5-a.md` |
| B | 1214 | 1114 | `2026-12-30-phase68-test-clean5-b.md` |
| C | 1125 | 1079 | `2026-12-30-phase68-test-clean5-c.md` |
| All | 3483 | 3325 | |

After joining (3317 tests): 3316 passed, 1 skipped, twice. All 13,295 arcs of the base ran again in both rounds. The engine packages' tests: 756 passed. No group relies on a test of another group.

The review (`2026-12-30-phase68-test-clean5-review.md`) found faults that only removed rows had caught. Five rows came back, and the counts above include them; the group records give the counts from before: one shutdown row of the request builder (A), the `index` row with detection before NVDA's processing (B), a second slider at the end of its range, turning the log on in secure mode, and the word "yes" of a stored switch (C). With them: 3321 passed, 1 skipped. The section on fixes in the review has the details.

The check of those fixes brought back two rows of the first install, for a profile without a speech section (C), and added a test of an index before a language change without detection (B): 3325 tests.

Then the branch was rebased onto `07b2b937`, which has the variant fixes and three more tests: 3486 tests before the cleanup, 3328 after; 3327 passed, 1 skipped. Coverage was measured again on that commit. Of 13,313 arcs, one did not run again: `pipeline/punctuation.py` 213 to 218. Only random examples of `test_property_another_synth_pauses_where_worldvoice_does` reach it, now and then; none of the four earlier rounds did, before or after the cleanup, and the test is still there.
