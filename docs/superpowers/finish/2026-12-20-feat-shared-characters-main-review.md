# Review：feat/shared-characters-main（共用字元的「跟隨主要語言」）

日期：2026-12-20。分支：`feat/shared-characters-main`（worktree `/workspace/WorldVoice-shared-characters-main`，`master` `7192e89` → `de887d8`，9 個 commit：4 個 `docs:`、1 個 `refactor:`、2 個 `feat:`、2 個 `test:`；11 個檔案，+551／−182）。基準 `master` 3764 passed／0 skipped；分支 3787 passed／0 skipped（+23；兩個數字都由審閱者重跑確認）。
審閱者：Opus 5.5，effort max（依使用者 2026-12-19 的決定改用 Opus 5.5 max，不用 Fable；唯讀，只新增本檔）。流程：一般流程（`DEVELOPMENT_WORKFLOW.md` §3.3）。Linux；同時最多 3 個 pytest 行程，全程有記憶體監控（MemAvailable 低於 3 GB 即停，沒有觸發）。

依據：

- spec `docs/superpowers/specs/2026-12-20-feat-shared-characters-main-design.md`（2026-12-20 與使用者決定）；被取代的 `2026-12-19-feat-shared-characters-mode-design.md` 與其 review `docs/superpowers/finish/2026-12-19-feat-shared-characters-mode-review.md`；plan `docs/superpowers/plans/2026-12-20-feat-shared-characters-main.md`（Review Focus 1–5 逐項檢查）；進度帳本 `.superpowers/sdd/2026-12-20-feat-shared-characters-main/progress.md`（5 行 `Ruling:`，逐行評估）。
- 實驗都在 scratchpad 的複本做：用暫時的 index（`GIT_INDEX_FILE` 加 `checkout-index`）各匯出一份 `7192e89` 與 `de887d8`，另有突變用的 `mut-tree`、`m5-tree`（拿掉形式規則）、`m8-tree`（「主要」的順序拿掉 A）；`ref` 以符號連結指到 `/workspace/WorldVoice/ref`。沒有用 `git stash`，沒有修改 worktree 與主 checkout 的原始碼。自寫的比對 harness 以 NVDA stub 同時載入兩棵樹的偵測器，沒有放進 repo。
- 行號以 head `de887d8` 為準：`detector:` = `addon/synthDrivers/WorldVoice/languageDetection/detector.py`，`settings:` = `…/languageDetection/settings.py`，`scripts:` = `…/languageDetection/scriptLanguages.py`，`panel:` = `addon/globalPlugins/WorldVoice/panels/detection.py`，`po:` = `addon/locale/zh_TW/LC_MESSAGES/nvda.po`，`readme:` = `addon/doc/zh_TW/readme.md`，`old-spec:` = `docs/superpowers/specs/2026-12-19-feat-shared-characters-mode-design.md`，`t-det:` = `tests/test_language_detector.py`，`t-set:` = `tests/test_detection_settings.py`，`t-panel:` = `tests/test_unicode_panel.py`。
- 用詞照 spec §2：A＝當前朗讀的語言（含偵測切換過去的語言）、B＝主要語言（文件標示的語言，否則為主要語音的語言；程式裡的 base／`cur_lang`）、C＝字元集假設的語言、D＝第一個有語音的候選語言。「跟隨」＝「跟隨前後文語言」（`follow`），「主要」＝「跟隨主要語言」（`main`）。「切換」＝ B 存在且 A 的主要語言和 B 不同。

## 結論

**可以 merge。** Critical 0、Important 0、Minor 6（M6 是幾個可不修的小地方；M1–M5 都便宜，建議 merge 前一起修）。

- **預設的「跟隨」和 `master` 逐位元組相同。** 自寫 harness 在 3 個 seed 下比對 630,000 組隨機朗讀序列與 630,000 組拼讀，0 差異（範圍見驗證表）；分支儲存值是 `follow`、`assumed`、`nearest`、空字串、`Main`、`Follow` 時都相同。程式上也推得出來：「跟隨」的順序仍是 A、B、C；`_covers` 只看主要語言，所以 B 或 C 被選中時主要語言必然和 A 不同，新的形式規則（`detector:73-74`）不會作用；`keeps` 在「跟隨」下等於 `_covers`（`detector:215-218`）。
- **「主要」符合 spec §2。** 順序表三列、範例表八列、plan 的 Review Focus 1–5 都一致；朗讀、拼讀、項目開頭的標點共用同一個順序（`keeps` 直接問 `find_language_for_script`）。依 spec 文字另寫的 oracle 在 100,000 組隨機文字上和實作 0 差異，朗讀與拼讀對每個有字元集的字元給出相同語言；經過所有 pipeline stage 與 `speak()` 的端到端探針（兩個偵測時間點）也得到 spec 的結果。
- **測試大致抓得到它們聲稱要抓的錯誤。** 18 個手動突變中 16 個讓測試失敗，1 個是等價突變；實作者 mutmut 在偵測器的 9 個存活者我逐一看過 diff，`keeps` 10 已由 `e52933e` 殺掉，其餘 8 個都是等價突變。唯一的缺口是「A 先於 D」：「主要」拿掉 A 但保留寫法的突變 8b 讓完整測試全部通過，卻會改變朗讀的語音（M2）。
- 其餘問題都在文件與測試細節：readme 的「來回切換」說明寫得比實際寬，也漏了韓文（M1）；拼讀沒有涵蓋 spec §2 範例表的每一列（M3）；readme.html 看不到步驟編號，「見上面第 2 步」對不上（M4）；過時註解（M5）。

