# Review：phase64-pipeline-handler（九個語音過濾器合成一個 handler，最終 review）

日期：2026-12-29。分支：`phase64-pipeline-handler`（worktree `/workspace/WorldVoice-phase64`，`master` `de1c0494` 到 `945e3ed9`，10 個 commit：3 個 `docs:`、1 個 `fix:`、2 個 `test:`、4 個 `refactor:`；33 個檔案，+1096／−510，其中產品程式 6 個檔案 +108／−130）。
審閱者：Fable 5.2（唯讀，只新增本檔）。流程：一般流程的最終 review（`DEVELOPMENT_WORKFLOW.md` §3.3）。這個分支之前沒有任何人審過。環境是 Linux，沒有真正的 NVDA 與 Windows；同時最多 3 個測試行程。

依據：

- spec `docs/superpowers/specs/2026-12-29-phase64-pipeline-handler-design.md`（使用者決定 D1／Q1 與 §15 的最低版本，預設決定 D2–D7）；plan `docs/superpowers/plans/2026-12-29-phase64-pipeline-handler.md`（Review Focus 1–5）；進度帳本 `.superpowers/sdd/2026-12-29-phase64-pipeline-handler/progress.md`（10 行 `Ruling:`）；`agent-rules.md`（其中兩條已被取代：phase 62–66 都在 7.2 出貨，最低 NVDA 版本是 2024.2）；`DEVELOPMENT_WORKFLOW.md` §3.3、§6、§7、§8；`storage/refactor11.md` §5、§8 的否決清單。
- 行號以 `945e3ed9` 為準：`G:` = `addon/globalPlugins/WorldVoice/`，`W:` = `addon/synthDrivers/WorldVoice/`，`N:` = `ref/nvda/source/`（`84756356c`）。「舊」指 `master` `de1c0494`，「新」指 `945e3ed9`。
- 實作者的報告與帳本只當作說法。下面每一項都註明是「執行」還是「閱讀」得到的。我的比對程式是自己寫的，沒有用實作者的 `diff.py`、`detect.py`、`window.py`，只讀過它們找出沒涵蓋的輸入（見「審閱者自行驗證的項目」之後的說明）。

## 結論

**可以 merge。** Critical 0、Important 0、Minor 5（F1–F5）。五項都不會讓語音停止或念錯；其中 F1 與 F4 是要讓使用者知道的文字，F2 是記錄不精確，F3 與 F5 是測試。

- **新舊行為相同（執行）。** 我自己寫的比對把兩個版本各自載入，經過 NVDA 自己的 `Filter`，比較回傳的型別、每個項目、CSV 列、日誌行與呼叫者的清單：一般模式 58,089 句沒有任何差別（兩個新種子）。設定或 context 讀不到的 89,119 句，輸出與 CSV 相同，只有日誌的筆數不同，那是 D2 的決定。
- **語言偵測每句剛好一次（執行）。** 用兩個版本真正的 `SynthDriver` 方法、真正的偵測器與 NVDA 自己的 `loadSettings`，在隨機的組態切換、`uwv` 與時間點變更之間念了 2 萬多句：`uwv` 開著時新版每句偵測一次，關著時零次，沒有例外；輸出和舊版相同。在「NVDA 已經換了組態、合成器還沒重新載入」的那一刻，舊版有 673 句偵測了零次或兩次，新版都是一次。
- **`945e3ed9`（偵測直接收到序列本身）安全（執行＋閱讀）。** 偵測只讀一次輸入、不修改、不保留：6,000 個清單在呼叫後內容與物件都沒變，也沒有被留住（弱參照已經失效）；同一份內容以清單、tuple、產生器三種形式交給新舊兩版，結果都相同。
- **測試可信。** 我在 scratch 複本做了 42 個突變，抓到 40 個。存活的 2 個：一個是等價的（偵測前多複製一次清單，沒有任何可觀察的差別），一個是守門測試的範圍限制（F3）。
- **數字和預期相同。** 完整測試 `TOTAL {'passed': 3329, 'skipped': 1}`；引擎測試 743 passed；prek、`git diff --check`、受保護路徑都乾淨。
- **D1 的影響描述漏了一個原因（F1）。** spec 的實驗把 NVDA 的「不支援的語言」提示關掉了，而它在 NVDA 的預設是開的。漏掉的情況和已經寫的那一種同類，而且新的順序就是每次重新啟動 NVDA 後本來的順序，所以我判斷不影響決定，但要讓使用者知道。
- **程式確實變簡單了。** 註冊狀態不再需要跟著設定變動：`refreshLanguageDetection`、`_onDetectionSettings`、偵測設定的訂閱機制、`listable`、九個閉包和搬移順序的函式都消失了；新增的只有 `_Outage`、`run_stages`、`pipeline_filter`、`_detectBeforeNvda`。在我的量測裡一句話經過管線的時間從約 660 µs 降到約 140 µs。

建議：F3、F5 便宜，merge 前順手做。F1 與 F4 請 coordinator 交給使用者看（都只是文字）。F2 不建議改程式，在修正記錄寫明接受即可。

## Critical

無。

## Important

無。

## Minor

### F1. D1 的影響描述漏了一個原因：NVDA 的「不支援的語言」提示（spec §7.2 第 241–245 行）

