# Phase 68 測試清理第 5 輪：審查

日期：2026-12-30。對象：分支 `phase68-test-clean5`（`1ebb3362`），和 `master` `4b2a2cdf` 比。
差異只在 `tests/`：19 個測試檔，3483 → 3317 個測試。我只審查，沒有改任何程式或測試。

## 1. 結論

**涵蓋範圍沒有少。「抓得到的錯至少和以前一樣多」大部分成立，有兩處不成立，建議合併前補上。** 沒有 Critical。

- 兩處 Important 都很小：一處加一行，一處加一列或改一個序列。修法我在暫存副本試過。
- 兩處 Minor 建議各加回一列。
- 其餘的移除與合併，我讀過理由、留下來的測試和背後的程式，理由都成立。合併或改寫的測試沒有少掉斷言。
- 整套測試分三份同時跑：`1208 passed`、`910 passed`、`1198 passed, 1 skipped`，合計 3316 通過、1 個略過。
- 收集到的 id：消失 280 個、出現 114 個，和 `gone.txt`、`new.txt` 完全相同。
- 我自己寫了 89 種改壞，每一種在清理前、清理後的測試各跑一次（第 7 節）：
  - 76 種前後都抓到。
  - 4 種只有清理後抓到，就是 C 組補的四個測試。
  - 2 種前後都沒抓到，和 A 組的發現 F3 相同。
  - 7 種只有清理前抓到：3 種是 Important（I1 兩種、I2 一種），2 種是 Minor（M1、M2），2 種是我刻意對著被移除的列寫的，不像會真的發生（M5）。
  - 這 7 種都再用清理後的整套測試跑過，每一次都是 `3316 passed, 1 skipped`。

## 2. 發現

### Critical

沒有。

### Important

**I1. 首次安裝的測試：`two profiles` 列開始時，`base` 已經被上一列寫過**

- 位置：`tests/test_core_install.py:80-92`。
- 原因：`base` 是 parametrize 給的同一個 dict。測試把它直接交給設定（第 89 行），程式就把值寫進去。同一個 `base` 的下一列開始時，裡面已經有 `autoLanguageSwitching = False`。這時程式就算改經 NVDA 寫入，NVDA 看到值沒變就不寫（`ref/nvda/source/config/__init__.py:1363-1367`），設定檔不變，測試通過。
- 這個毛病清理前就有。但清理前每個 `base` 的第一列是 `no speech section`，那一列是乾淨的，抓得到。這一輪移除了前兩列，現在第一列是 `own value`，兩個 `two profiles` 列都落在上面的情況。
- 現在沒人發現的錯：設定檔沒有 speech 節，或沒有自己的值時，改經 `config.conf` 寫入（C41、C42）。結果是「關閉自動語言切換」寫進當時作用中的設定檔，一般組態沒有改。清理前各有 1 個、2 個測試失敗；清理後整套通過。
- 最單純的退化（一律經 NVDA 寫入，C44）仍然抓得到，4 列失敗。
- 修法：測試第一行加 `base, profiles = copy.deepcopy((base, profiles))`，和 `tests/test_global_switches.py:50` 的做法一樣。不必把移除的列加回來。暫存副本的結果：沒改壞時 `17 passed`；C41、C42 各由兩個 `two profiles` 列抓到。
- 我另外用一個小外掛跑整套測試，找會改動 parametrize 值的測試：只有這一個函式。

**I2. `speak` 重排語言指令這一步，在時間點「之前」已經沒有測試需要它**

- 位置：`tests/test_worldvoice_speak.py:499`（`MAIN_ROWS` 的 `index` 列）與 `:254`。
- 移除的 `test_main_language_numbers[index-before]` 是唯一需要這件事的測試。
- `:254` 的 `test_language_changes_lead_the_commands_they_follow_and_revert_to_the_default_voice` 名稱說它測重排，時間點也是「之前」。但它的序列一開頭就是索引，request builder 本來就會把開頭的索引帶到下一段。所以把重排整個拿掉（B24），它還是通過。這一點清理前就是這樣。
- 現在沒人發現的錯：`inject_langchange_reorder` 被移進「之後才偵測」的條件裡（B05，`addon/synthDrivers/WorldVoice/__init__.py:372-376`）。時間點是「之前」時，夾在兩個語音之間的索引會留在前一個語音的段落。清理前 1 個測試失敗；清理後整套通過。
- 影響不大，索引只是提早回報。但 B 組移除 89 列的前提是「兩個時間點走同一段程式」，而 `speak` 在偵測之後還有三步。換成語音（B09）和去掉重複（B25）仍有測試守著，只有重排沒有。
- 修法擇一，兩種都在暫存副本試過，B05 和 B24 都會讓它失敗：
  - (a) `index` 列再跑一次 `timing="before"`。
  - (b) 把 `:254` 的序列改成索引前面有另一個語音的文字，例如 `[WV("zh"), "中", index, WV("en"), "12"]`，預期索引和 `"12"` 在同一段。這樣測試也名實相符。