以下各點是我確認沒有問題的部分：

- **規則本體（`detector:42-79`）。** `_candidate_order` 只組出 (A, B, C)，或「主要」且切換時的 (B, C, A)，`None` 的 B／C 不放進去；`find_language_for_script` 取第一個「用這種字元書寫且有語音」的語言，再試 D，最後回傳 A，和 spec §2 的「A step is taken only if…」與最後手段相同。「主要」但沒切換時順序就是「跟隨」的順序（spec 第三列 A＝B、C、D）；沒有 B 時不算切換（`detector:52`）。
- **「切換」只會在偵測插入的切換之後成立。** `detect` 遇到 NVDA 的 `LangChangeCommand` 或數字 wrapper 都把 `tmp_lang`、`cur_lang` 設成同一個值（`detector:259-261`），數字 wrapper 收尾用的是當時生效的語言（`pipeline/numberStages.py:187`）；`plan` 遇到 `LangChangeCommand` 開新的一段 stretch，狀態是 (L, L)（`:203-205`），遇到數字 wrapper 就結束這個 run（`:201-202`）。所以只有第一段 stretch 可能是切換。跨 utterance 延續照舊：「主要」下 `["ドラ", 結尾, "他"]` 的「他」得到 `zh_TW`。
- **項目開頭的標點（`detector:208-249`）。** `keeps`＝「A 能讀」且「從這個狀態查到的語言和 A 同一個主要語言」，所以切換過的 stretch 只有在 B、C 都讀不了（或 C 和 A 同一個主要語言）時才保留。我另外推了一遍決定字元的一致性：run 被移到 target T 之後，決定字元以 (T, B) 查詢一定仍得到 T（B 能讀時 T 就是 B；B 讀不了時 T 是 C、A 或 D，在 (T, B) 下仍是第一個能讀的），所以不會出現「標點跟著 T、字元本身卻是另一個語言」。`stretch_targets` 本身沒改。
- **設定（`settings:87-88`、`:118-120`，本分支沒有改這個檔）。** 值變成 `("follow", "main")` 後，`update()` 在寫入前拒絕 `assumed`，讀取時 `assumed`、`Main`、空字串都當成 `follow`；只有面板把 `shared_characters_mode` 傳給 `update()`（`panel:132`），而且只傳 `SHARED_CHARACTERS_MODES` 裡的值。
- **面板（`panel:42-63`、`:121-135`）。** 第一個控制項、永遠可用，標籤不變；第二個選項改為 `"Follow main language"`，兩個選項都有這個用途的 `# Translators:` 註解；儲存值 `assumed` 載入時選第一個選項，存「跟隨」時等於目前值，不寫入也不通知，`assumed` 留在設定檔。
- **po。** 舊 msgid 已刪除（repo 的 po 與 readme 都不再出現）；兩個共用 msgid 各帶兩段 `#.` 與兩個 `#:`，和 `xgettext` 重產的結果一致；`msgfmt --check` 通過，沒有 `#~` obsolete 項目；譯文「跟隨前後文語言」「跟隨主要語言」和數字語言的既有譯文相同，面板上讀起來自然。
- **舊 spec 的刪除線。** §1 的意圖、§2 的第一個目標、§3 的模式條文與三個條件、範例表的欄名、項目開頭標點那段、§5 的值、§6 的字串、§7 的提醒都已刪除並標上 "Corrected by `feat/shared-characters-main`"，開頭也加了一行說明；沒刪的部分（「跟隨」不變、anti-goal 等）仍然成立。
- **§8 限制。** 9 個 commit 都是英文 `<type>: <summary>` 加原因，0 個 `Co-Authored-By`；受保護路徑與 Neural 兩個指令都沒有輸出；`git diff --check` 乾淨；prek 全部 Passed，跑完 worktree 仍乾淨；`ref` 沒有被追蹤；沒有 `.pot`／`.mo`；文件只動了 zh_TW 的 readme 與 `nvda.po`。

