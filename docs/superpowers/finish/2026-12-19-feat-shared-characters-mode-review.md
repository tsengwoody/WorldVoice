# Review：feat/shared-characters-mode（自動切換語言後遇到共用字元時）

日期：2026-12-19。分支：`feat/shared-characters-mode`（worktree `/workspace/WorldVoice-shared-characters-mode`，`master` `f8b23b1` → `2553e05`，9 個 commit：4 個 `docs:`、4 個 `feat:`、1 個 `test:`；11 個檔案，+828／−49）。基準 `master` 3690 passed／0 skipped；分支 3746 passed／0 skipped（+56；兩個數字都由審閱者重跑確認）。
審閱者：Opus 5.5，effort max（本次依指派改用 Opus 5.5 max，不用 Fable；唯讀，只新增本檔）。流程：一般流程（DEVELOPMENT_WORKFLOW.md §3.3）。Linux，沒有安裝 xdist；同時最多 3 個 pytest／mutmut 行程，全程有記憶體監控（MemAvailable < 3 GB 即停，實際最低約 8.8 GB）。

依據：

- spec `docs/superpowers/specs/2026-12-19-feat-shared-characters-mode-design.md`（使用者 2026-12-19 核可）；plan `docs/superpowers/plans/2026-12-19-feat-shared-characters-mode.md`（Review Focus 1–5 逐項檢查）；進度帳本 `.superpowers/sdd/2026-12-19-feat-shared-characters-mode/progress.md`（6 行 `Ruling:`，逐行評估）；有交互作用的 spec `2026-11-09-fix-leading-punctuation-language-design.md`（U7、D2、D6、D10、D11）。
- 實驗都在 scratchpad 的複本做：用暫時的 index（`GIT_INDEX_FILE`）把 `2553e05`、`f8b23b1` 各 checkout 一份（`branch`、`master`），另有 `mut`／`mut2`（還原或突變用）、`fix`（I1 建議修法的試驗）、`e2e`（端到端探針）、`mm`（mutmut），`ref` 以符號連結指到 `/workspace/WorldVoice/ref`。沒有用 `git stash`，沒有修改分支 worktree 與主 checkout 的任何原始碼；scratch 測試檔只放在複本裡。
- 行號以 head `2553e05` 為準：`detector:` = `addon/synthDrivers/WorldVoice/languageDetection/detector.py`，`settings:` = `…/languageDetection/settings.py`，`scripts:` = `…/languageDetection/scriptLanguages.py`，`panel:` = `addon/globalPlugins/WorldVoice/panels/detection.py`，`po:` = `addon/locale/zh_TW/LC_MESSAGES/nvda.po`，`readme:` = `addon/doc/zh_TW/readme.md`，`spec:`、`plan:` 為上面兩份文件，`t-det:` = `tests/test_language_detector.py`，`t-set:` = `tests/test_detection_settings.py`，`t-panel:` = `tests/test_unicode_panel.py`。
- 「跟隨」= 選項「跟隨前後文語言」（`follow`，預設）；「假設」= 選項「使用字元集假設的語言」（`assumed`）。「主要語言」照 readme 第 2 步的定義：文件標示的語言，沒有標示時為主要語音的語言（程式裡的 base／`cur_lang`）。

## 結論

**I1 處理後可以 merge。** Critical 0、Important 1、Minor 6。

- **預設的「跟隨」和 `master` 逐位元組相同。** 90000 組隨機序列（文件語言指令含沒有語音的語言與各種地區代碼、數字 wrapper、七種停頓類別、index、兩種 utterance 結尾，數字語言 `default`／`main`／指定語言），偵測與拼讀的輸出都和 `master` 完全相同；儲存值是未知的字串（`"nearest"`）時也相同。
- **「假設」符合 spec 的部分：** spec §3 表格的每一列（第 4 列見 Ruling 3）、假名／諺文／注音／蒙古文之後的共用字元、文件語言指令前後、地區代碼（`zh_TW`、`zh_HK`、文件的 `zh_CN`）、拼讀都和 spec 一致；項目停頓大於 0 時，新項目開頭的標點跟著第一個決定字元（端到端兩個偵測時間點確認）；D6（語音切換不比逐字規則多）在 90000 組隨機序列沒有反例。
- **I1：** 切換後的語言**讀不了**下一個字元時，「假設」也讓字元集假設的語言蓋過主要語言。例如法文主要語音的 `Bonjour привет monde`，`monde` 改由英文朗讀；中文主要語音、漢字假設的語言維持預設日文時，`我用iPhone手機` 的「手機」改由日文朗讀。這和 spec §2 的目標與 anti-goal、面板的標籤、readme 的說明都不符；spec §3 的條文漏了「當前語言能讀這種字元」這個條件。修法一行，修正後全部既有測試仍通過。
- **測試大致抓得到它們聲稱要抓的錯誤：** 我在 scratch 複本做的 18 個還原或突變中，16 個會讓對應測試失敗；沒被抓到的 2 個都是 `plan` 記錄的「每一段的主要語言」（M3），其中一個會把文件標示為日文的段落改成韓文。

以下各點是我確認沒有問題的部分：