- **事實（執行＋閱讀）。** NVDA 2025.2 起的 `getSpeechSequenceWithLangs` 不只在「報讀語言」開啟時加文字。自動語言切換開著、`reportNotSupportedLanguage` 不是 off（NVDA 的預設是 `speech`，`N:config/configSpec.py:48`）、而且合成器沒有那個語言的語音時，它會加上「法文 (not supported)」，或是語言名稱加一聲嗶（`N:speech/languageHandling.py:39-47`）。這時「報讀語言」可以是關的。
- **spec 怎麼寫。** §7.2 寫「With NVDA's language report off, its default, practically nobody」，並說自動語言切換開著時 4,000 句只有 1 句不同。那次實驗的程式（spec 階段 scratch 的 `order.py` 第 14、25 行）把 `reportNotSupportedLanguage` 設成 `"off"`，合成器對每個語言都回答「支援」，所以量不到這個原因。使用者是看著這段描述決定 D1 的。
- **我的實驗（執行）。** 同一套比對，報讀語言關、自動語言切換開、WorldVoice 沒有法文語音：`reportNotSupportedLanguage` 為 `speech` 時 6,854 句有 9 句不同，為 `beep` 時 5 句，為 `off` 時 0 句；自動語言切換關時 0 句。不同的句子都是偵測「在 NVDA 處理語音指令前」、`uwv` 開、而且偵測是在工作階段中途才開啟的（spec 表格的第三列）。例子：舊版把「法文 (」交給中日文語音、「not supported)」交給英文語音；新版整句留給預設語音。
- **會聽到的條件。** 全部同時成立：NVDA 2025.2 以上；使用者把自動語言切換重新打開（WorldVoice 安裝時會關掉它，`addon/installTasks.py:64`）；文字裡有作者標記、而 WorldVoice 沒有語音的語言；偵測時間點是「之前」，而且是在工作階段中途才開啟。結果是那句提示由預設語音整句念出，不再被偵測拆開。這和每次以 WorldVoice 啟動 NVDA 之後的情形相同（表格第一列，新舊都一樣）。
- **判斷。** 和 spec 已經寫的「報讀語言」那一種同類，可能性一樣很低，新的行為也不比舊的差。所以列為 Minor，不建議改程式。
- **建議修法。** 在 spec §7.2 的「Who can hear it」補一點，寫出這個原因和上面的條件；merge 報告裡告訴使用者 D1 多了這一種情況；Windows 檢查清單第 7 項一併試。

### F2. 兩個邊角情況和舊程式不同，帳本的說法不精確（`W:pipeline/registry.py:200`、`:177`；帳本第 23 行）

兩個都是我的比對在特別的模式下找到的（執行），一般使用不會遇到。

1. **排在我們前面的別的附加元件，回傳一個讀到一半會丟例外的產生器。** 文字在新舊兩版都會遺失，因為那是對方的錯。差別在之後：
   - 舊版：第一個 handler 讀它時失敗，第二個 handler 讀到空的，於是後面的階段在空清單上跑，NVDA 拿到 `[]`，`speech.speak` 在第一個檢查就結束（`N:speech/speech.py:1142`）。
   - 新版：唯一的 handler 在 `:200` 失敗，NVDA 留著那個已經讀完的產生器。產生器不是空值，所以 `speech.speak` 繼續往下：語音檢視器多一個空行、`pre_speech` 會被通知、語音暫停中的話會呼叫 `cancelSpeech()`（`:1146-1160`），然後才發現沒有東西可念。排在我們後面的過濾器拿到的也是產生器而不是清單；會對清單做 `append` 之類操作的過濾器會失敗（31,395 句裡有 410 句，舊版多念了那個過濾器加的文字，新版沒有）。WorldVoice 自己的偵測在「之前」時會把它變回 `[]`。
   - 帳本寫「now NVDA keeps the exhausted generator, which speech.speak only iterates. No difference for the user」。前半句對，後半句不精確：有上面這些副作用。
2. **階段丟出不是 `Exception` 的 `BaseException`。** 舊版每個階段是 NVDA 的一個 handler，NVDA 的 `except:` 會接住，只少那一個階段。新版 `run_stages` 只接 `Exception`（`:177`），所以整個管線在那一句被 NVDA 跳過，念出的是沒有處理過的原文；輸入如果是產生器，已經被 `:200` 讀完，那一句就沒有聲音。我找不到實際的來源：NVDA 的 watchdog 丟的 `CallCancelled` 是 `Exception`（`N:exceptions.py:9`）。純屬理論。

- **判斷與建議。** 兩種情況都不建議改程式：第一種是別人的過濾器先壞了，第二種沒有實際來源，而且新的行為（NVDA 保留 handler 之前的值）本身說得通。請在修正記錄寫明接受這兩個差別，並更正帳本那一句；要的話在 spec §6 的表格加一列。

### F3. 最低版本的守門測試只看 `import` 進來的名稱（`tests/test_nvda_release_names.py:229-255`）

- **它抓得到的（執行）。** 把最舊版本改回 2024.1，測試失敗並指出 `speech.extensions.filter_speechSequence`；在驅動程式頂層、在類別本體裡、在 `try/except ImportError` 裡 import 一個 2025.1 才有的名稱（`gui.message.MessageDialog`），三種都失敗。只把 `buildVars.py` 改回 2024.1 時，`test_release_table_covers_the_supported_range` 失敗。
- **它抓不到的（執行）。** 載入時透過模組取用的名稱：`import gui.message` 之後在模組頂層寫 `gui.message.MessageDialog`（例如當基底類別），測試照樣通過（我的突變 a5 存活）。附加元件目前有 63 個「模組.名稱」的取用（含函式裡的）；實作者 scratch 裡的 `imports.py` 會查它們，但那不是 commit 進去的測試。我自己另外寫了一個用文字比對的查法，對 2024.2 的原始碼查了全部 59 個載入時的 import 與函式裡的 2 個，沒有缺；對 2024.1 只缺 `filter_speechSequence`（兩處）。所以現在沒有問題，只是同一類錯誤換一種寫法再出現時，守門測試不會響。反過來，用 `try/except ImportError` 保護的 import 也會被它擋下（a6）；將來真的需要這種寫法時，要在測試裡開例外。
- **另外兩點。**
  - `NOT_NVDA_SOURCE`（`:220-226`）用的是跑測試的 Python（3.14）的標準函式庫清單，NVDA 2024.2 到 2025.x 用的是 3.11。附加元件目前 import 的 38 個標準函式庫模組沒有 3.11 以後才有的（執行）。
  - plan 任務 0 寫的輔助函式叫 `binds`，並要求集合裡同時有 `filter_speechSequence` 與 `displayDialogAsModal` 兩個名稱；實作叫 `has_import`（`tests/nvda_releases.py:99`），只斷言前者（`:249`）。兩者都不影響功能（一個名稱就足以防止空集合通過），但帳本沒有對應的 `Ruling:`。
