# Review：fix/review1-first-batch（review 1 第一批修正）

日期：2026-12-29。分支：`fix/review1-first-batch`（worktree `D:\NVDA\NVDA_development\WorldVoice-review1-fixes`，`master` `b169452b` → `2a1b5d16`，15 個 commit：4 個 `docs:`、9 個 `fix:`、1 個 `refactor:`、1 個 `build:`；32 個檔案，+1932／−207）。分支完整測試 3116 passed／2 skipped（審閱者重跑一次，和實作者的數字相同）。
審閱者：Fable 5.2（唯讀，只新增本檔）。流程：一般流程（`DEVELOPMENT_WORKFLOW.md` §3.3）。Windows 11；同時只跑一個 pytest 行程；沒有碰使用者正在執行的 NVDA 與它的組態，也沒有顯示任何視窗。

依據：

- spec `docs/superpowers/specs/2026-12-29-review1-first-batch-design.md`（決定 D1–D8）；plan `docs/superpowers/plans/2026-12-29-review1-first-batch.md`（Review Focus 1–5）；進度帳本 `.superpowers/sdd/2026-12-29-review1-first-batch/progress.md`（7 行 `Ruling:`、已知的 M1–M5）；NVDA 原始碼 `ref/nvda`（2026.3 開發版）與 `release-2024.1` tag（最舊支援版本，用 `git show` 讀）。
- 第 1 批（T1–T5，到 `479f3a72`）已經有過階段 review，它的 C1 在 `81e8ed99` 修正。第 2 批（T6–T10，`18f6283b..2a1b5d16`）沒有人審過，是這次的重點。
- 行號以 `2a1b5d16` 為準：`role:` = `addon/globalPlugins/WorldVoice/panels/role.py`，`engine:` = `…/panels/engine.py`，`detection:` = `…/panels/detection.py`，`utils:` = `addon/globalPlugins/WorldVoice/utils.py`，`plugin:` = `addon/globalPlugins/WorldVoice/__init__.py`，`init:` = `addon/synthDrivers/WorldVoice/__init__.py`，`registry:` = `addon/synthDrivers/WorldVoice/pipeline/registry.py`，`readme:` = `addon/doc/zh_TW/readme.md`，`t-ui:` = `tests/test_role_panel_ui.py`，`N:` = `ref/nvda/source/`。
- 依指示不審：較大的重構、spec §13 的兩項「Found, not fixed」、使用者還沒決定的事（語音引擎與記錄旗標是否改為全域、移除 END_INDEX 模式、主要語言的語音規則、`EnhancedInputSlider`）。

## 結論

**可以 merge。** Critical 0、Important 0、Minor 4（F1–F4）。四項都不會讓語音停止，也不會遺失或改掉設定，可以和帳本上已知的 M1–M4 一起修。

- **十個項目的缺陷都消失，而且各有會失敗的測試。** 在 scratch 複本把每個修正改回去，對應的測試全部失敗。
- **`81e8ed99` 正確。** 第一次載入、一般載入、載入失敗、切換組態設定檔四種情況都對；分支上沒有其他「類別屬性讓 NVDA 以為設定已經存在」的地方。
- **三個面板的邏輯和 spec 一致。** 沒有找到無預警的重新啟動、沒有說一聲就遺失的變更，或控制項停用時還握著焦點的路徑。
- **測試可信。** 97 個突變抓到 92 個。存活的 5 個之中，4 個是等價的或在 NVDA 裡走不到，1 個是真正的測試缺口（F3）。
- **沒有驗證的最大一塊是真正 NVDA 裡的焦點與朗讀。** spec §12 的手動檢查還沒有人做，建議發佈 7.2 之前由使用者做一次（見「無法驗證的項目」）。

## Critical

無。

## Important

無。

## Minor

### F1. 面板因為「不是 WorldVoice」清空之後，WorldVoice 回來了也不會自己恢復，而且沒有告訴使用者怎麼恢復（`role:452-455`、`role:276-284`）

已用測試替身與真正的 wx 控制項重現。

