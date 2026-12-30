# Review：fix/stop-while-feeding（被拒絕的 stop 再試幾次）

日期：2026-12-30。分支：`fix/stop-while-feeding`（worktree `/workspace/WorldVoice-stop-retry`，`master` `7bc7a8d0` 到 `90322c4d`，2 個 commit：`52714a58` `fix:`、`90322c4d` `docs:`；6 個檔案，+125／−12，其中產品程式 1 個檔案 +21／−5，測試 3 個檔案 +100／−4）。
審閱者：Fable 5.2（唯讀，只新增本檔）。環境是 Linux，沒有真正的 NVDA、Windows 與音效裝置；同時最多 3 個測試行程。

寫法：

- 行號以 `90322c4d` 為準：`W:` = `addon/synthDrivers/WorldVoice/`，`T:` = `tests/`，`N<版本>:` = `ref/nvda` 的 `release-<版本>` tag。
- 作者的說法、程式註解與 spec 都只當作說法。下面每一項都註明是「閱讀」還是「執行」得到的。
- 作者的音效模型是用 Python 重寫的 NVDA 播放器。我對過 NVDA 的 C++ 之後才拿來用，另外自己寫了兩個實驗檔。
- `/workspace/WorldVoice-engines` 是私有 repo。這裡只寫它的測試數字；讀它的程式得到的結論寫在交接訊息。
- 實驗都在 `/tmp/claude-0/s/884501460469/scratchpad/stop-review/` 的複本做。worktree 只多了本檔；`/workspace/WorldVoice` 與 `/workspace/WorldVoice-engines` 沒有改動。

## 結論

**可以 merge。修法是對的，範圍也夠小。** Critical 0、Important 0、Minor 7（F1–F7）。沒有一項會影響使用者聽到的語音。建議 merge 前修 F1、F2、F3（都是測試，各一行到幾行，我在複本試過）。F4 到 F7 是文件用詞。

- **錯誤碼與正負號正確（閱讀＋執行）。** 兩個值是 `AUDCLNT_E_BUFFER_OPERATION_PENDING` 與 `AUDCLNT_E_NOT_STOPPED` 換成有號 32 位元的結果。NVDA 2024.2 到 2025.1 的 `wasPlay_stop` 回傳型別是 `HRESULT`，失敗時 ctypes 會丟出 `OSError`，`winerror` 就是這個負數。2024.2 多掛的 `errcheck` 排在後面，輪不到它。
- **再試的 stop 會把每一層收拾好（閱讀＋執行）。** 被拒絕時，NVDA 的 Python 播放器只做完「關閉 audio ducking」就丟出例外。再試成功的那一次會把剩下的都做完。結果和第一次就成功相同。
- **不會切掉下一段（閱讀＋執行）。** 等待是在 stop 這個呼叫裡面。每一個呼叫 stop 的地方，本來就排在下一段開始之前。模型裡下一段完整播出 200 毫秒，播放期間沒有多出來的 stop。
- **不會卡死，主執行緒幾乎感覺不到（閱讀＋執行）。** 等待期間不拿新的鎖。對方只剩一次記憶體複製，不需要 GIL，也不需要 WorldVoice 的鎖。沒有被拒絕時完全不等；被拒絕一次只等 1 毫秒；一個 stop 最多等 38 毫秒。
- **其他情況不變（閱讀＋執行）。** WinMM 的錯誤沒有 `winerror`。NVDA 2025.2 以上的 stop 不會回傳這兩個值。已經失效的引擎不等待。這三種情況下，失敗的 stop 都和修正前一樣立刻鎖住。
- **測試可信（執行）。** 拿掉修正後有 10 個測試失敗，失敗的原因正確。我做的 16 個錯誤抓到 14 個；存活的 2 個見 F2、F3。
- **共用的測試輔助函式讓引擎套件的一項行為檢查變弱（執行）。** 見 F1。產品行為沒有問題。
- **數字和作者相同。** 完整測試 3481 passed、1 skipped；引擎套件 756 passed。
- **兩個待決事項。** `close()` 不重試：不需要處理。spec §2.3 的版本範圍：確實寫錯了，只需要改文件（F5）。
- **沒有在 Windows 上驗證。** 這個競爭本身、真正的錯誤碼、真正的等待時間，在這裡都驗證不到。見最後一節。

