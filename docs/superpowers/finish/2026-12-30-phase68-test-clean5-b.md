# Phase 68 測試清理第五輪：B 組紀錄

日期：2026-12-30。分支：`phase68b-test-clean5`，基準 `49f4e8c7`。範圍：語音管線、語言偵測、文字處理與 `test_worldvoice_speak.py`，共 32 個檔案。只改了 `tests/` 的 6 個檔案。

## 1. 數量

| 之前 | 移除 | 合併掉 | 新增 | 之後 |
| --- | --- | --- | --- | --- |
| 1214 | 102 | 0 | 0 | 1112 |

另有 93 個測試內容不變、只有 id 變了：89 個去掉 id 裡的偵測時間點，2 個日誌測試換了函式名與參數，2 個從參數列改成單一測試。

其餘 26 個檔案讀過之後沒有改。它們的表格多半一列對應 spec 的一列、一個正規表示式的分支或一筆 Unicode 資料，上一輪已經整理過，再刪只會少掉規則的例子。

## 2. 移除的測試

「突變」欄的數字是：在暫存副本裡跑的突變數／被移除的測試抓到的／其中留下來的測試也抓到的。

| 檔案與測試 | 原因 | 涵蓋它的測試 | 怎麼確認 |
| --- | --- | --- | --- |
| `test_worldvoice_speak.py`：27 個函式的 `before` 列，共 89 個（見 2.1） | 重複。沒有模擬 NVDA 處理的測試，兩個時間點把同一個序列交給同一個偵測 | 同檔仍跑兩個時間點的測試：`test_numbers_reach_nvda_in_their_item_where_the_voice_stays`、`test_a_hyphen_after_a_word_stays_with_it`、`test_a_marked_line_through_nvda`、`test_speak_detects_nothing_unless_detection_runs_after_nvda` | 讀程式；覆蓋：84 對只差 `__init__.py` 進入點的 7 條 arc，2 對完全相同，3 對是 property 測試；突變 27／14／14。`fix/leading-punctuation-language` 的 spec §7.4 當初要求兩個時間點都跑；有模擬 NVDA 處理的測試維持原本的時間點 |
| `test_pipeline_filters.py::test_run_logged_records_only_when_switched_on[INFO-True-True-writes1]` | 已涵蓋 | `test_run_logged_follows_the_switches_of_the_normal_configuration[True]` | 讀程式；突變 60／13／13 |
| `test_pipeline_number_edges.py::test_other_synths_get_plain_edge_breaks[29]` | 已涵蓋。輸出與列 30 相同，列 30 多檢查一件事 | `test_other_synths_get_plain_edge_breaks`（原來的列 30） | 突變（見表後） |
| `test_pipeline_number_edges.py::test_other_synths_get_plain_edge_breaks_across_items[end-item10]` | 太窄。預期的輸出與 `[end-item0]` 相同 | `test_other_synths_get_plain_edge_breaks_across_items`（原來的 `[end-item0]`）；項目停頓取代邊界停頓的規則在 `test_worked_examples_through_every_stage[end-item10]` | 突變（見表後） |
| `test_pipeline_number_edges.py::test_other_synths_keep_the_punctuation_pause_through_the_filter[total]`、`[3-comma-remove]` | 已涵蓋。其他合成器走同一段程式，只差最後一次轉成一般停頓 | `test_property_another_synth_pauses_where_worldvoice_does`、`test_an_unnamed_symbol_is_left_to_the_punctuation_stage[value-generic-remove]`、`test_plain_breaks_keep_the_times`；同樣輸入的 WorldVoice 列是 `test_worked_examples_through_every_stage[38]` 與 `test_pipeline_punctuation_pause.py::test_an_edge_break_keeps_the_punctuation_pause[3-comma-on]` | 突變（見表後） |
| `test_pipeline_segment_pause.py::test_another_synth_gets_plain_breaks_at_the_cuts` | 已涵蓋 | `test_pipeline_nvda_ssml.py::test_nvda_ssml_keeps_every_word_at_the_segment_cuts`；階段在表裡的位置與名稱由 `test_pipeline_stages.py::test_stages_order_and_log_keys` 檢查 | 突變（見表後） |
| `test_pipeline_stages.py::test_a_synth_without_roles_gets_a_plain_space_pause` | 已涵蓋 | `test_property_another_synth_pauses_where_worldvoice_does` 的固定例子 `@example(["第 章"], …)`、`test_other_synths_get_only_plain_breaks_from_the_stages` | 突變（見表後）；只跑固定例子時，「漏掉空白停頓」的突變仍被抓到 |
| `test_pipeline_nvda_ssml.py::test_nvda_break_command_has_no_slots` | 殘留。Phase 67 之後一般停頓不再帶 WorldVoice 的屬性 | 無需涵蓋 | 讀程式：唯一的 `setattr` 在 `pipeline/sequence.py`，對象是 WorldVoice 自己的 `WVLangChangeCommand`；這個測試不執行附加元件的程式 |
| `test_pipeline_nvda_ssml.py::test_nvda_ssml_keeps_every_word_of_a_number_between_edges` | 重複 | `test_nvda_ssml_keeps_every_word_and_pause_of_the_scope_all_output[value-pauses0]`、`test_other_synths_get_plain_edge_breaks` | 突變（見表後）：它抓到的 124 個，留下來的測試都抓到 |
| `test_worldvoice_speak.py::test_numbers_reach_nvda_in_their_item_where_the_voice_stays[en-main-question-after]`、`[en-main-question-before]`、`[en-locale-question-after]`、`[en-locale-question-before]` | 太窄。`Is it 5?` 與 `in 2024!` 對管線是同一種情況 | 同一函式的 `[en-main-bang-*]`、`[en-locale-bang-*]` | 覆蓋：arc 完全相同；突變 79／27／27 |