使用者開著語音角色面板，在 NVDA 的「組態設定檔」對話框手動啟用一個使用 eSpeak 的設定檔，然後在面板動任何控制項（例如速度滑桿）。這時聽到「您當前的語音合成器不是 WorldVoice。」，面板清空，這是對的。接著使用者切回原本的設定檔，WorldVoice 重新啟動。面板仍然是空的：「地區名稱」沒有任何項目，其他控制項都停用，Tab 只到得了確定、取消、套用；切到別的類別再切回來也一樣。要按「套用」（或按確定後重新開啟對話框）面板才會無聲地重新填入，但是沒有任何訊息這樣說。

不會遺失任何東西，取消、確定、套用都正常，而且要連續換兩次合成器才會遇到，所以是 Minor。但是使用者只會覺得面板壞了。

**建議修法（擇一）：**

- 覆寫 `onPanelActivated`：`if not self.disable and not self._edited and not self._isCurrent(): self._reload()`，然後才呼叫 `super().onPanelActivated()`。這時面板還沒有顯示，`_reload` 不會移動焦點，焦點留在類別清單。2024.1 也有這個方法（`gui/settingsDialogs.py:386`）。使用者離開再回到這個類別就會恢復。
- 或者不改程式，在 `readme:125` 補一句「WorldVoice 回來之後，按套用或重新開啟對話框，面板才會重新顯示設定」。

### F2. WorldVoice 重建後，使用者選的語言已經不存在時，面板會無聲地改選第一個語言（`role:202-203`）

已用測試替身重現：使用者在「地區名稱」選「Chinese」，重建後的 WorldVoice 只提供 German 與 French，面板選到 German，沒有訊息。

「沒有編輯過、只是選語言」是不顯示訊息的情況（spec §10.2 表格第一列），所以使用者按方向鍵選了中文，「語音名稱」卻列出第一個語言的語音。如果沒有注意到就接著選語音，會指定給錯的語言。需要重建前後的語言清單不同才會發生：語言清單只列出看得到的語音，所以「保持主要語音引擎與地區語音引擎一致」開啟、而兩個設定檔的主要語音屬於不同引擎時就會不同。這很少見。NVDA 這時會不會讀出新的值，我沒有驗證。

**建議修法：** 語言已經不存在時不要選任何語言（和剛開啟面板時一樣，「語音名稱」是空的），也就是 `role:203` 只在 `locale in self._locales` 時 `Select`。Review Focus 5 要求的「重新載入不出錯」不受影響。

### F3. 測試缺口：處理常式失敗時「先重新載入，再顯示訊息」的順序沒有測試（`role:46-49`、`t-ui:670`）

把 `reportError(...)` 移到 `self._reload()` 之前，會載入這個面板的 11 個測試檔仍然全部通過（263 passed、1 skipped）。`test_the_message_comes_after_the_reload` 只涵蓋「WorldVoice 已經重建」那條路徑。程式本身是對的（`role:47-49`）。這個順序是焦點能回到一個可用面板的前提，值得鎖住。

**建議修法：** 加一個測試：讓 `presenter.setParameter` 丟出例外，把 `gui.messageBox` 換成記錄函式，斷言訊息出現時舊的 presenter 已經 `close`、面板已經有新的 presenter，而且「地區名稱」握有焦點。

### F4. 更新說明與新字串寫「語音角色面板」，readme 其他地方都寫「語音角色設定面板」（`readme:125`、`addon/locale/zh_TW/LC_MESSAGES/nvda.po:354`）

readme 有 6 處「語音角色設定面板」（包括同一份清單的 `readme:118`），只有新的這一條寫「語音角色面板」，新的 zh_TW 字串也是。兩種都看得懂，而且 readme 對其他面板本來就寫「語音引擎面板」「Unicode 偵測面板」。如果要一致，把這兩處改成「語音角色設定面板」即可；只改文字。

其餘用詞都和 NVDA、WorldVoice 既有的翻譯相同，四條更新說明的內容也都屬實（見下面「翻譯與更新說明」）。

## 指定重點的檢查結果

### `81e8ed99`（新組態的語言偵測）

| 情況 | 結果 |
|---|---|
| 第一次載入（組態裡還沒有 WorldVoice 區段） | `hasattr(synth, "uwv")` 為 False，NVDA 設成預設值 True 並存檔；`_set_uwv` 立刻依時間點登記偵測。對。 |
| 一般載入 | 先設預設值，再由 `loadSettings` 設成儲存的值；結尾的 `refreshLanguageDetection`（`init:362-363`）補上 NVDA 因為「值沒變」而跳過的情況。對。 |
| 載入中途失敗 | `finally` 仍會執行；`getattr(self, "uwv", False)`（`init:553`）不會蓋掉原本的例外。對。 |
| 切換組態設定檔 | 同一個 WorldVoice：`loadSettings(onlyChanged=True)`，結尾重新整理，時間點跟著新設定檔。換合成器：NVDA 重建，走第一或第二種情況。對。 |

