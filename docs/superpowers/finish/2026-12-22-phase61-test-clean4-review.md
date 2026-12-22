# Review：phase61-test-clean4（第四輪測試清理，並刪除到不了的程式碼）

日期：2026-12-22。分支：`phase61-test-clean4`（worktree `/workspace/WorldVoice-phase61`，`master` `d5a1564` → `e864fe3`，28 個 commit：19 個 `test:`、6 個 `refactor:`、3 個 `docs:`；測試 96 個檔案 +778／−6165，附加元件 7 個檔案 +26／−81）。分支完整測試 2992 passed／0 skipped（審閱者重跑）。
審閱者：Opus 5.6，effort max（唯讀，只新增本檔）。流程：一般流程（`DEVELOPMENT_WORKFLOW.md` §3.3）。Linux、Python 3.14。

依據：

- spec `docs/superpowers/specs/2026-12-22-phase61-test-clean4-design.md`（結果在 §9）和旁邊的三份清單；plan `docs/superpowers/plans/2026-12-22-phase61-test-clean4.md`（Review Focus 1–5）；進度帳本 `.superpowers/sdd/2026-12-22-phase61-test-clean4/progress.md`（4 個 `Ruling:`）；稽核 `storage/test-clean4.md`；NVDA 原始碼 `ref/nvda`。
- 行號以 `e864fe3` 為準。`RHVoice:`、`OneCore:` 是 `addon/synthDrivers/WorldVoice/driver/<引擎>/__init__.py`，`runtime/`、`bridge/` 在 `addon/synthDrivers/WorldVoice/`。
- **抽查方法：** 把同一個錯分別植入 `master` 和分支的副本。被移除的測試在 `master` 上失敗，這個錯才算「有效」；接著看分支留下的測試抓不抓得到。移除的抽查沒有重用實作者的錯。

## 結論

**可以 merge。** Critical 0、Important 0、Minor 4，都不影響使用者。M1、M2 是測試的缺口（`master` 也有），建議 merge 前各補幾行；M3、M4 可以不修。

- **消失的測試和清單完全一致。** 974 個正好是移除 837、合併 88、使用者決定 49；其餘 2958 個都還在。改動過的測試逐一讀過，沒有斷言、參數列或替身被悄悄放寬。
- **移除沒有留下缺口。** 手寫的 251 個有效錯誤，留下的測試抓到 241 個；沒抓到的 10 個，不是正式程式到不了，就是稽核已經接受。另外自動產生 885 個有效的小改動，只有 1 個沒抓到，而它改了也沒有差別。974 個測試分屬 430 個函式，其中 424 個至少試過一個有效的錯。
- **合併後的測試和補上的測試都有效，也不靠時機。** 並行的測試重複 3470 次，0 次失敗，其中 2330 次加上佔滿 CPU 的負載。例外是 M2：RHVoice 的新測試只守住一半。
- **刪掉的程式碼都到不了。** 包含三個工作區外掛和最低支援的 NVDA 2024.1。
- **實作者找到的兩個「沒有測試抓得到」的錯：** 停止的計數值得補一個小測試（M1）；VE 忽略錯誤結果不必補。

## Critical

無。

## Important

無。

## Minor

### M1. 沒有測試守住「還有別的停止在進行時不放行」（`tests/test_engine_control.py:17-40`，程式在 `runtime/engineControl.py:47-50`）

已重現。把 `StopGate.leave` 的 `self._stops -= 1` 改成 `self._stops = 0`，整套 2992 個測試照樣通過。`test_stop_gate_blocks_until_every_stop_returns` 的名字和稽核第 240 行都說它檢查巢狀計數，但它的兩個 `hold()` 同時結束，所以看不出「第一個結束就放行」。

這不是這個分支造成的。被移除的 `test_stop_gate_two_phase_enter_and_leave` 只有一進一出，在 `master` 上也抓不到。