- **建議修法（擇一，都便宜）。** (a) 讓守門測試也查函式本體以外的「模組.名稱」，邏輯在實作者的 scratch 程式裡已經有，約十幾行；或 (b) 在測試的註解寫明它不查這一種。兩個偏離 plan 的地方補記成 `Ruling:`。

### F4. 更新說明的那一行（`addon/doc/zh_TW/readme.md:111`）

- **現在的文字。**「**需要 NVDA 2024.2 或更新的版本：** 這個版本不能在 NVDA 2024.1 上使用，請先更新 NVDA。」位置在「WorldVoice 7.2 更新」的第一點，符合「phase 62–66 都寫在 7.2」的規則；用詞自然；除了這一行，`docs/superpowers` 以外已經沒有任何地方提到 2024.1（執行：`git grep "2024\.1"`）。
- **不夠準確的地方（閱讀）。** 這句話讀起來像是 7.2 才放棄 2024.1。實際上 tag `6.0`、`7.0`、`7.1` 的 `buildVars.py` 都寫最低 2024.1，而驅動程式在載入時就 import `filter_speechSequence`（`git grep` 三個 tag 都有），NVDA 2024.1 沒有這個名稱，所以那些版本在 2024.1 上本來就載入不了。7.2 改的是標示，不是實際的支援範圍。這一點沒有在 2024.1 上實際試過。
- **建議。** 文字是使用者看得到的，由使用者決定。比較準確的寫法例如：「**最低 NVDA 版本改為 2024.2：** WorldVoice 從 6.0 起就無法在 NVDA 2024.1 上載入，但先前仍標示支援 2024.1。現在 NVDA 2024.1 會在安裝時直接提示不相容；還在用 2024.1 的使用者請先更新 NVDA。」保留現在的文字也不算錯。其他語言的 readme 依慣例等 zh_TW 定稿後一起同步，這一行要記得帶過去。

### F5. 一個測試的名稱過時，一個測試已經被包含（`tests/test_driver_ui_hooks.py:79`、`tests/test_worldvoice_lifecycle.py:434`）

- `test_profile_switches_leave_another_add_ons_filter_in_front` 的迴圈現在只改時間點再套用過濾器，沒有任何「切換組態」的動作，也沒有任何東西會重新註冊。它仍然有用（突變 b6、c5、c8 都被它抓到），只是名稱說的事已經不存在。建議改名，例如 `test_a_timing_change_moves_no_filter`。
- `test_stages_register_after_the_detector`（`:434-437`）斷言的順序，已經包含在新的 `test_the_detection_filter_lives_from_construction_to_terminate`（`:317-330`，偵測器建好、過濾器註冊、管線啟動三者的順序）裡。可以刪掉。

## 審閱者自行驗證的項目

scratch 都在本次工作階段的暫存目錄 `phase64-final/`：`old`、`new` 是 worktree 的 `git clone --shared`（各有指向 worktree `ref` 的 symlink），分別在 `de1c0494` 與 `945e3ed9`。主要的 checkout、`ref/` 與其他 worktree 都沒有動。突變只改 `new` 這個複本，每次改完還原，最後 `git status` 是乾淨的。