## Critical

無。

## Important

無。

## Minor

### M1. readme 的「來回切換」說明比實際範圍寬，也漏了韓文（`readme:94`）

現在的寫法：「主要語音不是日文時，未標示語言的日文中，假名之後的漢字也會由主要語言朗讀，例如「ここは東京です」中的「東京」，語音會來回切換。」

實際上只有**主要語言能朗讀漢字**時，這些漢字才由主要語言朗讀（B 排第一）。審閱者用分支的偵測器跑「ここは東京です」（已安裝英、中、日、韓語音，「主要」）：

| 主要語音 | 漢字字元假設的語言 | 結果 |
| --- | --- | --- |
| 中文 `zh_TW` | 日文（預設） | ここは 日文、東京 **中文**、です 日文（來回切換） |
| 韓文 `ko_KR` | 日文（預設） | 東京 **韓文**（來回切換） |
| 英文 `en_US` | 日文（預設） | 整句日文，**不會**來回切換（B 讀不了漢字，C 是日文，保留 A） |
| 英文 `en_US` | 中文 | 東京由**中文（字元集假設的語言）**朗讀，不是主要語言 |

同樣的代價也出現在韓文：主要語音為中文時，「大韓民國은 民主共和國이다」中諺文之後的「民主共和國」改由中文朗讀（「跟隨」為韓文）。英文主要語音的使用者讀到現在這段，會以為「跟隨主要語言」會打亂日文，其實預設設定下不會。

建議改寫（保留 Ruling 5 的說明，把範圍寫準）：

> 主要語言能朗讀漢字時（例如主要語音為中文或韓文），未標示語言的日文中，假名之後的漢字也會改由主要語言朗讀，例如「ここは東京です」中的「東京」，語音會來回切換；韓文中諺文之後的漢字也一樣。主要語言不能朗讀漢字時（例如英文），這些漢字改用漢字字元假設的語言，維持預設的日文時不受影響。

### M2. 「切換後的語言先於第一個有語音的語言」（A 先於 D）沒有被測試釘住（`t-det:520-529`）

`no-zh-voice` 這一列的註解寫「B and C fail: the switched language before the first installed one (Korean)」，但漢字的候選順序是 `("zh", "ja", "ko")`（`scripts:66`），沒有中文語音時第一個有語音的是**日文**，和 A 相同，所以這一列分不出 A 與 D（spec §2 範例表第 4 列寫「B, C fail → A」，這句本身沒錯；但 plan 的表格把這一列標成「A before D」的測試，其實測不到這件事）。在 scratch 把「主要」的順序改成 B、C、D（拿掉 A，突變 8），這一列與整個 `test_shared_characters_by_mode` 都通過，只有 `test_property_main_moves_a_switched_language_to_third` 的一個 `@example`（`en_US`、`ja_JP`、`ko_KR`，切換的 `ja_JP`，假設 `zh`）失敗，而且只差在寫法：D 回傳 `"ja"`、A 是 `"ja_JP"`（`assert 'ja' == 'ja_JP'`），兩者是同一個語音。再讓 D 在和 A 同一主要語言時也回傳 A 的寫法（突變 8b），**完整測試 3787 個全部通過**（property 的隨機例子也沒抓到），但「한국漢字」在「主要」下變成 `("lang", "ko")`、`"한국"`、`("lang", "ja")`、`"漢字"`，聽得出來。

失敗情境：日後有人把「主要」改成 B、C、D（例如認為切換過的語言不該再用），英文主要語音、已安裝日韓語音、漢字假設中文但沒有中文語音時，「한국漢字」的「漢字」會從韓文變成日文，CI 不會發現。程式現在是對的，所以列為 Minor，但建議 merge 前補上。

建議：改正註解（例如「the first installed one is Japanese here, as A」），並在 `SHARED_CASES` 加一列分得出來的：`["한국漢字"]`、`("en_US", "ja_JP", "ko_KR")`、base `"en_US"`、cjk `"zh"`，兩種模式都是 `[("lang", "ko"), "한국漢字"]`。審閱者用 scratch 測試確認：這一列在分支上兩種模式都通過，在突變 8b 上 `main` 失敗。

### M3. 拼讀沒有涵蓋 spec §2 範例表的每一列（spec §5；`t-det:650-672`、`:962-967`）