- **規則本體（`detector:42-94`）。** 「跟隨」下 `_assumed_after_switch` 在第一行就回 `None`（`:59-60`），其餘四步和 `master` 相同；`_assumed_language`（`:42-48`）就是 `master` 第 3 步的檢查（候選語言＋已安裝語音，`_covers` 用同一個候選表）。`find_language_for_script` 現在在第 1 步之前讀設定（`:79-80`），只影響不傳 `settings` 的直接呼叫；產品程式碼只經過 `_script_language`，一律傳入整段只讀一次的設定（`detector:114-124`、`:133-134`）。
- **只有「偵測切換過去的語言」會讓位。** 「切換」以 `primary(current) != primary(base)` 判斷（`:61-64`），base 是 `_SequenceDetection.cur_lang`。NVDA 的 `LangChangeCommand` 與數字 wrapper 都把 `tmp_lang`、`cur_lang` 設成同一個值（`detector:270-272`、`:219`），所以 run 裡第二段以後的 stretch 都不是「切換」，只有第一段可能是；數字 wrapper 收尾時是「當時生效的語言」（`pipeline/numberStages.py:187`、`:460`），兩種模式下數字之後都回到主要語言。D11 的跨 utterance 延續照舊：「假設」下（漢字假設中文）`["ドラ", 結尾, "他"]` 第二個 utterance 的「他」仍算在切換之後，得到 `zh_TW`。主要語音沒有語言（`language` 為 `None`）時 base 為 `None`，「假設」不起作用（`:59`）。
- **Ruling 1 的 base 形式。** 假設的語言和主要語言同一個主要語言時回傳 base 的完整代碼：`zh_TW` 主要語音得到 `zh_TW`、`zh_HK` 得到 `zh_HK`、文件標示 `zh_CN` 時得到 `zh_CN`；主要語音英文時回傳儲存的 `zh`（和第 3 步相同）。
- **項目開頭的標點（`detector:194-260`）。** `keeps`（`:223-229`）＝「涵蓋」且「不讓位」；「跟隨」下等於 `master` 的 `covers`。target 仍由決定字元自己遇到的狀態算出（D2、D10），由後往前、遇到保留另一個主要語言的段落就停（D6、I2）的邏輯沒動。
- **設定（`settings:16-120`）。** confspec 新增的 `sharedCharactersMode` 是字串常值，預設 `follow`（`:23`），測試的 stub 以靜態解析讀到同一個預設值（`tests/nvda_stubs.py:142`）；讀取時不認得的值當成 `follow`（`:118-120`），`update()` 在讀取與寫入之前就拒絕未知的模式（`:87-88`），變更名稱是 `"shared_characters_mode"`（`:101`）。驅動的 `_onDetectionSettings` 只在 `timing` 變動時重新註冊（`__init__.py:502-505`），模式由偵測器每段讀一次，不需要通知。`DetectionSettings` 多了一個必填欄位，只有 `settings:64` 建構它（repo 與 `ref/Neural` 都沒有別處）。
- **面板（`panel:40-62`、`:120-134`）。** 第一個控制項、永遠可用；`Select(SHARED_CHARACTERS_MODES.index(...))` 不會丟例外（`get()` 已經正規化）；`onSave` 用一次 `update()` 送出三種設定，只通知一次。面板從標準函式庫的 `scriptLanguages` 取得模式的值，不經過偵測器，`test_the_dialog_reads_the_tables_without_the_detector` 仍通過。
- **端到端。** 在 scratch 的 speak harness 加一個日文語音後，「我喜歡ドラえもん，他很可愛」、「ドラえもん」＋「（他很可愛）」（項目停頓 10）、數字語言 `default`／`main`／`en`、兩個偵測時間點，結果都和偵測器層一致（144＋48 組）。
- **§8 限制。** 9 個 commit 都是英文 `<type>: <summary>`，0 個 `Co-Authored-By`；受保護路徑與 Neural 兩個指令都沒有輸出；`git diff --check master` 乾淨；prek 全部 Passed（ruff 0.16.3，`pyproject.toml:84`）；`ref` 沒有被追蹤；文件只動了 zh_TW 的 readme 與 `nvda.po`，沒有 `.pot`／`.mo`；`msgfmt --check` 通過；沒有動內層驅動與產生的 Unicode 資料檔。

## Critical

無。

## Important

### I1. 切換後的語言讀不了下一個字元時，「假設」也讓字元集假設的語言蓋過主要語言（`detector:59-68`、`:81-83`；spec §2 第 23、29 行、§3 第 35–38 行；`readme:84`、`:86`；`scripts:123-125`）

**原因。** `_assumed_after_switch` 只檢查三件事：模式是「假設」、當前語言的主要語言和 base 不同、字元集假設的語言有語音且和當前語言不同。它沒有檢查「當前語言本身能讀這種字元」（`self._covers(current_language, script)`）。`find_language_for_script` 在第 1 步之前就呼叫它（`:81-83`），所以切換後的語言讀不了這個字元、原本會走到第 2 步（主要語言）時，假設的語言也先被回傳，第 2 步被跳過。

**重現**（偵測器層；中文主要語音的兩列另以端到端確認：兩個偵測時間點、數字語言 `default`／`main`，單一項目的一列另含 `en`，結果相同）：

| 主要語音；已安裝語音；相關的假設語言 | 文字 | 跟隨（＝`master`） | 假設（分支） |
| --- | --- | --- | --- |
| 法文 `fr_FR`；fr、en、ru；拉丁 `en`（預設） | `Bonjour привет monde` | `monde` 法文 | `monde` **英文** |
| 德文 `de_DE`；de、en、ja；拉丁 `en` | `Das Wort 東京 bedeutet` | `bedeutet` 德文 | **英文** |
| 中文 `zh_TW`；zh、en、ja；漢字 `ja`（預設） | `我用iPhone手機` | 「手機」中文 | 「手機」**日文** |
| 同上，兩個項目、項目停頓 10 | `我用iPhone`、`（手機）` | `（手機）` 中文 | `（手機）` 整段**日文** |
| 烏克蘭文 `uk_UA`；uk、en、ru；西里爾 `ru`（預設） | `Привіт hello світ` | `світ` 烏克蘭文 | **俄文** |
| 尼泊爾文 `ne_NP`；ne、en、hi；天城文 `hi`（預設） | `नेपाल hello नेपाल` | 尼泊爾文 | **印地文** |
| 韓文 `ko_KR`；ko、en、ja；漢字 `ja` | `hello漢字` | 韓文 | **日文** |

拼讀一樣：`process_for_spelling("iPhone手機")`（主要語音中文、漢字 `ja`）得到 `("手機", "ja")`。

- 這些情況裡英文、俄文、日文根本讀不了下一個字元，和下列說法都不符：
  - spec 第 23 行的目標：「when the current language was reached by automatic detection **and can also read the next character**」；第 10 行：「characters the switched language can read」；
  - spec 第 29 行的 anti-goal：不蓋過主要語音的語言（這裡被蓋過的正是第 2 步會選的主要語言）；
  - 面板標籤 "When a switched language can also read the next characters:"／「自動切換語言後遇到共用字元時」；
  - `readme:84`「決定上面第 1 步是否適用」與 `:86`「就略過第 1 步」：第 1 步本來就不適用，讀者會預期照第 2 步回到主要語言；
  - `scripts:123-125` 的註解「another one that also reads it」。
- spec §3 的條文（第 35–38 行）只寫了兩個條件，plan 的 Interfaces 照抄，實作照條文做。所以這是 spec §3 的疏漏，不是實作偏離 spec；但 spec 的其他部分、使用者核可的標籤和 readme 都指向「能讀才讓位」。
- **影響範圍。** 預設的「跟隨」不受影響。選了「假設」的使用者中，凡是主要語言不是自己文字的預設假設語言者都會遇到：中文（漢字預設日文）、法德西義葡越等拉丁字母語言（拉丁預設英文）、烏克蘭／保加利亞文（西里爾預設俄文）、波斯／烏爾都文（阿拉伯預設阿拉伯文）、尼泊爾／馬拉地文（天城文預設印地文）。他們自己語言的文字只要接在任何外語字詞之後，就改由另一種語言朗讀，項目開頭的標點也跟著錯。readme 只提醒漢字的情況，而且照 readme 的規則說明，這些情況根本不該改變。
- 隨機語料中（seed 11，30000 組），「假設」和「跟隨」偵測結果不同的 680 組裡有 355 組來自這個情況。

**為什麼測試沒抓到。** spec §3 表格與所有新測試裡，切換後的語言都讀得了下一個字元（假名或諺文之後的漢字）；三個 property 拿「假設」和「同一個模式的逐字規則」比較（M4），抓不到規則本身的語意錯誤。plan 的 Review Focus 也沒有列「切換後的語言讀不了下一個字元」這種輸入。

**建議修法。**

