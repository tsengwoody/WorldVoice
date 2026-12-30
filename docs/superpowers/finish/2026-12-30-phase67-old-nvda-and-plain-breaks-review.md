# Review：phase67-old-nvda-and-plain-breaks（舊版 NVDA 上的 OneCore、其他合成器的停頓、小整理，最終 review）

日期：2026-12-30。分支：`phase67-old-nvda-and-plain-breaks`（worktree `/workspace/WorldVoice-phase67`，`master` `61abe630` 到 `25d1d4dd`，16 個 commit：7 個 `docs:`、1 個 `test:`、4 個 `fix:`、4 個 `refactor:`；40 個檔案，+911／−214，其中產品程式 12 個檔案 +81／−105，測試 21 個檔案 +368／−99）。
審閱者：Fable 5.2（唯讀，只新增本檔）。流程：一般流程的最終 review（`DEVELOPMENT_WORKFLOW.md` §3.3）。環境是 Linux，沒有真正的 NVDA、Windows 與音效裝置；同時最多 3 個測試行程。

依據：

- spec `docs/superpowers/specs/2026-12-30-phase67-old-nvda-and-plain-breaks-design.md`（使用者決定 D1、D2、每個版本三項小檢查、三個 phase 合成一個；協調者的預設 O1–O5，使用者還沒有確認）；plan `docs/superpowers/plans/2026-12-30-phase67-old-nvda-and-plain-breaks.md`（Review Focus 1–5）；進度帳本 `.superpowers/sdd/2026-12-30-phase67-old-nvda-and-plain-breaks/progress.md`（3 行 `Ruling:`）；`DEVELOPMENT_WORKFLOW.md` §3.3、§7、§8。
- 行號以 `25d1d4dd` 為準：`G:` = `addon/globalPlugins/WorldVoice/`，`W:` = `addon/synthDrivers/WorldVoice/`，`T:` = `tests/`，`N<版本>:` = `ref/nvda` 的 `release-<版本>` tag。「舊」指 `master` `61abe630`，「新」指 `25d1d4dd`。
- 實作者的報告、帳本與 spec 的說法都只當作說法。下面每一項都註明是「執行」還是「閱讀」得到的。管線的比對程式是我自己寫的。spec 作者的音效模型我讀過、對過 NVDA 的 C++ 之後才拿來用，而且是接在分支最後的程式上重跑。
- 使用者已經決定：spec §2.4 第 1 點的 stop 競爭在這個分支 merge 之後另外修。這裡只檢查這個分支有沒有讓它比 spec 說的更糟。

## 結論

**可以 merge。** Critical 0、Important 0、Minor 3（F1–F3）。三項都不影響語音：F1 與 F3 是測試與工具，F2 是更新說明的用詞。

- **D1 成立（閱讀＋執行）。** NVDA 2024.2 到 2025.3 的 token 確實是整數，2026.1 起才是 `HANDLE`。修正只有一個函式 `_isLive`，兩個用到的地方都對。DRAIN 在舊版用得到的每個播放器函式都存在，寫法和 NVDA 自己的驅動程式相同。在 12 組「版本×播放器」的計時模型上，分支最後的程式每一段都在音訊播完後 1 到 3 毫秒結束，沒有提早；取消、暫停、暫停後取消、結束合成器都沒有卡住。
- **不需要退回 LEGACY_DONE（閱讀＋執行）。** 兩種方式對播放器做的是同一組呼叫，差別只在 `idle()` 由哪個執行緒呼叫，以及每次取消多一次 stop。OneCore 的原生程式從 2024.2 到 2026.1 完全相同；2025.2、2025.3 的 WASAPI 播放器和 2026.1 以上（DRAIN 現在就在用的版本）邏輯相同。真的出問題時，隱藏設定 `legacyDone` 仍然可以手動切回。
- **stop 競爭沒有比 spec 說的更糟（閱讀＋執行）。** 模型裡每次取消 DRAIN 做 5 次 stop、LEGACY_DONE 做 4 次，和 spec 相同。讀 C++ 的結果是：第一個 stop 之後，送音訊的執行緒最多再寫一塊就離開，所以兩種方式真正暴露的都是每次取消的第一個 stop。我判斷實際機會幾乎相同，spec 說的「略高」是保守的說法。
- **WorldVoice 自己的輸出完全沒變（執行）。** 我的比對在 11 萬句上，WorldVoice 的結果新舊逐項相同。
- **其他合成器只少了重複的那一次停頓（執行）。** 同樣的 11 萬句裡有 1,008 句不同，全部是「兩個相鄰而且相同的停頓少了第二個」，文字與其他指令都沒有變。新版其他合成器的結果，等於 WorldVoice 的結果把停頓換成普通的 `BreakCommand`（92,049 句，沒有例外；舊版有 837 句不符合）。
- **其他合成器拿不到 WorldVoice 的停頓類別（執行）。** 另外 3 萬句裡隨機讓階段失敗（其中 7,525 句是九個階段全部失敗），並在輸入放進 WorldVoice 的停頓：新版輸出裡的每一個停頓都是普通的 `BreakCommand`。舊版有 1,496 句會把 WorldVoice 的類別交出去（全部階段失敗時），這個分支順便補上了。
- **測試可信，有一個缺口（F1）。** 我在 scratch 複本做了 32 個錯誤。改產品程式的 26 個全部被抓到。改測試載入器的 6 個全部存活：沒有任何測試確認「各版本的檢查」跑的真的是那一版的原始碼。現在跑的確實是那一版（我另外查過）。
- **數字和實作者相同。** 完整測試 3446 passed、1 skipped；引擎套件 751 passed；九個版本各跑一次 spec §2.7 的指令，沒有失敗；prek、`git diff --check`、受保護路徑都乾淨。
- **merge 不等於可以發佈。** spec §10 寫明：D1 要先在真正的 NVDA 2025.3 上通過手動測試，才能發佈 7.2。這一點我同意，也無法代替。