spec §5 要求「every row of the §2 table in both modes, reading and spelling」。朗讀八列都有；拼讀只有第 1、2、3、6 列（`test_spelling_follows_the_main_language_order`、`test_spelling_follows_the_shared_characters_mode`、`test_spelling_after_a_language_that_cannot_read_the_script_gives_the_base`），沒有第 4 列（沒有中文語音）與第 5 列（韓文主要語音的「かな漢字」）。第 7、8 列在拼讀相當於 locale 就是這段文字的語言（A 就是 B），風險低，可以不補。行為本身沒問題：審閱者的隨機檢查中，朗讀與拼讀對有字元集的字元一律相同；`process_for_spelling("かな漢字", "ko_KR")`（中日韓語音、漢字假設中文）在「主要」下是 `[("かな", "ja"), ("漢字", "ko_KR")]`，「跟隨」是 `[("かな漢字", "ja")]`；`("ドラえもん他很可愛", "en_US")`（英日韓語音、漢字假設中文）兩種模式都是 `[("ドラえもん他很可愛", "ja")]`。

建議：把這兩組加進 `test_spelling_follows_the_main_language_order` 的參數（也可以把 M2 的「한국漢字」一起加進來：兩種模式都是 `[("한국漢字", "ko")]`）。

### M4. readme.html 看不到步驟編號，「見上面第 2 步」對不上（`readme:79-91`）

NVDA 附加元件說明顯示的是 scons 用 Python-Markdown 3.11（只開 `tables`，`buildVars.py:89`）轉出的 `readme.html`。readme 用一或兩格縮排表示子清單，Python-Markdown 需要四格，所以子清單被攤平成外層 `<ul>` 的項目，編號也不見了：審閱者實際轉換後，上面的 1–4 步和「跟隨主要語言」底下新加的 1–4 步都變成沒有編號的項目，「1. 主要語言（見上面第 2 步）。」（`readme:87`）指不到任何看得見的「第 2 步」。這正是使用者討論時問過的地方（兩份清單的「主要語言」是不是同一個概念），這個指引就是用來回答它的。

縮排慣例是既有的（`master` 的舊文字也有「（見上面第 2 步）」），整份 readme 改成四格縮排可以另外處理。本分支便宜的修法是不用步驟編號，直接寫出定義，例如：「主要語言（與上面的「主要語言」相同：文件有標示語言時為該語言，否則為主要語音角色的語言）。」

### M5. 測試裡的過時註解（`t-det:1807-1808`、`t-set:100`）

- `t-det:1807`：「master_detection reads the same settings, so under "assumed" the oracle is the per-character rule of that mode.」參數已改成 `main`，註解應該跟著改成 "main"。
- `t-set:100`：「A value a newer WorldVoice or a hand edit stored reads as today's rule (spec §5).」參數現在包含測試版存下的 `assumed`（比較舊的值），建議補上「or a tester's "assumed" (spec feat/shared-characters-main §3)」。

### M6. 其他小地方（可不修）

- `readme:84`「遇到多種語言共用的字元（例如漢字）時，依哪一個順序決定朗讀的語言。」讀起來像問句，建議改成「……時，設定要依哪一個順序決定朗讀的語言。」
- `po:181`、`:185`、`:189`、`:193`、`:198`、`:203`、`:208`、`:213`、`:218` 的 `#: …/detection.py:N` 行號都差 1（第二個選項的翻譯註解從 3 行變 4 行，後面的字串往下移一行）。不影響 `msgfmt` 與翻譯；`master` 的 `__init__.py` 參照也有同類落差，下次翻譯同步時 `msgmerge` 會一起更新。
- `old-spec:36` 的更正文字「mode `main` tries …; it skipped step 2, so …」，其中 it 指的是被取代的 `assumed`，接在 `main` 的描述後面容易誤讀，建議寫成「the `assumed` mode skipped step 2」。

## 審閱者自行驗證的項目