### Minor

**M1. 滑桿「到範圍盡頭不算編輯」只剩 rate 一列**

- 位置：`tests/test_role_panel_ui.py:326`。
- 沒人發現的錯：`_setParameter`（`addon/globalPlugins/WorldVoice/panels/role.py:392`）改成一律拿 `rate` 來比（C01）。音調、音量、語調的滑桿在盡頭按鍵會被算成編輯。清理前 3 列失敗，清理後通過。
- 要有人把 `getattr` 換成固定屬性才會發生，可能性不高。滑桿其他的錯（C02b、C03b、C07 到 C12）留下的測試都抓得到。
- 修法：加回一列不是 rate 的，例如 `inflection`。

**M2. 安全模式少了「開啟記錄」那一列**

- 位置：`tests/test_global_plugin_menu.py:217-220`。
- 留下的是記錄已開啟的那一列，指令會去關閉記錄。移除的是記錄未開啟的那一列，指令會去開啟記錄。現在兩列都被同一個裝飾器擋下，所以「走同一條路」的理由成立。
- 沒人發現的錯：檢查被搬進兩個分支，只留在「關閉」那一邊（C61）。安全模式下就能開啟記錄。清理前 1 列失敗，清理後通過。
- 這是安全界線，一列很便宜。修法：加回 `("switchLogRecord", False)`。

**M3. 偏離已核准的 spec，只在 B 組紀錄的表格裡提了一句**

- 見第 3 節。建議在 spec 加註，並在這一輪的摘要裡告訴使用者。

**M4. 兩個錯現在各只剩一個測試抓得到，建議加註解說明不能移除**

- 其他合成器的空白停頓沒有轉成一般停頓（B12）：只剩 `tests/test_pipeline_number_edge_properties.py:396` 的固定例子 `@example(["第 章"], …)`。這一行現在沒有註解。
- `speak` 完全不重排（B24）：只剩 `test_main_language_numbers[index]`（`tests/test_worldvoice_speak.py:499`）。

**M5. 兩種刻意寫的改壞，不需要處理**

- A23：關閉時不取消「還沒有段落」的建構中請求。只有移除的 `test_cancel_with_only_silent_commands_held_returns_false[*-shutdown]` 四列抓得到。這個錯要同時看 `_closed` 和「沒有段落」兩個條件，程式裡沒有這樣的分支。`test_cancel_during_build_returns_false` 仍然跑 `shutdown`。
- C20：把 `is_boolean` 換成自己寫的清單，而且剛好只有留下的六個字。測試用的 `is_boolean` 本來就是替身（`tests/nvda_stubs.py`），移除的六列測的是替身。用 `bool()`（C28）或只認 `"True"`（C21）仍然抓得到。

## 3. 偵測時間點的列（spec §7.3、§7.4）

`docs/superpowers/specs/2026-11-09-fix-leading-punctuation-language-design.md` §7.4 寫「The rows of §3, in both timings」，§7.3 的 Invariant 2 也寫「both timings」。B 組移除的 89 列裡，約 25 列是這份 spec 的測試。

**今天的程式沒有少測任何東西。**

- 時間點只在一個地方讀（`__init__.py:541`），只用在兩個閘門（`:372`、`:551`）。兩個閘門都呼叫同一個 `_detectLanguages`。
- 被移除的列都沒有模擬 NVDA 的處理。這時「之前」和「之後」是同一個序列、同一段偵測、同一段 `speak`。
- 我用基準第一輪每個測試的 coverage 資料重算：90 對裡，85 對只差兩個進入點的 7 條 arc，2 對完全相同，3 對是 property 測試，差別來自隨機例子。
- 使用者真正會遇到的差別，是 NVDA 在偵測和 `speak` 之間處理文字。這只有傳了 `nvda=` 的測試測得到，那些測試兩個時間點都還在：`test_numbers_reach_nvda_in_their_item_where_the_voice_stays`、`test_a_hyphen_after_a_word_stays_with_it`、`test_a_marked_line_through_nvda`、`test_a_digit_in_a_symbol_name_takes_the_number_language_after_nvda`。spec §7.4 點名要看 NVDA 符號處理的兩組（`"नेपाल"`、`(नेपाल)`）沒有動。
- 兩個進入點各自仍有測試：`test_driver_ui_hooks.py`（讀 uwv 與時間點、過濾器的順序）、`test_profile_voice_writes.py`（切換設定檔時兩個方向各偵測一次）、`test_speak_detects_nothing_unless_detection_runs_after_nvda`。