建議：F1 便宜（兩個小測試，我在複本試過可行），merge 前順手做。F2 是使用者看得到的文字，請協調者交給使用者決定。F3 是一行，可以一起做。

## Critical

無。

## Important

無。

## Minor

### F1. 沒有測試確認「各版本的檢查」跑的是那一版的原始碼（`T:test_engines_on_nvda_releases.py:21-28`、`T:engine_contract_harness.py:115`、`:136`、`:163`、`T:nvda_releases.py:65`、`:107-117`）

- **現在是對的（執行）。** 我在複本加了一項檢查，讀每個驅動程式 `SynthDriver.__init__` 的原始碼標籤（`__code__.co_filename`）：22 組「引擎×版本」都是 `release-<版本>/synthDrivers/…`，eSpeak 的 `_espeak` 也是（88 passed）。帳本記的紅燈（修正前 OneCore 在 2024.2 到 2025.3 有 6 個失敗）也只有真的載入舊版原始碼才會出現。
- **缺口（執行）。** 把載入器改壞，所有測試照樣通過：

  | 改壞的地方 | 跑的測試 | 結果 |
  | --- | --- | --- |
  | `load_release_driver` 不管版本，一律載入工作目錄 | 用到 harness 的 12 個測試檔 | 418 passed |
  | OneCore 的 adapter 不把 `release` 傳下去（`:163`） | 同上 | 418 passed |
  | eSpeak 的 adapter 不傳（`:115`） | 同上 | 418 passed |
  | SAPI5 的 adapter 不傳（`:136`） | 同上 | 418 passed |
  | eSpeak 的 `_espeak` 固定用工作目錄（`T:espeak_drain_harness.py:318`） | 同上 | 418 passed |
  | `DEFAULT_RELEASE` 不讀環境變數（`T:nvda_releases.py:65`），以 `WORLDVOICE_NVDA_RELEASE=2025.3` 執行 | 4 個測試檔 | 200 passed |

- **為什麼會這樣。** 修正之後，OneCore 在新舊版本的行為相同。所以不管實際載入哪一版，三項檢查都會通過。
- **失敗情境。** 以後有人整理這幾個 harness，不小心讓版本參數失效。66 個各版本測試和九次完整檢查都會繼續是綠燈，實際上只是把目前的 NVDA 跑了 22 次。使用者同意「每個版本三項小檢查」是為了守住舊版 NVDA；在 commit 進去的測試裡，這個守門只在修正的當下被證明過一次，而且只有 OneCore。
- **建議修法（兩個測試合計十幾行，我在複本試過）。**
  1. 在 `T:test_engines_on_nvda_releases.py` 加一項，檢查載入的原始碼標籤。加上之後，上表前五個錯誤分別有 22、9、9、4、9 個失敗。我試的寫法：

     ```python
     def test_the_drivers_are_those_of_the_release(engine):
         sources = {engine.env.base.SynthDriver.__init__.__code__.co_filename}
         if engine.engine == "Espeak":
             sources.add(sys.modules["synthDrivers._espeak"].initialize.__code__.co_filename)
         assert all(source.startswith(f"release-{engine.release}/") for source in sources), sources
     ```

  2. 再加一個不指定版本的測試：載入的原始碼要符合 `WORLDVOICE_NVDA_RELEASE`，沒有設定時是工作目錄。放在 spec §2.7 的指令會跑到的檔案裡，或是把 `T:test_engines_on_nvda_releases.py` 加進那個指令。加上之後，第六個錯誤在設了環境變數時有 1 個失敗；沒設與設成 2025.3 時，正確的程式都是 89 passed。

### F2. 更新說明兩行的用詞（`addon/doc/zh_TW/readme.md:136`、`:137`）

- **整體沒有問題。** 兩行都放在「WorldVoice 7.2 更新」的最後，文字自然，內容和程式相符。「NVDA 的事件記錄」和 `:143` 以及 NVDA 自己的用詞一致。「作用範圍」「所有合成器(全域)」「數字模式」「不處理」「數字分組位數」「移除停頓位置的指定標點符號」都和 `addon/locale/zh_TW/LC_MESSAGES/nvda.po` 相同。
- **三個小地方（閱讀）。**
  1. `:136`「和在 NVDA 2026.1 之後一樣」：「之後」可以讀成不包含 2026.1。同一份文件 `:156` 的寫法是「NVDA 2025.3 以上版本」。
  2. `:137`「啟用標點停頓」：介面與 `:59`、`:61` 的名稱是「啟用標點停頓控制」。同一句後半的「移除停頓位置的指定標點符號」用的是完整名稱。
  3. `:137` 的條件少一項：數字之間的符號（例如「.」）要在「標點停頓字元」裡，而那個欄位預設是空的。少了這一項，以前也不會重複停頓。
- **建議。** 文字是使用者看得到的，由使用者決定。例如：
  - `:136` 改成「……OneCore 引擎現在和在 NVDA 2026.1 以上版本一樣，以每一段語音是否播放完畢來決定何時繼續。……」
  - `:137` 改成「……如果數字模式為「不處理」、數字分組位數大於 0，而且開啟「啟用標點停頓控制」與「移除停頓位置的指定標點符號」，數字之間的符號又在「標點停頓字元」中，「3.14」、「18.0.0」這類文字的數字之間現在只停頓一次，和使用 WorldVoice 時相同。以前會連續停頓兩次以上。」
  - 保留現在的文字也不算錯。其他語言的說明依慣例等 zh_TW 定稿後一起同步，這兩行要記得帶過去。

### F3. 照 `pyproject.toml` 的設定跑不完 mutmut，這次的 mutmut 是怎麼跑的也沒有記錄（`T:test_nvda_release_names.py:239`、`pyproject.toml:127`、帳本第 16 行、spec §10）