| 項目 | 指令 | 結果 |
| --- | --- | --- |
| 完整測試 | `python3 shards.py /workspace/WorldVoice-phase64 tests <logs>` | `TOTAL {'passed': 3329, 'skipped': 1} 72s 128 files`（略過的是 NUL 檔名，只有 Windows 才有） |
| 引擎測試 | 依交辦的指令執行一次，沒有改動任何引擎檔案 | `743 passed, 0 failed, 0 errors, 0 skipped in 24 s with 3 workers` |
| prek | `prek run --files <33 個變更的檔案>`（在 `new` 複本） | 全部 Passed，複本沒有被改動 |
| 空白 | `git diff --check master..945e3ed9` | 沒有輸出 |
| 受保護路徑 | `git diff --stat master..945e3ed9 -- 'addon/synthDrivers/WorldVoice/driver/*/driver/*' …/driver/sonic/ …/unicodeScripts/script_data.py …/unspaced_common_data.py`；`git ls-files …/driver/Neural` | 都沒有輸出 |
| commit 訊息 | `git log --format='%h %s%n%b' master..945e3ed9` | 10 個都是英文、有類型前綴、沒有任何 trailer，也沒有不該出現的名稱 |
| 管線新舊比對，一般模式 | `cmp_pipeline.py 9001 50 main`、`9002 50 main` | 29,088＋29,001 句，`DIFFERENCES: none`。其中階段失敗的約 29,100 句、被管線改動的約 37,000 句、有 CSV 列的約 17,300 句、有別的過濾器的約 22,800 句、其他合成器約 38,700 句、輸入是 tuple 的 5,914 句、產生器的 5,799 句 |
| 同上，設定或 context 讀不到 | `cmp_pipeline.py 9003 50 unreadable`、`9004 45 unreadable` | 62,737＋56,388 句（讀不到的 89,119 句）：型別、輸出、CSV 都相同，只有日誌不同（舊 156,104 筆，新 21,688 筆，D2）。可以讀的時候沒有任何「舊版記了而新版沒記」的階段錯誤；種子 9004 裡新版多記了 14,844 筆，是 spec §6 說的小改進 |
| 同上，句子中途改設定 | `cmp_pipeline.py 9009 45 flip`（較早還跑過種子 9007、9008，情形相同） | 26,140 句。中途改日誌層級（4,386 次）或日誌開關（4,684 次）：0 句不同（D4 成立）。中途改管線設定 9,137 次：1,027 句不同，新版整句用同一次讀到的設定（spec §7.3） |
| 同上，前面的產生器中途丟例外 | `cmp_pipeline.py 9005 45 dies` | 31,395 句；回傳型別不同 13,263 句（舊 `[]`，新是讀完的產生器），其餘差別都由此而來。見 F2 |
| 同上，階段丟 `BaseException` | `cmp_pipeline.py 9006 45 base` | 26,733 句；3,007 句輸出不同。見 F2 |
| 比對程式本身夠不夠靈敏 | 在 `new` 複本做 6 個錯誤（不做 plain break、階段輸入不複製、outage 不結束、順序顛倒、失敗後停止、全部共用一個 outage），各跑 6 秒 | 每一個都立刻被發現 |
| 設定讀取次數與時間 | `bench.py`（預設設定，三種句子） | WorldVoice：舊 659 µs、新 149 µs；其他合成器：舊 660 µs、新 133 µs。`config.conf` 的頂層讀取每句 18 次降到 10 次（剩下的主要是每個階段讀日誌層級，D4），handler 9 個變 1 個 |
| 偵測新舊比對 | `cmp_detect.py 9101 3000 plain`、`9102 12000 plain`、`9103 12000 plain` | 非視窗的 23,113 句：偵測次數與輸出都相同；新版 `uwv` 開時每句 1 次、關時 0 次，27,000 步沒有例外。視窗內 3,887 句：舊版在 `uwv` 開著時有 673 句是 0 次或 2 次，新版都是 1 次 |
| `945e3ed9`：輸入不被修改、不被保留 | 同一支程式的後半 | 每次 3,000 組內容，各以清單、tuple、產生器交給新舊兩版：結果全部相同；6,000 個清單呼叫後內容與物件不變，弱參照已失效 |
| D1 的順序實驗 | `cmp_detect.py 9105 8000 d1 <reportLanguage> <autoLanguageSwitching>`（四種組合），NVDA 的過濾器在合成器啟動後才註冊 | 報讀語言關：兩種都是 0／6,866。報讀語言開：35／6,866 不同，都是時間點「之前」且 `uwv` 開。順序：舊 `[九個階段…, getSpeechSequenceWithLangs, _detectLanguages]`，新 `[pipeline_filter, _detectBeforeNvda, getSpeechSequenceWithLangs]` |
| D1，加上「不支援的語言」提示 | `cmp_detect.py 9106 8000 d1 False True speech`、`… beep`、`… off`、`False False speech` | 9、5、0、0（各 6,854 句）。見 F1 |
| 偵測過濾器的生命週期，用 NVDA 自己的 `Filter` | 在 `new` 複本臨時加一個測試檔（用 `_construction_environment`），跑完刪除 | 8 項通過：建構後剛好註冊一次；`uwv` 還不存在時 `apply` 回傳原物件；`terminate` 後沒有殘留，再呼叫一次也無妨；在 manager、detector、bridge、pipeline 四個位置失敗後 `_handlers` 都是空的；兩個實例各自移除自己的；換到別的合成器再換回來時，別人的過濾器留在原位、偵測排到最後；每個實例只看自己的 `uwv`。第 9 項（沒有 `terminate` 就丟掉實例）是我的測試寫錯：測試環境自己還留著那個實例，和產品無關 |
| 測試的突變 | `mutate.py`，一次一個，跑相關的 14 個測試檔（偵測的幾個另加 `test_worldvoice_speak.py`） | 42 個，抓到 40 個，見下表 |
| 最低版本：載入時的名稱 | 我的 `names_check.py`（文字比對）與實作者的 `imports.py`，各對 `release-2024.2`、`release-2024.1` 取出的原始碼跑一次 | 兩支結果一致：2024.2 不缺；2024.1 只缺 `speech.extensions.filter_speechSequence`（`W:__init__.py:23`、`W:pipeline/registry.py:17`）。`imports.py` 另外列出 SAPI5 包裝在函式裡用到的 13 處模組屬性，那些由 phase 51 的機制擋住（NVDA 2025.3 之前用 NVDA 自己的驅動程式） |
| `filter_speechSequence` 與 `moveToEnd` | `git grep` 於 `release-2024.1`、`release-2024.2` | 2024.1 沒有 `filter_speechSequence`；2024.2 有（`speech/extensions.py:39`、`speech/speech.py:965`），`register`／`moveToEnd`／`unregister` 也都在 |
| Ruling：SAPI5 的版本清單 | `git rev-parse release-<v>:source/synthDrivers/sapi5.py` | 2024.1 與 2024.2 相同（`7354af70d`）；2024.3、2024.4 各不相同；2026.1 與 2026.2 相同（`d13c2423b`）。所以現在只需要略過 2026.2 |
| 改過的註解 | `git show release-2024.1:…`、`release-2024.2:…` | `ExecAndPump.funcRes` 2024.1 沒有、2024.2 有；`displayDialogAsModal` 在 2024.2 與 2024.4 只在 `gui/message.py`，2025.1 起 `gui/__init__.py` 也有；`_updateValueForControl` 的 AST 在 2024.1、2024.2、2025.3、2026.3 與目前的 `ref/nvda` 完全相同；2024.1 到 2025.1 的建置都用 Python 3.11 |
| 偵測設定的事件沒有別的使用者 | `git grep` 於 `addon`、`tests`、`tools`、文件，以及各引擎套件的原始碼 | `subscribe`、`DetectionListener`、`refreshLanguageDetection`、`_onDetectionSettings`、`listable`、`stage.handler`、`order_move_to_start_register` 都沒有殘留的使用者；`detection_settings` 只剩面板的 `get`／`update` 與驅動程式的 `get` |
| 發行過的版本 | `git show <tag>:buildVars.py`、`git grep filter_speechSequence <tag>`（6.0、7.0、7.1） | 三個都標示最低 2024.1，也都在載入時 import 這個名稱。見 F4 |