| 項目 | 指令／做法 | 結果 |
| --- | --- | --- |
| 分支完整測試 | `guard.sh python3 -m pytest -q -p no:cacheprovider tests`（worktree，系統 Python 3.14） | 3787 passed、0 skipped（159.85 s） |
| `master` 完整測試 | 同上，在 scratch 匯出的 `7192e89` | 3764 passed、0 skipped（165.67 s）；+23 與帳本相符（Task 1 +5、Task 2 +17、`e52933e` +1） |
| prek | `prek run --all-files`（worktree） | 8 個 hook 全部 Passed；跑完 `git status` 仍乾淨 |
| diff 檢查 | `git diff --check master...HEAD` | 無輸出 |
| 受保護路徑 | §7 的 `git diff --stat master -- …` 與 `git ls-files …/driver/Neural` | 兩個都無輸出 |
| commit | `git log master..HEAD` | 9 個，英文 `<type>: <summary>` 加原因；0 個 `Co-Authored-By`；沒有 `.pot`／`.mo`；`ref` 未被追蹤 |
| po | `msgfmt --check`、`msgfmt --statistics`、`grep '^#~'` | 通過；94 → 93 則；沒有 obsolete；舊 msgid 在 repo 的 po 與 readme 都不存在（只剩 spec 的引述） |
| po 與原始碼一致 | 以 scons 相同參數用 `xgettext` 重產 pot，再 `msgmerge` 和提交的 po 比對 | 兩個共用 msgid 的 `#.`、`#:` 與重產結果一致；只有 detection.py 之後的行號差 1（M6） |
| 翻譯註解 | `python3 -m pytest -q tests/test_translator_comments.py` | 9 passed |
| 「跟隨」逐位元組比對 | 自寫 harness 同時載入兩棵樹的偵測器。隨機：33 種語音（含地區與連字號代碼）中選 1–10 個；主要語音（偶爾是 `None`）；五種字元集假設語言（含 `zh_TW`、空字串、無效值）；數字語言 8 種（`default`、`main`、各地區）；序列含文字（漢字、假名、諺文、拉丁、西里爾、天城文、天城文數字、阿拉伯－印度數字、全形數字、阿拉伯、希臘、泰、注音、蒙古文、標點、結合符號）、文件語言指令（含 `None`、空字串、沒有語音的語言）、數字 wrapper、8 種停頓、index、`EndUtteranceCommand`、`ConfigProfileTriggerCommand`；分支儲存值隨機為 `follow`、`assumed`、`nearest`、空字串、`Main`、`Follow` | seed 11、12、13 共 630,000 組朗讀＋630,000 組拼讀，0 差異。敏感度：把分支改成 `main` 時，2,000 組就有 87 組不同 |
| 「主要」對照獨立 oracle | 依 spec §2 文字另寫 oracle（A、B、C、D，用這種字元書寫且有語音，加上帳本的形式規則），100,000 組隨機單項文字、兩種模式，逐字比對有字元集的字元；同時比對朗讀與拼讀 | 0 問題。敏感度：對 `master`（沒有 `main`）20,000 組有 552 個問題 |
| 形式規則看不看得到 | 「主要」模式下比對分支與 `m5-tree`（拿掉 `detector:73-74`） | 400,000 組朗讀＋拼讀 0 差異。敏感度：同一個 harness 對 `master` 20,000 組有 940 組不同 |
| spec §2 範例表 | 自寫腳本逐列跑兩種模式 | 8 列都和 spec 相同 |
| 邊界情境 | 同一腳本：連字號主要語音 `zh-TW`、文件標示 `zh_CN`、文件標示沒有語音的 `de_DE`、`LangChangeCommand(None)`、數字 wrapper、跨 utterance、蒙古文之後的西里爾字、日文主要語音的諺文加漢字 | 都符合 spec 的順序；B 回傳自己的寫法（`zh-TW`、`zh_CN`） |
| 端到端 | scratch 測試檔經 `test_worldvoice_speak` 的 `_synth`、所有 pipeline stage 與 `speak()`，加一個日文語音，兩個偵測時間點 | 「我喜歡ドラえもん，他很可愛」（漢字假設韓文）：「跟隨」與儲存值 `assumed` 為中文「我喜歡」、日文其餘；「主要」為中文、日文「ドラえもん，」、中文「他很可愛」；新項目「（他很可愛）」整段中文（以上 8 組有斷言，全部通過）。「ドラえもん2個他」在「主要」下：數字語言 `main` 為日文「ドラえもん」、中文「2個他」，`default` 為日文「ドラえもん2」、中文「個他」，和數字語言的規則一致 |
| 突變 | 見下表 | 18 個中 16 個被抓到，1 個等價，1 個存活（8b，M2） |
| mutmut 存活者 | 實作者的 mutmut 共 11 個存活者；在其 mutmut 複本用 `mutmut show` 看偵測器的 9 個 diff | `keeps` 10 已被 `e52933e` 殺掉，其餘都是等價突變；另 2 個在本分支沒動的 `settings.update`（見下） |
| Hypothesis deep | `HYPOTHESIS_PROFILE=deep python3 -m pytest -q tests/test_language_detector.py -k "property_main_moves or (property_detection_only_inserts and main) or (property_letters_go_to_installed and main) or (property_never_more and main)"`（每個 20,000 例） | 4 passed（237 s） |
| readme 呈現 | 用 Python-Markdown 3.11＋`tables`（與 scons 相同）把 zh_TW readme 轉成 HTML | 子清單被攤平、編號消失（M4） |