- **事實（執行）。** 在 scratch 複本只把 `source_paths` 縮成 spec 指定的三個檔案，執行 `mutmut run`：產生 327 個 mutant，然後停在收集階段：`1 failed, 1131 passed, 4 skipped`，`failed to collect stats. runner returned 1`。
- **原因。** 失敗的是 `test_the_oldest_release_has_every_nvda_name_imported_at_load`。mutmut 改寫過的檔案會 import `mutmut.mutation.trampoline`，這個守門測試把它當成「NVDA 2024.2 沒有的名稱」。測試是 phase 64 加的，`master` 上就是這樣，不是這個分支造成的。同一類的測試已經有現成的寫法：`T:test_listeners.py:109` 的 `skipif(running_under_mutmut(), …)`。`pyproject.toml:127` 只排除了 `test_hygiene_guards.py`。
- **和這個分支的關係。** spec §6 把 mutmut 列為 merge 前的檢查，帳本記了「327 mutants, 316 killed, 11 survived」。要得到這個結果，一定先繞過了上面的失敗。帳本與 spec §10 都沒有寫怎麼做的，實作者的 scratch 裡也沒有留下。
- **我的結果（執行）。** 在複本替那個測試加上略過的標記後重跑：327 個 mutant，316 個被抓到，11 個存活，和帳本完全相同。存活的就是 spec §10 列的那 11 個（見「mutmut 存活的 mutant」）。所以數字可信，缺的只是做法的記錄。
- **失敗情境。** 下一個動到核心決策模組的階段照 `DEVELOPMENT_WORKFLOW.md` §7 跑 mutmut，會直接失敗；或是每次用不同的繞法，數字無法互相比較。
- **建議修法。** 在 `T:test_nvda_release_names.py:239` 的測試加上 `@pytest.mark.skipif(running_under_mutmut(), reason="mutmut's copy imports mutmut")`（一行，另加一個 import）。在修正記錄寫明這次是怎麼跑的。

## 審閱者自行驗證的項目

scratch 都在本次工作階段的暫存目錄 `phase67-review/`：`tip`、`base` 是兩個 commit 的匯出（各有指向 `/workspace/WorldVoice/ref` 的 symlink），`mut` 是做突變用的乾淨複本，`exp` 是接上音效模型的複本，`clone` 是跑 prek 用的 clone。在 worktree 裡我只跑過測試與唯讀的指令，`git status --short` 一直是空的。主要的 checkout、`ref/` 與引擎的儲存庫都沒有動。