### 42 個突變

「抓到」後面是失敗的測試（只列主要的）。

| | 突變 | 結果 |
| --- | --- | --- |
| a1 | 版本清單與 `buildVars.py` 都改回 2024.1 | 抓到：`test_the_oldest_release_has_every_nvda_name_imported_at_load` 等 3 個 |
| a2 | 只把 `buildVars.py` 改回 2024.1 | 抓到：`test_release_table_covers_the_supported_range` |
| a3、a4、a6 | 在驅動程式頂層、類別本體、`try/except ImportError` 裡 import 2025.1 才有的名稱 | 都抓到：同上的守門測試 |
| a5 | `import gui.message` 後在頂層取用 `gui.message.MessageDialog` | **存活**（F3） |
| b1 | 每個階段各讀一次設定 | 抓到：`test_one_utterance_reads_the_context_and_settings_once` |
| b2 | 第一句讀到的設定留著重用（快取） | 抓到：同上，以及 `test_unreadable_settings_are_logged_once_per_outage` |
| b3、b4、b5、b8 | 讀不到時每句都記；outage 不結束；不接例外；把設定的 outage 算成各階段的 | 都抓到：`test_unreadable_settings_are_logged_once_per_outage` |
| b6 | 不把 handler 移到最前面 | 抓到：`test_one_handler_in_front_of_another_add_ons` 等 3 個 |
| b7 | plain break 只在迴圈結束後做一次 | 抓到：`test_a_failing_stage_leaves_another_synth_only_plain_breaks`、`test_an_unnamed_symbol_is_left_to_the_punctuation_stage` |
| b9 | 階段拿到清單本身而不是複本 | 抓到：`test_a_stage_that_changes_its_input_and_fails_changes_nothing` |
| b10 | 取消註冊時不還原字典步驟 | 抓到：`test_one_handler_in_front_of_another_add_ons` |
| c1、c2、c3 | 不註冊偵測過濾器；不取消註冊；排在管線之後才註冊 | 都抓到：`test_the_detection_filter_lives_from_construction_to_terminate`、`test_a_construction_that_fails_later_removes_the_detection_filter` |
| c4、c5 | 過濾器不看 `uwv`；不看時間點 | 抓到：`test_detection_before_nvda_reads_uwv_and_the_timing_at_each_call` 等（c5 共 14 個失敗） |
| c6、c7 | 讀 `uwv` 不給預設值；`uwv` 不存在時自己建立 | 抓到：`test_without_uwv_the_detection_filter_changes_nothing` |
| c8 | 過濾器照「上次載入設定時」的狀態決定（等於舊的註冊方式） | 抓到：`test_detection_runs_once_before_the_synth_learns_of_a_switch` 等 5 個 |
| c9 | `speak` 不管時間點一律偵測 | 抓到：`test_speak_detects_nothing_unless_detection_runs_after_nvda` 等 6 個 |
| c10 | 不偵測時回傳複本 | 抓到：`test_detection_before_nvda_reads_uwv_and_the_timing_at_each_call` 等 2 個 |
| c11 | 在偵測器建好之前就註冊 | 抓到：`test_failed_synth_construction_releases_acquired_resources` 等 2 個 |
| c12 | 偵測前先複製清單（`945e3ed9` 之前的寫法） | **存活**：等價，沒有可觀察的差別 |
| c13 | 從 `_TEARDOWN_ORDER` 拿掉偵測那一步 | 抓到：14 個失敗 |
| d1、d2 | `update` 把沒變的值也寫入；回傳寫入前的設定 | 抓到：`test_update_with_stored_values_writes_nothing`；`test_update_writes_only_the_given_changed_keys` 等 2 個 |
| e1、e2 | 日誌的標籤改用函式名稱；錯誤訊息改用日誌鍵 | 抓到：`test_the_log_shows_each_stage_before_and_after` 等 6 個；`test_a_failing_stage_is_skipped` 等 22 個 |
| g1 | 設定讀不到時把收到的物件原樣交回（不轉成清單） | 抓到：`test_unreadable_settings_are_logged_once_per_outage` |
| g2 | 不管誰在說話都要 WorldVoice 的設定 | 抓到：`test_one_utterance_reads_the_context_and_settings_once` |
| g3、g4 | 階段的 outage 不結束；每次失敗都記 | 抓到：`test_a_failing_stage_is_logged_once_per_outage` |
| g5 | 所有階段共用一個 outage | 抓到（238 個失敗） |
| g6 | 相鄰兩個階段對調 | 抓到：`test_stages_order_and_log_keys` 等 38 個 |
| g7 | 一個階段失敗後不跑後面的 | 抓到：`test_a_failing_stage_is_skipped` 等 30 個 |
| g8 | 註冊時不替換字典步驟 | 抓到：`test_one_handler_in_front_of_another_add_ons` |
| g9 | handler 改成臨時物件的 bound method（NVDA 的弱參照立刻失效） | 抓到（98 個失敗） |

