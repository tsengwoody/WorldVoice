# Review：phase6-engine-packages（RHVoice、VE、Cerence 改為引擎套件）

日期：2026-12-27。分支：`phase6-engine-packages`，兩個 worktree：

- WorldVoice：`D:\NVDA\NVDA_development\WorldVoice-phase6`，`master` `69c0837c` → `158a3f27`，7 個 commit（42 個檔案 +457／−7189）。
- 引擎 repo：`D:\NVDA\NVDA_development\WorldVoice-engines-phase6`，`master` `27e08f3` → `02e953f`，4 個 commit（15 個檔案 +400／−315）。

審閱者：Fable 5.2（唯讀，只新增本檔）。流程：一般流程（`DEVELOPMENT_WORKFLOW.md` §3.3）。Windows 11、Python 3.14.6（另以 3.13 比對 zip）。

依據：spec `docs/superpowers/specs/2026-12-27-phase6-engine-packages-design.md`、plan `docs/superpowers/plans/2026-12-27-phase6-engine-packages.md`（Review Focus 1–5）、進度帳本 `.superpowers/sdd/2026-12-27-phase6-engine-packages/progress.md`（6 個 `Ruling:`）、NVDA 原始碼 `ref/nvda`（`release-2026.3-76-g84756356c`）。`E:` 表示引擎 repo。使用者已決定的三件事（不搬移、不寫下載位置、VE 與 Cerence 不附授權文字）沒有重新討論。

## 結論

**可以 merge。** Critical 0、Important 0、Minor 3。三項都不影響已經在用這三個引擎的使用者；M1 是測試缺口，M2、M3 是文件用字。

- **移除是乾淨的。** 三個 zip 的內容和 `master` 附加元件裡的三個引擎逐位元組相同（文字檔為 LF），沒有多也沒有少。附加元件、測試、建置設定與引擎 repo 都沒有東西還依賴被移除的資料夾；`sonic`、`runtime/`、`text/arabic.py` 等五個套件用到的名稱都還在。
- **`package` 不會交出不該交的東西。** 內容只來自 git 的 `HEAD` 和 `engine.json` 列出且雜湊相符的二進位檔；IBM 由名稱和 `origin` 各擋一次。同一個 commit 在 Python 3.13 和 3.14 產生相同的位元組。
- **zip 在 7.1 和這個分支都能匯入。** 用 tag `7.1` 的 `extractCoreArchive` 和 `discovery` 實際解開、找到；用這個分支的 `unpack`、`place_imports`、`discovery` 也一樣，旁邊的使用者資料不變。
- **spec 對「保留什麼、失去什麼」的說法和程式碼、NVDA 原始碼相符。** 新測試確實守住語音角色、語音參數與啟用狀態：植入五種會弄丟它們的錯，都會失敗。
- **測試數字和帳本一致。** WorldVoice 2955 passed、15 failed（就是已知的 15 個）、2 skipped。

有兩件事要在發佈時處理，不是這個分支的缺陷，但會直接影響使用者，列在「使用者還沒確認的使用者可見預設」的第 1、2 項：商店的「新功能」文字（`addon_changelog`）還沒提到要先匯入；zh_CN、zh_HK、ru、uk 的說明文件仍寫 RHVoice 是內建的，也沒有這次的更新日誌。

## Critical

無。

## Important

無。

## Minor

### M1. 沒有測試守住「寫入失敗時舊的 zip 不變」（`E:tests/test_package.py:117-127`，程式在 `E:tools/enginesync/package.py:26`）

已重現。Review Focus 4 是「被拒絕或失敗的指令留下損壞或看起來較新的 zip」。被拒絕的七種情況都有測試，而且都發生在寫入之前；「失敗」這一半只靠 `files.write_file` 本身。把 `package.py:26` 改成直接 `target.write_bytes(...)`，`tests/test_package.py` 的 19 個測試全部通過。

**失敗情境：** 日後有人整理 `package()`，把 `files.write_file` 換成直接寫入。發佈者在磁碟快滿的機器上重新打包 RHVoice（4 MB），寫到一半失敗；資料夾裡的 `RHVoice.zip` 已被截斷，檔名和日期都像新的。指令雖然結束碼 1，但發佈者若照舊上傳資料夾裡的檔案，使用者匯入時會看到「壓縮檔損毀」，RHVoice 用不了。測試全部通過。