| 項目 | 指令 | 結果 |
| --- | --- | --- |
| 完整測試 | 把 `tests/test_*.py` 分成三組同時跑，每組 `python3 -m pytest -q -p no:cacheprovider` | 1084 passed＋1 skipped、1153 passed、1209 passed，合計 **3446 passed、1 skipped**，和實作者相同 |
| 引擎套件的測試 | 交辦的指令執行一次，沒有改動任何引擎檔案 | 751 passed，0 failed，0 errors，0 skipped |
| spec §2.7 的指令，九個版本各一次 | `WORLDVOICE_NVDA_RELEASE=<版本> python3 -m pytest -q <十個檔案>`，一次三個版本 | 2024.2 到 2025.2：各 227 passed、84 skipped（略過的都是 SAPI5，那些版本用 NVDA 自己的 SAPI5 驅動程式）。2025.3 到 2026.3beta6：各 311 passed。沒有失敗 |
| 未知的版本、空的環境變數 | `WORLDVOICE_NVDA_RELEASE=2031.1`、`WORLDVOICE_NVDA_RELEASE=`，各跑 `tests/test_nvda_ready.py` | 前者 1 failed、13 errors（不是略過）；後者 14 passed |
| prek | `prek run --all-files`，在 scratch 的 clone（`25d1d4dd`） | 8 個 hook 全部 Passed，clone 沒有被改動 |
| ruff | `ruff check addon tests`、`ruff format --check addon tests` | All checks passed；251 files already formatted |
| 空白 | `git diff --check 61abe630...25d1d4dd` | 沒有輸出 |
| 受保護路徑與 spec 說不會動的地方 | `git diff --stat 61abe630...25d1d4dd -- 'addon/synthDrivers/WorldVoice/driver/*/driver/*' …/driver/sonic/ …/unicodeScripts/script_data.py …/unicodeScripts/unspaced_common_data.py addon/core addon/locale …/WorldVoice/runtime …/bridge/completionPolicies.py docs/engine-interface.md`；`git ls-files …/driver/Neural …/driver/IBM` | 都沒有輸出 |
| commit 訊息 | `git log --format='%h %s%n%b' 61abe630..25d1d4dd` | 16 個都是英文、有類型前綴、沒有 Co-Authored-By |
| token 的型別 | 讀九個版本的 `synthDrivers/oneCore.py` | 2024.2 到 2025.3：`ocSpeech_initialize` 沒有設 `restype`，token 是整數。2026.1 起是 `HANDLE`。和 spec §2.1 相同 |
| OneCore 的原生程式 | `git diff --ignore-cr-at-eol release-2024.2 release-<版本> -- nvdaHelper/localWin10/oneCoreSpeech.cpp …/oneCoreSpeech.h` | 2024.3、2025.1、2025.3、2026.1 都沒有差別。2026.2 才多 25 行，是新的標點靜音函式 |
| WASAPI 的原生程式 | 同樣的比對，`nvdaHelper/local/wasapi.cpp` | 2024.2＝2024.4；2025.2＝2025.3；2026.1＝2026.3beta6。2025.3 到 2026.1 只改了授權文字與三處型別轉換。`stop()` 在 2025.1 以前會在呼叫它的執行緒做 `Reset()`，2025.2 起不會 |
| `nvwave.py`，2025.3 到 2026.1 | `git diff` | 只是把 `NVDAHelper.localLib.wasPlay_*` 換成 `wasapi.wasPlay_*`、搬移 `WAVEFORMATEX`，`feed` 多一次 `string_at` |
| wrapper 用到的 NVDA 名稱與呼叫方式 | 逐一對 2024.2、2025.1、2025.3、2026.1、2026.3beta6 的 `oneCore.py` | `ocSpeech_speak(token, 文字)`、設定函式 `(token, c_double)`、兩個 SSML 轉換器的建構參數、`WAVE_HEADER_LENGTH`、`HUNDRED_NS_PER_SEC`，都存在，而且和 NVDA 自己的寫法相同。播放器只用到 `feed`、`idle`、`open`、`pause`、`stop`、`sync`，WinMM 與 WASAPI 的播放器在每個版本都有，參數相同 |
| 計時的音效模型 | `python3 -m pytest -q -s tests/test_exp_audio.py`，在 `exp` 複本：分支最後的 wrapper＋該版本真正的 `oneCore.py` 與 `nvwave.py`＋模型裝置，12 組「版本×播放器」 | 127 passed、6 skipped（WinMM 沒有「拒絕 reset」的測試），82 秒。細節見下一節 |
| 管線新舊比對，一般輸入 | 我的 `test_dump_pipeline.py`，在 `base` 與 `tip` 各跑三次（種子 1：2 萬句；種子 20261230：6 萬句；種子 5：3 萬句，字元集偏重漢字與空白），再用 `cmp2.py` 比 | WorldVoice：11 萬句沒有任何差別。其他合成器：230＋740＋38 句不同，全部是「相鄰而且相同的兩個停頓少了第二個」；不同的句子都是數字模式「不處理」、分組位數大於 0、開啟移除與標點停頓。其他合成器的每一個停頓都是普通的 `BreakCommand` |
| 同上：其他合成器是否等於 WorldVoice 的結果換成普通停頓 | 同一支程式，只看輸入沒有 `WVLangChangeCommand` 的句子 | 新：16,703＋50,167＋25,179 句全部相等。舊：190＋616＋31 句不相等 |
| 這些輸入抽到的停頓類別 | 統計前 8 萬句的 WorldVoice 結果 | 數字停頓 25,935 句、數字邊緣 27,108、項目邊緣 9,586、項目內標點 15,778、標點 1,747、分段 8,517、空白停頓 69（第三次另有 2,060） |
| 管線新舊比對，階段失敗＋輸入帶 WorldVoice 的停頓 | 我的 `test_dump_failing.py`，種子 77，3 萬句，其他合成器；每個階段依機率在開頭或讀到一半時丟例外 | 有階段失敗的 20,633 句，九個階段全部失敗的 7,525 句，輸入帶 WorldVoice 停頓的 5,968 句。**新版輸出裡不是普通 `BreakCommand` 的停頓：0 句。舊版：1,496 句**（都是全部階段失敗）。新舊相同 28,323 句；只差類別 1,496 句；少一個重複停頓 179 句；另外 2 句見下 |
| 上面的另外 2 句 | 我的 `test_two_cases.py` | 輸入本身帶一個 `NumberBreakCommand`、後面的文字以標點開頭時，舊版把那個停頓併掉，新版留著。新版和 WorldVoice 拿到同一個輸入時的結果相同。只有把 WorldVoice 處理過的序列再交給別的合成器念才會遇到，文字不受影響 |
| 範圍不是「所有」時，其他合成器的文字 | 我的 `test_effective_identity.py`：真正的 `PipelineSettings.effective(False)`，4,000 句 | 舊：2,066 句被改動（數字被切開或逗號被拿掉）。新：0 句。這只在管線還註冊著的時候才有差別，見 O4 |
| 新的 property 測試抽到什麼 | 在複本的測試裡加計數，跑一次 | 302 個例子裡，七種 WorldVoice 停頓類別出現六種（最少的是標點停頓 6 次）。空白停頓這一次沒有抽到：字元集裡有漢字與空白，但機率低。要穩定涵蓋的話，加一行 `@example(["第 章"], "none", 0, 0, "", False, 0, 10, 0)` 即可（我試過：正確的程式通過，突變 12 失敗）。不列為發現，因為空白停頓另有專屬的測試 |
| 各版本的檢查載入的是哪一版 | 在複本加 F1 建議的檢查 | 88 passed，22 組都是該版本的原始碼 |
| 測試的突變 | 我的 `mutate.py`＋`mrun.sh`，一次一個，每次用新的複本 | 32 個：改產品程式的 26 個全部抓到；改測試載入器的 6 個全部存活（F1）。見下表 |
| mutmut | scratch 複本，`source_paths` 只留 `pipeline/registry.py`、`breaks.py`、`settings.py`，`mutmut run --max-children 2` | 照原設定：停在收集階段（F3）。替守門測試加上略過標記後：327 個 mutant，316 killed，11 survived，和帳本相同 |
| 殘留的名稱 | `grep` 於 `addon`、`tests`、`tools`，以及 `ref/Neural`、`ref/IBM` | `loadParameter`、`guardErrors(callback=`、`_shared_characters_mode`、`_EDGE_MARKER`、`_edge_kind`、`_plain_break`、`worldvoice_number_edge`、`_DLTChoice` 都沒有殘留的使用者。產品程式裡沒有過時的「每個階段之後」「已知限制」「標記」註解 |
| 停頓在日誌裡的樣子 | 讀 `N2024.2:speech/commands.py:186-187`、`N2026.3beta6:…:210-211`，以及 `W:pipeline/breaks.py` | NVDA 的 `BreakCommand.__repr__` 對每個子類別都印 `BreakCommand(time=…)`，WorldVoice 的子類別沒有自己的 `__repr__`。所以管線日誌的列不變，和 spec §3.2 相同 |
| Python 3.11 的語法 | `ast.parse(原始碼, feature_version=(3, 11))`，內層驅動程式以外的 93 個檔案 | 沒有錯誤。這只查得到一部分語法，見「無法驗證的項目」 |

### 32 個突變

