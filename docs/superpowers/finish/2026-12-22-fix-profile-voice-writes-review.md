# Review：fix/profile-voice-writes（組態設定檔只記住在其中改過的語音設定）

日期：2026-12-22。分支：`fix/profile-voice-writes`（worktree `/workspace/WorldVoice-profile-voice-writes`，`master` `b40cb6d` → `e301f7b`，8 個 commit：3 個 `docs:`、5 個 `fix:`；23 個檔案，+1070／−85）。分支完整測試 3866 passed／0 skipped（審閱者重跑）。
審閱者：Opus 5.6，effort max（唯讀，只新增本檔）。流程：一般流程（`DEVELOPMENT_WORKFLOW.md` §3.3）。Linux；同時最多 3 個 pytest 行程。

依據：

- spec `docs/superpowers/specs/2026-12-22-fix-profile-voice-writes-design.md`（使用者決定 U1–U3）；plan `docs/superpowers/plans/2026-12-22-fix-profile-voice-writes.md`（Review Focus 1–5）；進度帳本 `.superpowers/sdd/2026-12-22-fix-profile-voice-writes/progress.md`（2 行 `Ruling:`）；背景 `storage/refactor10.md` §3.1；NVDA 原始碼 `ref/nvda`。
- **模擬器（在 scratchpad，沒有放進 repo）：** 用 `ref/nvda` 真正的 `config.ConfigManager`（磁碟上的 `nvda.ini` 與 `profiles/*.ini`）、`synthDriverHandler`、`autoSettingsUtils`、`synthSettingsRing`，載入**整個** WorldVoice 套件與 `rolePresenter`；只有引擎核心是假的（VE：有等待時間參數，沒有 `inflection`；Espeak：有 `inflection`）。面板以它們實際呼叫的函式操作：`changeVoice`／setter、`saveSettings`（確定、套用）、`loadSettings`（取消）。`master` 與分支各一份，同一套劇本各跑一次。
- 行號以 `e301f7b` 為準：`init:` = `addon/synthDrivers/WorldVoice/__init__.py`，`manager:` = `…/voices/manager.py`，`presenter:` = `addon/globalPlugins/WorldVoice/rolePresenter.py`，`spec:` = 上述 spec，`readme:` = `addon/doc/zh_TW/readme.md`，`t-prof:` = `tests/test_profile_voice_writes.py`，`t-pres:` = `tests/test_role_presenter.py`。
- 以下以 A（英文）、B（中文）代表兩個語音，「Word」代表一個組態設定檔。

## 結論

**修正 I1 後可以 merge。** Critical 0、Important 2、Minor 4。I2 的根因在 `master` 就有，但這個分支讓它更早發生，修法只有一行，建議一起修。

- **主要目標達成。** spec 的 A–G 在真正的組態檔上都重現於 `master`、在分支上消失。同一套隨機操作（切換設定檔、設定環、兩個面板的確定與取消、換合成器、重新啟動），`master` 有 36% 的序列把沒改過的東西寫進設定檔，分支是 2.6%，而且全部來自 I1。
- **除了 I2 提早發生，沒有發現設定損毀或新的遺失。** 切換、結束合成器、NVDA+Ctrl+R、只換音訊裝置的設定檔都不再寫入。分支還修好 `master` 的一個遺失：在 Word 的語音角色面板改角色語音的音調，`master` 重新啟動後不見，分支保留。
- **spec 對 NVDA 的描述正確**（呼叫順序、三個 `loadSettings` 呼叫端、比較與寫入規則、行號），只有取消的情況漏了 I1，§4 最後一項與事實不符（M2）。
- **測試大致可靠：** 33 個還原檢查抓到 30 個，沒抓到的 3 個見 M3。

## Critical

無。

## Important

### I1. 在設定檔中打開 NVDA 的語音設定、什麼都沒改就按取消，參數會被寫進設定檔（`init:336-339`）

已重現。前提是主要語音「自己的存檔值」和 NVDA 語音區段的值不同；設定檔只選了另一個主要語音時通常就是這樣。

