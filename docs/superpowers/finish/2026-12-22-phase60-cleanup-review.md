# Review：phase60-cleanup（改名、移除沒有用到的程式碼、移除 `generics/`）

日期：2026-12-22。分支：`phase60-cleanup`（worktree `/workspace/WorldVoice-phase60`，`master` `133c211` → `59f78a0`，17 個 commit：11 個 `refactor:`、5 個 `docs:`、1 個 `test:`；48 個檔案，+560／−463）。分支完整測試 3932 passed／0 skipped（審閱者重跑）。
審閱者：Opus 5.6，effort max（唯讀，只新增本檔）。流程：一般流程（`DEVELOPMENT_WORKFLOW.md` §3.3）。Linux、Python 3.14；同時最多 3 個 pytest 行程。

依據：

- spec `docs/superpowers/specs/2026-12-22-phase60-cleanup-design.md`（預設 D1–D4）；plan `docs/superpowers/plans/2026-12-22-phase60-cleanup.md`（Review Focus 1–5）；進度帳本 `.superpowers/sdd/2026-12-22-phase60-cleanup/progress.md`（7 行 `Ruling:`）；背景 `storage/refactor10.md` §4、§7；NVDA 原始碼 `ref/nvda`。
- 行號以 `59f78a0` 為準。`numberStages:`、`segments:` 在 `addon/synthDrivers/WorldVoice/pipeline/`，`lifecycle:` = `…/runtime/_segmentLifecycle.py`。

## 結論

**可以 merge。** Critical 0、Important 0、Minor 3，三項都只是註解，不影響使用者。M1、M2 建議 merge 前順手改。

- **行為沒有改變。** 40,000 組隨機的朗讀序列與設定，從 NVDA 的過濾器一路跑到引擎呼叫，`master` 和分支的輸出完全相同；語言偵測另外窮舉 160,704 組，也相同。改名與註解的 commit 編譯後，除了改掉的名稱，和修改前完全一樣。
- **刪掉的程式碼都沒有使用者。** 查過 `addon/`、`tests/`、`tools/`、三個工作區外掛（Neural、IBM、Aisound）與動態查詢（`getattr` 等）。
- **移除 `generics/` 和 `sys.path` 修改是安全的。** 用真正的 7.1 打包檔與 NVDA 真正的附加元件載入程式模擬了「7.1 執行中安裝新版 → 重新啟動 → 重新載入外掛」，全部正常。
- **移除的並行測試沒有留下缺口。** 仍存在的行為都還有測試；失去測試的只有一個到不了的檢查（D4）和「`wait_idle` 不輪詢」。
- merge 後有一個資料夾要手動刪除，見「合併後要做的事」。

## Critical

無。

## Important

無。

## Minor

### M1. 數字停頓的 docstring 說「停頓 0 就不加停頓」，和程式不符（`numberStages:255`、`numberStages:271-274`）

已重現。`_NumberPauses` 寫「The breaks the number stage adds」，`_number_pauses` 寫「The number stage's breaks, or None when it adds none … A pause of 0 adds none」。實際上分組大小大於 0 時，`_translate_number` 在停頓 0 時仍會在各段之間加停頓，它自己的 docstring（`numberStages:242`）也這樣說：

```
分組大小 2、數字停頓參數 0、「pin 1234 ok」
_number_pauses → None
輸出 → 'pin 12'、NumberBreakCommand(0)、'34 ok'
```

**失敗情境：** 維護者相信 `None` 代表「這個階段不加任何停頓」，在 `pauses is None` 時省略分段，「1234」就不再分成「12」和「34」朗讀。`master` 的註解也有同樣的說法，但現在它是函式的說明。

**建議修法：** 說清楚這是數字**前後與數字之間**的停頓，例如：

```python
"""The breaks around and between numbers, or None for none.

... A pause of 0 adds none of them; the pieces of one number still get their breaks (_translate_number).
"""
```

### M2. 分段計數「不在語言命令重新開始」的理由不成立，也不是 spec 的理由（`segments:26-28`）

已重現。新註解說語言、索引、callback 命令「add no pause」，所以不重新計數；但同一句又說 0 ms 停頓**要**重新計數，因為「in WorldVoice each one ends a segment」。語言命令在 WorldVoice 也會結束一個區段（`bridge/commands.py:23`），0 ms 停頓也沒有停頓的時間，所以這兩個理由分不出兩者：