「抓到」後面是失敗的測試（只列主要的）。

| | 突變 | 結果 |
| --- | --- | --- |
| 1 | `get_segment_drain_support` 改回讀 `.value` | 抓到：`test_drain_is_selected_without_a_warning[OneCore-2024.2]` 到 `[OneCore-2025.3]`，6 個 |
| 2 | `_releaseParentNative` 改回 `token is not None and token.value` | 抓到：`test_onecore_a_failing_step_after_the_token_terminates_it_and_releases_the_host[2025.3]` 等 2 個 |
| 3 | `_isLive` 一律回傳 True | 抓到：4 個。兩種 token 的 `test_onecore_a_null_token_is_not_terminated`、`test_onecore_a_failing_nvda_constructor_releases_the_host`、`test_capability_rejects_partial_initialization[token]` |
| 4 | `_isLive` 改成 `token is not None` | 抓到：同樣的 4 個 |
| 5 | OneCore 的 profile 改回 `wasapi_dependent=True` | 抓到：只有 `test_the_audio_mode_reads_default` |
| 6 | 最後不做 plain break | 抓到：18 個，包含 `test_another_synth_gets_plain_breaks_when_every_stage_fails` |
| 7 | WorldVoice 也做 plain break | 抓到：7 個 |
| 8 | 改回每個階段之後都做（舊的行為） | 抓到：7 個，包含 `test_other_synths_keep_the_punctuation_pause_through_the_filter` 與新的 SSML 測試 |
| 9 | 把轉換放進最後一個階段的 `try` 裡 | 抓到：3 個，包含 `test_a_failing_stage_is_skipped[…-other]` 與「全部階段失敗」的測試 |
| 10–14 | `_plain_breaks` 分別漏掉數字、分段、空白、項目內標點、標點停頓 | 都抓到：9、3、1、5、2 個。新的 property 測試抓到其中四種。漏掉空白停頓的那一個它沒抓到，只有 `test_a_synth_without_roles_gets_a_plain_space_pause` 抓到 |
| 15 | 轉換後的時間變成 0 | 抓到：18 個 |
| 16–18 | `effective()` 分別少關 `number_mode`、`group_size`、`segment_length` | 都抓到：`test_effective_matches_the_old_synth_scoping` |
| 19 | 未知的時間點照原樣讀出 | 抓到：`test_an_unknown_stored_timing_reads_as_after` 三個參數等 5 個 |
| 20 | 未知的時間點讀成「之前」 | 抓到：4 個，包含 `test_an_unknown_stored_timing_selects_after` |
| 21、22 | `update()` 不檢查時間點；寫入之後才檢查 | 都抓到：`test_unknown_timing_is_rejected_before_any_write` |
| 23 | `DETECTION_TIMINGS` 兩個值對調 | 抓到：6 個 |
| 24–26 | `guardErrors` 不顯示錯誤；不記日誌；把例外丟出去 | 都抓到：`test_a_failing_handler_is_logged_and_shown_once` 等 |
| 27–32 | 測試載入器的六個錯誤（F1 的表） | **全部存活**（F1） |

### 我怎麼用 spec 作者的音效模型

- 模型是 spec 階段 scratch 裡的 `audio_models.py` 與 `test_exp_audio.py`，不是 commit 進去的測試。WASAPI 的部分是把 `wasapi.cpp` 的 `feed`、`sync`、`stop`、`completeStop`、`pause`、`resume` 逐行改寫成 Python；WinMM 的部分是一個照實際時間播放的佇列。
- 我先把它和 `N2024.2:nvdaHelper/local/wasapi.cpp` 逐段對過（閱讀）：`feed` 的等待與 `stopping` 檢查、`sync` 在暫停時繼續等而在 stop 之後離開、舊的 `stop()` 會 `Reset()`、32 位元的毫秒換算，都和 C++ 一致。它沒有模擬裝置切換，「緩衝區正在寫入」的時間幾乎是零，所以競爭要用注入的方式製造。
- 然後把它接到分支最後的程式上跑（執行），不是 spec 階段的原型：
  - 900 毫秒與 250 毫秒的兩段，12 組都在最後一個樣本之後 1 到 3 毫秒收到 `SEGMENT_DRAINED`，沒有提早；選到 DRAIN，沒有警告。
  - 播放中取消、尾段取消、尾段暫停（暫停期間不結束，恢復後才結束）、送音訊時暫停再取消、音訊到達前暫停、播放中結束合成器：都通過，下一段照常念出。
  - 每次取消的 stop 次數：DRAIN 5.0 次，其中 WASAPI 有 2.25 到 3.0 次發生在送音訊的期間，WinMM 是 0；LEGACY_DONE 4.0 次，其中 2.0 次。和 spec §2.4 相同。
  - 注入一次被拒絕的 reset：2024.2 到 2025.1 會讓 OneCore 鎖住，2025.2 以上沒有影響；DRAIN 與 LEGACY_DONE 一樣。和 spec §2.4 相同。

## D1 的風險，逐項判斷