- **參數一致關閉（預設）：** 一般組態的主要語音 A 速度 60，B 是中文角色，自己的速度 40；Word 只選 B 當主要語音。在 Word 打開語音設定、按 Esc，Word 就多了 `voices.B.rate = 60`。之後把 Word 的主要語音換成 A，中文在 Word 以 60 朗讀；沒開過面板時是 40。
- **參數一致開啟（回歸）：** Word 多了**每個已載入語音**的 `rate = 60`（VE／Cerence 的語音在啟動時全部載入）。之後一般組態改成 80 並關閉參數一致，Word 的其他語音停在 60；`master` 同樣操作是 80。`master` 沒有這個問題，是因為它載入時已經把 60 寫進一般組態的每個語音，現在（D1）不寫了。

**原因：** 取消也先執行 `manager.reload()`，主要語音回到自己的存檔值；接著 NVDA 的 `loadSettings` 在可寫入的狀態下設回 NVDA 區段的值，兩者的差異就被當成使用者的修改。spec §3.3 只考慮「試過的值已經寫入，所以取消也要寫」。這違反 U1 與 §3.3 自己的「the difference is no longer copied」，也不屬於 D5，因為沒有試過任何值。

**建議修法：** 取消時不重載。那時 state 就是已載入的值加上已寫入的試用值，所以只有真的試過的值會不同；面板開著時若手動切換設定檔，切換本身已經重載過。

```python
cancelling = not onlyChanged and self._voice is not None
if not cancelling:
	manager.reload()
self._storesVoiceParameters = cancelling
```

在 scratch 複本驗證：上述兩個情境都正確，隨機操作 1,500＋700＋600 組沒有任何複製（分支用同樣的種子有 39＋60＋66 組），完整測試 3866 passed。docstring 的「restoring the old ones stores them too」仍然成立。

**測試：** `t-prof:225` 的 NVDA 值與語音自己的值都是 50，所以抓不到。請加一個：一般組態 `rate=60`，Word 只有 `voice="VE:b"`，切到 Word 後 `synth.loadSettings()`，Word 的 voices 仍是空的；參數一致開與關各一次。

### I2. 在語音角色面板改的變體，下一次切換設定檔後就變回舊的（`presenter:156-158`）

已重現。確定時寫進 NVDA 語音區段的是 `PARAMETER_NAMES`，不含 `variant`；NVDA 區段的值在載入時優先，所以舊值會蓋回來。

- 主要語音的變體在面板從 X 改成 Y、確定：`master` 在下次重新啟動後變回 X；分支只要切到任何設定檔再回來就變回 X。
- 在面板把主要語言的角色換成另一個語音（「保持主要語音角色與地區語音角色一致」開啟時，主要語音會跟著換）：新的主要語音之後拿到**舊主要語音的變體**。發生時間同上。

這是既有的缺漏，不是這個分支引入的。`master` 的新值維持得比較久，是因為切換時把 X 誤寫進設定檔，再重讀一般組態的 Y；分支修掉了那個誤寫。這正是分支改過的迴圈，使用者明確改過的設定會無聲消失，所以列為 Important。

**建議修法：** 迴圈改成 `for parameter in (*PARAMETER_NAMES, "variant")`；合成器永遠提供變體設定，不需要能力檢查。scratch 複本驗證後兩個情境都正確。`t-pres:172` 的兩個案例要把 `variant` 加進預期的鍵，並加一個「改變體 → 確定 → 載入」的測試。

## Minor

### M1. 主要語音換掉後，舊的主要語音暫時保留 NVDA 的值（`manager:194`）

已重現。Word 的主要語音 B 以 NVDA 的 60 朗讀，自己的值是 40。在 Word 把主要語音換成 A 之後，B 以角色語音朗讀時仍是 60；切走再切回來，或重新啟動後才變成 40。速度、音調、變體與加速都會這樣。只影響記憶體中的值，不會寫錯。`master` 把 60 複製進 Word，所以一直是 60。