```
「aaaa bbbb 」＋命令＋「cccc dddd」，送到引擎的區段（不分段）
語言命令：2 個區段。0 ms 停頓：2 個區段，中間停 0 秒
```

spec 的理由是 O5（`2026-11-03-feat-segment-pause-design.md:96`）：「so N means the same for every synth」。`master` 的註解用代碼 `O5` 指向它，改寫後不見了。

**失敗情境：** 維護者照註解推論，把語言命令也加進重新計數的條件。同樣的分段字數，在 WorldVoice 和其他合成器就會切在不同的地方。`test_the_count_goes_on_across[language]` 會失敗，所以不會無聲發生，但測試裡也沒有寫理由。

**建議修法：** 「…and not at a language, index or callback command, so the length means the same for every synth.」

### M3. 一行註解沒有重新換行（`driver/__init__.py:27`，可不修）

118 個字元，超過專案的 110。ruff 不檢查註解長度，所以 hook 沒有報。重新換行即可。

## 合併後要做的事

主 checkout 的 `addon/generics/__pycache__/coreArchive.cpython-314.pyc` 是跑測試產生的，被 git 忽略，所以 merge 後 `addon/generics/` 不會消失。已在 scratch 複本重現：merge 後在那裡執行 `scons`，打包檔會多出這個 pyc。

它對使用者沒有影響（沒有東西會再把附加元件根目錄放進 `sys.path`，CI 也從乾淨的 checkout 打包），版面測試也照樣通過。merge 後刪除主 checkout 的 `addon/generics/` 就好。

## 審閱者自行驗證的項目

### 行為相同

| 項目 | 結果 |
| --- | --- |
| 完整測試（`fulltest.py`，分支的 worktree） | 3932 passed、0 failed、0 skipped，131 個檔案 |
| 測試清單比對（`pytest --collect-only`） | `master` 3934、分支 3932：少 7 個、多 5 個，見「移除與修改的測試」 |
| 每個程式碼 commit 各跑 12 個相關測試檔 | 13 個 commit 全部通過（618 或 619 個） |
| 自己寫的端到端比對：真正的設定服務、全部處理階段、語言偵測、WorldVoice 與其他合成器、命令轉換、區段組成 | 40,000 組（種子 20261222）與 12,000 組（種子 1），0 組不同。另外植入 13 個錯誤，確認這個比對抓得到：抓到 12 個，剩下 1 個在使用者能設定的值下沒有差別 |
| 語言偵測窮舉：開頭標點中間插入語言命令 × 後面的第一個字元 × 基準語言 × 已安裝的語音 × 共用字元模式 × 數字語言 | 160,704 組，0 組不同；3 個植入的錯誤都抓到 |
| Python 3.10、3.13 各 1,500 組 | 正常執行，兩版輸出相同 |
| 實作者的 `compare_behaviour.py`（40,000 組） | 120,000 行，0 行不同 |
| `prek run --all-files`、`git diff --check`、`Co-Authored-By` | 8 個 hook 全部 Passed；乾淨；0 個 |
| 受保護路徑、`driver/Neural`、翻譯、readme | 沒有修改 |
| `scons pot` | 93 則訊息，字串、譯者註解、檔案參照都相同 |

### 改名、註解與搬移的證明

| 項目 | 結果 |
| --- | --- |
| 自己寫的嚴格比對：`3dd0808`（`base_language` → `stretch_base`） | 1539 個 token 依序比對，改名 2 處；bytecode 相同，只有 `stretch_targets` 的區域變數名稱不同 |
| 同上：`70527a1`（`cur_lang`、`tmp_lang`） | `detector.py` 改名 26 處、`detector_harness.py` 9 處，其餘相同 |
| 同上：三個註解 commit（`98191da`、`5ead55e`、`154f492`） | 程式 token、bytecode、`noqa` 類指示都相同 |
| 同上：把一般的程式 commit 當成註解 commit、把改名對應寫反 | 都被拒絕，所以這個比對抓得到錯誤 |
| 搬移 `84cc605`（關閉改名偵測的原始 diff） | `coreArchive.py` 逐位元組相同（blob `7919e77eb8dd`）；整個 commit 只動到預期的 9 個路徑 |
| 實作者的 6 個證明指令 | 重跑全部 OK |

**實作者的腳本有兩種修改抓不到，這個分支都沒有發生。** 以後要重用時建議先補：

- `prove_rename.py` 比對字串與 AST 時把空白合併，所以字串內容裡的空白變動會通過（已重現）。
- `prove_move.py` 略過狀態為 `R` 的檔案，同一個 commit 裡其他內容不變的搬移不會列出來（已重現）。