### 突變（scratch 複本，每次只改一處，跑對應的測試檔後還原）

| # | 突變 | 結果 |
| --- | --- | --- |
| 1 | 「主要」的順序改回 A、B、C | 21 failed |
| 2 | 「主要」改成 B、A、C | 5 failed |
| 3 | 「主要」改成 C、B、A（接近舊的 `assumed`） | 22 failed |
| 4 | 沒有 B 也算切換 | 1 failed（`[ja-None-main-ja]`） |
| 5 | 拿掉形式規則（`detector:73-74`） | 2 failed（直接呼叫的測試與 property） |
| 6 | `keeps` 只看 `_covers` | 6 failed |
| 7 | `keeps` 讀即時設定 | 1 failed（`e52933e` 的測試） |
| 8 | 「主要」拿掉 A（B、C、D） | 1 failed（只有 property 的一個 `@example`，而且只差在寫法，見 M2） |
| 8b | 同 8，但 D 和 A 同一主要語言時回傳 A 的寫法 | **0 failed：完整測試 3787 passed**（偵測器測試另跑 3 次也都通過）；不是等價突變，見 M2 |
| 9 | 「跟隨」改成 A、C、B | 25 failed |
| 10 | 面板兩個選項對調 | 4 failed |
| 11 | `assumed` 仍是合法值 | 4 failed |
| 12 | 儲存的 `assumed` 讀成 `main` | 2 failed |
| 13 | 拼讀的 B 改用合成器語言 | 9 failed |
| 14 | 「切換」改用字串比較（不取主要語言） | 0 failed：等價。同一主要語言時 B 能讀 ⇔ A 能讀，形式規則回傳 A |
| 15 | 不論模式都用「主要」的順序 | 24 failed |
| 16 | `keeps` 只看是否切換 | 1 failed |
| 17 | 面板存「跟隨」時一律寫入 | 5 failed |

### 實作者 mutmut 的存活者

- `_candidate_order` 3、9：B 或 C 為 `None` 時仍放進順序；`_covers(None)` 為 False，等價。
- `_candidate_order` 15、17：`primary_language(None)` 讓「有 B 就算切換」；理由同突變 14，等價。
- `find_language_for_script` 3、5：`.get` 的預設值改成 `None`，`if not candidates` 一樣提早回傳，等價（既有程式）。
- `stretch_targets` 8：target 改用 `tmp_lang=None` 計算。只有一段 stretch 時，這段若保留，不論 target 是什麼結果都是 `None`；若不保留，A 讀不了或排在 B、C 之後，target 由 B、C、D 決定，和 A 為 `None` 時相同。多段時最後一段來自 `LangChangeCommand`（A＝B），略過 A 之後 B 就是 A。等價。
- `stretch_targets` 33：`range` 的終點改成 −2，最後一段多算一次，結果不變，等價（既有程式）。
- `settings.update` 4、8：既有的未知字元集訊息與集合，本分支沒動。
- `keeps` 10（讀即時設定）原本存活，`e52933e` 補了測試後被殺掉；突變 7 重現了這一點。

## plan 的 Review Focus

1. **主要語音帶地區、假設語言是裸代碼（`zh_TW`／`zh`）：符合。** `kana-then-han-assumed-zh` 期待 `("lang", "zh_TW")`；B 排第一且能讀時回傳 B 自己的字串（`detector:75`）。另外確認連字號 `zh-TW` 得到 `zh-TW`、文件標示 `zh_CN` 時得到 `zh_CN`。
2. **假設語言是切換語言的主要語言但寫法不同、B 讀不了（`en_US`、`ja_JP`、假設 `ja`）：符合，回傳 `"ja_JP"`**（`detector:73-74`）；拿掉形式規則時這個測試與 property 失敗。這條規則只影響回傳值，輸出上看不到（見 Ruling 評估）。
3. **切換過的語言讀不了這種字元（`我用iPhone手機`、`Bonjour привет monde`）：符合。** A 被略過後兩種模式都是 B、C、D；`test_a_switched_language_that_cannot_read_the_script_gives_the_base` 五列在兩種模式都通過（每列的字元集假設語言都和 B 不同）。把「主要」改成 C、B、A（突變 3）時共 22 個測試失敗，其中包括這個測試五列的 `main` 與拼讀那個測試的 `main`（審閱者重跑確認）。舊 review 的 I1（切換後的語言讀不了時，字元集假設的語言蓋過主要語言）在新規則下不再發生。
4. **拼讀的 locale 和合成器語言不同：符合。** B 是拼讀的 locale（`detector:121`），合成器 `en_US`、locale `zh_TW` 時「他很可愛」是 `zh_TW`；把 B 改成合成器語言（突變 13）時 9 個測試失敗。
5. **測試版存的 `assumed`：符合。** 讀成 `follow`、面板選第一項、存「跟隨」時不寫入也不通知、`assumed` 留著；`update(shared_characters_mode="assumed")` 在寫入前丟 `ValueError`。三種相關突變（11、12、17）都被測試抓到。