**對未來的錯，少的是一種：讓 `speak` 依時間點做不同事的錯。**

- 我寫了 11 種進入點的改壞（B01 到 B09、B24、B25），只有 B05 漏掉，就是 I2。補上 I2 之後，這一類我找不到漏掉的。

**形式上少的：spec 的字面要求。**

- 標點停頓與數字停頓那一對、項目停頓 0 的限制、Price/100、開頭往後看的列、「Follow main language」的包裝列、mirror，現在都只跑「之後」。

**我的建議：**

1. 接受這次移除。那些成對的列看起來像測了兩個時間點，其實沒有測到兩者真正不同的地方。
2. 補上 I2。
3. 這是改動使用者讀過並核准的測試要求，請明白告訴使用者，並在 spec §7.3、§7.4 加一句註記，指向 `tests/test_worldvoice_speak.py:442-445` 的規則。現在只有 B 組紀錄第 2 節的表格裡有一句，§7.3 沒有提。
4. 如果使用者要照 spec 的字面，把 `@TIMINGS` 加回那幾個函式就可以，約 25 列。我不認為有必要。

## 4. 該留下的

都留下了。

- `test_engines_on_nvda_releases.py`、`test_native_strategy_guards.py`、`test_hygiene_guards.py` 和設計第 3 節列的輔助模組都不在差異裡。
- `storage/test-clean4.md` 點名的七個 property 測試都還收集得到。
- 第 4 輪寫明「請不要再移除」的兩個測試還在：`test_scheduler_outcome_per_contract[END_INDEX-done_own]`、`test_same_source_late_events_do_not_finish_next_segment`。
- 第 4 輪因突變放回、現在仍在這個 repo 的測試，我逐一對過名稱，沒有一個在這一輪消失的 id 裡。
- 第 4 輪放回、這一輪移除的有三個：`test_a_synth_without_roles_gets_a_plain_space_pause`、`test_another_synth_gets_plain_breaks_at_the_cuts`、日誌的 `[INFO-True-True-writes1]` 列。Phase 67 之後已有別的測試抓得到同樣的錯（B11、B12、B15、B16、B21 到 B23），符合設計第 3 節的條件。
- `test_no_workspace_folder_replaces_an_engine_of_worldvoices_own[SAPI5]` 已加回，C33 只有它抓得到。

## 5. C 組補的四個測試

四個都對，也都會因為它說的那個錯而失敗。清理前這四種錯都沒有測試抓到。

| 缺口 | 測試 | 改壞 | 清理後 |
|---|---|---|---|
| 首次安裝、沒有設定檔時要經 NVDA 寫入 | `test_a_first_install_without_a_profile_survives_nvdas_next_write` | C40 | 失敗 |
| 清單不是 UTF-8 也算損壞 | `test_a_list_that_is_no_text_is_damaged_too` | C50 | 失敗 |
| `_write_list` 的 `file.flush()` | `test_only_the_list_is_flushed_and_it_appears_complete` | C51 | 失敗 |
| `_in_package` 的 `outer == inner` | `test_an_earlier_import_goes_when_the_new_one_covers_it[first11-second11-left11]` | C52 | 失敗 |

- 第一個測試的前提我對過 NVDA 的原始碼：NVDA 記得某一節不存在時，下一次寫入會放一個空的節蓋掉它（`ref/nvda/source/config/__init__.py:1455-1460`）。測試用的設定是 NVDA 自己的 `AggregatedSection`（`tests/nvda_profiles.py`）。
- C50 失敗的原因是對的：訊息變成「could not be put in place: UnicodeDecodeError」。

## 6. 作者的發現