**失敗情境：** 兩個停止在正式流程會重疊：使用者取消朗讀時，工作執行緒在 `speak` 返回後又停一次同一個引擎（`runtime/scheduler.py:588-591`）；或 OneCore 的控制錯誤（`OneCore:546`、`OneCore:571`）遇上 `cancel()`（`OneCore:595`）。以後若有人把計數改成旗標，先結束的停止就會放行下一段朗讀，還在進行的停止再把它切斷。使用者聽到的是新的一句少了開頭，或整句不見，而測試全部通過。

**建議修法：** 加這個測試。不需要執行緒；已在 scratch 確認現在會通過，植入上面的錯就失敗。

```python
def test_the_gate_stays_closed_until_every_stop_ends(control):
	condition = Condition()
	gate = control.StopGate(condition)
	with gate.hold():
		with gate.hold():
			pass
		with condition:
			assert not gate.clear
	with condition:
		assert gate.clear
```

### M2. RHVoice 的新測試只守住「丟掉排隊的語音」的一半（`tests/test_rhvoice_segment_drain.py:840`，程式在 `RHVoice:438-439`）

已重現。spec §9 和 commit `907a3df` 說，有排隊的紀錄留下來時 `test_cancel_drops_queued_speech_and_leaks_nothing` 就會失敗。`cancel()` 對排隊的紀錄做兩件事：從 `_segmentById` 移除，以及 `host.abandon(record)`。拿掉前者會失敗，拿掉後者整套測試照樣通過（`master` 的整套也一樣）。原因是測試排隊的是普通語音，而只有段落在等 `abandon` 放行。

**失敗情境：** 上一段剛結束、下一段還在 RHVoice 的佇列裡時，使用者取消朗讀。內層的 `cancel()` 清空佇列，那一段不會再執行；若 `abandon` 那兩行被改掉，它就永遠等不到結束，也一直佔著 RHVoice。之後 RHVoice 的每一段都不會出聲，直到重新載入語音驅動。沒有測試會失敗。OneCore、SAPI5、VE、Cerence 都有測試守著同一步，只有 RHVoice 沒有。

**建議修法：** 把排隊的那一句改成段落。已在 scratch 試過：現在會通過，加上 CPU 負載重複 60 次都沒有失敗；兩件事拿掉任何一件都會失敗。

```python
	# 取代 env.driver.speak(("queued",)) 和下一行
	_, _, queued = speak(env)
	eventually(lambda: len(tracked_segments(env.driver)) == 2)
	...
	# 後面那一段改用另一個編號，並確認排隊的那一段沒有事件
	_, _, events = speak(env, segment=2)
	assert events.wait_one().kind is env.rt.models.EventKind.SEGMENT_DRAINED
	assert queued == []
```

### M3. 移除之後留下的小東西（可不修）

都已用掃描確認，不影響測試結果。

- **兩個沒有人傳的參數：** `tests/test_runtime_completion_policies.py:295` 的 `policy`，`tests/onecore_drain_harness.py:78`、`:90` 的 `malformed`。原本使用它們的測試已經移除。
- **同一個檔案有兩個 `SPACED_NUMBERS`：** `tests/test_pipeline_number_groups.py:185` 是參數列，`:296` 是 Hypothesis 的產生器。

**失敗情境：** 維護者在檔案後段用 `SPACED_NUMBERS` 當參數列，拿到的卻是產生器，收集測試時就報錯；或花時間找誰會傳 `malformed`。

**建議修法：** 刪掉兩個參數；把第 185 行的名稱改成 `SPACED_NUMBER_ROWS`。

### M4. 三行改過或搬過的註解仍有單獨的決策代碼（可不修）

`DEVELOPMENT_WORKFLOW.md` §8 要求註解引用文件檔名，不寫單獨的代碼。這三行原本就有代碼，這次改了內容或位置，但沒有一起處理：

