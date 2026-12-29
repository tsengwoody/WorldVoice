# Review：phase63-settings-ui（設定介面，最終 review）

日期：2026-12-29。分支：`phase63-settings-ui`（worktree `/workspace/WorldVoice-phase63`，`master` `eabfcb6e` → `5979af91`，28 個 commit：9 個 `feat:`、6 個 `fix:`、4 個 `refactor:`、4 個 `test:`、5 個 `docs:`；55 個檔案，+2867／−728）。
審閱者：Fable 5.2（唯讀，只新增本檔）。流程：一般流程的最終 review（`DEVELOPMENT_WORKFLOW.md` §3.3）。環境是 Linux，沒有真正的 wx、NVDA 與 Windows；同時最多 3 個測試行程。

依據：

- spec `docs/superpowers/specs/2026-12-29-phase63-settings-ui-design.md`（使用者決定 U1–U4、預設決定 D1–D10、§14 手動檢查 1–14）；plan `docs/superpowers/plans/2026-12-29-phase63-settings-ui.md`（Review Focus 1–5）；進度帳本 `.superpowers/sdd/2026-12-29-phase63-settings-ui/progress.md`（11 行 `Ruling:`）與旁邊的 `batchA-review.md`、`batchB-review.md`；NVDA 原始碼 `ref/nvda`（`84756356c`）與最舊支援版本的 tag `release-2024.1`。
- 批次 A（任務 1–5）與批次 B（任務 6–10）已經有階段 review（都是 0 Critical、0 Important）。批次 C（任務 11–15）與 `efdda1c8` 之後的修正（`58a17134`、`34e1e597`）沒有人審過，是這次的重點；另外看各部分在對話框開著時怎麼互相影響。
- 行號以 `5979af91` 為準：`G:` = `addon/globalPlugins/WorldVoice/`，`W:` = `addon/synthDrivers/WorldVoice/`，`N:` = `ref/nvda/source/`（`84756356c`）；「2024.1」指 `release-2024.1` 的同一個檔案。
- 實作者的報告只當作說法。下面每一項都註明是「執行」還是「閱讀」得到的。

## 結論

**可以 merge。** Critical 0、Important 0、Minor 5（F1–F5）。五項都不會讓語音停止，也不會遺失或改掉使用者的設定。

- **批次 C 的四個修正都正確，而且各有會失敗的測試。** 在 scratch 複本把每個任務的產品檔改回修改前，對應的測試都失敗（共 23 個失敗）。
- **測試可信，有一個小缺口。** 我自己做了 64 個突變，抓到 59 個。存活的 5 個之中，3 個在真正的 NVDA 裡結果相同（見「審閱者自行驗證的項目」之後的說明），2 個是同一個測試缺口（F5）。
- **數字和預期相同。** 完整測試 `TOTAL {'passed': 3327, 'skipped': 1}`；引擎測試 743 passed；prek、`msgfmt --check`、受保護路徑、`git diff --check` 都乾淨。
- **NVDA 2024.1 沒有發現產品上的差別。** 用 2024.1 的原始碼跑設定介面的測試，失敗的 11 個都是釘在目前 NVDA 文字上的守門測試，或是依賴 NVDA 2025.1 才有的行為的期望值；其中 2 個在 `master` 上同樣失敗。
- **找到一個新的交互作用（F1）：** 同一次「確定」裡同時匯出日誌並要求重新啟動時，重新啟動會被 NVDA 拒絕，而且沒有提示。情況少見，`master` 上這個組合也是壞的（壞法不同），所以列為 Minor。
- **最大的未驗證部分仍然是真正 NVDA 裡的按鍵方向、焦點與朗讀。** 見「Windows 檢查清單」。

建議：F4 是改兩處文字，F5 是把一個測試裡的三個字換掉，merge 前順手改掉。F1–F3 由 coordinator 或使用者決定現在修還是記入後續；要修的話都是小修加一個測試（§3.4）。

## Critical

無。

## Important

無。

## Minor

### F1. 同一次「確定」同時匯出日誌與重新啟動時，重新啟動被 NVDA 拒絕，而且沒有提示（`G:pipelineLog.py:56`、`G:panels/log.py:84-85`、`G:panels/engine.py:110-115`）

閱讀（追蹤 NVDA 目前與 2024.1 的原始碼）；沒有執行，因為需要真正的 wx 事件迴圈。

情境：語音流程日誌原本是開的。使用者開啟設定，在「日誌紀錄」取消勾選啟用，在「語音引擎」多勾一個語音引擎，按「確定」。先被問「要重新啟動嗎」，答「是」；再被問「要匯出日誌嗎」，答「是」。

接下來的順序：

1. 「日誌紀錄」的 `onSave` 用 `wx.CallAfter` 排定匯出（`G:panels/log.py:85`）。
2. 「語音引擎」的 `postSave` 儲存組態，並把 `core.restart` 放進 NVDA 的事件佇列（`G:panels/engine.py:114-115`）。佇列由 10 毫秒後的計時器處理（`N:core.py:996-1013`）。
3. 對話框關閉後，wx 先執行匯出：檔案對話框以 `displayDialogAsModal` 顯示（`G:pipelineLog.py:56`）。NVDA 把它算成「開啟中的詢問」（`N:gui/message.py:77`；2024.1 `gui/message.py:39` 之後的計數）。
4. 計時器在檔案對話框的迴圈裡觸發，執行 `core.restart`。`triggerNVDAExit` 看到有開啟中的詢問就拒絕（`N:core.py:492-500`，2024.1 `core.py:401-405`），只在 NVDA 的 log 寫下「NVDA cannot exit safely, ensure open dialogs are closed」與「NVDA already in process of exiting, this indicates a logic error.」。

結果：日誌正常匯出，但 NVDA 沒有重新啟動，也沒有任何訊息或朗讀。語音引擎的開關已經存好，`_restart` 也已經清掉，之後再按「確定」不會再問。使用者以為已經重新啟動，新的語音引擎卻要等到手動重新啟動才會載入。