### 刪除的程式碼

| 項目 | 結果 |
| --- | --- |
| `cancel_current`、`still_wanted`、`parent`、`get_engine_label`、`get_engine_default_enabled`、`supports_variants`、`VoiceKey`、`number_re`、`_split_by` | `addon/`、`tests/`、`tools/`、`ref/Neural`、`ref/IBM`、`ref/Aisound` 與 NVDA 原始碼都沒有使用者；`getattr` 等動態查詢逐一看過，沒有一個會取到它們 |
| 外掛 import 了什麼 | 只有 `synthDrivers.WorldVoice.driver`（`Voice`、`getVoiceKey`）和 NVDA 的模組 |
| `extraCapabilities` 的讀取者 | 只有 `bridge/engineAdapter.py`，而且只看 `"waitfactor"`，D3 屬實 |
| `rolePresenter.variants` 移除的 `item != ""` | VE、Cerence 傳回的都是字典，其他引擎與三個外掛傳回空清單，條件一定成立 |
| `_run_owned` 移除的第一次讀取 `stop_done` | 使用前就被覆寫 |

### 第三組：`generics/` 與 `sys.path`

模擬使用 `ref/nvda` 真正的 `addonHandler`、`globalPluginHandler`、`synthDriverHandler` 與真正的 7.1 打包檔；wx 和 gui 是假的。先載入合成器、先載入外掛兩種順序都跑過。

| 項目 | 結果 |
| --- | --- |
| 7.1 執行中（舊的 `generics.coreArchive` 已載入）安裝分支的打包檔 | `installTasks` 從 `pendingInstall` 載入新的 `coreArchive.py`；核心檔案解壓到工作區，損壞的 zip 記錄後移除 |
| 重新啟動 | 只剩一個附加元件資料夾，沒有 `generics`；`sys.path` 不變；外掛與合成器都載入，log 沒有錯誤 |
| 重新載入外掛（NVDA+Ctrl+F3 走的路徑） | 正常，`coreArchive` 也會跟著重新載入 |
| 六個內建引擎 | 都能 import。Espeak、OneCore、SAPI5 可用；VE、Cerence、RHVoice 因為這裡沒有 DLL 與語音資料而不可用，`master` 相同 |
| 工作區外掛（Neural、IBM、Aisound 的複本） | 和 `master` 結果相同，`sys.path` 只多了它們自己的資料夾 |
| 從分支退回 `master` 的打包檔 | 正常 |
| 打包檔內容 | 兩邊都是 153 個檔案，唯一的差別是 `generics/coreArchive.py` 換成 `globalPlugins/WorldVoice/coreArchive.py` |

### 註解

逐一對照程式與被引用的 spec。除了 M1、M2 都正確，沒有遺失維護者需要的理由；沒有殘留的決策代碼、分支名或決定日期，引用的文件都存在。`voices/roles.py:20` 的日期是舊資料的版本，保留是對的。

### 移除與修改的測試

| 移除的測試 | 現在由誰涵蓋 |
| --- | --- |
| `test_cancel_current_…` | 方法已移除。停止期間不開始下一個工作、停止順序、重複來源、停止失敗仍有測試 |
| `test_nested_lease_…` | `test_a_lease_retired_twice_counts_once` |
| `test_a_child_producer_…` | `test_a_producer_is_refused_after_a_faulted_operation_retired` |
| `test_wait_idle_returns_true_…` | `test_wait_idle_returns_when_the_resource_is_released` |
| `test_wait_idle_rechecks_still_wanted_…`、`test_wait_idle_wakes_on_token_cancel_…` | 功能已移除 |
| `test_generics_is_imported_only_after_…` | 不再有 `generics` |

- **舊測試配新程式：** 第二組正好失敗實作者說的 10 個，其餘失敗都來自第三組的路徑與替身。
- **新測試配舊程式：** 第三組的新測試都失敗，表示它們真的在檢查這次的修改。
- **`effective()` 的守門測試：** 逐一拿掉六個 `…_wait_factor=0`，六次都失敗。
- **在 `_segmentLifecycle.py` 與 `scheduler.py` 植入 24 個並行錯誤**，跑三個相關測試檔：
  - 17 個被發現（其中 2 個以逾時的方式）。
  - 5 個新舊測試都沒發現，和這個分支無關。其中「釋放資源時不通知」沒有影響，因為兩條路徑本來就各自通知過一次。
  - 2 個只有舊測試會發現：D4 的檢查，以及 `wait_idle` 改成輪詢。前者到不了，後者只影響效率，不需要補測試。