- `tests/test_pipeline_number_edges.py:292`：`# O4: …`
- `tests/test_pipeline_unspaced_space.py:249-250`：`# F6: … (number edge pause spec O3)`。同一行的 `replace` 也應該是 `replaces`。
- `tests/test_pipeline_stages.py:330`：`(fix review N2)`

**失敗情境：** 好幾份 spec 都有自己的 O4、F6，讀者找不到出處。

**建議修法：** 拿掉代碼；需要出處時寫檔名，例如 `2026-10-24-feat-number-edge-pause-design.md`。

## 審閱者自行驗證的項目

### 清單與測試數

| 項目 | 結果 |
| --- | --- |
| 完整測試（`covrun.py --nocov`，分支的 worktree） | 2992 passed、0 failed、0 skipped |
| `pytest --collect-only` 比對兩邊的測試編號 | `master` 3932、分支 2992。少掉的正好是三份清單的 974 個；其餘 2958 個都有對應；多出 34 個 = 補缺口 32、合併後的新測試 1、RHVoice 1 |
| spec 旁的三份清單和 `storage/test-clean4-*.txt` | 相同；837 + 88 + 49 = 974，沒有重複 |
| 用 AST 比對 `tests/` 的每個定義 | 改 218、刪 343、加 46，全部讀過；沒有非預期的放寬 |
| 稽核理由中舉出的 310 個涵蓋測試 | 分支上都在；改名或合併過的也逐一對照 |

### 移除的抽查

| 方法 | 有效的錯 | 抓到 |
| --- | --- | --- |
| 手寫。重點是並行、取消、錯誤路徑、修過的錯、理由看起來薄弱的移除 | 251 | 241 |
| 把 6 個真正的修正 commit 還原（`8a34f3b`、`9532c17`、`5ab38b2`、`b3de842`、`6acda3d`、`d99ee2e`） | 6 | 5 |
| 自動產生：在移除的測試執行過的行，隨機改條件、數值、運算子或刪掉呼叫 | 590 | 590 |
| 自動產生：拿掉鎖、對調相鄰的敘述、拿掉 `raise`、`except`、`finally` | 80 | 79 |
| 自動產生：逐一走過前面還沒碰到的測試函式 | 215 | 215 |

- **還有 6 個函式沒有植入錯。** 2 個現在已經沒有在檢查東西（稽核第 217、218 行）。4 個是使用者決定移除的：兩個比對 `prek.toml` 的文字，一個檢查類別裡的名稱，一個守著這次刪掉的匯入退路。
- **對調敘述沒抓到的那一個不算。** 把 `runtime/segmentHost.py:698-699` 對調，舊測試失敗是因為它在等內部的旗標。改用不看旗標的寫法重複 150 次，兩種順序的行為相同；把旗標整行拿掉則會被稽核指名的測試抓到。
- **靠性質測試抓到的 11 個錯，每次都抓得到。** 各換 6 到 8 個種子重跑，沒有一次漏掉。

沒抓到的錯，逐一查過都不是失去保護：

| 錯 | 為什麼不算 |
| --- | --- |
| VE、Cerence 沒宣告 `PLAYED_OUT` 時移除它會出錯（手寫，以及還原 `d99ee2e`） | 到不了，兩個引擎一定有宣告。稽核第 368 行已接受 |
| 沒有 context 的 `speak` 執行時，取消要等它返回（`runtime/session.py:169-172`） | 到不了，排程器一定帶 context（`runtime/scheduler.py:556`、`:587`），那條路有測試。稽核沒有提到 |
| 沒有段落編號的事件也能結束段落；LEGACY_DONE 的工作接受段落的事件（`runtime/completion.py:43-46`） | 到不了：索引帳本一定附編號（`bridge/indexLedger.py:218`、`:298`），LEGACY_DONE 的來源拿不到段落通道（`bridge/nvdaEvents.py:161-163`）。稽核第 627 行說查詢函式改壞都抓得到，這兩個是例外；整套測試跑過，確實沒有測試失敗 |
| `Listeners` 弄丟關鍵字參數；`guardErrors` 弄丟傳回值 | 沒有人用。稽核第 1223、1231 行已接受 |
| 空的關卡集合被當成沒給 | 沒有引擎這樣用。稽核第 328 行已接受 |
| 負的分組大小；空字串的語言不算預設 | 不會出現。稽核第 966、1232 行已接受 |
| 產生的 Unicode 資料少一個漢字 | 只能由產生器修改，由受保護路徑的檢查把關。稽核第 1491 行已接受 |