和 `master` 比較：`master` 的檔案對話框直接呼叫 `ShowModal()`，NVDA 不知道它開著，所以重新啟動會在檔案對話框還開著時進行，匯出被打斷。這個組合在 `master` 上也是壞的，只是壞的是另一半；這個分支的任務 13 讓 NVDA 知道對話框開著，結果變成重新啟動被擋下。所以不算單純的退步，但是現在是「答了是卻沒有發生，也沒有說」。

**建議修法（擇一）：**

- 「語音引擎」面板放進佇列的函式改成：`gui.message.isModalMessageBoxActive()` 為真時用 `wx.CallLater` 稍後再試，否則才呼叫 `core.restart()`。2024.1 也有這個函式（`gui/message.py:19`）。測試：讓它先回傳真再回傳假，斷言只重新啟動一次，而且是在回傳假之後。這個做法不受面板順序影響，我建議這個。
- 或者「日誌紀錄」的 `onSave` 直接匯出，不用 `wx.CallAfter`，讓匯出的對話框在任何 `postSave` 之前就關閉。這會改變檔案對話框出現的時機（設定對話框還開著），要在 Windows 上確認焦點。
- 或者不改，把這個組合列進 Windows 檢查清單（下面第 7 項）。

### F2. 儲存的「語言偵測時間點」是 WorldVoice 不認得的值時，面板顯示的和實際的行為不同，而且按「確定」不再修復（`G:panels/detection.py:86-91`、`:154`；`W:__init__.py:375`、`:561`）

執行（在分支與 `master` 的 scratch 複本各跑一次探測）加閱讀。

情境：組態裡的 `detectLanguageTiming` 是 `before`、`after` 以外的值，例如手動編輯 `nvda.ini`，或以後的版本存了新的值之後又換回這一版。這時：

- 實際行為：朗讀路徑只在值等於 `after` 時偵測（`W:__init__.py:375`），過濾器只在值等於 `before` 時註冊（`W:__init__.py:561`），所以**完全不偵測語言**。
- 面板：找不到這個值就選第 0 項（`G:panels/detection.py:89-90`），顯示「在 NVDA 處理語音指令前」。

使用者開啟面板，看到一個正常的選項，按「確定」。`master` 會把顯示的值寫回去（探測：存檔後是 `before`），偵測恢復。分支只寫使用者動過的選項（`G:panels/detection.py:154`），所以什麼都不寫（探測：存檔後仍是 `later`），偵測繼續停著。要修復必須先改選另一個時間點再存（探測：存成 `after`）；想要「之前」還得再改回來存一次。

這是 spec §11 寫明的決定（「With this design neither is touched unless the user changes the choice」），測試 `tests/test_unicode_panel.py:138-147` 也釘住了。對「共用字元」的模式沒有問題：不認得的模式在執行時和面板上都當成 follow（`W:languageDetection/settings.py:118-121`）。時間點不一樣，執行時和面板各走各的。情況很少見，所以是 Minor；D7 是使用者還沒有確認的預設，請一起決定。

**建議修法（擇一）：**

- 儲存的時間點不在清單裡時，`_shown` 裡的時間點記成 `None`，下一次存檔就會寫入顯示的那一項（`G:panels/detection.py:89-91` 加一行；上面那個測試的參數拆成「模式維持」與「時間點修復」兩種）。其他選項不受影響。我建議這個。
- 或者讓 `DetectionSettingsService.get` 把不認得的時間點讀成預設的 `after`（和模式的做法一致），面板也跟著顯示「之後」。
- 或者維持現狀。

### F3. 日誌的三個詢問框仍然把 `gui.mainFrame` 當成 parent 傳入（`G:pipelineLog.py:85`、`:99`、`:115`；說明在 `:43-44`）

閱讀。不是這個分支造成的：這三個呼叫和 `master` 相同，spec §12.1 也只包含匯出。

任務 13 新寫的說明是「NVDA 只在對話框沒有 parent 時才把自己帶到前景，並在結束後把焦點還回去，所以都不給 parent」（`G:pipelineLog.py:43-44`）。同一個檔案裡的三個詢問框卻還傳 `gui.mainFrame`：

- 啟用前的確認 `confirmEnable`（`:85`）與停用後的「要匯出嗎」`askExport`（`:99`）：從指令呼叫時（`G:__init__.py:189-209`），焦點在別的程式。
- 啟動時的「要關閉日誌嗎」`askDisableOnStart`（`:115`）。

在 NVDA 2024.1 到 2024.4，`gui.messageBox` 有 parent 時不呼叫 `prePopup` 與 `postPopup`（2024.1 `gui/message.py:107`、`:115`；2024.4 相同）。所以這三個詢問框不會先把 NVDA 帶到前景，關閉後也不會回到原本的視窗。NVDA 2025.1 起有沒有 parent 都一樣（`N:gui/message.py:137` 一律傳 `parent or gui.mainFrame`）。實際上會不會跳不到前景，這裡看不出來，要在 2024.x 上試。

**建議修法：** 三個呼叫都拿掉第四個參數，和匯出的兩個訊息一致；`tests/test_pipeline_log.py:96` 的 `test_prompts_map_answers` 跟著改。或者先列進 Windows 檢查清單（第 17 項），在 2024.x 上有問題再改。

### F4. 更新說明的兩處文字（`addon/doc/zh_TW/readme.md:129`、`:131`）

閱讀。

- `:129`「語音引擎與日誌面板一律顯示一般組態」：面板在介面上叫「日誌紀錄」（zh_TW 目錄的 `Log Record`）。建議改成「語音引擎面板與日誌紀錄面板一律顯示一般組態」，使用者才對得上類別清單裡的名稱。`:128` 的標題「語音引擎與日誌的開關」講的是開關，不用改。
- `:131`「還沒有選擇語音的地區以前固定顯示英文「no-select」」：「地區以前」連在一起會讀錯。建議加逗號：「還沒有選擇語音的地區，以前固定顯示英文「no-select」，現在……」。

其餘四條我逐句對過程式：按鍵方向、哪些開關改成全域與要使用者做什麼、試聽參數的三種情況、Unicode 偵測面板的兩個改變，都和實際行為一致。NVDA 的用語（一般組態、組態設定檔、音訊輸出裝置、向上鍵、套用、確定）和 NVDA 自己的 zh_TW 目錄相同。spec §13 的六條文字和 readme 完全相同（執行比對）。