1. **segment 會不會提早或永遠不結束。** segment 在播放器的 `idle()` 回傳時結束（`W:driver/OneCore/__init__.py:189-208`）。每個版本的 `idle()` 都先 `sync()`。WASAPI 的 `sync` 等到播放位置追上送出的音訊，只有 stop 或裝置消失才提早離開；暫停時狀態仍是 playing，所以繼續等。WinMM 的 `sync` 等最後一塊的完成旗標或 stop。閱讀與模型的結果一致。
2. **取消。** `cancel()`（`:615-650`）先 stop 放開等待，再復原暫停，再 stop 一次。舊版播放器的 stop 都會叫醒等待的人。模型裡 12 組都在 2 秒內回來，被取消的那一段沒有任何事件。
3. **暫停。** 舊版的 `pause` 不需要 `sync` 佔用的鎖（WinMM 只拿裝置鎖），所以等待中可以暫停。模型裡尾段暫停 0.6 秒，播放量不到 15 毫秒，期間沒有結束事件。
4. **結束合成器。** `terminate()`（`:679-699`）先擋住新的工作、分離 callback、取消，再呼叫 NVDA 的 `terminate`。舊版 NVDA 的 `terminate` 之後 token 是 `None`，`_isLive(None)` 為假。模型裡播放中結束，3 秒內回來。
5. **裝置錯誤。** 2024.2 到 2024.4 的 `feed` 會把 Windows 的錯誤丟出來，2025.1 起只記日誌。丟出來時 `_segmentPlayback`（`:466-504`）記在那一段上並 stop 播放器，那一段失敗，整個朗讀要求結束一次。這和 2026.1 以上現在的行為相同，但和舊版 NVDA 上以前的行為不同，見「使用者還沒有確認的預設」第 2 點。
6. **stop 競爭。** DRAIN 多的那一次 stop，是 segment 的 token 被取消時由 `SegmentHost` 做的（`W:runtime/segmentHost.py:588`，經 `W:driver/OneCore/__init__.py:179-182`），這個檔案沒有改。它發生在送音訊的期間，所以模型裡「送音訊期間的 stop」是 3 次對 2 次。但 2025.1 以前的 `stop()` 一開始就把狀態設成 stopping（`N2025.1:nvdaHelper/local/wasapi.cpp` 的 `WasapiPlayer::stop`），`feed` 的迴圈每一圈開頭都會檢查它，所以第一個 stop 之後最多再寫一塊。後面的 stop 要撞上寫入，得剛好落在那一塊的複製期間。
7. **WinMM。** OneCore 建立播放器時沒有給 `closeWhenIdle`，預設是 `False`（`N2024.2:nvwave.py:208`），所以每一段結束時的 `idle()` 不會關閉裝置。`sync()` 等待時只拿 `_lock`，`pause` 與 `stop` 拿的是 `_waveout_lock`，所以等待中可以暫停與停止（`N2024.2:nvwave.py:433-552`）。
8. **32 位元與 Python 3.11。** 舊版 NVDA 是 32 位元、Python 3.11。token 當整數傳給沒有 `argtypes` 的函式，和 NVDA 自己的寫法相同。DRAIN 才會走到的程式（`prepare`、`_segmentPlayback`、`drain`）只用到 `wave`、`io`、`ctypes`，沒有 3.12 以後才有的東西（閱讀）。這一點沒有辦法在這裡執行。

## 其他合成器的停頓，逐條路徑判斷

- **建立 WorldVoice 停頓類別的地方**只有四個檔案裡的階段（`W:pipeline/numberStages.py`、`punctuation.py`、`segments.py`、`unspaced.py`），都只經過 `run_stages`。`items.py:32` 與 `sayAll.py:35` 建立的本來就是普通的 `BreakCommand`。`run_stages` 只有 `pipeline_filter` 一個呼叫者。
- **階段失敗。** 轉換在迴圈之後、`try` 之外（`W:pipeline/registry.py:190`），所以不管哪些階段失敗都會做。突變 6、9 與上面的 3 萬句確認了這一點。
- **排在我們前後的其他附加元件。** 我們的 handler 排在最前面（`:223`）。排在後面的過濾器，在其他合成器說話時看到的仍然是普通的停頓，和舊版相同。`_plain_breaks` 用 `isinstance`，所以輸入裡別人的 `BreakCommand` 子類別也會變成普通的，舊版也是這樣。
- **讀出全部。** `sayAll.py` 沒有改，停頓是普通的。
- **範圍與組態切換。** 範圍不是「所有」時管線不註冊。`effective()` 現在多關三個欄位，就算管線在切換的瞬間還註冊著，其他合成器的文字也原樣通過（上表：舊 2,066 句被改動，新 0 句）。
- **設定讀不到。** `pipeline_filter` 把收到的序列原樣交回（`:204-213`），不做轉換。這和 `master` 相同，也是 spec §3.3 寫明要保留的行為。只有輸入本身已經帶著 WorldVoice 的停頓時才有差別，那需要有人把 WorldVoice 處理過的序列再拿去給別的合成器念。
- **管線日誌。** 列的內容不變（見上表）。少了重複停頓的那些句子，標點階段之後的那一列會少一個停頓，這是預期的。

## Review Focus

| | 項目 | 判斷 |
| --- | --- | --- |
| 1 | 其他合成器說話時有階段失敗，仍然只拿到普通的停頓；全部階段失敗、輸入又帶著 WorldVoice 的停頓時也一樣 | 成立（執行）。突變 6、9 被抓到；3 萬句裡新版沒有任何例外，舊版有 1,496 句 |
| 2 | 文件或 NVDA 自己在數字旁邊放了停頓，其他合成器的結果和 WorldVoice 一樣長 | 成立（執行）。我的輸入有隨機的普通停頓（0、10、30 毫秒）：92,049 句全部相等。新的 property 測試也會抽普通停頓 |
| 3 | 舊版 NVDA 上 OneCore 說話時使用者按停止：被停掉的文字不回報任何事，下一段照常念出 | 成立（執行）。各版本的第三項檢查；模型裡播放中與尾段取消，12 組都通過 |
| 4 | 舊版 NVDA 上 OneCore 在 NVDA 建好 token 之後起不來：token 只釋放一次，空的 token 不釋放 | 成立（執行）。突變 2、3、4 都被 2025.3 的測試抓到 |
| 5 | `nvda.ini` 裡是未知的偵測時間點：會偵測語言，開啟與儲存面板都不寫入 | 成立（執行＋閱讀）。突變 19、20 被抓到。`get()` 是唯一建立設定的地方（`W:languageDetection/settings.py:59`），寫入時間點的只有面板，而且只在使用者改了選項時才寫（`G:panels/detection.py:151`） |

## 各項 Ruling 的判斷