### 我怎麼看實作者的三支比對程式

沒有拿它們的結果當證據。讀過之後，它們沒涵蓋而我的程式有涵蓋的是：

- `diff.py` 新舊兩邊共用同一批指令物件，而且把結果包進 `list()` 才比，所以回傳的**型別**從來沒被比過（F2 的第一點因此沒被看成差別）。它也不產生：前面的過濾器回傳 tuple、`None` 或沒問題的產生器；WorldVoice 自己的停頓子類別與帶標記的指令當輸入；`BaseException`；日誌層級或開關讀不到；句子中途改設定。
- `detect.py`、`window.py` 把 `_detectLanguages` 換成假的 `lambda q: ["<", *q, ">"]`，所以對 `945e3ed9`（真的偵測器直接收到序列）什麼也沒說。我的 `cmp_detect.py` 用真的偵測器、真的 `detect_with_number_language` 與語言指令函式。

## 七個問題的判斷

1. **新舊行為相同：成立（執行）。** 階段順序、輸出、CSV 列、日誌行、其他合成器、`speech_viewer` 的記錄點、失敗的階段單獨被跳過並被指名、設定或 context 讀不到時原文照念、每句只讀一次設定、沒有快取，都由上面的比對與突變 b1、b2、g5–g7 確認。不同的只有 D2（日誌筆數）與 F2 的兩個邊角。
2. **偵測過濾器從合成器開始到結束都註冊著：成立（執行＋閱讀）。**
   - 建構：teardown 的步驟先加（`W:__init__.py:285-288`），再註冊（`:291`），兩者之間沒有別的動作。在偵測器之前失敗就什麼都沒註冊；之後失敗由 `terminate(commit=False)` 移除。
   - 換合成器：NVDA 的 `setSynth` 先 `terminate` 舊的再建新的（`N:synthDriverHandler.py:523-533`）。兩個實例同時存在時鍵值不同（`id(實例)`），各自移除自己的。
   - 組態切換與重設：不再有任何註冊動作。重設時 NVDA 結束再啟動合成器，NVDA 自己的過濾器也是先取消再註冊（`N:speech/__init__.py:172-178`）；全域外掛不會重啟，所以範圍為「所有」時管線留在原位，和舊版相同。
   - 兩種時間點與 `uwv`：每次呼叫時才讀（`:547`、`:368`）。管線範圍「所有」時，管線可能比 WorldVoice 早註冊，那時它已經在最前面，偵測排在最後，順序仍然是先管線後偵測。
   - 每句剛好偵測一次，包括 NVDA 已換組態而合成器尚未重新載入的那一刻。
   - D1 的三列，對照 NVDA 的啟動順序與我的實驗都正確；影響的描述少了一個原因（F1）。
3. **移除偵測設定的變更事件：安全（執行）。** 唯一的訂閱者就是驅動程式的 `_onDetectionSettings`，它也一起移除了。
4. **執行緒（閱讀）。** 就我讀到的，NVDA 核心是在主執行緒呼叫 `speech.speak`：合成器的索引與結束事件由語音管理員排回主執行緒（`N:speech/manager.py:595`、`:722`），`synth.speak` 也在那裡被呼叫（`:436`）；Python 主控台與 NVDAHelper 同樣用 `queueHandler` 排進來。附加元件若從背景執行緒直接呼叫 `speech.speak`，過濾器就在那個執行緒跑，和舊版一樣。
   - 新增的共享狀態只有模組層的 `_settings_outage`；各階段的 `Stage.outage` 取代了原本閉包裡的旗標，壽命相同。競爭的最壞結果是多記或少記一行日誌。
   - 過濾器在 `uwv` 開、時間點為「之後」時，每句多讀一次偵測設定（我的量測約 3 µs）。各階段原本就在同一個執行緒讀組態。
   - 新版反而少了一種風險：NVDA 2024.2 到 2026.2 的 `Filter.handlers` 直接走訪活的字典（2026.3 才改成先複製），走訪途中有人註冊或取消會丟例外。舊版在載入設定、改 `uwv`、面板存檔時都會動註冊表，新版只在建構與 `terminate` 時動。spec §3.4 說 2024.1 和現在的 `apply`、`register`、`moveToEnd` 只差格式，這句話沒錯，但沒提到 `handlers` 的這個差別。
5. **`945e3ed9`：安全（執行＋閱讀）。** `add_detected_language_commands` 是產生器函式，`detect_with_number_language` 在回傳前用 `list()` 把它讀完（`W:pipeline/numberStages.py:211`、`:215`）；`_utterances` 與包裝數字的函式都自己建新清單。
6. **最低版本 2024.2。** 守門測試是真的（a1–a4、a6），範圍限制見 F3。`buildVars.py`、`pyproject.toml` 的註解、測試的版本清單、改過的四處註解都一致，而且我逐一對過 2024.2 的原始碼。readme 那一行見 F4。
   - spec §15 說「只為 2024.1 存在的程式碼留著，由這個階段的報告列出」。帳本沒有列；我找到的只有一處：`G:__init__.py:158-162` 用清單把 `import_archive` 的結果帶出執行緒，2024.2 起可以直接讀 `ExecAndPump(...).funcRes`（測試裡的假 `ExecAndPump` 在 `tests/ui_harness.py:1221`）。`:161` 新的註解是對的。留著沒有壞處。
7. **註解與文件、簡化、測試。** 新的與改過的註解我逐條對過程式，都對。產品程式淨減 22 行；`registry.py` 從 210 行變 226 行，但少了閉包工廠與兩個只為註冊存在的函式。被移除的 12 個測試（另有 4 個只是改名），對應的行為不是已經不存在（訂閱、重新註冊），就是由新測試涵蓋（見上表 b5、b6、g1、g2），沒有留下缺口。
   - 小地方：`pipeline_filter` 在 `:200` 複製一次，`run_stages` 在 `:171` 又複製一次。多一次清單複製，沒有影響，不列為發現。