可以在參數一致關閉時，換主要語音後對舊的主要語音呼叫 `settings.reload()`；也可以接受並寫進 spec。

### M2. 參數一致開啟時，`inflection` 取決於從哪個設定檔切過來（`manager:255-256`、`spec:94`）

已重現。一般組態的主要語音是 Espeak（`inflection` 70），Word 與 Excel 的主要語音是 VE（沒有 `inflection`），法文角色是 Espeak。從一般組態切到 Word，法文語音是 70；從 Excel 切到 Word 是 50。原因是 `reload()` 讓其他語音繼承**前一個**組態的主要語音，而 NVDA 之後不會設定主引擎沒有的參數。`spec:94` 說「That engine does not use it」，但別的引擎的角色語音會用到。

需要同時把兩個選項改成非預設（參數一致開、引擎一致關），所以影響很小。`reload()` 只讀每個語音自己的值，再由 `adopt_loaded_parameters()` 統一套用，就不會依賴路徑，也不再需要「主要語音先載入」；原型驗證過結果固定，但 `test_reload_takes_the_stored_main_voice_parameters_while_they_are_kept_consistent` 斷言中間狀態，要跟著改。若不修，至少更正 `spec:94`。

### M3. 三處修正還原後測試仍全部通過

- **OK 只寫改過的值**（`presenter:125`）：改成 `released = not self.keepParameters`，選項關閉（預設）時每次按確定都會把和組態不同的值（例如主要語音使用的 NVDA 值）寫進設定檔，197 個相關測試仍通過。模擬器確認會複製。
- **載入後全部標為已載入**（`manager:266-267`）：只標主要語音時，參數一致開啟下在設定檔改音調，會連速度一起寫給其他語音（模擬器確認）。`t-prof:238` 只測了選項關閉。
- **載入中止時仍套用等待時間參數**（`init:340-343`，第二個 Ruling）：改成只在成功時套用，沒有測試失敗。

建議：`t-prof:238` 以選項開、關參數化；在 `ProfiledConf` 上加一個「Word 中按確定、什麼都沒改 → Word 是空的」；等待時間參數加一個基底 `loadSettings` 拋例外的案例。

### M4. 文件與註解的小地方（可不修）

- `spec:80` 與舊 spec `2026-10-30-keep-other-engine-roles-design.md:96` 的更正說切換時只寫主要語言的角色。實際上一般組態還有舊版完整語言代碼的角色時，切換也會在設定檔寫入 `zh_TW = ""`（D3）。
- `presenter:123` 的「follow the main voice without storing its values」只適用於載入。開啟選項，或開啟時改參數，都會為每個已載入語音寫入。
- `readme:117` 的「沒有改過的語音參數…會跟著一般組態」在設定檔中換語音時不成立，見下面的 E1。

### 既有、這個分支沒有改變的問題

參數一致開啟時，在語音角色面板試一個值，再選一個還沒載入過的語音，然後取消：該語音停在試過的值，直到下次切換或重新啟動。`master` 相同；分支不會把它存起來（`master` 結束時會）。

## 審閱者自行驗證的項目