### 合併與補上的測試

| 項目 | 結果 |
| --- | --- |
| 15 組合併，每組 1 到 4 個自己的錯，共 28 個（3 個和上表重複） | 全部由合併後的測試抓到，其中 11 個是被取代的測試抓不到的，所以合併後比以前嚴 |
| 補缺口的 32 個測試、原地加強的 6 處斷言或輸入、RHVoice 那一個 | 每一個都至少因一個自己的錯而失敗；RHVoice 沒守住的另一半見 M2 |
| 11 個新增或合併的並行測試，各重複 60 次，做兩輪；第二輪加上 8 個佔滿 CPU 的行程 | 2280 次，0 次失敗 |
| 這個分支動過的 58 個並行測試，各重複 10 次，同樣加上 8 個行程 | 1190 次，0 次失敗 |
| 反過來：拿掉 VE、Cerence 等待回呼的那一行，在負載下各重複 25 次 | 50 次都抓到，不靠時機 |

### 刪掉的程式碼

| 項目 | 結果 |
| --- | --- |
| B1 `VoiceManager` 的兩個參數 | 只有 `synthDrivers/WorldVoice/__init__.py:249` 建立它，沒有傳這兩個參數 |
| B2 `drainSupport` 開頭的檢查 | 唯一的呼叫者 `contractFor` 已先檢查 |
| B3 `EngineSession.invalidate` | 沒有其他呼叫者。`open()` 換新的 `source_id`，`activate()` 會比對；關閉時先停掉排程器，所以不會和 `activate()` 重疊 |
| C1 `break_repeated_runs` 的長度參數 | VE、Cerence 都用預設值。新舊函式比對 255,987 個字串，0 個不同 |
| C2 `configobj` 的匯入退路 | NVDA 2023.1 到 2026.2 的每個版本都用 `configobj.validate`；附加元件最低支援 2024.1 |
| D3 面板的選單分支、未登錄的引擎 | 沒有面板用 `options`；`get_engine_enabled` 只由語音引擎面板呼叫，而且只問找得到的引擎 |
| `ref/Neural`、`ref/IBM`、`ref/Aisound` | 只匯入 `synthDrivers.WorldVoice.driver` 的 `Voice` 等名稱，沒有用到刪掉的東西 |
| 7 個檔案用 Python 3.11、3.13 的語法解析 | 正常 |

### 涵蓋率與其他檢查

| 項目 | 結果 |
| --- | --- |
| 和 `master` 的執行路徑逐一比對 | `master` 14643 條、分支 14582 條；刪掉的程式碼以外少 11 條：9 條和 spec §9 的說明相符，2 條只是行號改變 |
| 總表 | `master` 8696 行漏 67、分支路徑 2492 漏 89；分支 8662 行漏 63、分支路徑 2480 漏 88。都是 99% |
| 91 個改過的測試檔各自單獨執行 | 全部通過 |
| 整套測試倒著跑一次、隨機順序兩次 | 三次都是 2992 passed |
| `prek run --all-files`、`git diff --check`、受保護路徑、`Co-Authored-By` | 8 個 hook 全部 Passed；乾淨；沒有修改；0 個 |

## plan 的 Review Focus