2024.1 的 `_initSpecificSettings` 與 `handlePostConfigProfileSwitch` 邏輯相同（已讀）。分支新增的其他類別屬性（`engine:31` 的 `_restart`、`role:66-72` 的四個）都在 wx 面板上，NVDA 的 `initSettings` 看不到，沒有同類問題。

### 語音角色面板

對照 NVDA 的 `MultiCategorySettingsDialog`（`N:gui/settingsDialogs.py:508-802`；2024.1 的 `_doSave` 順序相同）逐一走過：

- **舊的編輯先結束：** `_reload` 先 `_closePresenter`（`role:238`）才 `_open`。WorldVoice 已經結束時只 `close` 不 `discard`，仍在執行時先 `discard`。
- **先移焦點：** 面板顯示時，`role:232-234` 在清空或停用任何控制項之前把焦點移到「地區名稱」；面板沒有顯示（目前是別的類別）就不移。清空後「地區名稱」維持啟用。
- **訊息在重新載入之後：** 兩條路徑都是（`role:47-49`、`role:257-264`）。訊息之後沒有任何程式再碰控制項，所以訊息開著的時候對話框被關閉，或使用者又操作了面板，都不會出錯。2024.1 的 `gui.messageBox` 直接呼叫 `wx.MessageBox`，擁有者是 NVDA 的主視窗而不是設定對話框，所以我假設這種巢狀操作在那裡可能發生；`ref/nvda` 的版本是 wx 的模態對話框。
- **取消、確定、套用：** 正常、已重建（有編輯／沒編輯）、另一個合成器（有編輯／沒編輯）、已清空、重新載入失敗，每種狀態都符合 spec §10.2。有編輯而 WorldVoice 已結束時，`onSave` 顯示一次訊息並丟出 `ValueError`，對話框保持開啟，下一次確定會成功。
- **建立但沒有顯示：** 不移焦點；儲存時的行為相同。
- **第二次、第三次重建：** 每次都只開一個編輯，舊的都已關閉。
- **另一個合成器之後 WorldVoice 回來：** 見 F1。可以接受，但是使用者沒有被告知。
- **對話框銷毀：** `_onDestroy`（`role:443-447`）關閉仍開著的編輯；面板沒有排入任何延後執行的呼叫。
- **已經寫入的語音參數：** 發現重建的那一次操作不會寫進舊的或新的 manager；之前試過的值留在已結束的舊 manager（是否已存檔是 spec §13 的第一項，不在範圍內）。訊息說「可能沒有儲存」，是誠實的說法。

### 語音引擎面板

- **最後一次回答算數。** 是→別的面板存檔失敗→再按確定：重新啟動，不再問。是→失敗→改回原樣→否：不重新啟動。驗證被別的面板擋下：什麼都沒寫，下次重新問。套用（是）再按確定：只問一次、只重新啟動一次。
- **會不會出現使用者已經不預期的重新啟動？** 沒有找到。唯一沒有再問就重新啟動的情況是：答「是」之後存檔被別的面板擋下，之後按確定時勾選的內容等於已經儲存的內容。這正是使用者同意過的那一組。
- **會不會漏掉？** 會，但是出於使用者自己的操作：答「是」→別的面板失敗→按**取消**。旗標已經寫入，不重新啟動，也不立刻存檔，結果和答「否」相同（D8）。重新開啟面板不會再問。列在下面的 U4 請使用者確認。

### Unicode 偵測面板

- 儲存的語言不在清單時，每一種文字都用同一個函式處理（`detection:106-122`），測試只用 Latin 這一種文字（三種儲存值），其他文字靠同一段程式。加入的項目依語言代碼排序，名稱格式和其他項目相同。
- 一個語言都沒有提供時：清單是空的而且停用，儲存時跳過這個欄位（`detection:130-132`），儲存的值不變。
- 清單在對話框開著時改變：清單是建立面板時的快照；沒有動過的選擇寫回同一個值，不會改掉設定。