### F5. 測試缺口：Review Focus 3 指名的測試沒有「移回編輯開始時的值」（`tests/test_role_panel.py:138-148`，夾具 `:103`）

執行。

Review Focus 3 的情況是「滑桿移開再移回原本的值，其他語音兩步都跟著，面板仍然算編輯過」。`test_moving_a_slider_back_reaches_every_voice` 把速度移開，再移回 `before`。但是夾具 `real_panel` 在同一個編輯裡已經先把速度移到 80（`tests/test_role_panel.py:103`），所以 `before` 是 80，而編輯開始時的值（還原的基準）是 50。測試沒有走到「移回編輯開始時的值」這一步，而這一步最容易寫錯：把「和原本一樣」當成「沒有變更」。

我在 `G:panels/role.py:392-393` 做了兩個這樣的突變。用真正的 presenter 與 store 的測試（`tests/test_role_panel.py`、`tests/test_profile_voice_writes.py`，共 50 個）全部通過：

- **移回編輯開始時的值就不套用。** 使用者把 50 移到 57 再移回 50；「保持參數一致」開著時，每個語音都停在 57，滑桿卻顯示 50。
- **移回編輯開始時的值就不算編輯過。** `_edited` 變回假，之後 WorldVoice 重新載入時不會提醒變更可能遺失。

`tests/test_role_panel_ui.py` 用的是假的 presenter，沒有還原的基準，表達不了這兩個突變。另一種寫錯的方式「和面板上次顯示的值相同就不算變更」，這個測試抓得到（1 failed）。產品程式是對的：`G:panels/role.py:392` 比的是語音現在的值。

**建議修法：** 把這個測試裡的三個 `rate` 換成夾具沒有動過的 `pitch`，`before` 就會是編輯開始時的值。我在 scratch 複本試過：換完後在分支的程式上通過，在兩個突變上都失敗。

## 審閱者自行驗證的項目

| 項目 | 指令或做法 | 結果 |
| --- | --- | --- |
| 完整測試 | 交辦的 `shards.py`（3 個行程、有記憶體監控），對 worktree 的 `tests` | `shard0 exit=0 1167 passed, 1 skipped in 55.78s`、`shard1 exit=0 1316 passed in 77.98s`、`shard2 exit=0 844 passed in 40.63s`；`TOTAL {'passed': 3327, 'skipped': 1} 79s 128 files`。跳過的是只在 Windows 有意義的 `tests/test_archive_import.py:258` |
| 引擎測試 | 依交辦的指令執行一次，沒有改動任何引擎檔案 | `743 passed, 0 failed, 0 errors, 0 skipped in 24 s with 3 workers` |
| prek | `prek run --files <master..5979af91 變更的 55 個檔案>`，在 scratch 複本執行 | 每個 hook 都 Passed（check yaml 沒有檔案可檢查），沒有檔案被修改 |
| 翻譯目錄 | `msgfmt --check -o /dev/null`，ar、ru、tr、uk、zh_CN、zh_HK、zh_TW | 7 個都通過，沒有 fuzzy |
| 受保護路徑（§7） | `git diff --stat master..5979af91 -- 'W:driver/*/driver/*' W:driver/sonic/ W:unicodeScripts/script_data.py W:unicodeScripts/unspaced_common_data.py`；`git ls-files W:driver/Neural` | 兩個都沒有輸出；`W:driver/` 整個沒有變更，`buildVars.py` 沒有變更 |
| 空白 | `git diff --check master..5979af91` | 沒有輸出 |
| Python 3.11 | 17 個變更的產品檔用 `ast.parse(feature_version=(3, 11))`，另外檢查 3.12 才有的 f-string 與型別語法 | 0 個問題 |
| commit 訊息 | `git log master..5979af91` 的標題、內文、時區，並搜尋 trailer 與不該公開的名稱 | 28 個都是 `<type>: <summary>` 加說明原因的內文、時區 `+0000`、沒有 trailer、沒有不該公開的名稱 |
| 任務 11 改回去 | `W:ui/voicePanel.py` 還原成 `c9babd68` 之前 | 2 failed：`test_nvda_updates_each_kind_of_control`、`test_every_slider_is_nvdas_and_shows_values_without_an_event` |
| 任務 12 改回去 | `G:panels/detection.py` 還原成 `e0bc3930` 之前 | 4 failed：其他合成器時仍儲存、沒有變更時不寫入（`[stored1]`）、只有變更的選項進入現在的組態設定檔、套用再確定只寫一次 |
| 任務 13 改回去 | `G:pipelineLog.py` 還原成 `8e1b64ad` 之前 | 4 failed：檔案對話框沒有 parent、結果用 NVDA 的訊息框、失敗有顯示也有記錄、訊息框自己出錯不算匯出失敗 |
| 任務 14 改回去（say-all） | `W:pipeline/sayAll.py` 還原成 `9d66ba4e` 之前 | 12 failed、1 passed |
| 任務 14 改回去（功能表） | `G:__init__.py` 還原成 `562b0beb` 之前 | 1 failed：`test_terminating_unbinds_the_menu_items`。`test_a_missing_tray_icon_stops_no_cleanup` 在舊程式上也通過，它守的是新增的那一步不能弄壞關閉流程 |
| 突變：任務 11 | 10 個（不更新選項、不顯示項目、不更新 `_<id>s`、不呼叫 NVDA 的方法、順序顛倒、不套用相依規則、把核取方塊或滑桿當成清單、選項反序） | 10／10 抓到 |
| 突變：任務 12 | 10 個（只在 WorldVoice 執行時存、全部語言都寫、時間點或模式一律寫、基準不更新或太早更新、基準用儲存值、停用仍存、時間點和模式對調、停用的選項也寫） | 10／10 抓到 |
| 突變：任務 13 | 11 個（檔案對話框有 parent、直接 `ShowModal`、訊息框有 parent、訊息框放回 `try` 裡、不記錄、沒有 traceback、標題錯、圖示對調、取消仍搬檔、少了原因） | 11／11 抓到 |
| 突變：任務 14 | 18 個（say-all 13 個、功能表 5 個） | 17／18 抓到；存活 1 個（見下） |
| 突變：`efdda1c8` 之後的修正 | 6 個（`58a17134` 的 `_onDestroy`、`34e1e597` 的兩個測試） | 5／6 抓到；存活 1 個（見下） |
| 突變：Review Focus 1–4 | 9 個（Focus 3 有 4 個） | 6／9 抓到；存活 3 個：1 個等價（見下），2 個是 F5 |
| F5 的確認 | 兩個「以編輯開始時的值為準」的突變，跑用真正 store 的兩個測試檔；再跑把 `rate` 換成 `pitch` 的指名測試 | 原本的測試：`50 passed`，兩個突變都存活。`pitch` 版：兩個突變都是 `1 failed`，分支的程式 `1 passed` |
| NVDA 版本比對 | `AutoSettingsMixin._updateValueForControl` 的語法樹，22 個正式版 tag（2024.1 到 2026.3.3）與目前的 NVDA | 全部相同 |
| NVDA 版本比對 | `_SayAllHandler.__init__` 與每一步讀取 `_getTextInfoSpeech` 的地方；`gui/message.py` 的 `messageBox`、`displayDialogAsModal`（2024.1、2024.4、2025.1、2025.3、目前）；結束與重設的順序（2024.1 `core.py:282-316`、`:892-917`，目前 `N:core.py:348-393`、`:1099-1128`） | 產品用到的名稱在 2024.1 都存在，行為和 spec 寫的一致。`speech.initialize()` 只在啟動與重設組態時呼叫 |
| 2024.1 原始碼跑測試 | scratch 複本把 `ref` 指到 `git archive release-2024.1` 取出的原始碼；測試替身補上兩個 2024.1 才需要的名稱（`FeatureFlag`、`queueHandler`）；16 個設定介面的測試檔 | `11 failed, 463 passed, 1 skipped`。4 個是釘住目前 NVDA 文字的守門測試（`tests/test_nvda_settings_copy.py`）；1 個是組態的守門測試（只描述目前的 NVDA）；4 個是「日誌紀錄」面板的期望值依賴 NVDA 2025.1 才有的「相同的值不寫入」；2 個在 `master` 上同樣失敗（見「分支以外的觀察」O1）。語音面板、say-all、日誌匯出、Unicode 偵測、語音角色面板的測試全部通過 |
| `master` 對照 | `master` 的 5 個測試檔同樣用 2024.1 原始碼 | `2 failed, 241 passed`，失敗的就是上一列最後 2 個 |
| F2 的探測 | 儲存的時間點是 `later`，建立面板後存檔，再改選「之後」存檔；分支與 `master` 各一次 | 分支：`later` → `after`；`master`：`before` → `after` |
| 移除或改名的測試 | 比對 `master` 與分支的測試名稱 | `test_export_with_dialog` 拆成 4 個（取消、成功、失敗都還在）；`_onDestroy` 的 3 個還原測試隨行為移除；「日誌紀錄」未變更不寫入的測試隨批次 A 的決定改成「寫入但不詢問」；其餘是改名或併成參數。沒有發現缺口 |
| readme 與 spec | spec §13 的 6 條與 readme 逐行比對；NVDA 用語查 NVDA 自己的 zh_TW 目錄 | 6 條完全相同；用語一致 |