**建議修法：** 加這個測試。已在 scratch 確認：現在會通過，改成直接寫入就失敗。

```python
def test_a_write_that_fails_keeps_the_older_zip(repo, tmp_path, monkeypatch):
	engine = make_engine(repo, "VE", upstream={"__init__.py": b"LIMIT = 1\n"}, outer={"__init__.py": b"\n"})
	older = package.package(engine, tmp_path / "out")
	before = older.read_bytes()
	files.write_file(engine.package / "__init__.py", b"# newer\n")
	commit(repo.root)

	def fail(source, target):
		raise OSError("disk full")

	monkeypatch.setattr(os, "replace", fail)
	with pytest.raises(OSError, match="disk full"):
		package.package(repo.engine("VE"), tmp_path / "out")
	assert [path.name for path in older.parent.iterdir()] == ["VE.zip"]
	assert older.read_bytes() == before
```

### M2. 說明文件第一次點名 VE、Cerence 可以下載匯入，卻沒說還需要它們自己的程式庫（`readme.md:95`，`addon/doc/zh_TW/readme.md:106`）

舊的句子只說「其他語音引擎請另外下載驅動語音包」，沒有點名。新的句子把 RHVoice、VE、Cerence 並列，步驟是「匯入 zip、重新啟動；沒有語音就到語音引擎面板確認已勾選」。VE.zip 和 Cerence.zip 只有 Python 程式（各 9 個檔案，約 91 KB），不含 `lib`、`common`、`voice`（spec §2 的非目標）。少了這些，引擎不算可用，而不可用的引擎在語音引擎面板沒有核取方塊（`addon/globalPlugins/WorldVoice/panels/engine.py:59-63`）。

**失敗情境：** 沒用過 VE 的使用者照說明匯入 VE.zip 並重新啟動。NVDA 沒有任何訊息，語音清單沒有 VE；照說明打開語音引擎面板，裡面也沒有 VE 可以勾選。對螢幕閱讀器使用者來說，步驟在這裡斷掉，唯一的線索是 log 裡一行 `engine is unavailable: missing …`。原本就有 VE 的使用者不受影響，因為程式庫已經在 `WorldVoice-workspace` 裡。

**建議修法：** 在兩份說明的同一段各加一句，不必寫下載位置。例如：

> VE and Cerence also need their own libraries and voices in "WorldVoice-workspace"; the zip file does not contain them, and without them the engine does not appear in the speech engine panel.

> VE 與 Cerence 另外需要它們自己的程式庫與語音資料（放在「WorldVoice-workspace」中）；zip 檔不包含這些檔案，缺少時語音引擎面板不會列出該語音引擎。

zh_TW 同一段的「如果沒有出現它的語音」可順手改成「如果沒有出現該語音引擎的語音」，「它的」在這裡指涉不清楚。

### M3. 英文更新日誌的用詞和說明其他地方不一致（`readme.md:101`）

「the speech role of its language」在英文說明裡的固定說法是「locale speech role」（`readme.md:27-31`），zh_TW 的對應句已經用了「該語言的地區語音角色」。讀者要回頭找設定時，搜尋「locale speech role」找不到這一句。

**建議修法：** 改成「…you may have to choose the main voice, the locale speech role of its language and the number language again, also in configuration profiles.」「main voice」在英文更新日誌其他項目也這樣用，可以不動。

## 審閱者自行驗證的項目

可用記憶體開始時 1.4 GB，全程最多同時一個 pytest 行程（一次兩個，彼此無關的檔案）。所有突變都在 scratch 複本上做，worktree 沒有改動（結束時 `git status --short` 兩邊都是空的）。

### 測試