| 發現 | 要處理嗎 | 說明 |
|---|---|---|
| A-F1 `test_onecore_names_only_settings_nvdas_driver_has` 比的是寫死的清單 | 不必；可以改名 | NVDA 那邊的清單依功能每個實例不同（`ref/nvda/source/synthDrivers/oneCore.py:224-239`），不能直接比相等。改個名稱就名實相符。 |
| A-F2 `admit_producer` 沒人走到的防護 | 不必 | 程式的註解已寫明今天不會成立。 |
| A-F3 `_closed` 的兩個檢查沒有測試需要 | 這一輪不必 | 我的 A21、A22 結果相同，清理前後都沒有測試失敗。它們只在 `shutdown` 設了 `_closed`、還沒呼叫 `cancel` 的那一瞬間有差別（`runtime/scheduler.py:506-510`）。 |
| A-F4 `_discard_operation_locked` 的 arc 時有時無 | **要決定** | 不是這一輪造成的。但使用者的條件是涵蓋範圍不變，這條 arc 會讓每次比對都可能出現假的「少一條」。建議另開一項：寫一個一定走到它的測試，或在比對工具裡把它列為已知不穩定。 |
| B-1 `pipeline/sequence.py:17-18` 的註解過時 | 小事 | 下次改到這個檔案時順手改。這一輪不動 `addon/` 是對的。 |
| B-2 `unicodeScripts/lookup.py:10-11` 到不了 | 不必 | 兩行防護，資料從 0 開始才到不了。 |
| B-3 三個測試檔的註解引用不存在的 spec | **要處理（小）** | 我確認兩個工作目錄的 `docs/superpowers/specs/` 都沒有 `2026-12-29-phase62-core-engine-fixes-design.md`。所有分支的 git 歷史裡也沒有這個檔名。請問使用者這份 spec 還在不在；不在就把三處註解改成直接寫出規則。行號：`tests/test_legacy_speech_commands.py:166`、`tests/test_engine_discovery.py:290`、`tests/test_runtime_request_builder.py:348`（B 組紀錄寫的 437 是清理前的行號）。 |
| B-4 Phase 67 審查紀錄的一句話過時 | 不必 | 我的 B12 證實現在是固定例子抓到。見 M4。 |
| C 四個沒補的小缺口 | 這一輪不必 | 最便宜的是 `PRE_RENAME_CONTRACT_NAMES` 的 `destroy_core`、`update_settings`：打錯字時，舊外掛不會被略過並提示。其餘三項只影響對話框外觀或測試工具。 |
| C `panels/role.py:291-292` 到不了 | 不必 | 防護，正常使用到不了。 |

作者沒有列、我另外發現的兩個「名稱說的比做的多」：I1 的 `two profiles` 列，和 I2 的 `:254`。

## 7. 我的改壞清單

- 每一種改壞放進兩份暫存副本的 `addon/`：一份帶清理前的測試，一份帶清理後的測試。兩份的 `addon/` 相同。
- 跑之前，兩份乾淨的副本都先整套跑過：清理前 `3482 passed, 1 skipped`，清理後 `3316 passed, 1 skipped`。
- 每一種只跑相關的測試檔。括號裡是失敗的測試數。「已移除或改名」包含只是 id 變了的測試。
- Hypothesis 用固定種子的 `mutmut` 設定。