**存活的 5 個突變之中，下面 3 個不是缺口（另外 2 個是 F5）：**

- **`unpatch` 記住第一次看到的 handler（任務 14）。** 重設組態後 NVDA 換了新的 handler，這個突變會讓我們的包裝留在新 handler 上，但 `_wrapper` 已經清掉，所以它只轉送、不停頓；下一次 `patch()` 再包一層新的。使用者聽到的還是一次停頓。想鎖住的話，可以在 `test_a_new_handler_is_patched` 之後加一句「`unpatch()` 後新 handler 的函式是原本的那個」。
- **面板被銷毀時又去還原編輯（`58a17134` 拿掉的行為）。** NVDA 結束時先儲存組態才結束語音，重設時先結束語音才重新載入組態（上表的行號，2024.1 與目前都是），所以這時寫的值進不了任何檔案。有沒有還原結果相同。
- **`GlobalSwitches.store` 記住 `config.conf` 物件。** NVDA 的 `config.conf` 整個行程都是同一個物件，重設只換掉它的 `profiles`。記住 `profiles` 清單或記住走哪一條路的兩個突變都抓到了（`test_storing_keeps_nothing_from_the_last_time`）。

## 各任務的判斷（批次 C 與之後的修正）

**任務 11，語音面板交給 NVDA 的 `_updateValueForControl`（`W:ui/voicePanel.py:253-264`）。** 正確。清單類的設定先重讀選項、更新 `_<id>s` 與清單的項目，再呼叫 NVDA 的方法依位置選取；儲存的值不在新清單裡時 NVDA 的方法遇到 `ValueError` 不選任何項目，和原本手抄的版本相同。焦點不會移動（和原本相同，NVDA 的方法只設定值）。設定環改值不會更新開著的面板，這也和原本相同，是 NVDA 的行為。2024.1 的方法和目前的完全相同（執行比對）。`isinstance(..., A | B)` 在 Python 3.11 可用。

**任務 12，Unicode 偵測面板（`G:panels/detection.py:125-157`）。** 正確，除了 F2。

- 其他合成器：`onSave` 只在面板開啟時就沒有 WorldVoice（`self.disable`）才跳過；`detection_settings.update` 不需要執行中的合成器，confspec 在套件載入時安裝後不會移除。WorldVoice 結束時已經取消訂閱（`W:__init__.py:292-295`），所以不會通知到已經結束的驅動；重建後的 WorldVoice 在 `loadSettings` 讀到新值。
- 組態設定檔：只傳和開啟時不同的選項，所以切換後不會把畫面上其他選項寫進新的組態設定檔。變更的選項寫進「現在」作用中的組態，這和 NVDA 自己的面板相同。
- 套用再確定：存檔後 `_shown` 更新，第二次不再寫。
- 存檔失敗：`_shown` 在寫入之後才更新，所以失敗時下一次會重試；`update` 自己也跳過和目前相同的值，重試不會重複通知。