| 項目 | 指令 | 結果 |
| --- | --- | --- |
| WorldVoice 完整測試 | `python -m pytest -q tests -p no:cacheprovider` | 2955 passed、15 failed、2 skipped（274 秒）。15 個就是已知的：9 個 `test_generated_unicode_data.py`、5 個 `test_archive_import.py`、1 個 `test_engine_discovery.py`。和帳本的 2959 + 1 − 5 相符 |
| 引擎 repo：工具的測試 | `pytest tests/test_package.py tests/test_drivers.py tests/test_records.py tests/test_engine_records.py` | 121 passed、2 skipped |
| 引擎 repo：layout | `WORLDVOICE=…\WorldVoice-phase6 pytest engine_tests/layout` | 16 passed（帳本寫 19，實際是 16：6 + 6 + 3 + 1） |
| 三個引擎和共用測試，跑在這個分支的 WorldVoice 上 | `pytest engine_tests engines/RHVoice/tests engines/VE engines/Cerence` | 594 passed、2 skipped（68 秒）。直接用 pytest 在 Windows 上可以跑，不必經過 `drivers.py test` |
| 同一組測試，附加元件換成 tag `7.1` | 同上，`WORLDVOICE` 指向 scratch（7.1 的 `addon/` + 分支的 `tests/`） | 534 passed、27 failed、33 errors。35 個是測試替身多傳了 7.1 沒有的 `get_windows_language`；16 個是 layout 測試需要 7.1 沒有的 `archive_import.py`；剩下 9 個就是 spec §6 說的「忽略暫停後的繼續」（`OSError: already playing` 5 個、`0x88890005` 4 個）。和 spec 的說法相符 |

### `package` 與 zip

| 項目 | 做法 | 結果 |
| --- | --- | --- |
| 三個引擎各打包兩次，Python 3.14 和 3.13 | `python tools/drivers.py package <E> --to <scratch>` | 兩次的 SHA-256 相同。引擎 repo `02e953f`：RHVoice 4,005,029 bytes `e868b50c…a927fd7a`；VE 91,463 bytes `36387972…44ea1efc`；Cerence 91,215 bytes `e510099d…9e08a74354`。名稱不分大小寫（`ve` 也寫出 `VE.zip`） |
| 拒絕 | `package IBM`、`Neural`、`ibm`、`Other` | 都是一行 `error:`、結束碼 1，沒有寫出檔案 |
| zip 的內容 | 和 `git archive master` 的 `driver/<E>/` 逐檔比對 | 檔名集合相同（RHVoice 6、VE 9、Cerence 9）；文字檔以 LF 比對相同，兩個 `RHVoice.dll` 逐位元組相同；含 `driver/gpl-3.0.txt`；沒有 `__pycache__`；全部 `ZIP_STORED`、1980-01-01、`create_system` 3、模式 `0o100644`；`testzip()` 通過 |
| VE、Cerence 的 `engine.json` | 讀 `binaries`、`external` | `binaries` 是空的，Nuance 的程式庫只列在 `external`，不會進 zip。IBM 的 `binaries` 有 `user-supplied`，`.gitignore:13` 也忽略 `ibmtts/` |
| 用 7.1 匯入 | tag `7.1` 的 `generics/coreArchive.extractCoreArchive` 和 `discovery.discover_engine_specs`，三種 workspace：空的、已有 `VE/lib` 與 `user.dic`、資料夾是小寫 `ve` | 都解開、沒有略過的檔案，原有資料不變。前兩種列出 `internal` 和 `external` 各一個同名引擎（後者勝出，如 spec §6）。小寫資料夾在 7.1 會被列成名為 `ve` 的引擎而載入失敗，內建的照常使用；更新後由這個分支的規則找到 `ve/VE` |
| 用這個分支匯入真正的 zip | `archive_import.unpack` + `place_imports` + `discovery`，3 個引擎 × 3 種 workspace × 版本 `7.1`、`7.2`、`8.0-test` | 27 個都通過：找到 `external`、`needs_worldvoice` 是 `None`、RHVoice 預設關閉而另兩個開啟、安裝的檔案和 zip 逐位元組相同、原有資料不變、沒有 warning 或 error、`_import` 清空 |
| 套件用到的 WorldVoice 名稱 | 用 AST 列出五個套件的 `from synthDrivers.WorldVoice… import …`，對照各版本的定義 | 這個分支、tag `7.1`、tag `7.0` 都找得到全部名稱；`6.2` 缺 `runtime.segmentHost` 等模組 |
| 這台機器 workspace 裡的其他套件 | 同樣的檢查，唯讀：`Aisound`、`MSC`、`YongDe`、`IBM`、`Neural` | 都沒有匯入被移除的三個引擎，用到的名稱都還在 |