## Critical

無。

## Important

無。

## Minor

### F1. `fail_next_stop` 換了讓 stop 失敗的位置，引擎套件少了一項行為檢查（`T:engine_contract_harness.py:89-91`；受影響的測試 `T:engine_contract.py:141-162`）

- **改了什麼（閱讀）。** 以前 `fail_next_stop()` 讓 `_player()` 給的物件失敗。現在一律讓 `_wave_player()` 給的物件失敗，也就是 `LeasedPlayer` 下面的 NVDA 播放器。新測試（`T:engine_contract.py:165`）需要這個位置，因為重試寫在 `LeasedPlayer.stop`。
- **對誰有差別（閱讀）。** WorldVoice 自己的三個 adapter 沒有覆寫 `_wave_player()`，兩個位置相同，沒有差別。引擎套件有一套的 adapter 兩個位置不同：`_player()` 給的是包在 NVDA 播放器外面的物件（`T:engine_contract_harness.py:85-87` 的說明）。對那一套，既有的 `test_segment_after_player_stop_failure_fails` 以前測的是「失敗從 `LeasedPlayer` 上面那一層冒出來時，引擎自己有沒有鎖住」。現在失敗從下面來，鎖住的是 `LeasedPlayer`，引擎自己的那一步不再有行為測試。
- **證據（執行，引擎套件的 scratch 複本）。** 我把那一套引擎「自己鎖住」的那一步改壞，改法寫在交接訊息：

  | 改壞的方式 | `master` 的輔助函式 | 這個分支的輔助函式 | 這個分支＋下面的建議 |
  | --- | --- | --- | --- |
  | 甲：整個拿掉 | 合約測試失敗（1 failed、122 passed） | 合約測試與那一套的專屬測試全部通過（128 passed）。跑全套 756 個時，有 2 項原始碼規則失敗（註解寫的理由要和處理方式一致），所以這種改法還是會被擋下 | 合約測試失敗（1 failed、127 passed） |
  | 乙：呼叫還在，但只在已經鎖住時才執行 | 合約測試失敗（1 failed、236 passed） | 全套和沒改壞時相同（755 passed；另 1 個是因為複本不是 git repo 而失敗，沒改壞時也一樣） | 合約測試失敗（1 failed、241 passed） |

  每一格跑的範圍不同（合約測試加那一套的專屬測試，或全套），所以總數不同。全套在複本裡固定有 1 個失敗，原因是複本不是 git repo，和這裡的改動無關。
- **失敗情境。** 以後有人整理那一套引擎的取消流程，讓它自己鎖住的那一步失效，但程式的字面還在（像乙）。引擎套件的 756 個測試全部通過。在使用者的電腦上，那一層的 stop 失敗之後，引擎的狀態不明，卻繼續接下一段。
- **建議修法（一行，我在複本試過）。** 沒有指定錯誤時，維持以前的位置：

  ```python
  player = self._wave_player() if error is not None else self._player()
  ```

  沒改壞引擎時，引擎套件的合約測試加那一套的專屬測試是 128 passed，WorldVoice 自己的合約測試是 48 passed。想寫得更清楚，可以改成兩個名稱不同的輔助函式。另一個做法是在那一套引擎自己的測試裡檢查這一步；這個我沒有試。
- **為什麼只列 Minor。** 產品程式是對的。直接拿掉那一步，還有原始碼規則擋著。少掉的是「那一步真的有效」的行為檢查，而且只有一套引擎。但這是這個分支造成的退步，WorldVoice 自己的測試又看不到，所以建議 merge 前修。

### F2. 沒有測試固定「要試幾次、總共等多久」（`T:test_segment_host.py:532-543`；`W:runtime/segmentHost.py:718`）

