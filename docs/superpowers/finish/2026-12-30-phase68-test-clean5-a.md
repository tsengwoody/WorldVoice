# Phase 68 測試清理第 5 輪：A 組紀錄

日期：2026-12-30。分支：`phase68a-test-clean5`（基準 `0dcb00be`）。範圍：runtime、NVDA bridge、語音引擎、NVDA 各版本的檢查，共 50 個測試檔。
依據：`docs/superpowers/specs/2026-12-30-phase68-test-clean5-design.md`。只改了 `tests/` 與本檔。

**結論：能清的很少。** 50 個檔都連同受測程式讀過。上一輪已經清得很徹底，之後加的測試幾乎都各守一條規則。45 個檔沒有動。

## 1. 數量

| 之前 | 移除 | 合併掉 | 新增（合併後） | 之後 |
|---|---|---|---|---|
| 1144 | 11 | 4 | 2 | 1131 |

另外有 7 個測試只是 id 變了，內容不變（第 2 節最後）。

## 2. 移除與合併

| 移除或合併的 id | 原因 | 涵蓋它的測試 | 怎麼確認 |
|---|---|---|---|
| `test_segment_host.py::test_leased_player_stop_failure_latches_a_control_error` | 重複 | 同檔 `test_leased_player_latches_any_other_stop_failure_at_once[None]`：同一條路徑，還多檢查 stop 只試一次、丟出的是哪個錯誤。沒有 `winerror` 屬性的錯誤由 `test_leased_player_latches_a_stop_failure_that_is_no_os_error` 涵蓋 | 閱讀，加 5 個手寫變異（`LeasedPlayer.stop` 不記下錯誤、記下後不往外丟、只認 `OSError`、不用 `getattr` 讀 `winerror`、`_stop_failed` 變成空的）。留下的測試全部抓到 |
| `test_runtime_scheduler.py::test_failure_stops_playback_and_completes_once[activate]`、`[speak]`；`test_a_failure_reports_no_further_index_and_done_once[activate-reported0]`、`[speak-reported1]` | 合併 | 合成同檔 `test_a_failure_stops_the_request_and_reports_done_once_and_no_further_index[activate-reported0]`、`[speak-reported1]`。兩個舊測試建同一個請求、在同樣兩處失敗；新測試保留兩邊全部的斷言 | 閱讀，加變異：`scheduler.py` 在舊的兩列跑過的行上有 330 個自動變異，舊的兩列抓到 163 個，合併後的測試每一個都抓到。其中 7 個讓新舊測試同樣卡住；其餘 156 個再各跑 3 次，每次都失敗 |
| `test_runtime_request_builder.py::test_unavailable_segment_does_not_block_next_voice`、`test_unavailable_default_and_repeated_missing_voices_recover`、`test_valid_indexes_and_breaks_keep_input_order`、`test_select_pause_and_end_flush_only_nonempty_segments[False]`、`[True]`、`test_command_and_index_only_segments_are_preserved` | 已涵蓋 | 同檔的性質測試 `test_without_is_silent_every_voice_change_ends_a_segment`（對隨機序列逐段、逐個停頓比對這條路徑的模型，六個例子都是它的特例），以及同檔固定輸入的測試 | 閱讀，加變異：`requestBuilder.py` 148 個自動變異，這六個抓到 62 個，同檔其餘測試每一個都抓到（性質測試用 3 個 seed；最先失敗的都是固定輸入的測試）。其中 7 個會讓用到排程執行緒的測試卡住，改用不開執行緒的測試再跑，也都抓到 |
| `test_runtime_request_builder.py::test_cancel_with_only_silent_commands_held_returns_false[end-shutdown]`、`[voice-shutdown]`、`[pause-shutdown]`、`[text-shutdown]` | 太窄 | 同一個測試的 `cancel` 列，加上同檔 `test_cancel_during_build_returns_false` 的四個 `shutdown` 列。建立請求的程式分不出取消和關閉：兩種情況下排程器都拒絕下一次 append | 閱讀；coverage（沒有少任何 arc）；變異：`scheduler.py` 在這四列跑過的行上有 146 個自動變異，四列抓到 48 個（其中 26 個是讓這四列卡住），請求建立與排程器兩個檔留下的測試每一個都抓到（其中 4 個是關閉時同樣卡住）；四列不會卡住的 22 個再各跑 3 次，每次都失敗。`requestBuilder.py` 的變異下，每個 `shutdown` 列失敗的情況和它的 `cancel` 列完全相同 |