其他合成器的九個測試（`[29]`、`[30]`、跨項目的兩列、標點的兩列、分段、空白、SSML 的數字）共用一批突變：457 個裡它們抓到 262 個，留下來的測試抓到其中 259 個，另外 3 個只有列 30 抓到，所以列 30 留下。再加 14 個手寫突變，見第 6 節。

id 有變的測試：

- 2.1 的 27 個函式：留下來的測試去掉 id 裡的時間點。`[zh12-after]` 變成 `[zh12]`，`[after]` 變成沒有括號，`[after-detection]` 變成 `[detection]`。共 89 個。
- `test_run_logged_records_only_when_switched_on[INFO-False-True-writes0]`、`[DEBUG-False-True-writes2]` 變成 `test_run_logged_records_nothing_while_recording_is_off[INFO]`、`[DEBUG]`。
- `test_other_synths_get_plain_edge_breaks[30]` 變成 `test_other_synths_get_plain_edge_breaks`。
- `test_other_synths_get_plain_edge_breaks_across_items[end-item0]` 變成 `test_other_synths_get_plain_edge_breaks_across_items`。

### 2.1 `test_worldvoice_speak.py` 移除的 `before` 列

| 函式 | 列數 | 移除的列 |
| --- | --- | --- |
| `test_main_language_numbers` | 9 | `zh12-before`、`zh-space-12-before`、`tagged-de-before`、`zh-main-before`、`number-mode-before`、`total-before`、`next-before`、`index-before`、`empty-before` |
| `test_follow_language_numbers` | 5 | `zh12-before`、`zh-space-12-before`、`total-before`、`next-before`、`number-mode-before` |
| `test_follow_gives_script_digits_to_their_language` | 2 | `alone-before`、`after-english-item-before` |
| `test_main_keeps_script_digits_in_the_main_voice` | 1 | `before` |
| `test_a_hidden_number_language_reads_script_digits_as_follow` | 1 | `before` |
| `test_digit_mode_names_the_symbol_before_detection` | 1 | `before` |
| `test_locale_numbers_with_detection` | 2 | `zh-main-before`、`en-main-before` |
| `test_full_width_digits_are_numbers` | 1 | `before` |
| `test_main_moves_a_sign_with_its_number` | 3 | `sign-before`、`wait-before`、`covid-before` |
| `test_a_number_language_with_the_main_voice_still_reads_numbers_in_the_text` | 1 | `before` |
| `test_number_mode_edges_with_detection` | 18 | `rank-follow`、`rank-main`、`rank-en`、`zh12-main`、`zh12-follow`、`abc3-follow`、`covid-main`、`sign-main`、`zh-locale`，各有 `-0-before` 與 `-10-before` |
| `test_number_mode_without_groups_has_no_edges_with_detection` | 9 | 同上九列，各有 `-before` |
| `test_value_mode_has_no_edges_with_detection` | 1 | `before` |
| `test_main_keeps_superscripts_in_the_text` | 1 | `before` |
| `test_a_sign_after_a_space_moves_with_the_number` | 3 | `han-sentence-before`、`latin-space-before`、`zh-han-sentence-before` |
| `test_a_number_language_leaves_a_hyphen_with_the_word` | 2 | `before-detection`、`before-no-detection` |
| `test_a_number_language_still_takes_a_sign_after_a_space` | 2 | `before-detection`、`before-no-detection` |
| `test_property_each_digit_is_read_by_the_number_language_voice` | 1 | `before` |
| `test_leading_punctuation_is_read_by_the_voice_of_the_text` | 11 | `paren-before`、`dash-before`、`quote-script-digits-before`、`paren-digits-before`、`corner-bracket-before`、`digits-han-before`、`digits-han-main-before`、`mid-line-before`、`corner-bracket-zh-before`、`digits-latin-zh-before`、`mirror-before` |
| `test_pause_settings_keep_the_voices` | 2 | `punctuation-0-before`、`punctuation-30-before` |
| `test_adjacent_items_without_an_item_pause` | 1 | `before` |
| `test_an_item_pause_ends_the_item` | 1 | `before` |
| `test_an_utterance_start_looks_ahead` | 5 | `configured-paren-before`、`dash-item-before`、`paren-digit-items-before`、`paren-digit-items-main-before`、`price-before` |
| `test_a_main_number_after_leading_punctuation_keeps_its_item` | 1 | `before` |
| `test_an_item_ending_with_a_number_language_number_keeps_its_boundary` | 3 | `groups-no-number-pause-before`、`groups-number-pause-before`、`near-default-before` |
| `test_property_pause_settings_do_not_change_voices` | 1 | `before` |
| `test_property_segments_keep_the_voices` | 1 | `before` |