- 在 `_assumed_after_switch` 的模式檢查之後（`:59-60`）加上 `if not self._covers(current_language, script): return None`，docstring 補上「當前語言能讀這種字元（第 1 步會沿用它）」。`keeps`（`:223-229`）本來就要求涵蓋，語意不變。
- 補測試：上表的法文、中文（漢字 `ja`）、烏克蘭文三列，兩種模式都期望「跟隨」的結果；再補一個拼讀的列。spec §3 的條件加一行，以「Corrected by review I1」標註。
- 我在 `fix` 複本試過這一行：
  - 上面三列的 scratch 測試在分支上「假設」的 3 組失敗，修正後全部通過；
  - `t-det`、`t-set`、`t-panel` 共 212 個測試全過，spec §3 表格每一列的結果不變；
  - 「跟隨」和 `master` 逐位元組相同（30000 組），「假設」的 D6 與「決定字元不變」在 90000 組隨機序列沒有反例；
  - M4 建議的跨模式 property 在分支上找到反例（天城文，當前 `en_US`、base `hi`、假設 `ne`：跟隨 `hi`、假設 `ne`），修正後 3000 例全過。

## Minor

### M1. zh_TW readme 的文字（`readme:85-87`、`:108`）

用詞與介面名稱都正確：「自動切換語言後遇到共用字元時」「使用字元集假設的語言」（`po:183`、`:190`）、「跟隨前後文語言」（`po:393`）、「漢字字元假設的語言」（`po:212`，去掉冒號）、「Unicode 偵測面板」。`## 下一版更新` 的新項目在最後一項。有四處建議修改：

1. **`:87` 的例子少了條件，照預設設定是錯的。** 「主要語音為中文時，「ここは東京です」中的「東京」會由中文朗讀」只在漢字字元假設的語言改成中文時成立；維持預設日文時整句都是日文（偵測器層與端到端都確認：漢字 `ja` 時「假設」下為 `ja:'ここは東京です'`）。前一句「主要語音不是日文時……假名之後的漢字也會改由假設的語言朗讀」在假設的語言是日文時也沒有改變。建議改寫為：「選擇「使用字元集假設的語言」前，請先把字元集假設的語言設成要使用的語言，例如漢字字元假設的語言預設為日文，要讓上例的「他很可愛」由中文朗讀，須改為中文。改為中文後，未標示語言的日文中，假名之後的漢字也會由中文朗讀，例如「ここは東京です」中的「東京」，語音會來回切換。」
2. **`:85` 的「直到這段朗讀結束或文件標示了語言」不完整。** 遇到其他語言的文字也會結束，例如已安裝英文語音時，「ドラえもんabc他」的「他」回到中文；數字語言為「跟隨主要語言」或指定語言時，數字之後也回到中文（端到端：「我喜歡ドラえもん3個，他很可愛」在「跟隨」＋`main` 下「3個，他很可愛」為中文）。建議寫成「直到切換到其他語言（例如遇到英文）、這段朗讀結束或文件標示了語言」。
3. **`:86` 的範圍與用語。**
   - 「文件標示的語言與主要語音的語言不受影響」建議改成「主要語言（見上面第 2 步）不受影響」。文件標示了其他語言時，偵測切換到主要語音的語言也算切換，會讓位：主要語音中文、文件標示 `ja_JP`、漢字假設的語言為日文時，「漢字ㄅㄆ漢字」中注音之後的「漢字」在「假設」下由日文朗讀（跟隨：中文）。
   - I1 修正後，「略過第 1 步」只描述了第 1 步會沿用的情況。第 2 步的主要語言也能讀、但和假設的語言不同時（例如主要語音為韓文、漢字假設的語言為中文，「かな漢字」的「漢字」由中文朗讀），程式也不走第 2 步。建議寫成「就不再沿用這個語言，直接改用字元集假設的語言」，並依「未確認的預設」第 5 項的決定調整。
   - I1 若不修，這一句必須改寫成第 1、2 步都略過，並說明讀不了的字元也會改變。
4. **`:108` 的更新日誌** 建議補半句「（需先把該字元集假設的語言設為要使用的語言，例如漢字設為中文）」，否則照預設設定選了這個選項，假名之後的漢字不會有任何改變。

### M2. spec 沒有照 Ruling 3（與 I1）更正（`spec:49`、`spec:35-38`）

- Ruling 3 判斷 spec §3 表格第 4 列「Undeclared 東京に行きます｜all Japanese」不正確（「跟隨」下「東京」在開頭，仍是中文），測試改用實際輸出，並加了「ここは東京です」。判斷正確（我重跑：`東京`→`zh_TW`、`に行きます`→`ja`），但 spec 本身沒有更正。建議照既有慣例，在該列用刪除線保留 `all Japanese`，改成「東京 Chinese, に行きます Japanese」，標註「Corrected by Ruling 3 (feat/shared-characters-mode)」，並把「ここは東京です」那一列補進表格。
- I1 修正時，第 35–38 行的條件一起補上（見 I1）。

### M3. `plan` 記錄的「每一段的主要語言」沒有測試釘住：兩個突變全部測試都過（`detector:208`、`:220`；`t-det:693-752`）

我在 `mut` 複本跑 `t-det`、`t-set`、`t-panel`、`test_translator_comments.py`、`test_worldvoice_speak.py`、`test_worldvoice_lifecycle.py`（476 個測試）：

| 突變 | 結果 | 改變的輸出 |
| --- | --- | --- |
| 第一段的 base 改用主要語音的語言：`[(self.tmp_lang, self.default_lang)]`（`:208`） | 476 passed | 主要語音日文、文件標示 `zh_TW`：`[L(zh_TW), "ドラ", BREAK, "（他）"]` 的「（」由中文變成日文 |
| 之後各段的 base 改用第一段的：`append((tmp_lang, self.cur_lang))`（`:220`） | 476 passed | 主要語音中文：`["（", L(ja_JP), "「", L(ko_KR), "漢"]` 在文件標示為日文的「「」前多插一個 `ko_KR`，**蓋過文件標示的語言**（違反 spec 第 29 行） |

帳本記錄的 mutmut 只會改運算子與常數，產生不了這種「換一個變數」的突變，所以 mutmut 的結果沒有反映這個缺口。

建議：在 `test_leading_punctuation_by_mode` 加這兩列（「假設」下各自的期望：第一列 `[("lang","zh_TW"), ("lang","ja"), "ドラ", BREAK, ("lang","zh_TW"), "（他）"]`；第二列和輸入相同）。我在 scratch 複本確認：分支上兩列都通過，兩個突變各自讓其中一列失敗。

### M4. 沒有 property 把兩個模式連起來，「假設」的語意錯誤抓不到（`t-det:1307`、`:1331`、`:1513`；`tests/detector_harness.py:73`）

- 三個加了 `mode` 參數的 property 都拿同一模式的逐字規則（`master_detection` 讀同一份設定）當 oracle，只能證明「項目開頭的規則沒有比逐字規則多切換」，證明不了逐字規則本身對不對，所以 I1 漏掉了。
- `test_property_inserted_commands_prefer_a_covering_base`（`t-det:1347`）只跑「跟隨」。這是對的：「假設」下切換後改用假設的語言時，即使主要語言也涵蓋該文字，插入的語言也不是主要語言，這個 property 本來就不成立（見「未確認的預設」第 5 項）。
- 建議加一個跨模式的 property：對隨機的文字集、當前語言、主要語言、已安裝語音與假設的語言，`find_language_for_script` 在兩種模式下的結果只有在「當前語言是切換過去的語言（主要語言不同）且能讀這種文字」時才可能不同。我在 scratch 寫了這個 property（3000 例）：分支上立刻找到 I1 的反例，I1 修正後全過。
- 可選：端到端的 speak harness 只有英文與中文語音（`tests/test_worldvoice_speak.py:23`），模式沒有端到端測試。偵測器取得設定的方式和其他偵測設定相同，風險低；我在 scratch 加了日文語音確認過兩個時間點。