一起拿掉的測試內部程式（不影響 id）：

- `test_segment_host.py`：`FakePlayer` 的 `stop_error`（只有被移除的測試用）；`test_ordinary_record_outcomes` 裡沒有任何一列會走到的 `cancelled` 分支。
- `test_sapi5_segment_drain.py`：`test_observable_worker_or_player_failure_fails_exact_context` 裡沒有任何一列會走到的播放器失敗分支。
- `test_runtime_request_builder.py`：只有那六個例子用的 fixture `recording_builder`，以及記錄器裡只有它們讀的兩個欄位。

只有 id 變了的測試：

| 之前 | 之後 | 原因 |
|---|---|---|
| `test_runtime_scheduler.py::test_all_concurrent_stops_finish_before_new_speech[2]` | 同名，沒有 `[2]` | 參數化只剩一列，改成一般測試 |
| `test_runtime_playback_context.py::test_index_range_accepts_inclusive_positive_bounds_and_is_frozen[1-1]` | 同名，沒有 `[1-1]` | 同上 |
| `test_runtime_playback_context.py::test_correlated_completion_requires_range[END_INDEX]` | 同名，沒有 `[END_INDEX]` | 同上 |
| `test_runtime_request_builder.py::test_cancel_with_only_silent_commands_held_returns_false[end-cancel]`、`[voice-cancel]`、`[pause-cancel]`、`[text-cancel]` | `[end]`、`[voice]`、`[pause]`、`[text]` | 拿掉 `shutdown` 列之後不再有第二個參數 |

## 3. 原本想移除、最後保留的

- `test_worldvoice_lifecycle.py::test_the_completion_setting_is_read_when_worldvoice_starts[damaged]`：`globalSwitches.py` 34 個自動變異裡，有 6 個在同檔只有它抓到（損壞的值當成關閉、只記錄一次）。
- 同一個測試的 `[in-a-profile]`，以及 `test_the_engines_of_the_normal_configuration_are_loaded[False]`：手寫變異「任何一個設定檔寫 True 就算開」在同檔只有這兩列抓到；反過來「寫 False 就算關」只有 `[True]` 抓到。所以兩個方向各需要一列。
- 同一個測試的 `[off]`：沒有找到只有它抓得到的錯。它是存成文字 `False` 這個最常見的情況，要移除就得依賴 C 組的 `tests/test_global_switches.py`，只省一列，所以保留。
- `test_runtime_request_builder.py::test_cancel_during_build_returns_false` 的四個 `shutdown` 列：全部測試裡只有它們會走到 `scheduler.py` 206→210 這條 arc（關閉後 append 被 `_closed` 擋下），拿掉就少一條 arc。
- 三個引擎自己的測試（`test_espeak_segment_drain.py`、`test_onecore_segment_drain.py`、`test_sapi5_segment_drain.py`，共 160 個）：其中 11 個跑的 arc 全部被共用契約測試（`test_engine_segment_contract.py`）跑過。逐一讀過，沒有一個重複契約測試：它們斷言的是各引擎自己的順序或數值（例如 index 先於原生呼叫返回、drain 等到播放器真的閒置、SSML 內容、不去寫 NVDA 自己的 OneCore 設定），契約測試沒有這些斷言。守順序的測試，自動變異分不出來，所以依指示保留。
- 對照表：在 11 個不含執行緒競爭的模組上做了 974 個自動變異，記下每個變異有哪些測試失敗。失敗情況完全相同的測試有十幾組，除了上面的 `shutdown` 列，逐組讀過都是不同的規則，只是這些變異分不出來（例如 `IndexRange` 的兩種不合法範圍；綁定被解除與被換掉）。`hostNames.py` 那一組另外用 5 個手寫變異確認：不讀 `__wrapped__`、不讀 `fset` 或 `fdel`、不走 MRO，各只有一個測試失敗。沒有因此移除任何測試。