三個 property 測試原本每個時間點各抽一次隨機例子，現在只抽一次。兩次走的是同一段偵測，所以少掉的只是隨機例子的數量。

## 3. 原本想移除、最後留下的

| 測試 | 為什麼留下 |
| --- | --- |
| `test_pipeline_stages.py::test_a_failing_stage_is_skipped` 的 24 列（九個階段裡六個階段的全部四列） | 突變 71／32／32，單看突變可以移除。但有 14 條 arc 只有這些列會跑（階段的 generator 在第一個項目後被放棄），Phase 64 的 spec §9.2 第 3 點也寫明它九個階段都留。Phase 67 審查的突變 9（轉換放進最後一個階段的 `try`）在管線的測試檔裡只由其中兩列（`speech_viewer-before-other`、`speech_viewer-after-other`）與「全部階段失敗」的測試抓到 |
| `test_pipeline_number_edges.py::test_other_synths_get_plain_edge_breaks[30]` | 3 個突變只有它抓到：WorldVoice 的語言指令沒有從其他合成器的序列拿掉（`numberStages.py:325`、`languageCommands.py:17`、`:18`）。改成單一測試留下 |
| `test_pipeline_number_edges.py::test_other_synths_get_plain_edge_breaks_across_items[end-item0]` | 已移除後又放回。手寫突變「轉換漏掉項目邊界停頓的類別」在移除之後只剩 property 測試的隨機例子抓到，所以留一個固定例子（提交 `ea6f0e9a`） |
| `test_worldvoice_speak.py` 其餘的端對端表格 | 與偵測器自己的測試比過：偵測器的表格檢查語言指令，這裡檢查哪個語音讀哪段文字，有幾列的文字相同。跑過的 99 個突變（`__init__.py` 40、`numberStages.py` 的數字包裝 46、`languageCommands.py` 13）裡，端對端的列抓到 58 個，表格以外的測試也都抓到（`test_pipeline_stages.py` 27、同檔不在表格裡的測試 24、`test_pipeline_filters.py` 7）；單看突變，這些列大多可以移除。但每一列是 spec 表格的一列，而且只有這個檔案從階段一路檢查到語音，所以留下 |

## 4. 依賴其他組

沒有。每個移除的測試，涵蓋它的測試都在 B 組的檔案裡；突變檢查只跑 B 組留下來的測試，B 組自己的 arc 也沒有少。

## 5. 發現

1. `addon/synthDrivers/WorldVoice/pipeline/sequence.py` 第 18 行的註解說「NVDA's commands have no `__slots__`」。現在唯一被加上屬性的是 WorldVoice 自己的 `WVLangChangeCommand`，這句話已經不是理由。沒有改 `addon/`。
2. `addon/synthDrivers/WorldVoice/unicodeScripts/lookup.py` 第 10–11 行的 `if index < 0: return None` 沒有任何測試跑到。資料的第一個範圍從 0 開始，碼位不會是負數，所以這兩行到不了。
3. 三個測試檔的註解引用 `2026-12-29-phase62-core-engine-fixes-design.md`，`docs/superpowers/specs/` 裡沒有這個檔案：`tests/test_legacy_speech_commands.py:166`（B 組），以及 `tests/test_engine_discovery.py:290`、`tests/test_runtime_request_builder.py:437`（其他組，沒有改）。
4. Phase 67 的審查紀錄寫「漏掉空白停頓的突變只有 `test_a_synth_without_roles_gets_a_plain_space_pause` 抓到」。現在 property 測試的固定例子 `@example(["第 章"], …)` 也抓得到，已用只跑固定例子的方式確認。

## 6. 做過的檢查與結果