| 項目 | 結果 |
| --- | --- |
| 完整測試（`fulltest.py`，scratch 的 detached worktree） | 3866 passed、0 failed、0 skipped，130 個檔案 |
| `prek run --all-files` | 8 個 hook 全部 Passed，跑完 worktree 仍乾淨 |
| `git diff --check`、受保護路徑、`git ls-files …/driver/Neural`、`Co-Authored-By` | 乾淨；兩個指令沒有輸出；0 個 |
| 註解規則（新增行找決策代碼、分支名、日期） | 0 個 |
| `loadSettings` 的呼叫端 | 只有 `synthDriverHandler.py:384`、`:600`、`gui/settingsDialogs.py:1628`，和 spec 相同。WorldVoice 沒有註冊 NVDA 的 `pre_configSave`，儲存組態不會寫入語音參數 |
| spec 引用的 NVDA 行號（6 處） | 全部對應正確 |
| 隨機操作 1：設定檔起始是空的，8 步；檢查設定檔有沒有沒改過的東西 | `master` 109／300 組；分支 39／1,500 組，全部是取消（I1）；I1 原型 0／1,500 |
| 隨機操作 2：設定檔起始有自己的語音、值、選項；另外檢查「現在的值等於重新啟動後的值」 | `master` 132／400；分支 344／1,800：176 組 I1、162 組 M1、6 組既有的取消問題，沒有其他種類 |
| 隨機操作 3：再加上變體、加速、`inflection` | 分支 102／600：66 組 I1、32 組 M1、4 組 I2。I1＋I2 原型 1,100 組中剩 1 組寫入，屬於 D5（先試音量、再第一次載入另一個語音、取消） |
| 設定檔使用另一個合成器（從 Word 切過去，再回到一般組態） | 分支：該設定檔與一般組態都不變。`master` 把 Word 的速度 80 寫進該設定檔 |
| 設定檔只換音訊裝置（NVDA 會重建 WorldVoice） | 分支：設定檔不變，一般組態改成 80 後它也是 80。`master` 複製六個參數與角色 |
| 語音角色面板在 Word 中移除角色、改音調、套用兩次，再按一次確定 | 分支只存 `fr = ""` 與 `pitch = 70`，第二次確定不寫入，重新啟動後相同。`master` 的角色仍在，參數一致關閉時音調在重新啟動後遺失 |
| NVDA+Ctrl+R、存檔後重新啟動 | 值回到存檔的內容，設定檔沒有被標為要儲存 |
| NVDA 沒有預設值的設定存了 `"70"` 與 `"abc"` | `"70"` 兩版相同。`"abc"`：`master` 之後每次改該語音都拋例外；分支維持有效的值，之後可以正常修改 |
| 執行緒：3 條執行緒持續載入與讀取語音，主執行緒連續切換，每種選項 10 秒 | 約 120 萬次讀取，沒有例外或死結；鎖的順序都是 store → state，載入不再從工作執行緒寫入組態。參數一致開啟時，模擬器中每次切換約有 0.7 ms 可以讀到兩個組態都沒有的值；切換通常伴隨取消朗讀，不需要處理 |
| 切換成本（150 個 VE 語音，中位數） | 參數一致關：`master` 5.7 ms、分支 4.4 ms；開：9.6 ms、5.2 ms |
| Neural（`ref/Neural`） | 只使用 `driver.Voice`，沒有用到改過的方法；`loadParameter` 保留在外掛契約中 |
| 改了預期的既有測試（8 個檔案、`runtime_harness.py`） | 逐一讀過，都符合 U1–U3 與新的載入順序，沒有放寬原本要抓的錯誤 |

### 還原檢查

每次在 scratch 複本還原一處，跑 10 個相關測試檔（197 個測試）。

| 範圍 | 還原的項目 | 抓到 |
| --- | --- | --- |
| 角色（A、B、D3） | 不比較就寫入；移除的角色不寫空值；不清舊版角色；覆寫純量 | 4／4 |
| 參數儲存（C、E） | 載入時寫預設值；存沒人存過的預設值；預設值蓋不掉存檔值；轉換失敗前已部分寫入；commit 寫全部；存完不標記；先標記再存；重載不標記；開始編輯就算已存；結束時不存 | 10／10 |
| 載入（D、F、Ruling） | 只重載有 instance 的；主要語音最後載入；主要語音繼承自己；不套用一致；不標為已載入；只標主要語音；舊順序；載入時寫入；啟動時寫入；取消不寫入；載入後一直不寫；中止時不標記；等待時間參數移到標記之後；中止時不套用等待時間參數；setter 不轉換 | 13／15 |
| 面板（G、D4） | 關閉選項只存改過的；總是全部存；選項關閉就全部存；不支援的參數也寫 | 3／4 |

### 兩層組態的測試 harness（`tests/nvda_profiles.py`）