### M5. zh_TW `nvda.po` 既有條目的原始碼行號過期（`po:174`、`:192-225`）

`po` 是手動編輯的（帳本：沒有安裝 scons，也沒有產生 `.pot`）。新增的三個條目行號正確（`detection.py:46`、`:50`、`:56`），但同一個檔案裡既有條目的參考沒有跟著更新：`Unicode Detection` 仍寫 `:17`（實際 `:22`）、時間點三個字串仍寫 `:47`／`:48`／`:52`（實際 `:76`／`:77`／`:81`）、五個字元集標籤仍寫 `:65`–`:73`（實際 `:94`–`:102`）。`master` 上這些行號和原始碼一致。只影響譯者看到的參考，不影響翻譯。建議安裝 SCons 後照 §6 用 `scons pot` 產生 `.pot`，再以 `msgmerge` 更新參考，或手動更正這幾行。

### M6. 「未知的儲存值存檔時不改寫」的 Ruling：理由不正確，和 plan 的 Review Focus 5 不同，也沒有測試（`settings:99-101`、`:118-120`；`plan:34`）

- 帳本的理由是「update() 和正規化後的讀取值比較，as for scripts」。實際上字元集與時間點的讀取不正規化，所以面板存檔時會改寫它們的未知值。我在 scratch 確認：儲存值為 `sharedCharactersMode="nearest"`、`detectLanguageTiming="later"`、`latinCharactersLanguage="xx"` 時按下存檔，後兩者被改成面板選到的 `before`、`en`（並通知 `timing`、`script_language`），只有模式仍是 `"nearest"`。
- plan 的 Review Focus 5 寫「saving the panel writes a valid value」。照字面理解為「存檔後儲存值有效」時，實作刻意不同（帳本 Ruling 4 也是這樣記錄的）。
- 行為本身可以接受：讀取一律當成 `follow`，留下未知值對日後的新版本較友善，使用者聽到的沒有差別。建議在帳本把理由改正（「與字元集、時間點不同，刻意保留未知值以便升級」），並加一個面板測試釘住這個選擇（儲存值 `"nearest"`、選「跟隨」存檔後仍是 `"nearest"`，不通知）；或改成和其他欄位一致（和原始儲存值比較）。

## Review Focus 逐項（plan）

1. **主要語言同一個主要語言、不同地區（`zh_TW` 主要語音、漢字假設 `zh`）：** 假名之後的漢字得到 `zh_TW`（`t-det` `kana-then-han` 列、`test_find_language_for_script_gives_way_only_after_a_switch`）。把 `:68` 改成一律回 `assumed` 時 8 個測試失敗。`zh_HK`、文件 `zh_CN` 我另外確認過。符合。
2. **假設的語言就是切換過去的語言（漢字假設 `ja`，出廠預設）：** 不多切換，保留當前語言的字串（`ja_JP`）。拿掉 `:66` 的同語言檢查時 `test_a_switched_language_assumed_for_the_script_keeps_its_own_form` 失敗。符合。
3. **切換與漢字之間有文件語言指令：** `L(ja_JP)` 讓日文成為主要語言、`L(zh_TW)` 再改回中文；拿掉 `:63-64` 的「切換」判斷時 7 個測試失敗（含 `command-makes-base`、`command-back`、`switched-run-before-a-covering-document-language`、`base-language-run-before-a-document-language`）。符合；跨段的 base 另見 M3。
4. **朗讀中途改選項：** 一段只用一種模式。把 `:81` 改成每個字元重讀設定時 3 個測試失敗（`test_the_mode_is_read_once_per_sequence` 等）。符合。
5. **新版或損壞設定的儲存值（`"nearest"`、`""`）：** 讀成 `follow`、面板選「跟隨」都符合（拿掉正規化時 4 個測試失敗）。「存檔寫入有效值」沒有照 plan 做，見 M6。

另外依協調者指定的重點：「跟隨」沒有回歸，包括沒有改字面、但經過共用 helper 的路徑（`plan`、`stretch_targets`、`keeps`、`process_for_spelling`、數字語言、`digits_by_script`、數字 wrapper、跨 utterance 延續、序列中途的 `LangChangeCommand`、`zh_TW`／`zh`／`zh_HK`、主要語言比較），由上面 90000 組的逐位元組比對涵蓋。

## 審閱者自行驗證的項目