### 突變（測試抓不抓得到）

| 植入的錯 | 結果 |
| --- | --- |
| `check_allowed` 不看 `origin` | `take_a_library_of_the_user` 失敗 |
| `check_allowed` 不看名稱 | `test_an_engine_that_is_not_listed_is_refused[IBM]` 失敗 |
| 拿掉 `sync.check_ready`；拿掉 `sync.unfinished` | `change_a_file`；`stop_a_sync` 失敗 |
| 內容改從工作目錄讀（不經 git） | `test_the_line_endings_of_an_editor_do_not_get_in` 失敗 |
| 壓縮；用現在的時間；不設 `create_system`；倒序 | `test_the_bytes_depend_only_on_the_content` 都失敗 |
| zip 少一層資料夾；二進位檔放錯資料夾 | `test_the_zip_has_the_committed_files_and_the_recorded_binaries` 失敗 |
| 印短的 commit；不檢查 `signal` 有沒有那個名稱 | `test_package_prints_what_identifies_the_file`；`test_the_tool_starts_without_the_signals_windows_lacks` 失敗 |
| zip 直接寫入，不經 `write_file` | **19 個都通過**，見 M1 |
| 把 VE 放回 `driver/` | `test_the_add_on_has_only_its_own_engines` 和 `test_every_driver_package_is_an_engine_or_listed` 失敗 |
| `driver/Neural/__init__.py`（沒有 manifest） | `test_every_driver_package_is_an_engine_or_listed` 失敗 |
| `driver/VE/` 只剩 `__pycache__` | 兩個守衛都通過（不是套件，無害；見「merge 時要注意」） |
| WorldVoice 結束時清掉用不到的語音角色；清掉不在的語音的參數；改掉不在的引擎的旗標；無效語音也讓角色跟隨 | 新測試 `test_the_settings_of_a_missing_engine_wait_for_its_return` 四個都失敗 |
| 匯入時不移除舊套件多出的 Python 檔 | `test_an_import_replaces_an_older_package` 三個都失敗 |
| discovery：workspace 排在內建前面；資料夾倒序；內外層名稱要求大小寫完全相同；自家引擎的比對不分大小寫改成區分；丟掉 `needs_worldvoice`；`import_root` 指錯；not ready 時記 error；不加入 `sys.path` | 每一個都至少有一個留下的測試失敗。被移除的 5 個取代規則測試原本順帶守住的順序、大小寫、載入方式，現在由 `test_discovery_reads_internal_then_external_engines_and_their_manifests` 等測試守住 |

### 其他

| 項目 | 結果 |
| --- | --- |
| 搜尋殘留 | WorldVoice：`driver/(RHVoice\|VE\|Cerence)`、`ENGINES_KEPT_ELSEWHERE` 只剩測試自己寫在暫存資料夾的 `driver/VE`；`without_engines` 留著，引擎 repo 要用。附加元件裡三個名稱只出現在註解。`pyproject.toml`、`prek.toml`、`sconstruct`、`buildVars.py` 的 glob 都不指向被移除的路徑。引擎 repo：`export` 只剩舊的 review 文件 |
| spec §3 的每一列 | 對照 `voices/manager.py`、`voices/roles.py`、`voices/settingsRepository.py`、`voices/numberLanguageChoice.py`、`panels/engine.py`、`rolePresenter.py`、`confspec.py` 和 `ref/nvda/source/synthDriverHandler.py:386-399`、`:540-548`：說法正確。語音角色面板按確定只寫改過的地區（`rolePresenter.py:128-139`），所以引擎不在時打開並儲存面板也不會清掉它的角色 |
| 內層驅動的 `_()` | 只在內層 `SynthDriver` 的設定名稱，WorldVoice 的介面不用，搬出附加元件後沒有少翻譯 |
| `.po` | `msgfmt --check` 結束碼 0；`msgid` 和 `buildVars.py:24` 的字串相同；沒有 fuzzy |
| 行尾 | 四個文件檔在 git 裡都是 LF（`git ls-files --eol`），`git diff --check` 兩邊都乾淨 |
| git 規則 | 11 個 commit 都是英文 `<type>: <summary>`、有內文、沒有 `Co-Authored-By`、作者與提交日期都是 +0000。新增的只有 spec、plan、`package.py`、`test_package.py`；沒有新增二進位檔，`ref` 沒有被追蹤。受保護路徑：`driver/` 底下只有刪除，`sonic`、Unicode 資料、引擎 repo 的 `engines/*/package` 和 `upstream` 都沒有變動 |
| `E:store/` | 有 RHVoice 兩個 DLL（`4a8f7607…`、`28069ac0…`），和 `engine.json` 相同 |