它執行 NVDA 真正的 `AggregatedSection` 與 `loadSettings`，寫入、比較與標記行為和模擬器一致，可以信任。界線是：支援的設定是固定的（不隨引擎改變），沒有 `initSettings`、`saveSettings`、設定環換語音與重建合成器，屬性測試也只涵蓋切換。I1、I2、M1、M2 都落在這些界線之外。

## plan 的 Review Focus

1. **兩個設定檔接連切換：** 正確。屬性測試涵蓋；隨機操作 2、3 也沒有值跨設定檔（例外只有 M2 的 `inflection`）。
2. **設定檔使用另一個合成器：** 正確，兩個方向都不寫入。
3. **參數一致開啟時在設定檔取消：** 試過的值會還原並儲存，正確；沒試過的值也被寫入，見 I1。
4. **一邊開、一邊關參數一致：** 正確，變體與其他語音的值不會混到另一個組態。
5. **移除的角色加上主要語言跟隨主要語音：** 正確，重新啟動後也是。

## 進度帳本的 Ruling

1. **setter 會轉換六個參數：合理，而且比 `master` 好。** 被拒絕的值現在在改變 state 之前就拋出，見上表的 `"abc"`。
2. **等待時間參數與套用一致放在 `finally`：合理。** 中止後不會留下之後被儲存的值；等待時間參數那一半缺測試（M3）。

## 使用者還沒確認的使用者可見預設

| 項目 | 評估 |
| --- | --- |
| D1 載入不寫入任何語音參數 | 建議維持，這是 U1 的核心。I1 是唯一的例外 |
| D2 主要語音與設定檔不同時，仍把主要語言的角色寫進設定檔 | 可以接受，和 `master` 相同，但請使用者知道：在 Word 用設定環經過 B 再回到 A，Word 就會留下 `zh = B`，之後不跟隨一般組態的中文角色。若不想要，可以改成查詢時才讓主要語言使用主要語音，不儲存（較大的修改） |
| D3 每次儲存角色都清掉舊版完整語言代碼的角色 | 建議維持。第一次切到 Word 時，Word 與一般組態的中文語音可能不同；回到一般組態後兩邊一致 |
| D4 關閉參數一致時，儲存已載入語音當時的值 | 建議維持。說明應該補上：**開啟**時也會為每個已載入語音寫入（和 `master` 相同） |
| D5 改回一般組態的值也會留在設定檔 | 建議維持，和 NVDA 自己的設定相同。I1 不屬於 D5 |

另外找到的：

- **E1. 在設定檔中選擇另一個語音，也會固定該語音的參數（請使用者確認）。** NVDA 會把和一般組態不同的值一起存進設定檔。例如一般組態速度 60，在 Word 選了自己速度 50 的 B，Word 就存下 `rate = 50`，一般組態之後改成 80 也不影響 Word；只是用設定環換過去再換回來，也會存下 `voice` 與 `rate`。這是 NVDA 的行為，`master` 相同；參數一致開啟時只會存語音與變體。使用者可能認為「沒改過速度」，建議在 `readme:117` 加一句：「在組態設定檔中選擇另一個語音時，NVDA 會把該語音和一般組態不同的速度、音調等一起存進去。」
- **E2. 參數一致開啟時在設定檔改一個參數，會為每個已載入語音寫入。** 之後在一般組態關閉這個選項，Word 仍使用這些值。合理，和 `master` 相同。
- **E3. 無效的存檔值不再於結束時被取代**（spec §3.2），朗讀時仍使用預設值。合理。

## 沒有驗證的部分

- Windows 上的 NVDA、真正的引擎與聲音、wx 面板本身；spec §6 的手動清單仍需要做，建議加一項：「Word 有自己的主要語音時打開語音設定、按 Esc，`profiles/word.ini` 不變」。
- `ref/nvda` 以外的 NVDA 版本。
- 兩個設定對話框同時開啟、又手動切換設定檔的情況只有讀程式碼，沒有執行。
- Neural 沒有執行，只讀了程式碼並靠既有的外掛契約測試；實作者的 25 個手動突變沒有逐一重做，改用自己的 33 個。

## 修正記錄