- **證據（執行）。** 把 `_STOP_RETRY_WAITS` 改成只剩 `(0.001,)`，用到的 9 個測試檔 415 個測試全部通過。
- **原因。** 測試從模組讀這個常數，再照它推算步驟。唯一的數字檢查是 `0 < sum(waits) <= 0.05`（`T:test_segment_host.py:535`），只管上限。
- **失敗情境。** 以後有人把等待縮成一次。測試全部通過，但修正的耐心從 38 毫秒變成 1 毫秒。spec 與 readme 寫的保證就少了一大半。
- **建議修法（我在複本試過）。** 把那一行改成下面這樣。改完後上面的錯誤會讓這個測試失敗（1 failed、81 passed）：

  ```python
  assert waits[0] <= 0.002 and 0.03 <= sum(waits) <= 0.05
  ```

### F3. 沒有測試「不是 `OSError` 的 stop 失敗也會鎖住」（`W:runtime/segmentHost.py:813`；修正前就有的缺口）

- **證據（執行）。** 把 `except Exception` 改成 `except OSError`，415 個測試全部通過。新測試裡丟的都是 `OSError`。
- **失敗情境。** 播放器的 stop 丟出別種例外（例如 `RuntimeError`）時，`LeasedPlayer` 不再鎖住，引擎在狀態不明下繼續接下一段。
- **建議修法（我在複本試過）。** 在 `T:test_segment_host.py` 加一個測試：stop 丟 `RuntimeError`，檢查它被原樣丟出、`control_error` 是它、沒有等待。加上之後，上面的錯誤會讓它失敗（1 failed、81 passed）。

### F4. spec §2.4 的標題和開頭還寫著「兩個都留著」（spec `2026-12-30-phase67-old-nvda-and-plain-breaks-design.md:68-73`）

- 標題是「Two old defects that stay」，第 70 行寫「neither is fixed by it」。第 1 點的正文也寫「a failed `stop` ends the engine」。更正只加在第 1 點最後一個小項（第 75 行）。
- 只讀標題或前幾行的人，會以為這個問題還在。
- **建議：** 在第 70 行後面加一句，說第 1 點已經由 `fix/stop-while-feeding` 處理，見該點最後一項。不必重寫正文。

### F5. spec §2.3 說「2024.2 到 2024.4 送音訊出錯會丟出例外」，版本範圍不對（同一份 spec 第 66 行）

- **來源（閱讀）。** WASAPI 的 `feed` 只有 2024.2 沒有 `try`（`N2024.2:source/nvwave.py:918-923`）。2024.3 起就接住 `WindowsError`、寫一行 log 後返回（`N2024.3:source/nvwave.py:913-929`；NVDA commit `544ccb168`，#16738，第一個包含它的版本是 2024.3）。WinMM 的 `feed` 在這些版本都自己處理錯誤。
- **影響。** 只有文件。WorldVoice 的程式不依賴這個範圍。照這一句做手動測試的人，在 2024.3 或 2024.4 上會等不到「整個要求失敗」。
- **建議：** 把那一句改成「只有 2024.2；從 2024.3 起 NVDA 只記錄」，並把引用改成 `N2024.3:source/nvwave.py:913-929`。

### F6. `docs/engine-interface.md` 沒有說 `LeasedPlayer.stop()` 現在可能會等（`docs/engine-interface.md:117-118`、`:151`）

- 文件寫「A failed `stop()` of a `LeasedPlayer` goes there by itself since 7.2」。現在還多一件事：被拒絕的 stop 會再試，最多等 38 毫秒，前幾次失敗不會到 `_stop_failed`。
- 寫引擎的人可能在拿著自己的鎖時呼叫 `stop()`，或覆寫 `_stop_failed`。這兩種人需要知道。
- **建議：** 在第 118 行補一句。這不是新增或移除名稱，不需要動 `tests/engine_interface.py`。

### F7. readme 那一行的用詞（`addon/doc/zh_TW/readme.md:138`）

內容正確，沒有誇大：版本範圍對，用了「可能」，「語音引擎」「合成器」「重新載入」和其他段落一致。三個小地方可以更順：