| 編號 | 改壞的地方 | 清理前 | 清理後 |
|---|---|---|---|
| A01 | 排程器：引擎失敗後不停止播放 | 抓到（2），其中 2 個已移除或改名 | 抓到（2） |
| A02 | 排程器：失敗後不取消同一請求剩下的段落 | 抓到（2），其中 2 個已移除或改名 | 抓到（2） |
| A03 | 排程器：失敗的請求每一段都回報一次「說完」 | 抓到（9），其中 4 個已移除或改名 | 抓到（7） |
| A04 | 排程器：失敗的請求不回報「說完」 | 抓到（10），其中 4 個已移除或改名 | 抓到（8） |
| A05 | 排程器：失敗後停止播放兩次 | 抓到（2），其中 2 個已移除或改名 | 抓到（2） |
| A06 | 排程器：speak 失敗後還回報索引 | 抓到（4），其中 1 個已移除或改名 | 抓到（4） |
| A10 | request builder：不能播放的語音，它的停頓還是送出 | 抓到（6），其中 2 個已移除或改名 | 抓到（4） |
| A11 | request builder：沒給 is_silent 時把非文字都當成不出聲 | 抓到（3），其中 1 個已移除或改名 | 抓到（2） |
| A12 | request builder：不能播放的語音，它的文字跑到下一段 | 抓到（3） | 抓到（3） |
| A13 | request builder：沒有文字的段落被丟掉 | 抓到（10），其中 1 個已移除或改名 | 抓到（9） |
| A14 | request builder：請求沒有送出 | 抓到（17），其中 6 個已移除或改名 | 抓到（11） |
| A15 | request builder：請求送出兩次 | 抓到（15），其中 6 個已移除或改名 | 抓到（9） |
| A16 | request builder：再選同一個語音時不結束段落 | 抓到（2） | 抓到（2） |
| A18 | request builder：一個語音不能播放，下一個語音也不播放 | 抓到（7），其中 2 個已移除或改名 | 抓到（5） |
| A20 | 排程器：shutdown 不取消任何請求 | 抓到（測試卡住） | 抓到（測試卡住） |
| A21 | 排程器：關閉後 append 不再被 `_closed` 擋下 | **沒抓到** | **沒抓到** |
| A22 | 排程器：關閉後 submit 不再被 `_closed` 擋下 | **沒抓到** | **沒抓到** |
| A23 | 排程器：關閉時不取消還沒有段落的建構中請求 | 抓到（4），其中 4 個已移除或改名 | **沒抓到** |
| A30 | LeasedPlayer：stop 直接讀 `error.winerror`（一般 OSError 沒有） | 抓到（3），其中 1 個已移除或改名 | 抓到（2） |
| A31 | LeasedPlayer：stop 失敗時不記下控制錯誤 | 抓到（7），其中 1 個已移除或改名 | 抓到（6） |
| B01 | `_detectBeforeNvda` 直接呼叫偵測器，不經過數字語言 | 抓到（38），其中 26 個已移除或改名 | 抓到（12） |
| B02 | speak 在兩種時間點都偵測 | 抓到（6） | 抓到（6） |
| B03 | `_detectBeforeNvda` 在兩種時間點都偵測 | 抓到（14） | 抓到（14） |
| B04 | `_detectBeforeNvda` 不看 uwv | 抓到（2） | 抓到（2） |
| B05 | speak 只在「之後」才重排語言指令 | 抓到（1），其中 1 個已移除或改名 | **沒抓到** |
| B06 | `_detectBeforeNvda` 用通用 context 偵測 | 抓到（38），其中 26 個已移除或改名 | 抓到（12） |
| B07 | 偵測用的 context 隨時間點不同 | 抓到（32），其中 26 個已移除或改名 | 抓到（6） |
| B08 | `_detectBeforeNvda` 從不偵測 | 抓到（78），其中 64 個已移除或改名 | 抓到（14） |
| B09 | speak 只在「之後」才把語言指令換成語音 | 抓到（84），其中 75 個已移除或改名 | 抓到（9） |
| B10 | 其他合成器：每個階段之後都轉成一般停頓 | 抓到（7），其中 2 個已移除或改名 | 抓到（5） |
| B11 | 其他合成器：分段停頓沒有轉成一般停頓 | 抓到（3），其中 1 個已移除或改名 | 抓到（2） |
| B12 | 其他合成器：空白停頓沒有轉成一般停頓 | 抓到（2），其中 1 個已移除或改名 | 抓到（1） |
| B13 | 其他合成器：項目邊緣的數字停頓沒有轉成一般停頓 | 抓到（2），其中 1 個已移除或改名 | 抓到（2） |
| B14 | 其他合成器：標點停頓沒有轉成一般停頓 | 抓到（2） | 抓到（2） |
| B15 | 分段停頓只給 WorldVoice | 抓到（10），其中 1 個已移除或改名 | 抓到（9） |
| B16 | 空白停頓只給 WorldVoice | 抓到（16），其中 1 個已移除或改名 | 抓到（15） |
| B17 | 標點停頓只給 WorldVoice | 抓到（49），其中 2 個已移除或改名 | 抓到（47） |
| B18 | 其他合成器收到 WorldVoice 的語言指令 | 抓到（1），其中 1 個已移除或改名 | 抓到（1） |
| B19 | 其他合成器的數字被包成數字語言 | 抓到（35） | 抓到（35） |
| B20 | 一般停頓的時間變成 0 | 抓到（18），其中 9 個已移除或改名 | 抓到（11） |
| B21 | 記錄開啟時每個階段跑兩次 | 抓到（3），其中 2 個已移除或改名 | 抓到（2） |
| B22 | 記錄開啟時階段回傳輸入 | 抓到（4），其中 2 個已移除或改名 | 抓到（3） |
| B23 | 記錄要到 DEBUG 等級才寫 | 抓到（8），其中 1 個已移除或改名 | 抓到（7） |
| B24 | speak 完全不重排語言指令 | 抓到（2），其中 2 個已移除或改名 | 抓到（1） |
| B25 | speak 只在「之後」才去掉重複的語言指令 | 抓到（1） | 抓到（1） |
| B26 | 其他合成器：數字邊緣停頓沒有轉成一般停頓 | 抓到（9），其中 5 個已移除或改名 | 抓到（6） |
| B27 | 其他合成器：項目內的標點停頓沒有轉成一般停頓 | 抓到（5），其中 2 個已移除或改名 | 抓到（3） |
| B28 | 其他合成器：數字之間的停頓沒有轉成一般停頓 | 抓到（9） | 抓到（9） |
| C01 | 角色面板：範圍盡頭的判斷每個滑桿都拿 rate 來比 | 抓到（3），其中 3 個已移除或改名 | **沒抓到** |
| C02a | 角色面板：`onVariantChange` 沒有裝飾器 | 抓到（4），其中 2 個已移除或改名 | 抓到（2） |
| C02b | 角色面板：`onSliderMoved` 沒有裝飾器 | 抓到（18），其中 14 個已移除或改名 | 抓到（4） |
| C02c | 角色面板：`onKeepParameterConsistentChange` 沒有裝飾器 | 抓到（4），其中 2 個已移除或改名 | 抓到（2） |
| C02d | 角色面板：`onRateBoostChange` 沒有裝飾器 | 抓到（4），其中 2 個已移除或改名 | 抓到（2） |
| C02e | 角色面板：`onKeepEngineConsistentChange` 沒有裝飾器 | 抓到（4），其中 2 個已移除或改名 | 抓到（2） |
| C02f | 角色面板：`onKeepVoiceConsistentChange` 沒有裝飾器 | 抓到（4），其中 2 個已移除或改名 | 抓到（2） |
| C03a | 角色面板：變體的處理函式標成 `navigates=True` | 抓到（1） | 抓到（1） |
| C03b | 角色面板：滑桿的處理函式標成 `navigates=True` | 抓到（4），其中 3 個已移除或改名 | 抓到（1） |
| C03c | 角色面板：rateBoost 的處理函式標成 `navigates=True` | 抓到（1） | 抓到（1） |
| C05 | 角色面板：換成別的合成器時，訊息不提未儲存的變更 | 抓到（12），其中 9 個已移除或改名 | 抓到（3） |
| C06 | 角色面板：只有瀏覽的處理函式才檢查 WorldVoice 是否還在 | 抓到（31），其中 21 個已移除或改名 | 抓到（10） |
| C07 | 角色面板：移動滑桿不把面板標成已編輯 | 抓到（24），其中 13 個已移除或改名 | 抓到（11） |
| C08 | 角色面板：移動滑桿設定參數兩次 | 抓到（11），其中 8 個已移除或改名 | 抓到（4） |
| C09 | 角色面板：四個滑桿都送出最後一個參數（lambda 晚綁定） | 抓到（30），其中 17 個已移除或改名 | 抓到（14） |
| C10 | 角色面板：只有 rate 滑桿用 NVDA 的翻頁步距 | 抓到（4），其中 3 個已移除或改名 | 抓到（1） |
| C11 | 角色面板：按鍵沒有改變數值也算編輯 | 抓到（4），其中 4 個已移除或改名 | 抓到（1） |
| C12 | 角色面板：滑桿的處理函式一律讀 rate 滑桿 | 抓到（7），其中 6 個已移除或改名 | 抓到（1） |
| C20 | 全域開關：自己寫一份只有六個字的布林清單 | 抓到（6），其中 6 個已移除或改名 | **沒抓到** |
| C21 | 全域開關：只有文字 "True" 算開 | 抓到（6），其中 3 個已移除或改名 | 抓到（3） |
| C22 | 全域開關：設定檔沒有這一節時改經 NVDA 寫入 | 抓到（6），其中 4 個已移除或改名 | 抓到（3） |
| C23 | 全域開關：有設定檔時儲存會清空這一節 | 抓到（5），其中 2 個已移除或改名 | 抓到（4） |
| C24 | 全域開關：一般組態沒有 WorldVoice 節時改經 NVDA 寫入 | 抓到（5），其中 2 個已移除或改名 | 抓到（4） |
| C25 | 全域開關：一般組態沒有這一節時改經 NVDA 寫入 | 抓到（7），其中 4 個已移除或改名 | 抓到（5） |
| C26 | 引擎面板：重設後仍和先前顯示的內容比較 | 抓到（4） | 抓到（4） |
| C27 | 全域開關：經 NVDA 寫入時沿用第一次拿到的節（重設後是舊的） | 抓到（2） | 抓到（2） |
| C28 | 全域開關：用 `bool()` 讀儲存的值 | 抓到（17），其中 3 個已移除或改名 | 抓到（14） |
| C30 | discovery：版本比較把位數較多的當成較新 | 抓到（4），其中 2 個已移除或改名 | 抓到（2） |
| C31 | discovery：版本只比第二位以後 | 抓到（4），其中 1 個已移除或改名 | 抓到（3） |
| C33 | discovery：workspace 的資料夾可以取代 SAPI5 | 抓到（1） | 抓到（1） |
| C40 | 首次安裝：一律直接寫進一般組態（缺口測試 1） | **沒抓到** | 抓到（1） |
| C41 | 首次安裝：最上層設定檔沒有 speech 節時改經 NVDA 寫入 | 抓到（1），其中 1 個已移除或改名 | **沒抓到** |
| C42 | 首次安裝：設定檔沒有自己的值時改經 NVDA 寫入 | 抓到（2），其中 2 個已移除或改名 | **沒抓到** |
| C43 | 首次安裝：有設定檔時換掉一般組態的整個 speech 節 | 抓到（1），其中 1 個已移除或改名 | 抓到（1） |
| C44 | 首次安裝：一律經 NVDA 寫入（修正前的寫法） | 抓到（8），其中 4 個已移除或改名 | 抓到（4） |
| C50 | 匯入：清單不是 UTF-8 時不算損壞（缺口測試 2） | **沒抓到** | 抓到（1） |
| C51 | 匯入：`_write_list` 少了 `file.flush()`（缺口測試 3） | **沒抓到** | 抓到（1） |
| C52 | 匯入：`_in_package` 少了 `outer == inner`（缺口測試 4） | **沒抓到** | 抓到（1） |
| C60 | 外掛：記錄指令在安全模式不被擋下 | 抓到（2），其中 1 個已移除或改名 | 抓到（1） |
| C61 | 外掛：安全模式只擋「關閉記錄」，不擋「開啟記錄」 | 抓到（1），其中 1 個已移除或改名 | **沒抓到** |
| C62 | 外掛：重設組態後不重新同步 | 抓到（3），其中 2 個已移除或改名 | 抓到（2） |