| 項目 | 指令或做法 | 結果 |
| --- | --- | --- |
| 全套測試（分支） | scratch 複本 `branch`：`python3 -m pytest -q -p no:cacheprovider tests`（記憶體監控） | 3746 passed，0 skipped（172 秒） |
| 全套測試（基準） | scratch 複本 `master`：同上 | 3690 passed，0 skipped（168 秒） |
| 全套測試（worktree） | worktree：`python3 -m pytest -q -p no:cacheprovider tests`（記憶體監控） | 3746 passed，0 skipped（159 秒） |
| hook | worktree：`prek run --all-files` | 8 個 hook 全部 Passed，沒有修改檔案 |
| 空白、受保護路徑、Neural | `git diff --check master`；DEVELOPMENT_WORKFLOW §7 的兩個指令 | 都沒有輸出 |
| commit 規範 | `git log master..HEAD`（grep `co-authored`）；`git ls-files ref`；`git diff --name-only master...HEAD -- addon/doc readme.md addon/locale` | 0 個 `Co-Authored-By`；`ref` 未追蹤；只有 zh_TW 的 readme 與 `nvda.po`；ruff 0.16.3 |
| po | `msgfmt --check -o /dev/null addon/locale/zh_TW/LC_MESSAGES/nvda.po`；比對其他語言的「Follow surrounding text language」 | 通過；ar、ru、tr、uk、zh_CN、zh_HK 的既有譯文都是通用說法，沿用 msgid 沒有問題 |
| 「跟隨」對 `master` 的回歸 | 自寫語料產生器（seed 11–13，各 30000 組；文字含假名、漢字、諺文、注音、蒙古文、西里爾、天城文、阿拉伯、希臘、泰文、全形標點、結合符號與隨機 BMP 字元；文件語言 10 多種含 `None`、`xx_YY`、`zh_CN`；七種停頓、index、兩種 utterance 結尾、數字 wrapper；數字語言 5 種；拼讀含 locale），`master` 與分支各跑一次，比對 JSON 輸出 | 90000 組偵測與拼讀輸出逐位元組相同；分支儲存值為 `"nearest"` 時（seed 11）也相同 |
| 「假設」的不變量 | 同一產生器，seed 21–23 各 30000 組，以 `master_detection`（同一模式的逐字規則）為 oracle | 語音切換變多 0 組；決定字元的語言改變 0 組；文字不同 0 組（分支與 I1 修正版都是）。「跟隨」seed 21 也是 0 |
| I1 的重現 | 偵測器層探針（主要語音法、德、中、烏、尼、韓）；`e2e` 複本端到端（中文主要語音＋日文語音，兩個時間點；單一項目：數字語言 `default`／`main`／`en`；兩個項目、項目停頓 10：`default`／`main`） | 如 I1 表格；端到端「手機」與「（手機）」在「假設」＋漢字 `ja` 下由日文語音朗讀 |
| I1 修法試驗 | `fix` 複本加一行 `_covers` 檢查：scratch 測試、`t-det`＋`t-set`＋`t-panel`、語料 | scratch 測試分支 3 failed／修正後 6 passed；212 passed；修正版「跟隨」= `master`（30000 組）；「假設」與「跟隨」不同的組由 680 降為 335 |
| 跨模式 property（M4 建議） | scratch Hypothesis，3000 例 | 分支：失敗（天城文 `en_US`→base `hi`、假設 `ne`）；修正版：通過 |
| spec §3 表格、地區代碼、其他文字 | 探針：`zh_HK`、文件 `zh_CN`、儲存 `zh_TW`、主要語音 `ja`／`ko`／`en`、注音＋漢字、蒙古文＋西里爾、主要語音無語言、拼讀 | 和 spec 一致（第 4 列見 Ruling 3）；`zh_HK`→`zh_HK`、文件 `zh_CN`→`zh_CN`；主要語音 `None` 時兩種模式相同 |
| 項目開頭的標點（端到端） | `e2e` 複本，項目停頓 10：`["ドラえもん", "（他很可愛）"]`、`["ドラえもん。", "「他很可愛」"]`，兩個時間點、數字語言 `default`／`main` | 漢字 `zh`＋「假設」：開頭標點整段中文；「跟隨」：整段日文；項目停頓 0 時「（」仍跟前一項目（既有限制，readme 已寫） |
| 還原：拿掉 `:81-83` 的分支 | `mut` 複本，跑 6 個測試檔（476 個測試） | 10 failed |
| 還原：不回 base 形式（`:68` 一律回 `assumed`） | 同上 | 8 failed |
| 還原：拿掉同語言檢查（`:66`） | 同上 | 1 failed |
| 還原：拿掉 `base is None` 檢查（`:59`） | 同上 | 1 failed |
| 還原：拿掉「切換」判斷（`:63-64`） | 同上 | 7 failed |
| 還原：`keeps` 只看涵蓋（`:227-229`） | 同上 | 3 failed |
| 突變：第一段的 base 用 `tmp_lang` | 同上 | 3 failed |
| 突變：第一段的 base 用 `default_lang`（`:208`） | 同上 | **0 failed**（M3） |
| 突變：之後各段的 base 用第一段的（`:220`） | 同上 | **0 failed**（M3） |
| 突變：每個字元重讀設定（`:81`） | 同上 | 3 failed |
| 突變：拼讀的 base 用當前語言（`:146-151`） | 同上 | 6 failed |
| 還原：設定不正規化（`settings:120`） | 同上 | 4 failed |
| 還原：`update()` 不驗證／寫入後才驗證 | 同上 | 1 failed／1 failed |
| 突變：變更名稱改成 `timing`；不寫入 | 同上 | 2 failed／2 failed |
| 還原：面板不存模式／不選儲存值 | 同上 | 1 failed／1 failed |
| M3 的建議測試 | scratch 測試兩列，分支與兩個突變 | 分支 2 passed；兩個突變各 1 failed |
| M6 的行為 | scratch 面板測試：三種未知儲存值按下存檔 | 模式保留 `"nearest"`；時間點改成 `before`、拉丁改成 `en` 並通知 |
| mutmut | scratch 複本 `mm`（`pyproject.toml` 的 `source_paths` 另加 `settings.py`）：`mutmut run --max-children 3 "addon.synthDrivers.WorldVoice.languageDetection.*"`（mutmut 3.8.0，記憶體監控） | 404 個 mutant（`detector.py` 331、`settings.py` 73）：392 killed、12 survived，和帳本最後剩下的 12 個完全相同（`find_language_for_script` 3/5、`plan` 21/26、`stretch_targets` 33、`detect` 3/12/18/19/40、`update` 4/8） |

Linux 上的測試只驗證受控的邊界。Windows 上的 NVDA、實際的語音引擎（中文、日文語音）、speech manager 與音訊都沒有驗證到；面板在 NVDA 設定對話框中的版面、焦點順序與 NVDA 讀出的名稱需要在 Windows 手動確認。

## 帳本 `Ruling:` 的評估

| # | Ruling | 評估 |
| --- | --- | --- |
| 1 | 假設的語言和主要語言同一個主要語言時，用主要語言的完整代碼（`zh_TW`），不用儲存的 `zh` | **合理，建議接受。** 和第 2 步一致：回到主要語言時用它自己的代碼（例如 `zh_HK`），不會改用儲存的 `zh` 而可能選到另一個地區的語音。只差地區，主要語言相同。我確認 `zh_HK` 與文件 `zh_CN` 都得到各自的代碼；拿掉時 8 個測試失敗。列入未確認的預設 |
| 2 | 模式的值放在標準函式庫的 `scriptLanguages.py` | 合理。偵測器不能 import `settings.py`（`config`、`logHandler`），面板本來就讀這個模組；`test_the_dialog_reads_the_tables_without_the_detector` 仍通過 |
| 3 | spec §3 第 4 列（`東京に行きます`，跟隨＝all Japanese）不正確，測試照實際輸出，另加「ここは東京です」 | **判斷正確**（我重跑確認），但 spec 沒有更正，見 M2 |
| 4 | 未知的儲存模式在面板存「跟隨」時不改寫 | 行為可以接受；理由「as for scripts」不正確，也和 plan Review Focus 5 不同，見 M6 |
| 5 | Task 3：plan 的 `across-a-document-language` 列把 `BREAK` 換成 `EndUtteranceCommand` | **合理。** 前面已有決定字元時，文件的 `LangChangeCommand` 會結束 run（U7，`detector:216`），原本的輸入根本不會有兩段；換成 utterance 結尾後才真的跨過文件語言。只改測試輸入；把 `keeps` 還原成只看涵蓋（Task 3 之前）時這一列失敗，確認它測得到 Task 3 的改動 |
| 6 | Task 4：zh_TW 的 `po` 條目提前到 Task 4 | 合理。`test_every_source_msgid_has_a_zh_tw_translation` 要求每個 msgid 都有 zh_TW 譯文，內容相同、只早一個 commit。手動編輯造成的行號問題見 M5 |

帳本的 mutmut 紀錄：我獨立重跑的結果和帳本相同（404 個 mutant，最後 12 個存活）。我用 `mutmut show` 看了改動過的程式碼裡存活的 mutant，帳本的說明都正確：
- `find_language_for_script` 3/5 把 `.get(script, ())` 改成 `None` 或不給預設值，是等價的，因為 `if not candidates` 也涵蓋 `None`；
- `stretch_targets` 33 把 `range` 下限改成 `-2`，迴圈只是多走一次最後一段，同樣的指派或 `break`，結果相同；
- `update` 4/8 是既有的行：未知的字元集仍在寫入前因 `current.script_language[script]` 丟出 `KeyError`，另一個只差訊息文字。