| | Ruling | 判斷 |
| --- | --- | --- |
| a | Task 2：`test_onecore_a_null_token_is_not_terminated` 也在 2025.3 上跑 | 合理。修正同時決定兩種 token 的結果；突變 3、4 在兩種 token 上都由它抓到 |
| b | Task 2：新增 `test_the_audio_mode_reads_default` | 合理，而且必要。突變 5 只有它抓得到，引擎合約的音效模式檢查抓不到 |
| c | Task 8：用 package-driver 的逐位元組比對，取代已經不存在的 `export --check` | 合理。這個分支沒有動 `addon/core/`（執行：diff 沒有輸出），所以隨附的引擎和 `master` 逐位元組相同。那個比對我沒有重做；引擎套件的測試是 751 passed |
| — | 帳本的 Note：未知的版本會失敗，不是略過 | 合理，和 spec §2.7 相同。我試過 2031.1：1 failed、13 errors。打錯版本號不會變成綠燈 |
| — | 帳本的 mutmut 那一行 | 數字我重現了，但怎麼跑的沒有記錄，見 F3 |

## mutmut 存活的 mutant

我自己跑的結果（做法見 F3）和 spec §10 相同：327 個 mutant，316 個被抓到，11 個存活。`pipeline/breaks.py` 的 mutant 全部被抓到。11 個我都用 `mutmut show` 看過 diff：

| 存活的 mutant | 數量 | 判斷 |
| --- | --- | --- |
| `_Outage.__init__`、`_Outage.ends` 把 `False` 存成 `None`（`W:pipeline/registry.py:55`、`:64`） | 2 | 等價。這個值只被 `not self._ongoing` 讀（`:59`） |
| `register_stages`、`unregister_stages` 的 debug 文字改成 `None`、前後加 XX、改成大寫 | 6 | 只是除錯日誌的文字，沒有程式讀它 |
| `moveToEnd(pipeline_filter, None)`、不給第二個參數（`:223`） | 2 | 等價。NVDA 的預設是 `False`（`N2024.2:extensionPoints/util.py:127`、`N2026.3beta6:extensionPoints/util.py:138`），`None` 也是假值 |
| `PipelineSettingSpec.convert` 的下限 `<=` 改成 `<`（`W:pipeline/settings.py:116`） | 1 | 等價。會重設的只有 `group_size` 與 `segment_length`，兩者的下限與預設值都是 0，所以 0 只是被「重設」成 0 |

和 spec §10 的說法一致，沒有需要補的測試。

## 使用者還沒有確認的預設

使用者聽得到或看得到的在前。

1. **O1：沒有任何版本或音效模式會自動退回 LEGACY_DONE。** 使用者同意的是「和新版一樣走 DRAIN」，不留自動退路是協調者定的。我的判斷：合理，理由見「D1 的風險」。手動的退路還在（隱藏設定 `legacyDone`）。
2. **舊版 NVDA 上，OneCore 一段語音失敗時的行為變了（spec §2.3，不在 O1–O5 的表裡）。** 照 spec 的說法，以前會接著念下一段；連續失敗五次時 NVDA 會換合成器（`N2024.2:synthDrivers/oneCore.py:431-441`，我讀過）。現在和 2026.1 以上相同：整個朗讀要求結束一次，按任何鍵就恢復；DRAIN 的路徑不呼叫 NVDA 的那個函式，所以不會自動換合成器。在 2024.2 到 2024.4 上，送音訊時音效裝置出錯就屬於這一種。更新說明沒有寫這一點。
3. **O3：未知的偵測時間點讀成「之後」。** 以前這種情況完全不偵測語言，而面板顯示「之前」；現在會偵測，面板顯示「之後」。只有手動改過 `nvda.ini` 才會遇到。我同意。
4. **更新說明兩行的文字（F2）。**
5. **stop 競爭與 7.2 發佈的先後。** 使用者已經說 merge 之後再修。在修好之前，2024.2 到 2025.1 的使用者遇到它的機會，照 spec 的說法是略高，照我讀 C++ 的判斷是幾乎相同。請協調者確認那個修正會不會趕在 7.2 發佈之前。
6. **O4：`effective()` 多關三個欄位。** 一般使用沒有差別，因為那個範圍下管線不會註冊。它是保險。我同意。
7. **O2：環境變數叫 `WORLDVOICE_NVDA_RELEASE`。** 只有開發時用得到。
8. **O5：多兩份舊 spec 加了更正的註記。** 四份的註記我都讀過，寫法一致，舊的文字用刪除線保留。另外有三份舊 spec 順帶提到那個標記（`2026-10-26-phase38-pipeline-split-design.md:28`、`:73`，`2026-11-03-feat-segment-pause-design.md:155`、`:170`，`2026-11-09-fix-leading-punctuation-language-design.md:165`）。它們描述的是當時的程式，不是決定，我認為不必加註。
9. **其他語言的說明文件還沒有這兩行。** 依慣例等 zh_TW 定稿後同步。

## Windows 檢查清單

照 spec §6.1 做，不重抄。依我檢查的結果，最值得花時間的是：

1. **NVDA 2025.3 上的第 1 到 4 步與第 7 步。** 這是發佈 7.2 的條件。第 7 步的日誌不該再有 `WorldVoice OneCore uses LEGACY_DONE`。
2. **第 2 步在 2025.1 或任何 2024.x 上。** 快速交替按 Ctrl 與方向鍵 30 秒。OneCore 如果沉默而且日誌有 stop 的錯誤，那是 spec §2.4 的舊競爭；請照 spec 說的用 `legacyDone` 再試一次，記下兩邊各幾次。
3. **第 9 步（2024.x 關掉 WASAPI）。** WinMM 是另一個播放器，DRAIN 從來沒有在它上面跑過，我這邊只有模型的結果。
4. **其他合成器的停頓。** 用 spec 寫的那組設定念「18.0.0」「3.14」「1,2,3」，再把數字模式改成數值模式念一次，確認沒有其他地方的停頓變了。