### 兩批之間的交互作用（對話框開著時還原組態或切換設定檔）

- 設定對話框開著時，NVDA 會暫停設定檔的自動觸發，切換設定檔的指令也會拒絕。仍然可能的是「組態設定檔」對話框的手動啟用、NVDA+Ctrl+R，以及 NVDA 的「選擇合成器」。
- 這些操作讓 NVDA 重建 WorldVoice 時，語音角色面板由第 2 批的邏輯處理。第 1 批加的事件處理（`plugin:59-71`）只重新同步作用範圍、重新補上讀出全部的修補，不碰面板。沒有發現新的衝突。
- 語音引擎面板現在和「目前儲存的旗標」比較，所以還原組態之後，沒有動過的面板按確定也會詢問（U5）。這是有問過的，不是無聲的改變。
- 範圍外、只讀程式碼的觀察：切換到另一個同樣使用 WorldVoice 的設定檔時，WorldVoice 不會重建，面板仍被視為「目前的」，滑桿顯示的是切換前的值，也沒有提示。`master` 就是這樣，這個分支沒有改變它。

### 測試是否抓得到它聲稱的事

- 第 1 批 27 個突變：25 個被抓到。存活 2 個：`getattr(self, "uwv", True)`（NVDA 一定先設好 `uwv`，走不到）、空白文字改用 `text.strip()` 判斷（偵測器對全空白只回傳一段，等價）。
- 第 2 批 70 個突變：67 個被抓到。存活 3 個：`postInit` 不檢查 presenter（NVDA 不會呼叫面板的 `postInit`，等價）、`onSave` 改成 `lost=False`（那裡 `edited` 一定是 True，等價）、F3。
- 測試替身和真正 wx 的差異：我用 NVDA 環境的 wxPython 4.3.1 在從未顯示的視窗上確認了 `SetItems` 會清掉選擇、程式設定值不會觸發事件、`IsShown()` 在對話框隱藏時對已顯示的面板仍回傳 True、停用狀態的傳遞、`EVT_WINDOW_DESTROY` 只有一次是面板自己。也把真正的 `role.py` 接到真正的控制項走過重建、另一個合成器、WorldVoice 回來、隱藏時儲存、銷毀，結果和測試替身一致。替身沒有焦點模型，隱藏的視窗也拿不到焦點，所以焦點只能靠讀程式碼。

### 翻譯與更新說明

- 新字串「上次套用之後，在語音角色面板所做的變更可能沒有儲存。請檢查設定，需要時再變更一次。」語句自然，意思和英文相同。`msgfmt --check` 通過；兩個 `Translators:` 註解都會被擷取。
- `readme:122-125` 的四條：用詞和 NVDA 的 zh_TW 翻譯相同（組態設定檔、還原為已儲存的組態、重設組態為預設值、讀出全部、字元說明、拼讀、狀態列、「處理字元及符號時依靠語音的語言」、合成器、對話框），也和 WorldVoice 既有的名稱相同（讀出全部停頓參數、作用範圍、語言偵測時間點、「根據 Unicode 字元偵測語言」）。只有 F4 一處不一致。
- 內容屬實：重設為預設值後停頓是預設的 10（實際 110 毫秒），說明寫「變回預設值」是對的；「切換到使用其他合成器的組態設定檔再切換回來」在對話框開著時可以用「組態設定檔」對話框做到；Backspace 的確走 `speech.speakSpelling`（`N:editableText.py:320`）。
- merge 之後、發佈 7.2 之前要記得：`master` 最後兩個 commit 才把各語言的 readme 與翻譯補齊，這個分支又讓 zh_TW 的 readme 多了四條、介面多了一個字串。其他五份 readme 還沒有這四條；ar、ru、tr、uk、zh_CN、zh_HK 會以英文顯示新訊息。spec §11 已經說明這是發佈前同步時再做的事。

## 已知 Minor（M1–M5）的看法

沒有一項需要提高等級，記下的修法都對。