`plan` 21/26 的 `run_end` 偏移 11 月的 review 已確認等價；`detect` 的 5 個在這次沒改的函式裡。另外兩個沒被抓到的突變不是 mutmut 會產生的種類，見 M3。

## 使用者還沒確認的使用者可見預設

需要使用者決定的新項目：

1. **I1 的處理。** 建議：只在切換過去的語言**能讀**下一個字元時才讓位（和面板標籤、readme、spec §2 一致）。若維持現狀（讀不了也讓位），readme 與面板標籤都要改，並在 readme 寫明「主要語言不是自己文字的預設假設語言的使用者，外語字詞之後的文字會改由假設的語言朗讀」。

協調者或實作者的預設、使用者尚未逐項確認的行為：

2. **拼讀也照同一規則**（spec §3，orchestrator's call）：漢字假設的語言為中文、「假設」下拼讀「ドラ他」時，「他」用中文（`zh_TW`）。
3. **未知的儲存值讀成「跟隨」**（spec §5，orchestrator's call），而且面板存檔時不改寫（Ruling 4，M6）。
4. **面板第一個控制項、永遠可用**（spec §6，orchestrator's call）。
5. **主要語言也能讀、但和假設的語言不同時，用假設的語言。** 照 spec §3 的條文，切換後的語言讓位給字元集假設的語言，不是回到主要語言。例如主要語音韓文、漢字假設的語言為中文時，「かな漢字」的「漢字」由中文朗讀，不是韓文；主要語音中文、漢字維持預設日文時，「한국漢字」的「漢字」由日文朗讀，不是中文（跟隨：韓文）。另一種做法是「略過第 1 步、照第 2 步回到主要語言」：中文主要語音的使用者不必改漢字的假設語言就能得到中文，但選項名稱「使用字元集假設的語言」就不完全貼切。readme `:84` 的「決定上面第 1 步是否適用」容易讓人以為接著走第 2 步（M1 第 3 點）。
6. **Ruling 1：** 和主要語言同一個主要語言時用主要語言的完整代碼（`zh_TW`），聽到的是主要語音。
7. **出廠的漢字假設語言是日文。** 選「假設」但沒改漢字設定時，中文主要語音的使用者在假名之後聽不到任何改變，諺文之後的漢字卻改由日文朗讀（上一項）；主要語音英文時，注音之後的漢字也改由日文朗讀（「ㄅㄆ中文」的「中文」，跟隨：中文）。I1 修正前，中文主要語音下英文字詞之後的中文也會變成日文。readme 有提醒漢字預設為日文（M1 第 1、4 點建議寫得更明確）。
8. **跨文件語言指令時，切換過去的段落取決定字元實際得到的語言**（D10 的延伸）：`["ドラ", 結尾, "（", L(ko_KR), "漢"]` 的「（」由韓文朗讀（`switched-run-before-a-covering-document-language`）。
9. **主要語音沒有語言時，「假設」不起作用**（base 為 `None`，`detector:59`）。
10. **readme 的文字**（M1 的四處）在使用者定稿前都還可以改；其他語言的 readme 與 `.po` 之後再同步。

## 修正記錄

修正者：Opus 5.5（DEVELOPMENT_WORKFLOW.md §3.4），2026-12-19。範圍為 `5b2f916` 之後的 commit。全套測試 3764 passed／0 skipped（修正前 3746；新增 18 個：I1 12 個、M3 4 個、M4 1 個、M6 1 個）；`prek run --all-files` 全部 Passed；`git diff --check master` 與 §7 兩個受保護路徑指令都沒有輸出；`msgfmt --check` 通過。

- **I1：`46bfd05`**（fix）＋ `8da6174`（spec）。`_assumed_after_switch` 在模式檢查之後加上 `if not self._covers(current_language, script): return None`，docstring 與 `find_language_for_script` 的說明一併補上條件。先寫失敗的測試：`test_a_switched_language_that_cannot_read_the_script_gives_the_base`（法文 `Bonjour привет monde`、中文＋漢字 `ja` 的 `我用iPhone手機`、兩個項目的 `我用iPhone`＋`（手機）`、烏克蘭文、尼泊爾文；兩種模式都期望「跟隨」的結果）與拼讀的 `test_spelling_after_a_language_that_cannot_read_the_script_gives_the_base`（`iPhone手機`）；修正前「假設」的 6 個失敗，修正後全過。spec §3 的條件加上第二項「當前語言也能讀這個字元」，標註 *Corrected after review (2026-12-19), I1*；帳本記一行 `Ruling:`。
- **M1：`498f4f0`。** zh_TW readme：選項說明改成「遇到這個語言也能朗讀的字元時，決定沿用這個語言，或改用字元集假設的語言」，不再寫「決定第 1 步是否適用」；「跟隨」的結束條件補上「切換到其他語言（例如遇到英文）」；「假設」改寫為「也能朗讀這種字元…就不再沿用當前朗讀的語言，直接改用字元集假設的語言」，補上讀不了時仍依原順序的例子（「我用iPhone手機」的「手機」回到主要語言），範圍改為「當前朗讀的語言就是主要語言（見上面第 2 步）時也不受影響」；「ここは東京です」的例子改為先說明要把漢字字元假設的語言改為中文，並加上「主要語音不是日文時」；更新日誌補上「使用前需先把該字元集假設的語言設為要使用的語言，例如把「漢字字元假設的語言」設為中文」。
- **M2：`8da6174`。** spec §3 表格第 4 列的「跟隨」欄以刪除線保留 `all Japanese`，改為「東京 Chinese, に行きます Japanese」，標註 *Corrected after review (2026-12-19), Ruling 3*；補上「ここは東京です」與「我用iPhone手機」（I1）兩列。
- **M3：`e92a953`。** `test_leading_punctuation_by_mode` 加兩列 `first-stretch-base-is-the-document-language`、`a-declared-stretch-keeps-its-language`（兩種模式）。分支上都通過；第一段的 base 改用 `self.default_lang`、之後各段的 base 改用 `self.cur_lang` 兩個突變各讓其中一列（「假設」）失敗，已確認。
- **M4：`6e1be74`。** 新增 Hypothesis property `test_property_the_modes_differ_only_where_a_reading_switched_language_gives_way`：兩種模式的結果「不同」若且唯若「當前語言是切換過去的語言、能讀這種文字，且這種文字假設的語言有語音、主要語言和當前語言不同」（比審閱者的單向版本更強）。兩個 `@example`（天城文 `en_US`→base `hi`、假設 `ne`；漢字 `en_US`→base `zh_TW`、假設 `ja`）在修正前的程式碼上失敗，修正後通過；只靠隨機抽樣時（預設 200 例）5 個 seed 中有 2 個在修正前找到反例，所以以 example 釘住；修正後 `deep` profile（20000 例）通過。
- **M5：`685bf9f`。** 沒有安裝 scons，手動把 `nvda.po` 中 `detection.py` 九個既有條目的參考改成目前的行號（`:22`、`:76`、`:77`、`:81`、`:94`、`:96`、`:98`、`:100`、`:102`）；`msgfmt --check` 通過。
- **M6：`2b13a48`**（測試）＋帳本。保留現行行為（未知的儲存模式在面板存「跟隨」時不改寫）；帳本新增一行 `Ruling:` 更正理由：字元集與時間點的讀取不正規化，面板存檔會改寫它們的未知值，只有模式在讀取時正規化而被保留，留給日後認得它的版本。新增 `test_saving_follow_keeps_an_unknown_stored_mode`（儲存值 `"nearest"`、存「跟隨」後仍是 `"nearest"`，不通知 `shared_characters_mode`）；把 `update()` 改成一律寫入模式時這個測試失敗，已確認。