- **標題「不再一直沒有聲音」** 讀起來不順，也和內文的「從此沒有聲音」不一致。建議：「停止朗讀不再讓語音引擎從此沒有聲音」。
- **「現在停止後可以繼續朗讀」** 容易被讀成「從停下來的地方接著唸」。NVDA 的使用手冊用「繼續」說明 Shift 的暫停功能。建議：「現在停止後，之後的內容可以照常朗讀」。
- **「正送出聲音」** 只在這裡出現。readme 其他地方用「輸出」（音訊輸出裝置）。建議：「正在輸出聲音」。

「停止朗讀」和 NVDA 使用手冊對 Ctrl 的說明相同。實際上任何中斷朗讀的動作都算（例如移動焦點）。我認為不必改。

## 各個問題的依據

### 1. 錯誤碼與 ctypes

- **數值（執行）。** `0x8889000B` → `-2004287477`，`0x88890005` → `-2004287483`。測試裡另外兩個不重試的值：`0x88890004` → `-2004287484`，`0x88890007` → `-2004287481`。
- **哪個 API 會回傳（閱讀）。** 2024.2 到 2025.1 的 `WasapiPlayer::stop()` 先 `client->Stop()` 再 `client->Reset()`，失敗就直接回傳（`N2024.2:nvdaHelper/local/wasapi.cpp:536-558`、`N2025.1:…:588-610`）。2025.2 起 `Reset` 移到 `completeStop()`，失敗只記錄（`N2025.2:…:589-625`）。NVDA commit `7437c809f`（#18434）的說明寫明 `WavePlayer.stop` 會丟出 `AUDCLNT_E_BUFFER_OPERATION_PENDING`。2025.2 的 `stop()` 註解說，裝置還沒停就 `Reset` 會得到 `AUDCLNT_E_NOT_STOPPED`（`N2025.2:nvdaHelper/local/wasapi.cpp:590-594`）。
- **ctypes（閱讀＋執行）。** 每個 `wasPlay_*` 的 `restype` 都是 `HRESULT`（`N2024.2:source/nvwave.py:1086`、`N2025.1:…:547`）。2024.2 另外設了 `errcheck`（`N2024.2:…:1087`、`:756-758`），它丟的 `WindowsError(res)` 沒有 `winerror`。我用同樣的機制在這裡試過：回傳型別自己的檢查先跑；它丟出例外時，`errcheck` 不會被呼叫。所以 2024.2 拿到的也是帶 `winerror` 的那一個。
- **有號（閱讀）。** NVDA 自己也拿 `e.winerror` 和 comtypes 的有號常數比較（`N2025.1:source/nvwave.py:433`），另一處先 `& 0xFFFFFFFF` 才和無號值比較（`N2025.1:source/audioDucking.py:96`）。

### 2. 被拒絕之後，各層的狀態（閱讀；再試之後的那一欄另有模型的執行結果）

| | 被拒絕：正在寫入（`…000B`） | 被拒絕：剛被重新啟動（`…0005`） | 再試成功之後 |
| --- | --- | --- | --- |
| 裝置 | 已停止。緩衝區沒有清空，留著剛寫的那一塊 | 還在播放 | 停止，緩衝區清空 |
| C++ 播放器 | `stopping`，沒有叫醒等待的人。送音訊的執行緒寫完這一塊就收尾 | 送音訊的執行緒看到 `stopping`，收尾後返回 | `stopping`。下一次 `feed` 開頭會收尾，和平常的 stop 相同 |
| NVDA 的 Python 播放器 | 只做了 ducking 的關閉。`_lastActiveTime`、`_isPaused`、`_doneCallbacks`、音量都還沒重設 | 同左 | 全部重設 |
| audio ducking | 已關閉 | 同左 | 再關一次。NVDA 註明可以重複呼叫（`N2024.2:source/audioDucking.py:242-250`） |