補充：

- A20 在兩邊都讓測試卡到時限，算抓到。
- 清理後只靠 property 測試抓到的只有 B12，而且是它的固定例子，不是隨機例子。
- 最大的幾項移除：
  - `test_worldvoice_speak.py` 的 `before` 列：B01 到 B09、B24、B25，只漏 B05。
  - request builder 的舊例子：A10 到 A18 全抓到，每一種都有固定的測試抓到，不只靠 property。
  - 合併後的排程器失敗測試：A01 到 A06 全抓到。它有兩個舊測試全部的斷言。
  - 角色面板的滑桿表與「別的合成器」表：C01 到 C12，只漏 C01。
  - 全域開關的列：C20 到 C28，只漏刻意寫的 C20。

## 8. 沒有驗證的

- Windows 上沒有跑任何東西。略過的那 1 個測試需要 Windows。
- 引擎套件的測試沒有跑。這一輪沒有改任何輔助模組。
- `prek run --all-files` 沒有另外跑。
- 改壞是抽樣，共 89 種手寫的。三組作者的自動突變我沒有重跑。
- 整體的 arc 比對（13,295 條）我沒有重算，只重算了 `test_worldvoice_speak.py` 那些成對的列。
- 找「會改動 parametrize 值」的外掛只比對印出來不含記憶體位址的值，含指令物件的序列沒有比。
- A21、A22 只跑了 5 個 runtime 測試檔，沒有跑整套。
- 第 3 節建議 4 的「約 25 列」是我照函式名稱數的，沒有逐列對 spec。