仍待使用者決定：上面「使用者還沒確認的使用者可見預設」第 2–10 項不變（第 1 項 I1 已照建議修正：只有能讀才讓位）。第 5 項（主要語言也能讀、但和假設的語言不同時用假設的語言）照 spec 的條文維持，readme 已照現行行為描述。I1 為 Important，依 §3.4 需由協調者派 Opus 5.5（xHigh）做修正 review。

## 修正 review（Opus 5.5 xHigh）

日期：2026-12-19。審閱者：Opus 5.5，effort xHigh（DEVELOPMENT_WORKFLOW.md §3.4「修正 review」；唯讀，只在本檔附加這一節）。範圍：review commit `5b2f916` 之後的 8 個 commit（`46bfd05`..`9a856a9`：1 個 `fix:`、3 個 `test:`、4 個 `docs:`；7 個檔案，+217／−21），對照上面的發現與「修正記錄」。行號以 head `9a856a9` 為準，簡稱同上。

做法：用暫時的 index（`GIT_INDEX_FILE`＋`git checkout-index`）在 scratchpad 取出 `9a856a9`（head）、`5b2f916`（修正前，以下稱 pre）、`f8b23b1`（`master`）各一份，再從 head 做 5 個還原複本（`mI1`、`mM3a`、`mM3b`、`mM6a`、`mM6b`）和一個 mutmut 複本，`ref` 以符號連結指到 `/workspace/WorldVoice/ref`。沒有用 `git stash`，沒有修改 worktree 與主 checkout 的原始碼。同時最多 3 個 pytest／mutmut 行程，全程有記憶體監控（MemAvailable < 3 GB 即停；抽查最低約 9.2 GB）。

### 結論

**七項修正都確認，可以 merge。** 沒有新的 Critical、Important 或 Minor；另有兩點可選的建議（見「新發現」）。「跟隨」仍和 `master` 逐位元組相同；全套測試 3764 passed／0 skipped，和修正記錄相同。

### 逐項確認

**I1：確認。**

- 程式（`detector:63-64`）：在模式與 base 的檢查之後加上 `if not self._covers(current_language, script): return None`。`_covers` 就是第 1 步（`:88`）用的檢查，所以現在只有在第 1 步本來會沿用切換過去的語言時才讓位；讀不了時 `_assumed_after_switch` 回 `None`，字元照第 2–4 步走，和「跟隨」相同。
- 閱讀、拼讀（`process_for_spelling` 經 `_script_language` 進同一個函式）和項目開頭的標點（`stretch_targets` 的 target 也由同一個函式算出）三條路徑一起修正。`keeps`（`:227-233`）本來就要求涵蓋，加了這一行後語意不變。docstring（`:51-60`、`:76-79`）與 spec §3 新增的條件一致。
- 還原（`mI1`，拿掉 `:63-64`；跑 `t-det`、`t-panel`、`t-set`、`tests/test_worldvoice_speak.py`，共 468 個測試）：**7 failed**，即 `test_a_switched_language_that_cannot_read_the_script_gives_the_base` 的 5 個 `assumed`、`test_spelling_after_a_language_that_cannot_read_the_script_gives_the_base[assumed]` 與跨模式 property（兩個 `@example` 都失敗）。「跟隨」的 6 個仍通過，符合預期（「跟隨」不經過這個分支）。
- 探針（head）：review I1 表格的法文、中文（漢字 `ja`，單一項目與兩個項目）、烏克蘭文，兩種模式的結果相同，都回到主要語言；spec §3 表格與 readme 的例子也一致（見 M1、M2）。

**M1：確認**（`readme:84-87`、`:108`）。四處都照建議改了：

1. `:87`：先說明要把漢字字元假設的語言改為中文，再舉「ここは東京です」，並加上「主要語音不是日文時」。探針：漢字 `ja` 時整句日文；漢字 `zh` 時「東京」為中文（主要語音中文得到 `zh_TW`、英文得到 `zh`）；文件標示 `ja_JP` 時整句日文，所以加上的條件是對的。
2. `:85`：結束條件補上「切換到其他語言（例如遇到英文）」。探針：「ドラえもんabc他」的「他」回到 `zh_TW`。
3. `:84`、`:86`：不再寫「決定第 1 步是否適用」「略過第 1 步」，改成「決定沿用這個語言，或改用字元集假設的語言」「就不再沿用當前朗讀的語言，直接改用字元集假設的語言」，並補上讀不了時仍依原順序（「我用iPhone手機」）、當前語言就是主要語言（第 2 步的定義，含文件標示的語言）時不受影響。這和 I1 修正後的程式一致，也照實描述了未確認的預設第 5 項（探針：主要語音韓文、漢字 `zh` 時，「かな漢字」的「漢字」為 `zh`）。
4. `:108`：更新日誌補上要先設定字元集假設的語言。

用詞：「自動切換語言後遇到共用字元時」「使用字元集假設的語言」「跟隨前後文語言」「漢字字元假設的語言」「Unicode 偵測面板」都和 `po` 的譯文相同。只改了 zh_TW，沒有動其他語言的 readme。

**M2：確認**（`spec:38`、`:50-53`）。

- 第 4 列的「跟隨」欄以 `~~all Japanese~~` 保留原文，改為「東京 Chinese, に行きます Japanese」，標註 *Corrected after review (2026-12-19), Ruling 3*。
- I1 的條件是新增的一項（原文沒有可以刪除的字），標註 *Corrected after review (2026-12-19), I1* 並說明原因；新增的兩列註明 *added after review*。
- 探針確認第 4、5、7 列兩種模式的輸出都和表格相同（`東京に行きます` 的「假設」為 `東京`／`に`／`行`／`きます` 中日交替）。
- 標註的寫法和既有 spec 常見的 "Corrected by review M1" 略有不同，但有日期與發現編號，可以追溯，不影響。

**M3：確認**（`t-det:740-759`）。兩列 `first-stretch-base-is-the-document-language`、`a-declared-stretch-keeps-its-language`。突變 `mM3a`（`:212` 第一段的 base 改用 `self.default_lang`）：1 failed（前一列的 `assumed`）；`mM3b`（`:224` 之後各段的 base 改用 `self.cur_lang`）：1 failed（後一列的 `assumed`）。和修正記錄相同。

**M4：確認**（`t-det:1447-1517`）。