- **中間插進別的呼叫（閱讀）。** 另一個 stop：各自重試，互不影響，都是「停止再清空」。送音訊的執行緒：這時段落已經取消，它最多再寫一塊，寫完後自己也會 stop（`W:runtime/segmentHost.py:755-759`）。`sync`、`idle`：C++ 的狀態不是 `playing` 就立刻返回（`N2024.2:nvdaHelper/local/wasapi.cpp:567-582`）。`pause`：NVDA 在主執行緒呼叫它，和 `cancel` 同一個執行緒，不會插在主執行緒的重試中間。別的執行緒在重試時，C++ 的狀態不是 `playing`，pause 什麼都不做（`N2024.2:nvdaHelper/local/wasapi.cpp:597-606`）；Python 那一層設的 `_isPaused` 會被再試成功的 stop 重設，和平常的 stop 相同。`close`：見第 6 點。
- **模型（執行）。** 讓裝置接下來的 1 到 7 次清空被拒絕。這些次數由同時在 stop 的兩三個執行緒分攤（取消的執行緒、`WorldVoiceSegmentStop`、送音訊的執行緒）。結果：沒有鎖住，取消花 3 到 22 毫秒，下一段正常結束，播出 200 毫秒，播放期間 0 次 stop。結束後 C++ 是 `stopping`、裝置沒有在播、沒有留下的音訊、`_doneCallbacks` 是空的、`_isPaused` 是 False、`_lastActiveTime` 是 None。兩種錯誤碼、2024.2 與 2025.1 都一樣。

### 3. 呼叫 stop 的地方（閱讀）

| 呼叫的地方 | 執行緒 | 等待時拿著的鎖 | 下一段為什麼還沒開始 |
| --- | --- | --- | --- |
| OneCore `cancel` 的第 1 個 stop（`W:driver/OneCore/__init__.py:634`） | NVDA 主執行緒 | StopGate | StopGate 還沒放開 |
| OneCore `cancel` 的第 2 個 stop（`:647`） | NVDA 主執行緒 | StopGate、`_segmentPauseLock` | 同上 |
| eSpeak `cancel` → NVDA 的 `_espeak.stop()`（`W:driver/Espeak/__init__.py:213-217`） | NVDA 主執行緒 | host 的 admission | admission 還沒放開 |
| `_feed_admitted` 的 `finally`（`W:runtime/segmentHost.py:755-759`） | 送音訊的執行緒 | 沒有鎖；佔著這一段的 consumer 計數 | host 等計數歸零 |
| `_request_stop` → `stop_native`（`W:runtime/segmentHost.py:589`） | `WorldVoiceSegmentStop` | 沒有 | `run()` 等 `stop_done` |
| drain 路徑與收尾的 `stop_player`（`W:runtime/segmentHost.py:550`、`:566`、`:608`、`:616`、`:624`、`:659`） | 引擎或 host 的工作執行緒 | 沒有 | 同一個工作執行緒做完這個 stop 才接下一筆；segment 另外要等 `handoff` |
| OneCore `_failSpeaking`（`:600`）、`_afterControlFault`（`:571`）、callback 的錯誤路徑（`:504`）、`drain` 的錯誤路徑（`:204`） | 各自的執行緒 | `_failSpeaking` 拿著 StopGate，其他沒有 | 同上面各列；`_afterControlFault` 這時引擎已經失效，不等待 |

- **死結（閱讀）。** `sleep` 不拿鎖。失敗時要拿的 host 鎖，修正前的失敗路徑就在拿，順序沒有變。對方完成寫入不需要我們的任何鎖。
- **主執行緒（閱讀＋執行）。** 一個 stop 最多等 38 毫秒；等完還是被拒絕的話，引擎鎖住，後面的 stop 不再等。OneCore 的 `cancel` 有兩個 stop，理論上限是 76 毫秒，要連續十次以上剛好撞上那一次記憶體複製才會發生。模型裡要讓一次寫入拖到 30 毫秒，取消才會等到約 40 毫秒。我的壓力實驗（900 次取消，同時一直在送音訊，寫入最多拖 3 毫秒）裡，一個執行緒最長只等了 3 毫秒。
- **下一段太早開始（閱讀）。** 不會。等待在 stop 裡面，上表每一列都還沒放行。修正前，失敗的 stop 是立刻丟出例外並鎖住，下一段直接失敗。