**任務 13，匯出的對話框與訊息（`G:pipelineLog.py:40-69`）。** 正確；F1 是它和重新啟動的交互作用，F3 是同一個檔案裡沒有動到的部分。

- 檔案對話框沒有 parent，並用 `displayDialogAsModal`：2024.1 與目前的 NVDA 都只在沒有 parent 時呼叫 `prePopup`／`postPopup`。這個函式從 `gui.message` 匯入，2024.1 的 `gui` 沒有匯出它。
- 結果的訊息在 `try` 之外，所以訊息框自己出錯不會被當成匯出失敗；失敗時另外寫進 NVDA 的 log（含 traceback）。圖示在目前的 NVDA 對應到錯誤與一般兩種樣式。
- 從指令呼叫：`script_switchLogRecord` 用 `wx.CallAfter`，所以在 wx 的迴圈裡執行。從面板呼叫：`wx.CallAfter(pipelineLogService.export)`，按「確定」時設定對話框已經關閉，按「套用」時還開著；兩種情況 `GetParent()` 都是空的，所以都會呼叫 `prePopup`／`postPopup`。視窗實際的擁有者由 wx 決定，這一點無法在這裡驗證。

**任務 14，say-all（`W:pipeline/sayAll.py`）。** 正確。只有 `_wrapper` 指到的那一層會加停頓（`:31`），所以不會有兩次停頓。

- 其他附加元件包在我們外面：我們那一層仍然停頓一次。之後重新載入外掛：`unpatch` 看到最上層不是自己就不動 handler，只把 `_wrapper` 清掉；`patch` 再包一層新的在最上面。舊的那一層留在下面，只轉送。
- 其他附加元件先包、我們在外面：`unpatch` 把它的函式放回去，它的改動還在。
- 重複 `patch`：最上層已經是自己就不做事。
- 執行中的 say-all：NVDA 每一行都從 handler 重新讀函式（2024.1 `speech/sayAll.py:291`，目前 `:342`），所以不會中斷，下一行起生效。
- 重設組態：NVDA 在重設途中通知，之後才 `speech.initialize()` 建立新的 handler；`_repatchSayAll` 排在事件佇列，重設整個結束後才執行（`G:__init__.py:62-73`）。外掛已經結束時不會再包（`_terminated`）。
- 模組狀態 `_wrapper`、`_wrapped` 放在合成器的套件裡，「重新載入外掛」只刪 `globalPlugins*` 模組，所以狀態還在，這是「再包一層」的判斷能成立的原因。
- 做不到的情況（本來就無法防）：另一個附加元件在我們包在外面時，把 handler 的函式直接換回它自己存的原始函式。這時停頓會消失，直到下一次 `patch()`（重新載入外掛或重設組態）。
- 行為上和 `master` 的一個差別：`master` 每次都用 `speech.speech.speak` 等函式重新建立 handler，其他附加元件對這幾個模組屬性的替換會順便被帶進 say-all。現在不再重建，和沒有 WorldVoice 的 NVDA 相同。WorldVoice 自己只替換 `speakSpelling` 與 `processText`（`W:__init__.py:321-324`、`W:pipeline/speechDictionary.py:29`），不受影響。

**任務 14，功能表（`G:__init__.py:75-101`）。** 正確。`Unbind(wx.EVT_MENU, item)` 的第二個參數是 `source`，wx 用項目的 id 找綁定，所以在 `Remove` 與 `Destroy` 之前做。NVDA 結束時外掛比系統匣圖示早結束（`N:core.py` 的 `_handleNVDAModuleCleanupBeforeGUIExit` 在 `_closeAllWindows` 之前，2024.1 `:389-390` 相同）。圖示不存在時的 `AttributeError` 與 C++ 物件已經刪除時的 `RuntimeError` 都和原本一樣被接住。

**任務 15，readme 與 spec §14。** 見 F4。spec §14 的 14 項和做出來的東西一致；spec 與 plan 裡提到手動檢查編號的地方（§5 的「6」、§6 的「1 to 4」）都對得上新的清單。

**`58a17134`（`_onDestroy` 不再還原）與 `34e1e597`（兩個測試）。** 正確。理由我用 2024.1 與目前的 `core.py` 各確認了一次（見上表）。兩個新測試各抓到它說要抓的突變。

## 各部分在對話框開著時的交互作用

都是閱讀 NVDA 的 `MultiCategorySettingsDialog`（先全部 `isValid`，再全部 `onSave`，最後全部 `postSave`；只有 `ValueError` 會讓對話框留著；面板依建立的順序處理）加上各面板的程式得到的。測試替身沒有「整個對話框一起存檔」，面板測試各自模擬這個順序（`tests/test_settings_panels.py:486-494`），所以這一節沒有執行。

| 情況 | 結果 | 判斷 |
| --- | --- | --- |
| 手動切換組態設定檔（合成器不變），然後「確定」 | 引擎與日誌開關仍寫進一般組態（`store` 每次重新看 `profiles`）；Unicode 偵測只寫變更的選項；標題到下一次換類別才更新（spec §16，和 NVDA 相同） | 正確 |
| 切換到使用其他合成器的組態設定檔，或用 NVDA+Ctrl+S 換合成器，或換音訊輸出裝置 | WorldVoice 結束時 `end_edit` 還原並關閉編輯，試聽的值不存。語音角色面板編輯過時，第一次「確定」顯示訊息並留著對話框；這一次排在它後面的面板還沒存。第二次「確定」語音角色面板已經重新載入、沒有編輯，其餘面板照常存檔，Unicode 偵測的基準還是開啟時的，所以變更仍然寫入 | 正確，沒有東西遺失 |
| 同上，按「取消」 | `onDiscard` 看到 WorldVoice 已經不是原本那個就不再還原，不會出現錯誤訊息 | 正確 |
| 還原為已儲存的組態或重設為預設值，然後「確定」 | 引擎開關寫進重新載入後的組態，而且和它比較，所以不會漏問重新啟動（Review Focus 1）；say-all 重新包上 | 正確 |
| 「語音引擎」有變更而且另一個面板存檔失敗 | 重新啟動延到下一次成功的存檔，只問一次（批次 A 的測試） | 正確 |
| 「日誌紀錄」停用並匯出，同時「語音引擎」要求重新啟動 | 重新啟動被 NVDA 拒絕 | **F1** |
| 「套用」之後再「確定」 | 各面板第二次都不重複寫入或詢問 | 正確 |