## 分支以外的觀察（不計入上面的數字）

- **`DEVELOPMENT_WORKFLOW.md` §7 還沒有各版本的指令。** spec §2.7 說這由協調者補，因為那個檔案不在儲存庫裡。目前還沒補。
- **`W:__init__.py:372`、`:551` 仍然寫字串 `"after"`、`"before"`。** 新的常數 `TIMING_AFTER`、`TIMING_BEFORE` 就在 `W:languageDetection/scriptLanguages.py:133-134`。spec 沒有要求改，行為也沒有問題，只是同一個值有兩種寫法。
- **7.0 的更新說明（`addon/doc/zh_TW/readme.md:156`）說 OneCore 會等每一段語音播放完畢。** 在 NVDA 2026.1 之前，這句話到這個分支才成立。新的那一行已經說明了，不必改舊的。
- **很長而沒有中斷的語音（spec §2.4 第 2 點）。** `framesToMs` 的 32 位元溢位在每個版本都有，是 NVDA 的問題，兩種完成方式都一樣。
- **有名稱的版本會多拿到一些替身**（例如 2026.1 也拿到 `winVersion` 與 `config.conf["speech"]`）。這是 spec §2.7 的設計：工作目錄什麼都不加，所以目前 NVDA 的新依賴仍然會讓測試失敗。

## 無法驗證的項目

- **真正的 Windows、音效裝置與 OneCore 語音。** 所有結論都來自原始碼、替身與計時模型。模型是 spec 作者寫的 Python 改寫；我對過 C++，但改寫的人和我可能有同樣的誤解。
- **stop 競爭在真正的 Windows 上多常發生。** 模型只能用注入的方式製造它。
- **DRAIN 在舊版 NVDA 上聽起來如何。** 段與段之間的空隙、WinMM 重新開啟裝置的時間。
- **Python 3.11、32 位元。** 這裡只有 Python 3.14。語法只做了部分檢查，執行時的差別只能用讀的。
- **2024.x 上真正的裝置錯誤。** 例如拔掉耳機。只讀過程式。
- **替身遮住的東西。** 各版本的檢查用的是該版本的 `synthDrivers/*.py`，但 `nvwave`、`speechXml`、`NVDAHelper`、`config` 與原生 DLL 都是替身。播放器這一塊由上面的模型與閱讀補上，但那個模型不是 commit 進去的測試。
- **引擎套件。** 只跑了測試。Task 8 的逐位元組比對沒有重做。
- **其他附加元件的過濾器實際上長什麼樣子。** 沒有調查。

## 修正記錄

日期：2026-12-30。三項都先對照程式確認，描述都正確。產品程式沒有改。

| 項目 | 處理 |
|---|---|
| F1 | 已修：`db5992e8`，加了兩個測試。`test_the_drivers_are_those_of_the_release`（`T:test_engines_on_nvda_releases.py`）檢查 22 組「引擎×版本」的驅動程式都讀自該版本。`test_the_drivers_are_those_of_the_chosen_release` 檢查沒有指定版本時，讀的是 `WORLDVOICE_NVDA_RELEASE` 的版本，沒有設定時是工作目錄。第二個放在 `T:test_engine_segment_contract.py`，spec §2.7 的指令本來就會跑到它，所以指令沒有改。spec §2.7 補上說明 |
| F2 | 已修：`42e530a9`，照建議的文字改兩行，spec §7 引用的兩行同步。使用者可以再改；其他語言還沒有同步 |
| F3 | 已修：`7d989b0f`，照建議加上略過標記 |
| 空白停頓的例子（review 不列為發現） | 已加：`c6f7e639`，照建議的那一行 `@example`。在暫存的副本讓 `_plain_breaks` 漏掉空白停頓，這個 property 測試現在會失敗 |

**F1 的六個錯誤**，在暫存的副本一次放一個，跑上面兩個測試檔（沒有錯誤時 133 個通過）。修改前六個都沒有抓到：

| 錯誤 | 修改後 |
|---|---|
| `load_release_driver` 一律載入工作目錄 | 22 個失敗 |
| OneCore 的 adapter 不傳 `release` | 9 個失敗 |
| eSpeak 的 adapter 不傳 | 9 個失敗 |
| SAPI5 的 adapter 不傳 | 4 個失敗 |
| `_espeak` 固定用工作目錄 | 9 個失敗 |
| `DEFAULT_RELEASE` 不讀環境變數，以 `WORLDVOICE_NVDA_RELEASE=2025.3` 執行 | 3 個失敗 |

第六個錯誤只有在設了環境變數時才抓得到；平常的完整測試沒有設，不會發現。

**F3：spec §10 的那次 mutmut 是怎麼跑的。** 在暫存的副本執行，工作目錄的設定沒有動。副本的 `pyproject.toml` 改了三處：`source_paths` 只留三個檔案；`pytest_add_cli_args` 加上 `--ignore=tests/test_nvda_release_names.py`，跳過整個檔案；`also_copy` 加上 `docs/`，事後確認並不需要，沒有它時讀 `docs/engine-interface.md` 的測試會自己略過。指令是 `mutmut run --max-children 3`。

修正後在新的副本重跑，只把 `source_paths` 縮成 `pipeline/breaks.py`，沒有其他改動：通過收集階段，30 個 mutant 全部被抓到。

**修正後的檢查**（`7d989b0f`；之後只加了這份記錄）：完整測試分三份同時跑，`889 passed`、`1336 passed, 1 skipped`、`1246 passed`，合計 3471 passed、1 skipped。多出的 25 個是 F1 的 22＋3 個。spec §2.7 的指令：2024.2 是 `229 passed, 85 skipped`，2025.3 是 `314 passed`。引擎套件 `751 passed, 0 failed, 0 errors, 0 skipped`（F1 改了 `T:engine_contract_harness.py` 與 `T:nvda_releases.py`，所以重跑）。