## plan 的 Review Focus

1. **數字模式不分組，數字在一項的結尾和下一項的開頭：** 正確，只有一個停頓（`room 1 2`、停頓、`3 4 left`）。三種模式、分組 0 與 2、停頓 0 與 50 共 12 種組合，和 `master` 都相同。
2. **開頭標點中間的語言命令：** 正確，見上面的窮舉。
3. **在 7.1 執行中安裝：** 正確，見第三組。
4. **沒有東西把根目錄放進 `sys.path` 時載入內建引擎：** 正確。
5. **朗讀中關閉 VE 或 Cerence：** 正確，仍會等到資源釋放。指定的兩個測試抓得到「不等」「太早返回」「等錯條件」。它們測的是共用層；把 VE、Cerence 的 `wait_idle()` 呼叫（`VE:875`、`Cerence:885`）拿掉時沒有測試失敗。這是既有的缺口，`master` 相同，不必在這個分支補。

## 進度帳本的 Ruling

| Ruling | 評估 |
| --- | --- |
| 描述舊 tuple 的 docstring 在程式 commit 改寫 | 合理，否則中間的 commit 會描述不存在的參數 |
| `tools/generate_unspaced_common.py:5` 保留決定日期 | 合理，spec 把 `tools/` 列為非目標 |
| 新增的理由都來自 spec 或程式 | 大致屬實，例外是 M2 |
| `"variant"` 的註解在程式 commit 修改 | 合理 |
| `admit_producer` 保留到不了的檢查 | 合理，見 D4 |
| 內建引擎的測試放在 `test_engine_discovery.py` | 合理，那裡能建立臨時的引擎套件，不需要 NVDA |
| 俄文 `nvda.po` 保留 Poedit 的舊路徑 | 合理，只是翻譯工具的資料，phase 33 起就已失效 |

## spec 的預設

| 預設 | 評估 |
| --- | --- |
| D1 先把迴圈變數改成 `stretch_base` | 建議維持。分成兩個 commit 才能各自證明 |
| D2 測試的對照實作一起改名 | 建議維持 |
| D3 `extraCapabilities` 仍可寫 `"variant"` | 建議維持。外掛契約不變，註解也說明沒有人讀 |
| D4 保留 `operation not in self._operations`（`lifecycle:334`） | 可以接受。在 scratch 複本記錄這個檢查，完整測試一次都沒有觸發；讀程式也確認到不了。現在沒有測試也沒有註解說明這一點；要保留的話，可以加一句理由，或直接刪掉這兩行 |

## 使用者還沒確認的使用者可見預設

無。D1–D4 都不改變使用者聽到或看到的東西。

## 沒有檢查的項目

- Windows、真正的 NVDA、真正的語音引擎與語音、wx 介面。spec §4 的手動項目（安裝到 7.1 上、內建引擎朗讀、檔案匯入、載入外掛）仍需在 Windows 上做。
- 更新時 DLL 被鎖住的情況。
- 較舊的 NVDA 使用的 Python 3.11（只抽查了 3.10 與 3.13）。

## 修正記錄

日期：2026-12-22。四項都先對照程式與 spec 確認屬實，在同一個 commit `d142c89` 修正，只改註解與 docstring。

| 項目 | 結果 | 修改 |
| --- | --- | --- |
| M1 | 已修正 | `_NumberPauses` 與 `_number_pauses` 改稱「數字前後與數字之間的停頓」，並說明停頓 0 時，分組數字的各段之間仍會加停頓（`_translate_number`） |
| M2 | 已修正 | 理由改回 spec 的 O5：不在語言、索引、callback 命令重新計數，同樣的分段字數在每個合成器才有相同的意思 |
| M3 | 已修正 | 重新換行，沒有超過 110 個字元的行 |
| D4 | 保留檢查，加一行理由 | 現在到不了：operation 都是在停止接受 producer 或工作失效之後才移除，前一個檢查已先擋下；留著當保護 |

驗證（在 `d142c89` 上）：

- `prove_comments.py`：4 個檔案除了註解與 docstring 都和修改前相同。
- 完整測試 3932 passed、0 failed、0 skipped；`compare_behaviour.py` 120,000 行，0 行不同。
- `prek run --all-files` 8 個 hook 全部 Passed；`git diff --check` 乾淨；受保護路徑沒有修改。

只有 Minor，所以不需要再審閱修正。