## 修正記錄

日期：2026-12-30。每一項都先對照程式確認。產品程式沒有改。

| 項目 | 處理 | commit |
|---|---|---|
| I1 | 照建議：測試一開始先複製 `base` 和 `profiles` | `deea169e` |
| I2 | (a)、(b) 都做。`index` 列在時間點「之前」也跑（`[index-before]`）。`:254` 的測試多了一個索引，放在前一個語音的文字和語言指令之間；原來的索引和斷言都保留 | `e75fc545` |
| M1 | 加回一列 `inflection` | `1e977722` |
| M2 | 加回 `("switchLogRecord", False)` | `b73b72e3` |
| M3 | B 組紀錄加第 7 節，寫明偏離已核准的 spec；spec §7.3、§7.4 各加一段註記，原文保留 | `1f782e74` |
| M4 | 兩處加註解。補上 I2 之後，`speak` 完全不重排（B24）已有三個測試抓到。`index` 列現在獨自守住的是另一個錯（下表的 X1），註解寫的是這一個 | `6ee4853c` |
| M5，A23 | 加回一列 `[end-shutdown]` | `517b54dd` |
| M5，C20 | 加回一列 `"yes"` | `63866cdc` |

第 6 節 B-3 那三處註解沒有改：使用者知道那份 spec 放在別的地方。