## plan 的 Review Focus

| 項目 | 評估 |
| --- | --- |
| 1. 沒有套件就更新會不會弄壞設定 | 不會。新測試涵蓋一般組態和設定檔、WorldVoice 結束之後、引擎回來之後；四種突變都抓到。主要語音被 NVDA 換掉是預期的，更新日誌有寫 |
| 2. 匯入蓋在使用者的程式庫、語音、字典上 | 資料不變，同名和小寫資料夾都驗證過，用的是真正的 zip 和 WorldVoice 真正的匯入程式；舊套件多出的模組會被移除 |
| 3. 錯誤或私人的檔案進了 zip | 進不去：內容只來自 `HEAD` 和雜湊相符的二進位檔。快取、編輯器行尾、未 commit、被忽略、改過的 DLL、IBM 都有測試，突變都抓到 |
| 4. 被拒絕或失敗的指令留下壞的 zip | 被拒絕的情況都守住。寫入失敗的情況程式是對的，但沒有測試，見 M1 |
| 5. 引擎的複本回到 `driver/` | 兩個守衛都會指出來。已安裝的附加元件不會有這種狀況：NVDA 更新時先刪掉整個舊資料夾再換上新的（`ref/nvda/source/addonHandler/__init__.py:646-657`）。真的同時存在時，行為和 7.1 一樣：workspace 的那一份勝出 |

## 進度帳本的 Ruling

| Ruling | 評估 |
| --- | --- |
| 一次只跑一個 pytest，低於 0.7 GB 就停 | 合理。這台機器開始前只有 1.4 GB 可用，plan 的 3 GB 做不到；我這次也是這樣跑，結果相同 |
| `package` 印完整的 commit，不是短的 | 合理。這是發佈者要記下來辨識檔案的東西，有測試守住 |
| 多改了 `tests/test_engine_registry.py` | 合理。原本的測試靠附加元件裡真正的 VE；現在自己寫一個 VE 套件到 workspace，測的事情沒變 |
| `8ba65af5` 是 amend 自己還沒 push 的 commit | 可以接受。目的是讓每個 commit 都能通過測試，沒有改到別人的歷史 |
| `prek --all-files` 在 scratch clone 跑 | 合理。在 worktree 跑會把約 230 個檔案改成 LF。我沒有重跑（這台機器沒有獨立的 ruff），見「沒有驗證的部分」 |
| 多改了 `E:tests/test_records.py` 的 docstring | 合理，只是把 `export` 換成現在的說法 |
| 更正：引擎 repo 的基準數字不是完整一次跑出來的 | 更正是對的。順帶一提，帳本寫 layout 有 19 個測試，實際是 16 個 |

## 使用者還沒確認的使用者可見預設

1. **商店「新功能」的文字。** `buildVars.py:29` 的 `addon_changelog` 還是上一版的內容。這是使用者在更新**之前**唯一看得到的地方；說明文件裡的更新日誌要更新後才讀得到。spec §7 建議的文字是「RHVoice, VE and Cerence are no longer included: download and import them before you update.」，由使用者在訂版本時寫。
2. **其他語言的文件維持舊內容。** zh_CN、zh_HK、ru、uk 的說明仍寫 RHVoice 是內建的（例如 `addon/doc/zh_CN/readme.md:3`、`:95`），也沒有這次的更新日誌；ar、ru、tr、uk、zh_CN、zh_HK 六個語言的附加元件描述會退回英文，直到譯者更新。這符合「其他語言留給譯者」的規則，但這次的內容是「更新前要先做一件事」，簡體中文使用者看不到。
3. **Q1：** 移除「workspace 的引擎取代內建的」規則和它的測試。
4. **Q2：** 只有三個引擎可以打包，IBM 和 Neural 繼續手動複製。
5. **Q3：** 移除 `export`、`export --check`。
6. **Q4：** RHVoice 匯入後預設關閉，VE 和 Cerence 預設開啟；`minimumWorldVoiceVersion` 維持 `"7.1"`；套件沒有自己的版本號，用 SHA-256 和 commit 辨識。
7. **Q5：** zip 不壓縮（RHVoice 4.0 MB，壓縮的話約 1.5 MB）。
8. **問題 1 (a)：** 先更新才匯入的使用者會失去主要語音，只在文件說明，不另外記住。
9. **zip 的檔名**是 `RHVoice.zip`、`VE.zip`、`Cerence.zip`，匯入的提示會顯示這個名稱。
10. **zh_TW 更新日誌移除了「可以單獨更新語音引擎」一項**（從未發佈過）。