## 4. 依賴其他組

無。每一個移除或合併的測試，涵蓋它的測試都在 A 組自己的檔案裡。也沒有改動或刪除任何共用的輔助模組。

## 5. 發現

都不需要改產品程式；F1 與 F4 請協調者決定要不要另外處理。

- **F1 測試名稱說的比做的多。** `test_onecore_segment_drain.py::test_onecore_names_only_settings_nvdas_driver_has` 把 `Voice.supportedSettings()` 和一份寫死的清單比，並沒有和 NVDA 的 OneCore driver 比。NVDA 那邊是每個實例算出來的（`_get_supportedSettings`），測試的替身沒有那些設定類別，不是幾行改得好，所以只列出來。WorldVoice 這邊的清單被改動時它仍然會失敗。
- **F2 沒有測試走到的防護。** `runtime/_segmentLifecycle.py` 的 `admit_producer` 裡 `if operation not in self._operations` 這個分支沒有任何測試走到；程式的註解也寫明今天不會成立。
- **F3 測不出來的條件。** `runtime/scheduler.py` 的 `_require_building_locked` 與 `submit_request` 都檢查 `self._closed`。關閉時所有請求都會被取消，所以這兩個條件只在關閉進行到一半的那一瞬間有差別。分別拿掉之後，A 組 1131 個測試全部通過。不是錯誤，只是目前沒有測試能說明它們需要。
- **F4 只靠執行緒時機才走到的分支。** `runtime/_segmentLifecycle.py` `_discard_operation_locked` 開頭的提早返回（163→164），只有 `test_espeak_segment_drain.py::test_failed_cleanup_stop_blocks_queued_and_later_native_admission` 的兩列偶爾走到：連跑 8 次，7 次有、1 次沒有，而且每次是哪一列不一定。基準的兩輪各由不同的一列走到。之後比對 coverage 時，這條 arc 會時有時無。
- 沒有找到只有測試才用到的產品程式，也沒有找到產品錯誤。

## 6. 執行過的檢查

變異全部在 scratch 複本上做，每個做完都還原。共 1,647 個：手寫 15 個、自動比對 658 個（`requestBuilder.py` 148、`scheduler.py` 330 與 146、`globalSwitches.py` 34）、對照表 974 個。另外重跑：`scheduler.py` 的 156 個與 22 個各 3 次。

| 檢查 | 結果 |
|---|---|
| `python3 -m pytest -q -p no:cacheprovider` 加 A 組 50 個檔 | `1131 passed in 41.10s` |
| 收集到的 id 和基準比 | `collected: 1131`；少了 22 個、多了 9 個，全部列在第 2 節（移除 11、合併掉 4、改名 7；合併後 2、改名 7） |
| coverage（每個測試一個 context），和基準兩輪都有的 arc 比 | 基準 7861 條。單跑一次少 2 條，都是 F4 那個沒有動過的 eSpeak 測試的時機問題；把那個檔多跑的 8 次算進來是 `lost: 0` |
| `prek run --all-files` | 全部 Passed |
| `git diff --check 0dcb00be HEAD` | 沒有輸出 |

沒有做的：完整測試（另外兩組同時在改它們的檔案，要等合併後跑）、引擎套件的測試、Windows 上的任何測試。