## 進度帳本的 Ruling

- **Task 1（plan 算 3768，實際 3769）：合理。** 只是算式（改名的面板列被當成刪除）。我用兩棵樹的 `--collect-only` 比對重算 Task 1 為 +5：設定測試 +3（拒絕寫入多了 `assumed`，讀取多了 `assumed` 與 `Main`），面板測試 +2（載入改成 `assumed` → 0 加上 `main` → 1，取代原本的 `assumed` → 1；存「跟隨」保留未知值多了 `assumed`）；`[1-assumed-True]` 改名為 `[1-main-True]`，數量不變。偵測器測試 196 → 214（Task 2 +17、`e52933e` +1）。最終 3764 → 3787 和兩邊重跑的數字一致。
- **Task 2：`keeps` 問 `find_language_for_script`：合理，也是最穩的寫法。** 朗讀、拼讀、開頭標點不可能各說各話。「跟隨」下等於原本的 `_covers`（差異比對 0）；「主要」下決定字元一定得到 run 的 target（推導見上，oracle 檢查 0 問題）；四個「主要」的 property 在 deep profile 下通過。代價是每段 stretch 多查一次順序，可以忽略。
- **Task 2：形式規則（選到和 A 同一主要語言的語言時回傳 A 的字串）：合理，而且比帳本說的更無害。** 偵測只在主要語言改變時才插入切換（`detector:292`；拼讀 `detector:138`），同一主要語言的不同寫法本來就不會造成切換；`stretch_targets` 的 target 只有在多段 run 時才可能被插入，而多段 run 的最後一段來自 `LangChangeCommand`，不會是切換，用不到這條規則。審閱者在「主要」模式下比對分支與 `m5-tree`（拿掉規則），400,000 組朗讀與拼讀 0 差異。帳本寫的「若錯誤，使用者聽不到假設語言裸代碼對應的另一個語音」，即使拿掉規則也不會發生；規則只決定 `find_language_for_script` 的回傳值（`test_a_switched_language_assumed_for_the_script_keeps_its_own_form` 與 property 直接呼叫它）。
- **Task 3（property 多加 example）：合理。** `master` 的 property 有 2 個 example，plan 要加 1 個，`903c78a` 實際加了 4 個（帳本只記了假設 `ko` 那一個）。多加的 example 便宜，也確實有效：帳本記錄實作者的 B、A、C 突變只靠隨機例子抓不到、加了 example 才抓到；突變 8 也只靠其中一個 example 抓到。但那個 example 只抓到寫法的差異，「A 先於 D」仍沒有被釘住（M2）。
- **Task 5（readme 保留「來回切換」的說明）：保留是對的，寫法要改準。** 行為確實存在（`starts-with-kana`、`starts-with-han` 兩列），使用者選這個選項前應該知道；但現在的條件寫成「主要語音不是日文時」，範圍太寬，也漏了韓文（M1）。

## 使用者還沒確認的使用者可見預設

1. **測試版存的 `assumed` 升級後讀成「跟隨前後文語言」。** 面板顯示「跟隨前後文語言」，存檔不改寫，也不會自動換成「跟隨主要語言」（spec §3，協調者的決定，理由是 `assumed` 沒有正式發布）。用過測試版舊選項「使用字元集假設的語言」的人，要自己重新選「跟隨主要語言」。
2. **「跟隨主要語言」下，未標示語言的日文與韓文會來回切換語音。** 主要語言能讀漢字（中文或韓文主要語音）時，日文中假名之後的漢字、韓文中諺文之後的漢字，一律改由主要語言朗讀；字元集假設的語言改變不了這點，想保留日文或韓文只能選「跟隨前後文語言」，或由文件標示語言。這是使用者規則的直接結果，readme 有提（Ruling 5，範圍見 M1），但 spec §2 的範例表沒有列出，建議讓使用者知道。
3. **形式規則（帳本 Task 2 的第二個 Ruling，實作者的決定）。** 審閱者確認它在朗讀與拼讀的輸出上看不到，只影響 `find_language_for_script` 的回傳值；列出供參考。
4. **readme 的文字。** 選項說明、範例與「下一版更新」條目都是實作者寫的，使用者還沒看過；其他語言的 readme 與 po 照慣例之後再同步。