## Review Focus

| 項目 | 判斷 |
| --- | --- |
| 1. 對話框開著時還原或重設組態，再按「確定」 | 通過。`test_engine_panel_saves_into_the_configuration_loaded_after_a_reset` 抓到「記住 `profiles` 清單」與「記住走哪條路」兩個突變；「記住 `config.conf` 物件」存活，但在 NVDA 裡等價 |
| 2. 組態設定檔名稱含 `%` 或大括號 | 通過。把標題當成格式字串的兩個突變（`.format()` 與 `% ()`）都被 `test_the_title_shows_any_profile_name_as_it_is` 抓到 |
| 3. 滑桿移開再移回原值，「保持參數一致」開著 | 程式正確，但指名的測試比它說的弱。`test_moving_a_slider_back_reaches_every_voice` 抓到「和面板上次顯示的值相同就不算變更」；「移回第一次看到的值不算變更」是被 `test_a_key_at_the_end_of_the_range_edits_nothing` 抓到的；以編輯開始時的值為準的兩個突變在用真正 store 的測試裡存活，因為夾具已經先動過速度（F5） |
| 4. 編輯開著時用設定環改速度，再換合成器 | 通過。「已儲存的值不推進還原基準」的突變被 `test_a_ring_change_during_an_open_edit_is_kept_by_nvda` 抓到；「結束編輯只關閉不還原」被另外 4 個測試抓到 |
| 5. 其他附加元件包住我們的 say-all 時重新載入外掛 | 通過。`test_patching_again_below_another_add_on_gives_one_pause` 抓到「舊的那一層仍然停頓」「不再包一層」「包的不是目前的函式」三個突變 |

## 各項 Ruling 的判斷

| Ruling | 判斷 |
| --- | --- |
| A：關於引擎的句子另外用一個 commit 拿掉，不改寫 `e7fad8ff` | 已因分支搬到 `eabfcb6e` 而解決。plan 第 21 行現在寫的是「不搬移引擎」，和 Q1 一致 |
| A：`storeSwitches(switches, checkBoxes)` 接收核取方塊而不是值 | 同意。先把每個方塊讀完才寫，所以讀取失敗時組態不變；記錄與提示音只在一個地方（`G:panels/base.py:14-25`）。只有兩個面板呼叫它 |
| A：只有開關存成功才問要不要匯出 | 同意。問句的內容是「日誌已經停用」，沒存成功時這句話是假的（`G:panels/log.py:84`） |
| A：語音角色面板的 `sliderEnable`／`sliderDisable` 在任務 7 才改名 | 同意，只是順序。產品與測試裡已經沒有這兩個名稱，也沒有 `BaseSettingsPanel`（執行搜尋） |
| B：介面測試在假的 `wx.Slider` 上跑 NVDA 自己的 `EnhancedInputSlider` | 同意。按鍵的邏輯是 NVDA 的，NVDA 改了測試會知道。代價是沒有 `ref/nvda` 時這些測試會跳過，spec §14 已經寫明。用 2024.1 的類別跑也通過 |
| B：WorldVoice 結束後 `onDiscard` 不再動那個編輯 | 同意。`end_edit` 已經還原並關閉，對關閉的編輯再 `discard` 會丟 `RuntimeError`，「取消」就會跳出錯誤訊息（`G:panels/role.py:404-411`） |
| B：語音角色面板的滑桿放在一個字典、用一個處理函式 | 同意。事件不帶是哪一個滑桿，用 `partial` 綁參數名稱是最小的做法。真正的 wx 上按鍵事件能不能到達，是 Windows 檢查第 1 項 |
| B（計畫時發現）：等待參數不屬於編輯，setter 同時推進基準 | 同意。只推進 `waitfactor` 一個欄位，不影響其他待還原的值；`test_cancel_keeps_a_wait_factor_changed_meanwhile` 通過 |
| B（記錄、未修）：經由 NVDA 改的值會連同主要語音尚未儲存的值一起存 | 可以接受，但這是使用者聽得到的行為，列在「使用者還沒有確認的預設」第 12 項。spec §10 與 readme 的句子都沒有說得比實際多 |
| B 之後：`_onDestroy` 不再還原（`58a17134`） | 同意，理由已用兩個版本的 NVDA 確認 |
| C：不另外加 `test_a_stored_value_missing_in_the_list_selects_nothing` | 同意。`test_a_variant_the_new_list_lacks_leaves_no_selection`（`tests/test_voice_settings_panel.py:176-185`）就是這個測試：新清單沒有儲存的值時，項目換新、沒有選取 |
| C：我們的包裝在別人下面時 `patch()` 再包一層，只有最新的一層停頓 | 同意。隔著別人的包裝看不到自己那一層，這是唯一不會多停一次也不會少停一次的做法。代價是留下不停頓的舊層；只有「我們先結束、別人後結束」的重新載入順序會多留一層，每層只多一次轉送 |
| C：NVDA say-all handler 的守門測試放在 `tests/test_say_all.py` | 同意（`:176`）。用 2024.1 的原始碼也通過 |
| C：readme 關於試聽參數的那一條只列三種情況 | 同意。寫成「一律不再存入」會是假的，因為有上面那個經由 NVDA 改值的情況。現在的句子準確 |

## 使用者還沒有確認的預設（使用者聽得到或看得到的）

spec 的 D1–D10 都是「orchestrator 以建議的預設決定，使用者可以在 merge 前改」：