## Review Focus

| | 項目 | 判斷 |
| --- | --- | --- |
| 1 | 範圍「所有」、OneCore 或 eSpeak、有階段失敗時，剩下的仍然念出，停頓都是普通的 `BreakCommand` | 成立。`test_a_failing_stage_leaves_another_synth_only_plain_breaks` 抓得到 b7；我的比對有約 38,700 句其他合成器、約 29,100 句有階段失敗，逐項比較類別，沒有差別 |
| 2 | 組態讀不到時原文照念，每次 outage 一筆日誌，緊接著失敗的階段仍被指名 | 成立。b3、b4、b5、b8、g1 都被 `test_unreadable_settings_are_logged_once_per_outage` 抓到；89,119 句輸出相同。補充（執行，和 `master` 相同）：整個 `WorldVoice` 區段都讀不到、而且說話的是 WorldVoice 時，文字能通過過濾器，但 `speak` 自己在讀偵測時間點時會丟 `KeyError`（`W:__init__.py:368`）；其他合成器不受影響 |
| 3 | 在設定環或組態切換改了設定，下一句就用新的 | 成立。沒有快取；b2 被測試的第二句抓到 |
| 4 | NVDA 已換組態、合成器尚未重新載入時說話，偵測剛好一次 | 成立。c8 被 `test_detection_runs_once_before_the_synth_learns_of_a_switch` 抓到；我的比對在視窗內 3,887 句都是一次（`uwv` 關時零次） |
| 5 | WorldVoice 起不來、NVDA 改用別的合成器時，不留下任何過濾器 | 成立。c2、c11 被抓到；用 NVDA 自己的 `Filter` 在四個失敗位置都確認 `_handlers` 是空的 |

## 各項 Ruling 的判斷

| | Ruling | 判斷 |
| --- | --- | --- |
| a | 守門測試每個缺少的名稱只報一個位置 | 合理。第一個位置就夠找到它 |
| b | `SAPI5_RELEASES` 只略過 2026.2 | 合理，blob id 我重查過（見上表） |
| c | `test_stage_handlers_bind_like_nvda_filter_dispatch` 在任務 1 就移除；代價是不再檢查 handler 的 `__name__`／`__doc__` | 合理。現在每個測試都經過 NVDA 自己的繫結；`pipeline_filter` 是普通的模組函式，名稱就是它自己的。g9 顯示測試看得到註冊是否有效 |
| d | `test_driver_ui_hooks.py` 在任務 1 也改 | 合理，它的夾具原本讀 `stage.handler` |
| e | plain break 的測試用三個小階段而不是九個 | 合理。只有會看輸入的階段才分得出 D3；九個階段的跳過由 `test_a_failing_stage_is_skipped` 涵蓋（g7） |
| f | 兩個舊測試由兩個新測試取代 | 合理，新的斷言更多（g2、b5、g1） |
| g | 生命週期的測試不分「之前」「之後」 | 合理。過濾器只在被呼叫時讀時間點；兩種時間點由 `test_detection_before_nvda_reads_uwv_and_the_timing_at_each_call` 涵蓋，我的 scratch 測試也確認了 |
| h | `update` 保留 `if not writes: return current` | 合理。省一次讀取，d1、d2 有測試守著 |
| i | 偵測收到序列本身，不先複製 | 合理，見第 5 點。c12 存活正好說明複製沒有作用 |
| j | 測試名稱 `run_handlers` 改成 `run_filter` | 合理。同樣的道理還有一個名稱沒改（F5） |
| — | 帳本的「Finding (not in the spec)」：前面的產生器丟例外，「No difference for the user」 | 不精確，見 F2 |
| — | 沒有記成 Ruling 的兩個偏離：`has_import` 取代 `binds`；只斷言一個名稱 | 無害，見 F3 |

## 使用者還沒有確認的預設（使用者聽得到或看得到的）

1. **D1 多一種會聽到的情況（F1）。** 使用者同意 D1 時看到的描述沒有包含 NVDA 的「不支援的語言」提示。我的判斷是不影響決定，但請使用者知道。
2. **readme 的那一行文字與位置（F4）。** 最低版本是使用者決定的；這句話怎麼寫、放在 7.2 的第一點，是實作者定的。
3. **D2：設定或 context 讀不到時的日誌。** NVDA 日誌每次 outage 只有一筆「WorldVoice: the speech pipeline could not read its settings and was skipped」，不再是九筆各指名一個階段。只有看日誌的人會注意到。
4. **D6：一個 handler 這件事不寫進 readme。** 一般使用沒有任何變化，我同意。
5. **spec §7.4 的修正。** NVDA 已換組態而合成器尚未重新載入的那一刻，偵測現在剛好一次；以前可能零次或兩次。算是修好一個小錯。
6. **spec §6 的小改進。** 設定剛恢復可讀時就失敗的階段，現在會被記下來；以前不會。
7. **其他語言的說明文件還沒有這一行。** 依慣例等 zh_TW 定稿後同步。

D3（每個階段之後都做 plain break）、D4（日誌層級與開關每個階段各讀一次）、D5（移除事件）、D7（比對只跑一次、不留成測試）是內部的決定，使用者看不到；我檢查過，都同意。

## Windows 檢查清單（使用者在 phase 66 之後做一次，最重要的在前）