## merge 時要注意

- **主 checkout 的 `buildVars.py` 有未 commit 的 7.1 → 7.2**，和這個分支改的描述只差兩行。git 會拒絕 merge 到有修改的檔案；先處理那個修改，兩邊的變更都要留下。
- **主 checkout 會留下空殼資料夾。** `driver/VE/driver/ve2/__pycache__` 和 `driver/Cerence/driver/ttsapi/__pycache__` 是被忽略的檔案，merge 後 `driver/VE`、`driver/Cerence` 還在。測試不會失敗，但從主 checkout 直接打包會把它們包進去；請從乾淨的 worktree 打包，或手動刪掉這兩個資料夾。
- **發佈順序：** 三個 zip 要先讓使用者拿得到，再發佈不含引擎的 WorldVoice（spec §11 第 5 步）。
- **`DEVELOPMENT_WORKFLOW.md` 有幾處要跟著改**（使用者自己的文件）：§6「打包版本不含 Neural」、§7 的 `git ls-files …/driver/Neural`、§8「VE 與 Cerence 的內層…」現在都屬於引擎 repo。另外建議在 §7 加上「merge 前在引擎 repo 對這個分支跑三個引擎的測試」：WorldVoice 自己的測試現在完全不會載入這三個引擎。
- 和這個分支無關、順帶看到的：英文 `readme.md` 的「Next Update」在 `master` 上就只有 3 項，zh_TW 有 10 項。

## 沒有驗證的部分

- **真正的 NVDA、真正的程式庫與聲音。** spec §8 的七項手動檢查都沒有做：我沒有碰使用者的 NVDA 和它的組態。特別是「7.1 同時載入內建和 workspace 的同名引擎」只從程式碼和 7.1 的 discovery 推得，沒有在 NVDA 裡實際跑過；RHVoice 的 32 位元也沒有驗證。
- **7.1 以前的版本。** 更新日誌建議「更新前先匯入」沒有限定版本。7.0 的 discovery 和 7.1 相同，套件用到的名稱在 7.0 都找得到，但沒有跑測試；6.2 缺少套件需要的模組，匯入後的套件在那裡應該載入失敗、內建的照常使用，這一點只是從程式碼推得。
- **Linux。** `drivers.py test all`、`tests/test_suite.py`、`tests/test_sync.py` 在 Windows 不能完整跑；跨作業系統的 zip 位元組相同只驗證了「同一台機器、兩個 Python 版本」。
- **`prek run --all-files`、ruff 0.16.3 和 scons 打包**沒有重跑，依賴實作者在 scratch clone 的結果；我只確認了 `git ls-tree HEAD` 的 `driver/` 底下只剩 `Espeak`、`OneCore`、`SAPI5`、`sonic`。
- **數字語言那一列**和 spec 一樣只讀了程式碼（`voices/numberLanguageChoice.py:20-28`），沒有測試。

## 修正記錄

| 項目 | 處理 |
|---|---|
| M1 | 已修：引擎 repo `05f6f9c`，加入 `test_a_failed_write_keeps_the_older_zip`。改成直接寫入時會失敗，恢復後通過 |
| M2 | 已修：WorldVoice `f8195b4b`，兩份說明都加上程式庫與語音資料的說明；zh_TW「它的語音」改為「該語音引擎的語音」 |
| M3 | 已修：WorldVoice `f8195b4b`，改為「the locale speech role of its language」 |