1. **D1**：已經存在組態設定檔裡的引擎與日誌開關不再使用，留在檔案裡不清除；只在 NVDA 的 log 寫一行說明是哪些組態設定檔，不顯示訊息。先前只在某個組態設定檔啟用的語音引擎現在是停用的（Q1：使用者已決定不搬移）。
2. **D2、D3**：標題的格式和 NVDA 相同，「一般組態」用 NVDA 自己的翻譯。切換組態設定檔後，標題到下一次換類別才更新。
3. **D4**：滑桿在範圍兩端按了沒有作用的鍵，不算編輯。
4. **D5**：英文是「Not selected」；zh_TW 與 zh_HK 是「未選擇」，zh_CN 是「未选择」。ar（غير محدد）、ru（Не выбран）、tr（Seçilmedi）、uk（Не вибрано）是實作者翻的，沒有母語者看過。
5. **D6**：語音角色面板開著時 WorldVoice 結束，只是試聽的值會丟掉。
6. **D7**：Unicode 偵測面板不管哪個合成器都存檔，而且只寫使用者動過的選項。連帶的結果是不認得的時間點不再被「確定」修復（F2）。
7. **D8**：匯出失敗用 NVDA 的訊息框顯示，標題是「語音流程日誌」、錯誤圖示，並寫進 NVDA 的 log；成功的標題是「成功」。
8. **D9**：say-all 的停頓不再重新建立 NVDA 的 say-all。
9. **D10**：只在 zh_TW 的 readme 的 7.2 清單說明，啟動時沒有訊息；其他語言的 readme 與目錄之後一起同步。
10. **U2 的細節**：Page Up／Page Down 一次移動 10（NVDA 的大步），但不小於該設定的最小步；語音角色面板的滑桿是 1 與 10。
11. **等待參數**：語音角色面板開著時在設定環改全域等待參數，按「取消」後新的值保留（計畫時發現並修正）。
12. **經由 NVDA 改的值**：語音角色面板開著時，在設定環或 NVDA 的語音設定面板改主要語音的速度、音調、音量、語調、速度加倍或變聲，會把主要語音尚未儲存的值一起存下來，包含正在試聽的；之後按「取消」不會還原。「保持參數一致」開著時是每個語音。spec §10 記為「不改」。
13. **「日誌紀錄」面板**：每次存檔都寫入每一個開關（寫進一般組態）；開關存不成功時只有提示音，不問匯出。

## Windows 檢查清單（使用者在 phase 66 之後做一次）

最重要的在前面。括號裡是 spec §14 的編號；「新」是這次 review 加的。可以的話，最新的 NVDA 與 2024.1 各做一次。

1. **（1）語音角色面板的滑桿會改變聲音。** 選一個語言與語音，在四個滑桿各按一次向上鍵，聲音要立刻改變。Linux 上無法證明按鍵事件到得了處理函式。
2. **（2）顯示數值不會被當成變更。** 語音角色面板只選有語音的語言，按「確定」再開啟：沒有任何改變。把一個速度改一步，「確定」再開啟：只有它改變。特別是 2024.1 的 wx。
3. **（3）按鍵方向。** 語音流程面板的「全域等待參數」與一個 0–100 的滑桿，以及語音角色面板的「速度」：向上、向下、Page Up、Page Down、Home、End、向左、向右、滑鼠與滾輪。每個鍵只改一次，兩端讀出的內容和 NVDA 語音設定面板的「速度」相同。
4. **（12 後半，新增細節）讀出全部每一段之後停頓一次，不多也不少。** 一般情況；「還原為已儲存的組態」之後；「重新載入外掛」（NVDA+Ctrl+F3）之後連做兩次；手邊有會改 say-all 的附加元件時，確認它的效果還在，而且仍然只停一次。讀到一半時重新載入外掛，朗讀不會中斷。
5. **（7）試聽的值不會被存下來。** 語音角色面板改速度但不按「確定」，用 NVDA+Ctrl+S 換合成器再換回來：速度是舊的。這時「取消」沒有錯誤訊息；「確定」會說變更可能沒有儲存，對話框留著，再按一次「確定」可以關閉。換音訊輸出裝置再做一次。
6. **（11，新增細節）匯出日誌時的焦點。** 三種走法：用指令停用（焦點在別的程式）；在「日誌紀錄」面板停用後按「確定」；按「套用」。每一種都匯出到一般資料夾一次、沒有寫入權限的位置一次。焦點要進入檔案對話框與訊息，結束後回到原本的地方（「套用」時回到設定對話框）。失敗時 NVDA 的 log 有記錄。
7. **（新，F1）同一次「確定」停用日誌並匯出，同時變更語音引擎並答應重新啟動。** 匯出完成後 NVDA 有沒有重新啟動。沒有修 F1 的話，預期不會重新啟動，NVDA 的 log 有兩行錯誤。
8. **（6）標題。** 有組態設定檔作用時開啟設定，用 Ctrl+Tab 走過每個類別：NVDA+T 讀出類別與組態設定檔，「語音引擎」與「日誌紀錄」讀出一般組態。注意標題有沒有被讀太多次。組態設定檔名稱含 `%` 或大括號時也正常。
9. **（10）全域開關。** 有組態設定檔作用時停用一個語音引擎並重新啟動：有沒有組態設定檔都是停用的。用指令開啟日誌再結束組態設定檔：仍然是開的。
10. **（13，新增細節）Unicode 偵測面板。** 改一個選項，換成其他合成器，按「確定」，換回來：變更還在。另外做一次：同時在語音角色面板改了值，第一次「確定」對話框留著，第二次「確定」後 Unicode 偵測的變更還在。
11. **（14）NVDA 語音設定面板。** 換語音引擎與語音：語音清單、變聲清單與各數值都跟著變；儲存的變聲不在新清單時沒有選取、也沒有錯誤。
12. **（12 前半）功能表。** 重新載入外掛後，WorldVoice 功能表只有一個，兩個項目都能用。之後結束 NVDA，log 沒有錯誤。
13. **（5）「未選擇」** 以介面語言讀出；阿拉伯文介面（由右至左）做一次。
14. **（4）** 語音角色面板選語音後用 Tab 走過滑桿：數值讀一次，而且是那個語音的值；順序不變，Alt+R、Alt+P、Alt+N、Alt+O 到得了各自的滑桿。
15. **（8）** 語音角色面板改了速度但沒有確認，直接結束 NVDA：log 沒有錯誤，重新啟動後速度是舊的。
16. **（9）** 語音引擎有自己的等待參數時：開啟語音角色面板，在設定環改全域等待參數，按「取消」：新的值保留。
17. **（新，F3，只有 NVDA 2024.x）** 焦點在別的程式時用指令開關日誌：確認的詢問框會到前景，回答後焦點回到原本的程式。日誌開著時啟動 NVDA：啟動時的詢問框也一樣。
18. **（新，F2，可選）** 把 `nvda.ini` 的 `detectLanguageTiming` 改成不認得的值再啟動：確認面板顯示的內容與實際有沒有偵測，作為決定 F2 的依據。