### 4. 其他引擎、WinMM、較新的 NVDA、已經失效的引擎

- **WorldVoice 自己的引擎（閱讀）。** OneCore 與 eSpeak 都經過 `LeasedPlayer.stop`，都得到這個修正。SAPI5 在 NVDA 2025.3 之前用的是 NVDA 自己的驅動程式，不經過 `LeasedPlayer`，所以沒有「鎖住」這回事。
- **引擎套件。** 測試 756 passed。讀程式的結論寫在交接訊息。
- **WinMM（閱讀）。** 它的錯誤是 `WindowsError(res, 文字)`，沒有 `winerror`，所以不重試，和修正前一樣立刻鎖住。
- **NVDA 2025.2 以上（閱讀＋執行）。** stop 不再呼叫 `Reset`，回傳不了這兩個值。模型裡 2025.2 沒有被拒絕的 stop。重試的程式在這些版本用不到。
- **已經失效的引擎（閱讀＋執行）。** 不等待，直接丟出例外（`W:runtime/segmentHost.py:815-816`）。這樣引擎失效後，每次按鍵的取消不會各多等 38 毫秒。讀 `control_error` 時沒有拿鎖；最壞是多等或少等一次，沒有別的後果。

### 5. 測試

- **沒有修正時（執行）。** 把 `segmentHost.py` 換回 `master` 的版本：10 個失敗。3 個合約測試（eSpeak、OneCore、SAPI5）失敗在 `cancel` 丟出 `OSError: the device is being written to`，原因正確。7 個單元測試失敗在找不到 `sleep` 與 `_STOP_RETRY_WAITS`。保留這兩個名稱、只把 `stop` 換回舊的：6 個因為行為不對而失敗；另外 4 個是「這種情況不重試」的測試，舊程式本來就符合，所以通過。
- **我做的錯誤（執行，9 個測試檔，沒改壞時 415 passed）。**

  | 錯誤 | 結果 |
  | --- | --- |
  | 寫入中的錯誤碼差一 | 5 failed |
  | 錯誤碼改成無號的 `0x8889000B` | 5 failed |
  | `NOT_STOPPED` 不重試 | 1 failed |
  | 任何錯誤都重試 | 7 failed |
  | 只等一次 `(0.001,)` | **存活**（F2） |
  | 完全不等 | 6 failed |
  | 十次 20 毫秒 | 1 failed |
  | 引擎失效後仍然等 | 1 failed |
  | 最後一次被拒絕時不鎖住 | 1 failed |
  | 每一次被拒絕都鎖住 | 6 failed |
  | 不呼叫 `sleep` | 3 failed |
  | 丟出第一個錯誤而不是最後一個 | 1 failed |
  | `except OSError` 取代 `except Exception` | **存活**（F3） |
  | 丟掉再試那一次的回傳值 | 2 failed |
  | 第一次嘗試之前就先等 | 8 failed |

  加上「拿掉修正」，共 16 個，抓到 14 個。`segmentHost.py` 不在 mutmut 的清單裡，所以是手動做的。
- **新的合約測試在舊版的驅動程式上（執行）。** 用 `WORLDVOICE_NVDA_RELEASE` 指定 2024.2 與 2025.1：eSpeak 與 OneCore 通過，SAPI5 照設計跳過。
- **穩定性（執行）。** 和 stop 有關的合約測試，WorldVoice 連跑 25 次、引擎套件連跑 12 次，沒有失敗。

### 6. 兩個待決事項