1. **被移除的測試是某個聽得到的錯唯一的守門員：** 沒有找到，見「移除的抽查」。
2. **留下的測試靠別的測試先執行才通過：** 沒有。單獨、倒序、隨機順序都通過。
3. **新的並行測試不穩定：** 沒有，重複 3470 次都通過。
4. **刪掉的程式碼其實走得到：** 沒有，外掛和已儲存的設定都查過。
5. **合併保留了路徑卻少了斷言：** 沒有，逐一對照過；數字範例的合併也確認仍會先檢查數字階段本身的輸出。

## 進度帳本的 Ruling

| Ruling | 評估 |
| --- | --- |
| 第 `46` 列改成 `共12,345元`；另一列不動 | 合理。編號不變，清單仍然有效；另一列守的是前面有空白的情況 |
| 停頓係數的比對用 `"segment_wait_factor" in factors`，不比個數 | 合理。整份設定的比對仍會抓到漏掉的係數 |
| 合併後的契約測試多檢查原生呼叫的次數 | 合理，被取代的 OneCore 測試有這一項 |
| `start_controlled_playback` 保留 `legacy_after_segment` | 合理，`test_a_cancelled_late_feed_is_stopped_before_its_successor` 還在用 |

spec §9 另外列的四項（兩個改名、兩個檔案不合併、兩個測試檔補上 `configobj` 的替身）也都合理。

**實作者的第二個錯（VE 忽略錯誤結果）不必補測試。** `veCheckForError` 會先對同樣的結果丟出例外，後面那個檢查只是備援，拿掉它沒有差別。真的忽略錯誤結果時，`test_native_error_status_fails_context_through_installed_errcheck[VE]` 和 `test_failed_ordinary_speech_still_publishes_done[VE]` 都會失敗。

## 使用者還沒確認的使用者可見預設

無。

## 沒有檢查的項目

- Windows、真正的 NVDA、真正的語音引擎與聲音。
- 鎖的先後順序和真正的競爭。大多數的鎖拿掉後，新舊測試都不會失敗；這是既有的限制，spec §3.3 也列為不補。自動產生的這一批沒有包含 Cerence，因為它的程式和 VE 相同。
- Python 3.11、3.13 只做語法解析，沒有在上面執行測試。
- spec §3.3 決定不補的其他缺口，只確認它們在 `master` 上就存在，沒有逐一重做。

## 修正記錄

日期：2026-12-22。四項都先對照程式確認屬實，全部修正；只改測試和文件，沒有改附加元件的程式。

| 項目 | commit | 修改 |
| --- | --- | --- |
| M1 | `ef09de8` | 加上 `test_the_gate_stays_closed_until_every_stop_ends`，不用執行緒 |
| M2 | `9d38cfe` | `test_cancel_drops_queued_speech_and_leaks_nothing` 除了普通語音，再排一個段落，並確認取消後那個段落沒有任何事件；spec §9 改正原本說得太滿的地方 |
| M3 | `be4eb0a` | 刪掉 `policy` 和 `malformed` 兩個參數；參數列改名為 `SPACED_NUMBER_ROWS` |
| M4 | `a59920c` | 三行註解拿掉決策代碼，其中兩行改寫文件檔名；`replace` 改成 `replaces` |

和建議不同的地方：M2 的建議是把排隊的普通語音換成段落。這裡兩種都排，普通語音的那一條路仍然有測試。

驗證：

- **M1：** 在副本把 `leave` 改成 `self._stops = 0`，修正前沒有測試失敗，現在新測試失敗。
- **M2：** 在副本分別拿掉 `abandon` 和移除紀錄的那一半，兩次都由這個測試抓到；修正前拿掉 `abandon` 沒有測試失敗。加上 8 個佔滿 CPU 的行程重複 60 次，0 次失敗。
- 完整測試 2993 passed、0 failed、0 skipped（2992 + M1 的 1 個）。
- `prek run --all-files` 全部 Passed；`git diff --check` 乾淨；受保護路徑沒有修改。

只有 Minor，所以不需要再審閱修正。