- **M1：同意 Minor，修法正確。** 用真正的偵測器確認：主要語言是 zh_TW 時 `hello\n` 被分成 `hello`（en）與 `\n`（zh_TW），全空白的那一段 NVDA 不會去掉，所以讀出換行的名稱。`master` 拼讀目前這一行時就已經這樣，這個分支把它擴大到選取文字、剪貼簿等。先套用 NVDA 的規則（不是全空白就 `rstrip`）再分段，也會一併修好原本那一行的情況。另外有一個原本就有的小差異不在 M1 內：中間的段落如果以空白結尾（例如「中文 abc」的「中文 」），那個空白會被 NVDA 去掉而不讀出。
- **M2：同意 Minor，修法正確。** 只有別的附加元件刻意把自己的 filter 排到最前面時才有差別。
- **M3：同意 Minor，修法正確。** `resync()` 失敗時 NVDA 會記錄例外；放進 `finally` 後讀出全部的停頓仍會補回。
- **M4：同意 Minor。** 兩種做法（傳複本，或用測試守住）都可以。記錄寫入失敗已經由 `_LogWriter` 自己吞掉並有測試；缺的只是「記錄開啟時 stage 本身失敗」的測試。
- **M5：** 我也沒有辦法在 Windows 執行 mutmut。代替的是對 `registry.py` 的 `_stage_handler` 手動做 6 個突變，全部被抓到。

## Ruling 逐條

1. **T5，`site_scons/` 加進 mutmut 的 `also_copy`：** 合理，只影響突變測試的複本。
2. **`refreshLanguageDetection` 讀 `uwv` 而不是 `_uwv`：** 合理，經由 NVDA 的屬性結果相同。
3. **T9，重建後的 WorldVoice 在執行但重新載入失敗時，顯示錯誤訊息而不是「不是 WorldVoice」：** 同意，那句話在這時是假的。列為 U2 請使用者確認。
4. **T9，zh_TW 條目放在 T9 的 commit：** 合理，否則那個 commit 的測試會失敗。
5. **T9，移除兩個舊的 `onSave` 測試：** 合理。它們期待的是「無聲遺失」這個已經修掉的行為；新測試涵蓋兩種情況，相關突變都被抓到。
6. **T10，用既有用詞而不是 spec 建議的文字：** 同意，既有用詞才和 NVDA 一致。
7. **T10，重設為預設值後停頓是預設值而不是 0：** 屬實（預設 10，讀出全部時 10 + 100 毫秒）。spec §2.3 與 §12 的「0」是 spec 寫錯，說明文字是對的。

## Review Focus 1–5

1. **另一個合成器執行時還原組態：** 相關的兩個突變（還原時不重新同步、`resync` 不做事）都被抓到。通過。
2. **記錄開啟時 stage 失敗，或讀不到設定：** 文字仍會讀出，突變被抓到；記錄寫入失敗不影響 stage 的效果。「記錄開啟時 stage 失敗」沒有專門的測試（M4）。通過。
3. **拼讀全空白的文字：** 只讀一次，和以前相同。通過。
4. **已啟用但隱藏的引擎：** 套用後不再問，旗標保留；「把隱藏的引擎算進去」的突變被抓到。通過。
5. **重建後沒有原本選的語言，或完全沒有語言：** 重新載入不出錯。選到第一個語言這一點見 F2。通過。

## 審閱者自行驗證的項目