- **`close()` 不重試：不需要處理（閱讀）。** `LeasedPlayer` 沒有 `close`，呼叫會直接到 NVDA 的播放器，那裡的 `close()` 就是 `stop()`。WorldVoice 自己的引擎只有 eSpeak 會呼叫，而且在送音訊的執行緒結束之後（`N2025.1:source/synthDrivers/_espeak.py:394-402`）；NVDA 的 OneCore 驅動程式不關播放器。沒有別的執行緒在寫，就不會被拒絕。這時引擎也正要結束，就算失敗也沒有東西要保護。引擎套件的部分寫在交接訊息，結論相同。
- **spec §2.3 的版本範圍：寫錯了，只改文件。** 見 F5。

## 我自己驗證的項目

| 項目 | 方式 | 結果 |
| --- | --- | --- |
| 複本和分支相同 | 執行（比對 607 個檔案） | 沒有差異 |
| 完整測試（在複本），分三份同時跑，有記憶體監控 | 執行 | 1103＋1149＋1229 = 3481 passed、1 skipped，和作者相同 |
| 引擎套件：`python3 tools/drivers.py test all --worldvoice /workspace/WorldVoice-stop-retry` | 執行 | 756 passed，和作者相同 |
| 用到 harness 的 10 個測試檔，在 2024.2、2024.3、2024.4、2025.1、2025.2 的驅動程式上各跑一次 | 執行 | 每一版 231 passed、86 skipped（跳過的是舊版上的 SAPI5） |
| 16 個錯誤（第 5 點） | 執行 | 抓到 14 個，存活 2 個 |
| F2、F3 的建議寫法 | 執行（複本） | 沒改壞時 82 passed；兩個存活的錯誤各讓 1 個測試失敗 |
| F1：引擎套件的兩種改壞方式，各配三種輔助函式 | 執行（複本） | 見 F1 的表 |
| 和 stop 有關的合約測試連跑 | 執行 | WorldVoice 25 次、引擎套件 12 次，沒有失敗 |
| ctypes 的檢查順序與有號值 | 執行（Linux，Python 3.14） | 回傳型別的檢查先跑；它丟出例外時 `errcheck` 不被呼叫 |
| 作者的模型實驗重跑 | 執行 | 17 passed |
| 我的模型實驗：2024.2 與 2025.1；兩種錯誤碼；被拒絕 1、2、3、5、6、7、12 次；寫入拖 4、30、60 毫秒；一般朗讀；暫停後被拒絕 | 執行 | 40 passed（這些實驗印出觀察值，我讀的是印出來的結果）。7 次以內不鎖住。12 次：兩個執行緒各用完六次的兩組鎖住，三個執行緒分攤的兩組沒有鎖住。寫入拖 30 毫秒：被拒絕 10 次，取消約 40 毫秒，沒有鎖住。拖 60 毫秒：等完後鎖住，下一段失敗，和修正前相同，只是晚約 40 毫秒。一般朗讀與暫停後被拒絕：沒有鎖住，下一句播出 200 毫秒，`_isPaused` 有重設 |
| 我的壓力實驗：900 次取消，同時送音訊，每次寫入拖 0、0.5、3 毫秒 | 執行 | 6 passed。被拒絕 0、約 17、約 200 次；沒有鎖住，一個執行緒最長等 3 毫秒，最後一段播出 200 毫秒 |
| NVDA 各版本的 `wasapi.cpp`、`nvwave.py`、`audioDucking.py`、`_espeak.py`、`oneCore.py` | 閱讀 | 見「各個問題的依據」 |
| 每一個呼叫 `LeasedPlayer.stop` 的地方 | 閱讀 | 見第 3 點的表 |
| `ruff check` 與 `ruff format --check`（改到的 4 個 Python 檔，ruff 0.16.3） | 執行 | 通過 |
| `git diff --check`、受保護路徑 | 執行 | 乾淨、沒有變動 |
| spec 的三處更正與 readme 那一行 | 閱讀 | 內容正確；用詞見 F4、F5、F7 |

## 沒有驗證的