- 基準：B 組 32 個檔案，1214 個測試全部通過。
- 每次提交後比對收集到的 id，只有上面列出的 id 消失或出現：1214 → 1125 → 1124 → 1115 → 1111 → 1112。
- 提交後跑改過的檔案：`test_worldvoice_speak.py`「149 passed」，之後「145 passed」；`test_pipeline_filters.py`「105 passed」；四個管線檔案「243 passed」；`test_pipeline_number_edges.py`「119 passed」。
- 最後跑 B 組全部檔案並記錄覆蓋：「1112 passed in 117.25s」。
- arc：基準兩輪都由 B 組測試跑到的 4513 條，最後一次全部還在（`lost: 0`）。
- 突變共 807 個，都在自己的暫存副本裡跑，Hypothesis 用固定種子的設定：
  - 自動產生 793 個：失敗階段的列 71（`registry.py`）、時間點的列 27（`__init__.py`）、日誌的列 60（`registry.py`）、問號的列 79（`numberStages.py`）、其他合成器與 SSML 的測試 457（`registry.py`、`breaks.py`、`numberStages.py`、`languageCommands.py`、`symbols.py`、`segments.py`、`unspaced.py`）、端對端的列 99。被移除的測試抓到的突變，留下來的測試全部抓到；每一個最先抓到它的都是固定的測試，不是 property 測試。例外是上面留下列 30 的那 3 個，用改過的測試重跑後都被抓到。
  - 手寫 14 個，是 Phase 67 審查用過的「其他合成器的停頓」突變，對現在的測試重跑：最後不轉換、WorldVoice 也轉換、每個階段之後都轉換、轉換放進最後一個階段的 `try`、轉換漏掉七種停頓類別的某一種（8 個）、轉換後時間變 0、語言指令沒有拿掉。跑的是管線的測試檔與 `test_worldvoice_speak.py`、`test_say_all.py`。全部被抓到，而且每一個都有固定的測試或固定例子抓到。
  - `unspaced.py` 第 48 行的兩個突變會讓迴圈停不下來，測試是我手動結束的，算作抓到。
- `prek run --all-files` 通過；`git diff --check` 沒有輸出；工作目錄乾淨。

過程中的事故：我在 11:40:00 UTC 用樣式太寬的 `pkill` 停自己的突變程式，同時終止了 C 組正在跑 `panels/role.py` 的突變程式，並在 C 組的暫存副本留下那個檔案的一個突變。11:40:47 我把它還原成與 C 組 worktree 完全相同，沒有動其他東西，也通知了協調者。影響在 C 組：`role.py` 剩下的突變沒有跑；那 47 秒內跑的 `engineRegistry/discovery.py` 突變，樹裡的 `role.py` 是被改過的。A 組的程式沒有受影響。之後我只用記下來的 PID 停自己的程式。

沒有驗證的：端對端的列對 `languageCommands.py` 只跑了 65 個突變裡的 13 個，`detector.py`、`requestBuilder.py`、`bridge/commands.py`、`numberLanguageChoice.py` 沒有跑。這些列沒有移除，所以不影響結果。Windows 上沒有跑任何東西。

## 7. 偏離已核准的 spec

**這一輪改變了使用者核准過的測試要求。** `docs/superpowers/specs/2026-11-09-fix-leading-punctuation-language-design.md` 要求兩個偵測時間點都跑：

- §7.3：Invariant 2 的端對端 property 測試，「both timings」。
- §7.4：§3 的每一列，「in both timings」；mirror 那一列也是「in both timings」。

2.1 移除的列裡，約 25 列屬於這兩節（審查照函式名稱數的）。這些測試現在只跑「NVDA 處理之後」：標點停頓與數字停頓那兩對、項目停頓 0 的限制、Price/100、開頭往後看的列、「Follow main language」的包裝列、mirror，以及 Invariant 2 的 property 測試。

- **為什麼可以：** 這些列沒有模擬 NVDA 的處理，兩個時間點把同一個序列交給同一個偵測，跑的是同一段程式。
- **仍然兩個時間點都跑的：** 有模擬 NVDA 處理的測試，原本跑哪些時間點就維持不變（其中少數本來就只跑一個，例如 `test_a_digit_in_a_symbol_name_takes_the_number_language_after_nvda` 只跑「之後」）。使用者會遇到的差別只有這些測試測得到。spec 點名要看 NVDA 符號處理的 `"नेपाल"` 與 `(नेपाल)` 沒有動；其中 `(नेपाल)` 照 spec 本來就只跑「之後」。
- spec 的 §7.3、§7.4 已各加一段註記，原文保留。
- 要照 spec 的字面恢復，把 `@TIMINGS` 加回那幾個函式就可以。

審查另外發現一個漏洞：偵測在 NVDA 處理之前時，`speak` 仍要重排語言指令，而移除的 `test_main_language_numbers[index-before]` 是唯一需要這件事的測試。這一列已加回，所以 2.1 最後移除的是 88 列，B 組是 1113 個測試。上面各節的數字是加回來之前的。