## 分支以外的觀察（不計入上面的數字，和 `master` 相同）

- **O1. NVDA 2024.1 到 2024.4 不會跳過相同的值。** `AggregatedSection.__setitem__` 在這幾版只對功能旗標比較（2024.1 `config/__init__.py:1217-1273`；2023.3 到 2024.4 都是），「值相同就不寫、不標記組態設定檔為已修改」是 2025.1 才有的（`N:config/__init__.py:1364-1368`）。WorldVoice 有幾處依賴它，例如 `W:pipeline/settings.py:454-458` 的說明。所以在這幾版，有組態設定檔作用時在語音流程面板按「確定」，會把每個值都寫進那個組態設定檔；語音角色面板沒有變更時按「確定」也會把組態設定檔標成已修改（`tests/test_profile_voice_writes.py:411` 用 2024.1 的原始碼在 `master` 與分支都失敗）。NVDA 自己的面板在那幾版也是這樣。守門測試 `tests/test_nvda_config_guards.py:54` 只描述目前的 NVDA。這個分支沒有讓它變差：全域開關一律進一般組態，Unicode 偵測面板現在自己只寫變更的選項，反而不再依賴它。要不要為舊版處理，請另外決定；最低支援版本是 2024.1。
- **O2. 語音流程面板在對話框開著時切換組態設定檔或還原組態後，仍然把畫面上每個值寫進現在的組態。** 這和任務 12 替 Unicode 偵測面板修掉的是同一類情況，NVDA 自己的面板也是這樣。不在這個 phase 的範圍。
- **O3. 「匯入檔案」的檔案對話框**仍然以 `gui.mainFrame` 為 parent 並直接 `ShowModal()`（`G:__init__.py:110-115`）。它只從 NVDA 功能表開啟，這時 NVDA 已經在前景，風險比 F3 小。
- **O4.** `G:dialog.py:39` 有一行中文註解，是原本就有的，這個分支沒有動到。

## 無法驗證的項目

- **真正的 wx、NVDA 與 Windows：** 按鍵方向、焦點、朗讀內容、對話框的前景與模態。這個環境沒有安裝 wx，所以 spec §12.3 說「在真正的 wx 視窗上試過 `Unbind`」我無法重做；`wx.Slider.SetValue(slider, value)` 在真正的 wx（尤其 2024.1 的版本）不送事件，也只能靠 Windows 檢查第 2 項。
- **沒有 parent 的檔案對話框實際的擁有者視窗**由 wx 決定（目前作用中的視窗，否則是 NVDA 的主視窗）。這是依我對 wxWidgets 的了解，`ref/` 裡沒有它的原始碼。
- **F1 的先後順序**（`wx.CallAfter` 的匯出比事件佇列的計時器早執行）是讀 NVDA 的 `CorePump` 加上對 wx 的了解推得的，沒有執行。
- **NVDA 2024.1** 只做到原始碼層級：語法樹比對、讀 `gui/message.py`、`core.py`、`speech/sayAll.py`、`config/__init__.py`，以及用它的原始碼跑測試替身。沒有在真正的 2024.1 上執行。
- **整個對話框一起存檔的流程**（多個面板的「套用」「確定」「取消」）是閱讀得到的，測試替身沒有這一層。
- **突變測試**是手動做的 64 個，沒有跑 mutmut。
- **ar、ru、tr、uk 的「Not selected」翻譯**沒有母語者看過。其他語言的 readme 依規則還沒有同步。
- **批次 A 與批次 B** 我讀了全部的差異、重跑了完整測試，並對 Review Focus 1–4 與 `efdda1c8` 之後的修正做了突變；沒有重做兩份階段 review 已經做過的每一個突變。

## 修正記錄

日期：2026-12-29。每一項都先對照程式確認，五項的描述都正確。

| 項目 | 處理 |
|---|---|
| F1 | 已修：`d86f6b25`，照建議的第一種做法。「語音引擎」面板改把 `restartOnceDialogsClose` 放進事件佇列：NVDA 還有開啟中的詢問時，200 毫秒後再試，全部關閉後才呼叫 `core.restart`。檔案對話框關閉到顯示結果之間沒有事件迴圈，所以不會在中間重新啟動。測試 `test_the_restart_waits_until_no_question_is_open` 修改前失敗（詢問還開著就呼叫了重新啟動），三個突變都抓到。Windows 檢查清單第 7 項的預期結果改為：關閉匯出的最後一個訊息後，NVDA 重新啟動 |
| F2 | 不修，已記錄在 spec §11。只有損壞或手動編輯過的組態才會有不認得的時間點；先選另一個時間點再存就能修復。檢查清單第 18 項不必做 |
| F3 | 已修：`f8a16ecc`，三個詢問框都不再傳 parent；`test_prompts_map_answers` 現在檢查三次呼叫的參數，修改前失敗。說明移到檔案開頭，spec §12.1 補上 |
| F4 | 已修：和這份記錄同一個 commit。改為「語音引擎面板與日誌紀錄面板」，並加上逗號；spec §13 的文字同步。新的六條裡的面板名稱（語音流程、語音角色、語音引擎、日誌紀錄、Unicode 偵測）都和 zh_TW 目錄中面板標題的譯文相同 |
| F5 | 已修：`cdf142d4`，改移動夾具沒有動過的 `pitch`。兩個突變（移回編輯開始時的值就不套用；就不算編輯過）在舊的測試上都存活，在新的測試上都失敗 |

修正後的完整測試：`TOTAL {'passed': 3329, 'skipped': 1}`，128 個檔案。核心模組與翻譯目錄都沒有改，所以沒有重跑引擎測試與 `msgfmt --check`。