- **Windows 上的一切。** 這個競爭本身、`Reset` 實際回傳的值、`OSError.winerror` 實際的數字、音訊是否聽得出差別，都沒有驗證。NVDA 的 commit 說明證實了「會丟出例外」，沒有證實數字。
- **真正的等待時間。** NVDA 2024.2 到 2025.1 用的是 Python 3.11。就我的記憶，它在 Windows 10 1803 以上用高解析度的計時器，`sleep(0.001)` 大約就是 1 毫秒。在更舊的系統上，每次等待可能被拉長到一個計時週期（約 15.6 毫秒），五次等待最壞約 94 毫秒。這只影響多等多久，不影響對錯。我沒有辦法在這裡量。
- **錯誤碼的數值沒有對過 SDK 的標頭檔。** 這台機器上沒有；`ref/nvda` 的原始碼也只寫名稱。數值來自我對 `audioclient.h` 的記憶。
- **`comtypes.HRESULT` 就是 `ctypes.HRESULT`。** 這裡沒有 comtypes 的原始碼。我的 ctypes 實驗用的是同樣的機制，不是 Windows 上的那個型別，Python 版本也不同。
- **模型不是 NVDA。** 它是作者用 Python 重寫的播放器。我對過 `stop`、`feed`、`sync`、`pause` 的流程，但它沒有模擬 audio ducking，那一部分只靠閱讀。
- **`prek run --all-files` 我沒有跑。** 複本不是 git repo，我也不想在 worktree 裡跑可能改檔案的 hook。改用 `ruff` 檢查改到的檔案。
- **F1 的另一個做法**（在那一套引擎自己的測試裡檢查）我沒有試。

## 修正記錄

日期：2026-12-30。七項都先對照程式確認，描述都正確，全部已修。產品程式沒有改。

| 項目 | 處理 |
| --- | --- |
| F1 | 已修：`5259927f`，照建議：沒有指定錯誤時讓 `_player()` 失敗，指定錯誤時讓 `_wave_player()` 失敗。docstring 說明原因 |
| F2 | 已修：`50dcb250`，照建議的那一行 |
| F3 | 已修：`6385bfea`，加了 `test_leased_player_latches_a_stop_failure_that_is_no_os_error` |
| F4 | 已修：`bf1a4e17`，在 spec §2.4 開頭那一段的後面加一段更正。標題與正文沒有改 |
| F5 | 已修：`f65b1c7f`，舊的句子加刪除線，後面寫「只有 2024.2；從 2024.3 起 NVDA 只記錄」與新的引用 |
| F6 | 已修：`feb71331`，在 `ControlFaultPolicy` 那一列補一句。沒有新增或移除名稱 |
| F7 | 已修：`0aff4eb4`。標題照建議。另外兩處放進整句後稍作調整：「如果在語音引擎正在輸出聲音時」有兩個「在」，改成「如果在語音引擎輸出聲音時」；「現在停止後，之後的內容可以照常朗讀」有兩個「後」，改成「現在停止之後，仍可照常朗讀其他內容」。使用者可以再改；其他語言還沒有同步 |

**F1 到 F3 的錯誤**，在暫存的副本一次放一個（F1 用引擎套件的副本，原本的 repo 沒有動）：

| 錯誤 | 跑的範圍 | 沒有錯誤時 | 修改後 |
| --- | --- | --- | --- |
| F1 甲：整個拿掉 | 那一套引擎的全部測試 | 275 passed | 4 failed、271 passed。合約測試 `test_segment_after_player_stop_failure_fails` 失敗；另外 3 個是原始碼規則與 ruff |
| F1 乙：只在已經鎖住時才執行 | 同上 | 275 passed | 2 failed、273 passed。同一個合約測試失敗；另一個是 ruff 的格式檢查，因為我把改壞的程式寫成一行 |
| F2：等待只剩 `(0.001,)` | `T:test_segment_host.py` | 82 passed | 1 failed、81 passed |
| F3：`except OSError` | 同上 | 82 passed | 1 failed、81 passed |

**修正後的檢查**：完整測試 3482 passed、1 skipped（多的 1 個是 F3 的測試）；引擎套件 756 passed；`prek run --all-files` 8 個 hook 全部 Passed；`git diff --check` 沒有輸出；受保護路徑沒有變動。Windows 上的情形仍然沒有驗證。