修正者：Opus 5.6，effort high（`DEVELOPMENT_WORKFLOW.md` §3.4），2026-12-22。範圍為 `faa8eaf` 之後的 commit。完整測試 3881 passed／0 skipped（修正前 3866，新增 15 個案例）；`prek run --all-files` 全部 Passed；`git diff --check` 與受保護路徑的指令沒有輸出。各項發現都先對照程式碼確認，內容都同意；只有 I1 與 M1 的建議修法有出入，見下。

- **I1：`350b011`。** 取消時不重載，和建議相同；另外**也不執行 `adopt_loaded_parameters()`**。建議的版本只跳過重載，會把所有現值標為已載入。NVDA 的設定與 WorldVoice 的設定是兩個可以同時開啟的對話框，這時語音角色面板還沒確定的修改會被當成已儲存：按確定不會寫入，按取消也不會還原。修正前的分支則是在取消時直接丟掉那些修改。
  - 先寫測試，修正前 7 個案例失敗：什麼都沒試就取消（參數一致開、關）、試過另一個語音後取消、只試音調後取消（開、關）、語音角色面板有未確定的修改時取消（之後確定、之後取消）。修正後全部通過。
  - Hypothesis 屬性測試改成每次切換後都再取消一次，仍不寫入任何語音參數。
  - 突變：恢復重載、只採用建議的版本（仍執行 adopt）、取消時不寫入，三個都被抓到。
- **I2：`4952cf1`。** 確定時也把主要語音的 `variant` 寫進 NVDA 語音區段，和建議相同。先寫測試，修正前失敗：改變體後切換設定檔再回來；在面板換主要語音（新語音有自己的變體、使用預設變體）；沒有變體的引擎寫入 `default`；`test_apply_writes_nvdas_section_only_what_the_main_voice_supports` 的兩個案例加上 `variant`。修正後全部通過，還原後會失敗。readme 的下一版更新加了一項。
- **M1：不修，寫進 spec §4。** 換主要語音時重載舊的主要語音並不安全：
  - 用設定環換到另一個語音再換回來時，會改用語音自己的值，和離開前聽到的不同。
  - 「試另一個語音後取消」會再次把 NVDA 的值寫進設定檔，也就是 I1。加上這個修法後，`test_cancel_after_trying_another_voice_writes_no_voice_parameter` 失敗，已確認。
  - 不修的影響只在記憶體，下次切換或重新啟動後就恢復。
- **M2：`f0b8129`。** 只更正 spec：以刪除線保留「That engine does not use it」，說明其他引擎的角色語音會用到、結果取決於從哪個組態切過來，附上例子與需要的選項。行為不變。
- **M3：`64f1e88`。** 三處都補上測試：
  - 語音角色面板什麼都沒改就確定，設定檔是空的（參數一致開、關）。
  - `test_a_change_after_a_switch_stores_only_that_parameter` 以參數一致開、關參數化。
  - 等待時間參數的測試加上 NVDA 載入中止的案例。
  - 三個還原各做一次突變，都被抓到。
- **M4：`f0b8129`，面板註解在 `4952cf1`。**
  - spec §3.1、§3.5 與舊 spec：補上切換時也會清空舊版完整語言代碼的角色。
  - `rolePresenter.py` 的註解：改為只描述載入時的行為。
  - readme：加上「在組態設定檔中選擇另一個語音時，NVDA 仍會把該語音和一般組態不同的速度、音調等一起存進該組態設定檔。」
- **其他：`f0b8129`。** spec 的手動清單加上第 7 項（打開語音設定、按 Esc，`profiles/word.ini` 不變）與第 8 項（變體，I2）；D4 補上開啟參數一致時也會為每個已載入語音寫入；E1 寫進 §4。

沒有處理：「既有、這個分支沒有改變的問題」（語音角色面板試值後選擇尚未載入的語音再取消），以及 D5 的一種情況：參數一致開啟時，在語音面板試一個值、期間第一次載入另一個語音、再取消，該語音也會存下還原的值。

仍待使用者確認：D1–D5 與 E1。沒有在 Windows 上驗證。