1. **一般朗讀。** 用 WorldVoice 逐行、逐字、逐字元、拼讀與「全部朗讀」各念一段中英混合、有數字與標點的文字：數字、標點停頓、項目停頓都和 7.1 相同，沒有漏字。NVDA 日誌裡沒有「Error running handler」也沒有「pipeline stage … failed」。
2. **語言偵測。** 時間點「之前」與「之後」各念一段混合語言的文字；用設定環把「偵測語言」關掉再打開；建立兩個時間點不同的組態，來回切換各幾次。每次都應該只切換一次語音，不重複、不漏掉。
3. **管線範圍「所有」。** 換成 OneCore 與 eSpeak，各念有標點、數字的句子：有停頓，而且停頓之後的文字沒有不見。
4. **最舊的 NVDA。** 用 NVDA 2024.2（可攜版即可）安裝 7.2：能載入、能選 WorldVoice、能念。用 NVDA 2024.1 安裝：NVDA 應該直接說不相容，而不是裝完才出錯。這兩點都只讀過原始碼，從來沒有跑過。
5. **重設與換合成器。** 「還原到已儲存的組態」；換到別的合成器再換回 WorldVoice；各做兩三次。之後第 1、2 項仍然正常，偵測沒有變成兩次。
6. **管線日誌。** 所有開關打開，念幾句後匯出：每個階段一組 before／after，順序和以前一樣。
7. **D1。** NVDA 2025.2 以上，以 WorldVoice 啟動、時間點為「之後」，再把時間點改成「之前」（不重新啟動）：(a) 開啟 NVDA 的「報讀語言」，讀一頁有其他語言標記的網頁；(b) 關掉「報讀語言」、開啟 NVDA 的自動語言切換，讀一段標記成 WorldVoice 沒有語音的語言的文字。語言名稱與「不支援」的提示會由預設語音念出，和重新啟動 NVDA 之後相同。
8. **其他附加元件。** 如果平常有用會改語音內容的附加元件，開著它重複第 1 項。

## 分支以外的觀察（不計入上面的數字，和 `master` 相同）

- 整個 `WorldVoice` 組態區段讀不到時，WorldVoice 的 `speak` 會丟例外（見 Review Focus 第 2 項的補充）。這不是這個分支造成的，spec 的目標也只涵蓋管線的設定。
- 表格第一列與第二列的順序不同（以 WorldVoice 啟動 NVDA，或是從別的合成器換過來），所以 NVDA 加的文字會不會被偵測，本來就取決於合成器是怎麼啟動的。D1 沒有改變這一點。

## 無法驗證的項目

- 真正的 NVDA 與 Windows：語音實際的聲音、停頓的長短、語音切換。所有結論都來自 Linux 上的原始碼、NVDA 自己的 `Filter`、`AggregatedSection`、`loadSettings` 與替身。
- NVDA 2024.2 與 Python 3.11 上實際載入附加元件；NVDA 2024.1 顯示不相容的訊息。只對過名稱，沒有執行過。
- 真正的執行緒行為：哪些附加元件會從背景執行緒呼叫 `speech.speak`，只能從 NVDA 的原始碼推論。
- 其他附加元件的過濾器實際上長什麼樣子。沒有做調查，和 spec 一樣。
- 真正的 `speechContext()` 的成本（語音數量多的時候）。我的時間量測用的是替身。
- F4 說的「6.0 到 7.1 在 2024.1 上載入不了」是從原始碼讀出來的，沒有在 2024.1 上試過。

## 修正記錄

日期：2026-12-29。每一項都先對照程式確認，五項的描述都正確。

| 項目 | 處理 |
|---|---|
| F1 | 已修：和這份記錄同一個 commit，不改程式。spec §7.2 補上「不支援的語言」提示這個原因與它的條件，原因從兩個改為三個；第一點與結尾原本說只要「報讀語言」關著就沒有差別，也一併更正；§14 的 Windows 檢查第 6 項加上這種情況。我重跑了 spec 階段的實驗，改成沒有法文語音，並用容易出現差別的測試資料：報讀語言關、自動語言切換開時，4,000 句中有 567 句（`speech`）、298 句（`beep`）、0 句（`off`）不同；自動語言切換關時是 0 句。plan 與程式註解沒有寫到這個條件，不必改 |
| F2 | 不改程式，接受這兩個差別，已寫進 spec §6 的表格。第一種是別人的過濾器先失敗，文字在新舊兩版都會遺失；第二種找不到實際來源。帳本那句「No difference for the user」已更正 |
| F3 | 已修：`4b7b5a02`，採用建議 (b)，在守門測試的註解寫明它只看 import 進來的名稱，看不到透過模組取用的屬性；spec §15 也補上。兩個偏離 plan 的地方已在帳本補記成 `Ruling:` |
| F4 | 已修：`39f10705`。改為「**最低 NVDA 版本從 2024.1 改為 2024.2：** WorldVoice 從 5.0 起就已經無法在 NVDA 2024.1 上使用。還在使用 NVDA 2024.1 的話，請先更新 NVDA。」建議的文字寫「從 6.0 起」，但 `v5.0` 到 `7.1` 的十個 tag 都在載入時 import `filter_speechSequence`，`v4.1` 沒有，所以寫 5.0。這是從原始碼讀出來的，沒有在 2024.1 上試過。合併後使用者決定更新說明不提舊版本的問題，所以拿掉「WorldVoice 從 5.0 起……」那一句 |
| F5 | 已修：`4b7b5a02`。測試改名為 `test_a_timing_change_moves_no_filter`。刪除 `test_stages_register_after_the_detector` 之前，把管線啟動移到偵測器之前試過：它和 `test_the_detection_filter_lives_from_construction_to_terminate` 都失敗（共 4 個失敗、18 個通過） |

修正後的完整測試：`TOTAL {'passed': 3328, 'skipped': 1}`，128 個檔案；比之前少的一個就是 F5 刪除的測試。產品程式沒有改，所以沒有重跑引擎測試。