| 項目 | 指令或方法 | 結果 |
|---|---|---|
| 完整測試（一次） | `.venv-worldvoice/Scripts/python -m pytest -q tests -p no:cacheprovider`，在 `2a1b5d16` | 3116 passed、2 skipped，240.87 秒；之後 `git status` 乾淨 |
| scratch 複本基準 | `git archive 2a1b5d16` 解到 scratchpad，跑 15 個相關測試檔 | 400 passed |
| 第 1 批突變 | 自己寫的腳本：改一處、跑相關測試、還原 | 27 個，抓到 25 個 |
| 第 2 批突變 | 同上 | 70 個，抓到 67 個 |
| F3 的突變再確認 | 同一個突變，改跑會載入語音角色面板的 11 個測試檔 | 263 passed、1 skipped，仍然存活 |
| M1 與十六進位值 | 暫時的測試，用真正的偵測器呼叫 `process_for_spelling` | `hello\n` → `hello`／`\n` 兩段；`0x4e2d` → `0`（zh_TW）與 `x4e2d`（en） |
| 語音角色面板情境 | 暫時的測試，用 `t-ui` 的 fixture：清空後 WorldVoice 回來、語言消失、三次重建後取消、隱藏時儲存、重新載入失敗後套用 | 清空的面板到套用才填回（F1）；語言消失選到第一個（F2）；其餘符合 spec |
| 語音引擎面板順序 | 暫時的測試：是→失敗→取消；是→失敗→第三組→取消詢問→改回→確定；儲存的旗標被換掉；套用（是）→確定；否→改回→是 | 5 個都符合上面的描述 |
| 真正的 wx | `D:\NVDA\nvda\.venv` 的 Python 3.13 與 wxPython 4.3.1，視窗從未顯示 | 見「測試是否抓得到」 |
| NVDA 2024.1 | `git show release-2024.1:…`：`_doSave` 順序、`postSave`、`onPanelActivated`、`wx.MessageBox`、`_initSpecificSettings`、`handlePostConfigProfileSwitch`、`blockAction.Context.SECURE_MODE`、兩個組態事件、`resetConfiguration` 的順序、`speech.speakSpelling`、`moveToEnd` | 分支用到的名稱與順序都存在 |
| 翻譯檔 | `msgfmt --check -o /dev/null addon/locale/zh_TW/LC_MESSAGES/nvda.po` | 沒有輸出，exit 0 |
| Translators 註解 | `xgettext --language=Python --keyword=_ --add-comments=Translators:` 對 `role.py`、`base.py` | 兩個註解都連同 msgid 被擷取 |
| 用詞 | 在 NVDA 的 `source/locale/zh_TW/LC_MESSAGES/nvda.po` 與 WorldVoice 的 po、readme 查每個用詞 | 除 F4 外都相同 |
| Python 3.11 語法 | `ast.parse(…, feature_version=(3, 11))` 對 10 個改過的附加元件檔案 | 全部通過（只檢查文法） |
| 空白與受保護路徑 | `git diff --check b169452b..2a1b5d16`；§7 的兩個受保護路徑指令 | 都沒有輸出 |
| commit | `git log --format=…` | 15 個都是 +0000，沒有 Co-Authored-By |

暫時的測試與腳本都只放在 scratchpad，已經刪除；沒有改動任何原始碼或測試。

## 使用者還沒確認的使用者可見預設

spec 列出的 D1–D8（都由協調者以建議值決定）：

- **D1** 經由 `speech.speakSpelling` 的拼讀也依偵測到的語言；空文字仍讀「空白」。
- **D2** 失敗的 stage 在那一句被跳過，每次故障只記錄一次，不用語音告知使用者。
- **D3** 儲存的文字語言不在清單時，以一般名稱加入清單，不標示「未安裝」。
- **D4** 發生錯誤或 WorldVoice 重建後，語音角色面板就地重新載入，對話框保持開啟，不再關閉重開。
- **D5** 沒有套用的語音角色變更不會帶到重建後的 WorldVoice；請使用者檢查並重做。
- **D6** 新增一個字串。
- **D7** 安全模式下兩個指令完全封鎖，連關閉記錄也不行。
- **D8** 語音引擎面板答「否」仍會儲存旗標，只是不重新啟動。

沒有人列出、但使用者看得到或聽得到的：

- **U1（D1 的範圍比 spec 列的大）：** 還有四個呼叫端也跟著改變：檢閱游標按三次讀出字元數值時的十六進位值（`N:globalCommands.py:2333`；以測試用的預設偵測設定、主要語言 zh_TW 來說，「0x4e2d」的「0」歸中文、「x4e2d」歸英文，中間多一次語音切換）、點字輸入時受保護的字元（`N:braille/input/inputHandler.py:207`）、Word 的拼字錯誤（`N:NVDAObjects/IAccessible/winword.py:559`）、LibreOffice 刪除的文字（`N:appModules/soffice.py:517`）。
- **U2：** 重建後的 WorldVoice 在執行、但面板重新載入失敗時，面板清空，訊息是一般的錯誤文字加上細節（T9 的 Ruling）。
- **U3：** 面板清空後，要按套用、確定或重新開啟才會再顯示設定，而且沒有提示（F1）。
- **U4：** 語音引擎面板答「是」之後，如果別的面板存檔失敗而使用者按取消：旗標已經儲存，不重新啟動，和答「否」相同。
- **U5：** 語音引擎面板和「目前儲存的旗標」比較。因此還原組態或手動切換設定檔之後，沒有動過的面板按確定也會詢問，答「是」會把面板上的勾選寫回去並存檔。
- **U6：** 套用時答「否」之後再把勾選改回原樣，會再問一次要不要重新啟動，雖然執行中的引擎本來就是那一組。
- **U7：** 「不是 WorldVoice」與「變更可能沒有儲存」這兩個提醒，用的是錯誤圖示與標題「WorldVoice 設定 - 錯誤」。
- **U8：** WorldVoice 重建後，如果沒有編輯過，選語言或按套用／確定時面板會無聲地重新載入，不顯示訊息。
- **U9：** 重建後原本選的語言不存在時，改選第一個語言（F2）。
- **U10：** 更新說明與新字串的實際文字和 spec §11 建議的不同（T10 的 Ruling）。