**改壞的結果。** 在新的暫存副本一次放一個，跑相關的整個測試檔。沒有改壞時先跑一次：`1150 passed`。

| 編號 | 修正後失敗的測試 |
|---|---|
| B05 | 2 個：`test_language_changes_lead_the_commands_they_follow_and_revert_to_the_default_voice`、`test_main_language_numbers[index-before]` |
| B24 | 3 個：上面兩個，加 `test_main_language_numbers[index]` |
| X1（新）：`speak` 只在時間點「之前」才重排 | 1 個：`test_main_language_numbers[index]` |
| C41 | 2 個：首次安裝的兩個 `two profiles` 列 |
| C42 | 2 個：同上 |
| C01 | 1 個：`test_a_key_at_the_end_of_the_range_edits_nothing[inflection]` |
| C61 | 1 個：`test_secure_mode_blocks_the_scripts[switchLogRecord-False]` |
| A23 | 1 個：`test_cancel_with_only_silent_commands_held_returns_false[end-shutdown]` |
| C20 | 1 個：`test_a_switch_is_read_as_nvda_reads_a_boolean[yes-True]` |
| B12 | 1 個：`test_property_another_synth_pauses_where_worldvoice_does` |

這一輪審查列出「只有清理前抓到」的 7 種，現在都抓得到。

**修正後的檢查**（`1f782e74`；之後只加了這份記錄和設計第 6 節的數字）：

- 收集到 3322 個測試，比審查時多 5 個。A 組 1132、B 組 1113、C 組 1077。
- 整套測試分三份同時跑：`1211 passed`、`911 passed`、`1199 passed, 1 skipped`，合計 3321 通過、1 個略過。
- arc 比對：`stable base arcs: 13295 lost: 2`。少的兩條是 `_segmentLifecycle.py` 的 `(163, 164)` 和 `(164, -162)`，也就是 `_discard_operation_locked` 那個看執行緒時機的提早返回（第 6 節 A-F4）。同樣的整套測試再跑一輪，結果相同，還是少這兩條。接著單獨跑一次 `tests/test_espeak_segment_drain.py` 並加進第二輪的資料，就走到了：`stable base arcs: 13295 lost: 0`。這個檔案和 `addon/` 在這個分支都沒有改過。

**複查修正之後**（Opus 5.6 xhigh）：I2 和 M1 到 M5 確認修好，I1 還有一個漏洞。

| 項目 | 處理 | commit |
|---|---|---|
| Important：沒有一列是「啟用的設定檔沒有 `speech` 這一節」。三種改壞清理前抓得到，修正後仍抓不到 | 加回 `no speech section`，兩種一般組態各一列。C41、C42 各有 4 列失敗，複查的三種改壞各有 2 列失敗 | `2089099e` |
| Minor：偵測關閉時 `speak` 不重排，沒有測試抓得到（清理前也一樣） | 新增 `test_an_index_moves_behind_a_language_change_of_the_document_without_detection`，確認會失敗 | `c8ecb775` |
| Minor：「模擬 NVDA 處理的測試兩個時間點都跑」說得太廣 | 改成「維持原本的時間點」 | 這份紀錄的 commit |

上面的 commit 編號已改成接到最新 `master` 之後的編號。