- `test_property_the_modes_differ_only_where_a_reading_switched_language_gives_way` 斷言：兩種模式的結果不同，若且唯若 base 不是 `None`、當前語言是切換過去的語言且能讀這種文字、這種文字有假設語言的設定、假設語言能讀且主要語言和當前語言不同。
- 我對照 `_assumed_after_switch` 與第 1 步檢查這個 oracle：條件成立時，「跟隨」回當前語言，「假設」回假設語言或 base 的形式，兩者主要語言不同，字串一定不同；條件不成立時，兩種模式走同一段程式。oracle 正確，而且比 review 建議的單向版本更強。
- `mI1` 上兩個 `@example` 都失敗。拿掉兩個 `@example`、只靠隨機抽樣（預設 200 例）時，10 個 seed 中只有 2 個（seed 1、5）抓到 `mI1`，和修正記錄的「5 個 seed 中 2 個」相符。所以用 `@example` 釘住是必要的，測試註解也寫明了。
- head 上 `HYPOTHESIS_PROFILE=deep`（20000 例）通過。

**M5：確認**（`po:174`、`:181-225`、`:390-391`）。12 個 `detection.py` 參考都和 head 的原始碼行號相同（`:22`、`:46`、`:50`、`:56`、`:76`、`:77`、`:81`、`:94`、`:96`、`:98`、`:100`、`:102`），`pipeline/settings.py:60` 也正確；`msgfmt --check` 通過。

**M6：確認**（`t-panel:204-211`；帳本「Review fixes」的第一個 `Ruling:`）。

- 新的理由正確：`get()` 只把模式正規化，字元集與時間點讀到的是原始儲存值，所以 `update()` 會改寫後兩者的未知值，模式的未知值則保留。
- 還原 `mM6a`（改成和原始儲存值比較，也就是 review 提的「和其他欄位一致」）：只有新測試失敗（1 failed）；`mM6b`（一律寫入）：4 failed，含新測試。新測試確實釘住了目前的選擇。

### 新發現

Critical：無。Important：無。Minor：無。

可選的建議（不影響 merge）：

1. `readme:86` 的第一句同時用了「若……而且……」與「只要……就……」兩組條件連接詞，句子偏長。內容正確；使用者定稿 zh_TW 文字時，可以考慮改成「當前朗讀的語言若是自動偵測切換過去的語言（與主要語言不同）且也能朗讀這種字元，而這種字元假設的語言已安裝語音、與當前朗讀的語言不同，就不再沿用當前朗讀的語言，直接改用字元集假設的語言。」
2. 修正記錄沒有寫修正後的 mutmut 結果（§7：動到核心決策模組時要跑）。我在 scratch 補跑了 `LanguageDetector` 的方法：158 個 mutant，156 killed、2 survived。存活的就是帳本與 review 已判定等價的 `find_language_for_script` 3/5（`.get(script, ())` 改成 `None` 或不給預設值）。新的一行產生的 5 個 mutant（`_assumed_after_switch` 4–8：去掉 `not`、把 `current_language` 或 `script` 換成 `None` 或省略）都被殺掉，`_assumed_after_switch` 的 26 個全部 killed。結果記在下表，不需要再修。

### 審閱者自行驗證的項目（修正 review）

| 項目 | 指令或做法 | 結果 |
| --- | --- | --- |
| 全套測試（worktree） | `python3 -m pytest -q -p no:cacheprovider tests`（記憶體監控） | 3764 passed，0 skipped（164.6 秒） |
| hook | worktree：`prek run --all-files` | 8 個 hook 全部 Passed，沒有修改檔案 |
| 空白 | `git diff --check master` | 沒有輸出 |
| 受保護路徑、Neural | DEVELOPMENT_WORKFLOW §7 的兩個指令 | 都沒有輸出 |
| commit 規範 | `git log --format='%h %s%n%b' 5b2f916..HEAD`（grep `co-authored`）；`git diff --stat 5b2f916..HEAD` | 8 個 commit 都是英文 `<type>: <summary>`，內文說明原因；0 個 `Co-Authored-By`；只動了 `detector.py`、兩個測試檔、zh_TW 的 readme 與 `nvda.po`、spec 和本檔；`ref` 未追蹤；ruff 0.16.3（`pyproject.toml:84`） |
| po | `msgfmt --check -o /dev/null addon/locale/zh_TW/LC_MESSAGES/nvda.po`；比對 `detection.py` 的 `_()` 行號 | 通過；12 個參考都正確 |
| I1 還原 | `mI1`：`pytest` `t-det`＋`t-panel`＋`t-set`＋`tests/test_worldvoice_speak.py`（468 個） | 7 failed（5 個閱讀、1 個拼讀、property） |
| M3 突變 | `mM3a`、`mM3b`：同上 | 各 1 failed（各自的 `assumed` 列） |
| M4 | `mI1`：property 的兩個 `@example`；拿掉 `@example` 的副本，`--hypothesis-seed=1..10`；head：`HYPOTHESIS_PROFILE=deep` | 兩個 example 都失敗；只靠隨機抽樣時 2／10 個 seed 失敗；deep 20000 例通過（41.5 秒） |
| M6 還原 | `mM6a`（和原始儲存值比較）、`mM6b`（一律寫入）：`pytest` `t-panel`＋`t-set`（34 個） | 1 failed／4 failed；head 34 passed |
| 「跟隨」對 `master` | 自寫語料產生器（seed 101–103，各 50000 組）：依文字分組的片段（漢字、假名、諺文、注音、拉丁、西里爾、蒙古、天城文、阿拉伯、希臘、標點與數字、其他），20 種語音任選 1–7 個，主要語音 3% 為 `None`，13 種文件語言（含 `None`、`xx_YY`、`zh_CN`），`BreakCommand`（0／10）、七種停頓、index、兩種 utterance 結尾、數字 wrapper，數字語言 4 種，五個假設語言隨機，拼讀含 locale；每組輸出偵測結果、同模式的逐字 oracle 與拼讀 | head 的「跟隨」和 `master` 150000 組逐位元組相同；儲存值為 `"nearest"` 時也相同；pre 的「跟隨」也相同 |
| 「假設」的不變量 | 同一語料，head 的「假設」，和同模式的逐字 oracle 比較 | 文字不同 0、語音切換變多（D6）0、決定字元的語言不同 0（150000 組） |
| 「假設」修正前後 | 同一語料，pre 與 head 的「假設」 | 不同的組：1308／1272／1323（每個 seed 50000 組），兩份程式碼在執行上只差 I1 這一行；head 的「假設」與「跟隨」不同的組：975／929／920 |
| 探針 | spec §3 表格第 1、4、5、7 列；readme 的例子；review I1 表格的法文、烏克蘭文；主要語音韓文的「かな漢字」；諺文之後的漢字 | 都和 spec、readme 一致 |
| mutmut | scratch 複本：`mutmut run --max-children 3 "addon.synthDrivers.WorldVoice.languageDetection.detector.xǁLanguageDetectorǁ*"`（mutmut 3.8.0，記憶體監控）；`mutmut show` 看存活的與新一行的 mutant | 158 個 mutant：156 killed、2 survived（`find_language_for_script` 3/5，等價，和帳本相同）；`_assumed_after_switch` 26/26 killed，含新的一行的 4–8 |

Linux 上的測試只驗證受控的邊界。Windows 上的 NVDA、實際的中文與日文語音、面板在 NVDA 設定對話框中的實際呈現，仍要照上面 review 的說明手動確認。