## 無法驗證的項目

- **真正 NVDA 裡的焦點與朗讀。** 訊息關閉後焦點是否回到「地區名稱」並讀出保留的語言、`SetFocus` 加上重新填入時 NVDA 讀了什麼、沒有編輯時套用會先把焦點移到「地區名稱」再由 NVDA 移回類別清單而可能多讀一次。隱藏的視窗拿不到焦點，我又不能顯示視窗或碰使用者的 NVDA。另外 `utils:28-33` 的訊息框沒有指定父視窗，2024.x 會以 NVDA 的主視窗為擁有者；關閉後焦點回到哪裡要實機確認。這和 `master` 的錯誤訊息相同，不是這個分支引入的。
- **spec §12 的手動檢查**，以及真正的語音引擎與音訊輸出。
- **mutmut**（M5）。
- **2024.1 到 `ref/nvda` 之間的版本**只讀了 2024.1 的原始碼，沒有執行。
- **真正的 wx 測試用的是我自己寫的最小 `SettingsPanel` 與 `BoxSizerHelper`**，不是 NVDA 的 `gui` 套件。
- **F2 發生時 NVDA 會不會讀出新選到的語言。**

## 修正記錄

日期：2026-12-29。修正者：Opus 5.6。F1–F3、M1–M4 的行為變更都先寫測試；F3 與 M4 的「記錄開啟時 stage 失敗」是補測試，程式本來就對（F3 用審閱者的突變確認會失敗）。

| 項目 | 處理 |
|---|---|
| F1 | 已修：`a86e86f9`，再次選到這個類別時，在面板顯示之前重新載入，焦點留在類別清單。使用者一直留在面板上時，NVDA 不會通知面板，所以更新說明補了一句怎麼恢復（`403c6f71`） |
| F2 | 已修：`a541bcef`，選過的語言已經不存在時不選任何語言，「語音名稱」是空的 |
| F3 | 已補測試：`c77d6c52` |
| F4 | 已修：`6edc2b04`。Decided by the user (2026-12-29)：統一用「語音角色面板」，不加「設定」，和建議修法相反（先前的 `403c6f71` 照建議修法改，已改回）。zh_TW 的訊息維持原本的文字，zh_TW readme 原有的 6 處與新的說明都改用這個名稱。**還沒同步：** `addon/doc/zh_HK/readme.md` 仍寫「語音角色設定面板」，發佈前和其他 readme 一起同步 |
| M1 | 已修：`d3f683ee`，分段之前先套用 NVDA 對結尾空白的規則；全空白的文字照舊整段交給 NVDA |
| M2 | 已修：`9de92749`，登記語言偵測時不再移動 stage。新登記的 filter 排在最後，stage 登記時自己會排到最前面，所以順序仍然正確 |
| M3 | 已修：`f2ba1662`，放進 `finally` |
| M4 | 已修：`20ea603c`，stage 拿到的是複本；兩個測試都已加入 |
| M5 | 未修：mutmut 不能在 Windows 上直接執行，維持未完成 |
| spec §2.3、§12 手動檢查 3 | 已更正：`04c37cd8`，重設為預設值後停頓是預設值，不是 0；舊文字以刪除線保留 |

`Ruling:` F1 的條件比建議修法多一項：只有 WorldVoice 正在執行時才重新載入。照原本的條件，另一個合成器執行時回到這個類別，還有內容的面板會無聲地清空，控制項也跟著停用，使用者就聽不到「您當前的語音合成器不是 WorldVoice。」。如果判斷錯誤，只要拿掉一個條件。

因此「使用者還沒確認的使用者可見預設」中，U3 改為：WorldVoice 回來之後，切換到別的類別再切換回來，面板就會恢復，更新說明有寫；U9 改為：不選任何語言。