## 沒有驗證的部分

- Windows 上的 NVDA、實際語音引擎與音訊裝置都沒有驗證；沒有打包測試版本。
- 端到端只在 Linux 的 speak harness 跑（NVDA 與語音引擎都是 stub）。

## 修正記錄

修正者：Opus 5.5（`DEVELOPMENT_WORKFLOW.md` §3.4），2026-12-20，從 `1e7e1dd` 開始。六項 Minor 都修了；沒有 Critical／Important，所以不做修正 review。

- **M1**（`3ab103e`）：readme 改寫為「選擇「跟隨主要語言」時，未標示語言的日文或韓文中，假名或諺文之後的漢字也依這個順序決定：主要語言能朗讀漢字時（主要語音為中文、日文或韓文）由主要語言朗讀，否則由漢字字元假設的語言朗讀，語音因此可能在句中來回切換。」並附中文主要語音（東京、民主共和國）與英文主要語音的例子。比 review 建議的寫法多兩點，都先用分支的偵測器跑過（中英日韓語音，四種主要語音 × 三種漢字假設語言 × 兩種模式，日文「ここは東京です」與韓文「대한민국은 民主共和國이다」）：日文主要語音時韓文中的漢字也改由日文朗讀；英文主要語音、漢字假設維持預設的日文時，日文不受影響，但韓文中的「民主共和國」改由**日文**朗讀（「跟隨」為韓文）。見下方 Ruling。
- **M2**（`abd7333`）：`no-zh-voice` 的註解改為「the first installed one is Japanese here, as A」；`SHARED_CASES` 新增 `no-zh-voice-after-hangul`（`["한국漢字"]`、`("en_US", "ja_JP", "ko_KR")`、base `en_US`、cjk `zh`，兩種模式都是 `[("lang", "ko"), "한국漢字"]`）。在 scratch 複本套用突變 8b：新列的 `main` 失敗；分支上通過。
- **M3**（`70f14ae`）：`test_spelling_follows_the_main_language_order` 加上文字、語音、假設語言三個參數，補 spec §2 第 4 列（`ドラえもん他很可愛`、英日韓語音、`en_US`、`zh`，兩種模式都是 `[("ドラえもん他很可愛", "ja")]`）、第 5 列（`かな漢字`、中日韓語音、`ko_KR`、`zh`：「跟隨」`[("かな漢字", "ja")]`，「主要」`[("かな", "ja"), ("漢字", "ko_KR")]`），也一併加入「한국漢字」（兩種模式都是 `[("한국漢字", "ko")]`）。新增常數 `EJK`。突變 8b 讓「한국漢字」的 `main` 失敗；突變 1（「主要」改回 A、B、C）讓第 5 列的 `main` 與原有兩列失敗。
- **M4**（`3ab103e`）：「主要語言（見上面第 2 步）」改為「主要語言，與上面順序中的主要語言相同：文件有標示語言時為該語言，否則為主要語音角色的語言。」用 Python-Markdown 3.11＋`tables` 轉換確認：子清單仍被攤平（整份 readme 的縮排慣例沒有改），但這一項不再依賴看不到的編號。
- **M5**（`91bf11b`）：`t-det` 的 property 註解改為 "main"（`master_detection` 用偵測器自己的 `_language_for_character`，所以確實跟著模式）；`t-set` 的註解補上測試版存下的 `assumed`。
- **M6**：readme 的選項說明改為「……時，設定要依哪一個順序決定朗讀的語言。」（`3ab103e`）；zh_TW po 的 9 個 `#: …/detection.py:N` 各加 1，和重產的 pot 及原始碼行號一致，`msgfmt --check` 通過（`6864468`）；舊 spec :36 的更正文字改為「the replaced `assumed` mode skipped step 2」（未刪除的文字，直接改寫，`5330455`）。

Ruling（記入進度帳本）：M1 的 readme 寫出「英文主要語音、漢字假設預設日文時，韓文中的漢字改由日文朗讀」。這是 spec §2 順序（B 讀不了 → C）的直接結果，不是新行為，但 review「使用者還沒確認的使用者可見預設」第 2 點只提到中文／韓文主要語音；這個情況代價更明顯（韓文的漢字由日文語音朗讀），建議一併讓使用者知道。若不想要，只能由使用者決定改變規則或把漢字假設改成韓文。

驗證：完整測試 3795 passed、0 skipped（3787 + M2 的 2 + M3 的 6）；`prek run --all-files` 全部 Passed；`git diff --check master` 無輸出；§7 兩個受保護路徑指令無輸出。
