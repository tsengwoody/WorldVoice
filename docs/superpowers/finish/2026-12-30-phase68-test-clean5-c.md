# Phase 68 測試清理第 5 輪：C 組紀錄

日期：2026-12-30。分支 `phase68c-test-clean5`，從 `49f4e8c7` 開始，12 個 `test:` commit。
範圍：設定、面板、語音與角色、引擎登錄與檔案匯入、守門測試、工具，共 48 個測試檔。48 個檔案都讀過，改了其中 8 個。只動 `tests/`。

下功夫的程度不一樣：自動改壞做了 14 個模組（第 6 節），是上一輪之後測試增加最多的地方；其餘的測試檔只是讀過，沒有改壞，也沒有從中移除測試。

## 1. 數量

| 項目 | 數量 |
|---|---|
| 清理前 | 1125 |
| 移除 | 54 |
| 合併掉 | 1 |
| 新增 | 3 |
| 清理後 | 1073 |

另有 8 個測試內容不變，只是 id 變了，列在第 2 節各表下方和 2.8。

這一組能再拿掉的不多。上一輪之後新增的測試大多各有自己的規則；這次拿掉的幾乎都是表格裡走同一條路的列。兩個匯入的測試檔沒有移除任何測試。

## 2. 移除與合併的測試

「改壞」指把一個錯放進 scratch 副本的 `addon/`，看留下的測試會不會失敗。自動產生的改壞每個模組一批，數字在第 6 節；「手寫」是針對被移除的列會抓到的錯另外寫的。

### 2.1 `tests/test_global_switches.py`（46 → 37）

| 移除的 id | 理由 | 涵蓋它的測試 | 怎麼確認 |
|---|---|---|---|
| `test_a_switch_is_read_as_nvda_reads_a_boolean` 的 `[1-True]`、`[true-True]`、`[yes-True]`、`[false-False]`、`[no-False]`、`[off-False]` | 太窄。這些字都在 NVDA 自己的清單裡，WorldVoice 只呼叫 NVDA 的 `is_boolean`，每個字走同一條路。 | 同一個測試留下的 6 列：`True`、`"True"`、`"on"`、`False`、`"False"`、`"0"` | 改壞 37 處（自動 34、手寫 3：改用 `bool()`、只和 `True` 比、只認固定大小寫的字），留下的列都抓得到 |
| `test_store_with_a_profile_active_changes_only_the_normal_configuration` 的 `[empty-no-section]`、`[empty-empty-section]`、`[empty-other-values]` | 太窄。有組態設定檔啟用時，`store` 直接寫進第一個設定檔，不看啟用中的那一個裡面有什麼。 | 同一個測試留下的 3 列（設定檔有自己的值，三種一般組態各一列）。空的設定檔由 `test_the_completion_switch_is_stored_in_the_normal_configuration[profile]` 和 `test_storing_replaces_a_refused_switch[profile]` 負責 | 改壞 46 處（自動 34、手寫 12，其中一處是「設定檔沒有這一節就改走 NVDA」），留下的測試都抓得到 |

id 變了：留下的 `[own-value-no-section]`、`[own-value-empty-section]`、`[own-value-other-values]` 變成 `[no-section]`、`[empty-section]`、`[other-values]`。

### 2.2 `tests/test_core_install.py`（20 → 17，含新增 1 個）

| 移除的 id | 理由 | 涵蓋它的測試 | 怎麼確認 |
|---|---|---|---|
| `test_a_first_install_with_a_profile_active_changes_only_the_base` 的 `[base-no speech section]`、`[base-speech section]`、`[empty base-no speech section]`、`[empty base-speech section]` | 太窄。有設定檔啟用時，安裝程式直接寫進第一個設定檔；設定檔有沒有 `speech` 這一節不影響走的路。 | 同一個測試留下的 4 列：`[base-own value]`、`[base-two profiles]`、`[empty base-own value]`、`[empty base-two profiles]` | 改壞 55 處（自動 52、手寫 3：一律走 `config.conf`、寫進最後啟用的設定檔、一般組態一定要先有 `speech`），留下的 4 列都抓得到 |

新增 `test_a_first_install_without_a_profile_survives_nvdas_next_write`，原因在第 5 節。

### 2.3 `tests/test_global_plugin_menu.py`（31 → 29）

| 移除或合併的 id | 理由 | 涵蓋它的測試 | 怎麼確認 |
|---|---|---|---|
| `test_a_reset_resyncs_at_once_and_patches_say_all_later[False]`、`[True]` | 合併成一個沒有參數的測試。處理重設的函式不收參數，分不出是不是回復原廠設定。 | `test_a_reset_resyncs_at_once_and_patches_say_all_later`（新 id） | 讀程式；改壞 112 處（自動 111、手寫 1：重設後不重新同步），結果和兩列時一樣 |
| `test_secure_mode_blocks_the_scripts[switchLogRecord-False]` | 太窄。安全模式下，指令還沒看記錄的開關就被擋掉。 | `test_secure_mode_blocks_the_scripts[switchLogRecord-True]` | 手寫改壞（記錄的指令在安全模式不擋）：留下的列失敗 |

### 2.4 `tests/test_settings_panels.py`（75 → 73）

| 移除的 id | 理由 | 涵蓋它的測試 | 怎麼確認 |
|---|---|---|---|
| `test_the_title_shows_any_profile_name_as_it_is[中文]`（id 寫成 `[\u4e2d\u6587]`） | 太窄。中文名稱和其他名稱走同一條路，測試用的 wx 替身也不會改動它。 | 同一個測試留下的 3 列 | 改壞 33 處（自動 30、手寫 3），沒有一處只有這一列抓得到 |
| `test_engine_panel_saves_into_the_configuration_loaded_after_a_reset[normal]` | 重複（兩層）。引擎面板的程式不分有沒有設定檔；兩種寫法在 `GlobalSwitches` 裡，由 `test_global_switches.py` 測。 | 留下的那一列（重設後有設定檔啟用）；`test_global_switches.py::test_switches_follow_the_configuration_nvda_loads` | 面板的 73 處改壞，兩列結果完全相同；`GlobalSwitches` 的 12 處手寫改壞，`[normal]` 失敗時留下的那一列一定也失敗 |

id 變了：留下的 `[profile]` 不再有參數，id 是 `test_engine_panel_saves_into_the_configuration_loaded_after_a_reset`。

### 2.5 `tests/test_role_panel_ui.py`（107 → 76）

| 移除的 id | 理由 | 涵蓋它的測試 | 怎麼確認 |
|---|---|---|---|
| `test_the_keys_move_a_role_slider_as_nvdas` 的 `[pitch]`、`[volume]`、`[inflection]` | 太窄。四個滑桿由同一個迴圈做出來，共用一個處理函式。 | 同一個測試（只剩速度滑桿）；四個滑桿做得一樣由 `test_role_sliders_are_nvdas_with_nvdas_steps` 檢查 | 自動改壞 336 處，加手寫 2 處（只有速度滑桿用 NVDA 的步距、音調滑桿改成一般滑桿），留下的測試都抓得到 |
| `test_a_key_at_the_end_of_the_range_edits_nothing` 的 `[pitch]`、`[volume]`、`[inflection]` | 同上 | 同一個測試（只剩速度滑桿） | 手寫改壞（移到同一個值也算修改）：留下的測試失敗 |
| `test_a_change_after_a_rebuild_is_not_carried_out_and_the_user_is_told` 的 `[pitch]`、`[volume]`、`[inflection]` | 太窄。這個測試每個處理函式要一列，四個滑桿是同一個函式。 | 同一個測試的 `[rate]` 和其他 6 列 | 手寫改壞 8 處（逐一拿掉 6 個處理函式的保護、把 2 個函式標成只是瀏覽）：留下的列都失敗 |
| `test_a_change_that_fails_reloads_the_panel_and_reports_the_error` 的 `[pitch]`、`[volume]`、`[inflection]` | 同上 | 同一個測試的 `[rate]` 和其他 6 列 | 同上，另加「失敗訊息不提未儲存的修改」 |
| `test_any_action_with_another_synthesizer_empties_the_panel` 的 18 列：`_variantsChoice`、`rate`、`pitch`、`volume`、`inflection`、`_rateBoostCheckBox`、`_keepEngineConsistentCheckBox`、`_keepConsistentCheckBox`、`_keepParameterConsistentCheckBox`，各有 `-False` 和 `-True` | 太窄。換了合成器時，每個處理函式都在同一個地方、還沒執行就被擋下。 | 同一個測試留下的 4 列（只瀏覽的 `_localesChoice` 和會修改的 `_voicesChoice`，各有改過和沒改過）。某個處理函式少了保護，由上面兩個測試各自的列抓到 | 自動改壞 336 處，沒有一處只有這 18 列抓得到；逐一拿掉保護的 6 處手寫改壞都由上面兩個測試抓到 |
| `test_a_move_edits_once` | 被涵蓋 | `test_parameter_controls_edit_the_selected_voice`（每個滑桿正好呼叫一次）和 `test_only_a_change_marks_the_panel_as_edited`（改過的標記） | 自動改壞 336 處，沒有一處只有它抓得到 |

id 變了：`test_the_keys_move_a_role_slider_as_nvdas[rate]` 和 `test_a_key_at_the_end_of_the_range_edits_nothing[rate]` 不再有參數，id 沒有 `[rate]`。

### 2.6 `tests/test_engine_discovery.py`（97 → 90）

| 移除的 id | 理由 | 涵蓋它的測試 | 怎麼確認 |
|---|---|---|---|
| `test_a_value_that_is_no_version_is_reported_and_refuses_nothing` 的 `[True]`、`[value10]`（值是 `["8"]`） | 太窄。不是文字的值都走同一條路。 | 同一個測試的 `[7.2]`、`[8]`、`[value9]`（值是 `{}`） | 自動改壞 272 處加手寫 3 處，留下的列都抓得到 |
| `test_an_engine_is_refused_only_by_an_older_worldvoice` 的 `[7.2-8.0-False]`、`[7.2-7.1.9-True]` | 被涵蓋。和旁邊的列比法相同。 | 同一個測試的 `[7.2-7.10-False]`、`[7.2-7.1-True]`、`[7.10-7.9-True]`；`test_versions_compare_as_lists_of_numbers` 比任意兩個版本 | 自動改壞 272 處：這兩列抓到的每一處，都還有輸入固定的測試抓得到，不是只靠隨機的性質測試 |
| `test_no_workspace_folder_replaces_an_engine_of_worldvoices_own[SAPI5]` | 太窄。和 `[OneCore]` 是同一種：名字在清單裡，測試的 `driver/` 裡沒有這個資料夾。 | `[OneCore]`；清單裡有哪些名字由 `test_the_add_on_has_only_its_own_engines` 守住 | 「清單少了 SAPI5」「清單改成看 `driver/` 裡有什麼」都抓得到。**有一種抓不到：** 程式特地把 SAPI5 這個名字排除在外。現在的程式對三個名字一視同仁，我判斷這種錯不會自然發生，所以仍然移除 |
| `test_an_unpacked_archive_names_the_engines_that_need_a_newer_worldvoice` 的兩列：成員名稱開頭是 `./` 和 `/../../`（清理前的 `[members3-found3]`、`[members6-found6]`） | 太窄。去掉根目錄和點的是 Python 的 zipfile。`./` 不改變路徑，`/../../` 是留下的 `/` 和 `../` 合起來。 | 同一個測試開頭是 `/` 和 `../` 的列；`tests/test_archive_import.py::test_member_names_cannot_leave_the_import` | 手寫改壞（把壓縮檔裡的名稱直接交給檢查）：`/`、`../` 的列和 `test_member_names_cannot_leave_the_import` 失敗；`./` 的列本來就抓不到 |

id 變了：最後這個表的 id 是列的編號。拿掉兩列後，後面的列編號往前移，所以消失的 id 是 `[members16-found16]`、`[members17-found17]`，但它們的內容都還在。`test_a_value_that_is_no_version_is_reported_and_refuses_nothing[value11]`（值是 `{}`）變成 `[value9]`。

### 2.7 `tests/test_archive_import.py`（97 → 99）和 `tests/test_archive_import_interruptions.py`（102 → 102）

沒有移除，新增 2 個（第 5 節）。

- **100 個亂數種子全部留下。** `docs/superpowers/finish/2026-12-26-import-files-in-use-handover.md` 記著：當初審閱找到兩個會弄丟檔案的錯，100 個種子裡分別只有 7 個和 3 個抓得到。這次自動改壞也有一處（`_is_leftover` 不看資料夾裡有沒有檔案）只有 4 個種子和搜尋測試抓得到。種子少了，同類的錯就可能漏掉。把 100 個種子併成一個測試只會讓數字變小。
- 兩個搜尋測試一個管放到定位，一個管解壓縮，都留下。有一處自動改壞（不能寫入時也刪空資料夾）只有搜尋測試抓得到。
- `test_archive_import.py` 清理前的 97 個測試裡，30 個各是某一處自動改壞唯一抓得到的測試（只跑這個檔案時），其餘是各有規則的情境。表格裡有幾列走同一條路，照 design §2 可以拿掉；但這個檔案保護的是使用者的引擎檔案，每列只花幾十毫秒，所以留下：
  - `DAMAGED_LISTS` 的空字串、40 個 NUL、被截斷的 JSON 三列都是「不是 JSON」；`{}` 和 `{"archive": "VE.zip"}` 都是「沒有 files」。8 處手寫改壞確認每一組裡的列結果相同。
  - `test_the_old_engine_comes_back_when_the_list_of_a_half_placed_import_is_damaged` 的 `"[]"` 那一列和空字串那一列在這個情境裡走同一條路。
  - `test_an_import_inside_an_archive_is_left_out[_import]` 被 `[_IMPORT]` 涵蓋。

### 2.8 `tests/test_worldvoice_pipeline_settings.py`（18 → 18）

沒有移除。`test_voice_parameters_commit_and_follow_the_consistency_policy` 的表格在上一輪只剩 `[True-volume]` 一列，測試裡卻還按參數選預期結果。改成沒有參數的測試，id 少了 `[True-volume]`。手寫改壞 3 處（不通知其他語音、不看設定一律通知、不儲存），改之前和改之後抓到的測試相同。

## 3. 原本想移除、因為改壞的結果而留下的測試

- `test_settings_panels.py::test_the_title_shows_any_profile_name_as_it_is[a (b) & c]`：把標題裡的 `&` 變成兩個，只有這一列抓得到。
- `test_engine_discovery.py::test_no_workspace_folder_replaces_an_engine_of_worldvoices_own[OneCore]`：把「自己的引擎」改成看 `driver/` 裡有什麼，只有這一列（和已移除的 `[SAPI5]`）抓得到。
- `test_role_panel_ui.py` 的 `test_a_change_after_a_rebuild_is_not_carried_out_and_the_user_is_told` 和 `test_a_change_that_fails_reloads_the_panel_and_reports_the_error`：原本想各留兩三列。拿掉任何一個處理函式的保護，都只有那個函式自己的列抓得到，所以每個處理函式留一列（各 7 列）。
- `test_role_panel_ui.py::test_a_key_at_the_end_of_the_range_edits_nothing`：原本想整個移除。「移到同一個值也算修改」只有它抓得到，所以留下速度滑桿這一個。

另外有兩組列，改壞時每一列的結果都相同，仍然留下：

- `test_global_switches.py::test_switches_stored_first_survive_a_later_write_through_nvda` 的 3 列：它們變的是 NVDA 事先讀過哪一節，也就是 NVDA 記住了什麼，這正是這個錯發生的地方。
- `test_unicode_panel.py::test_a_stored_language_that_is_not_offered_is_listed_and_kept` 的 3 列：儲存的語言排在清單的第一個、中間、最後一個。

## 4. 依賴其他組的測試

無。每一個被移除的測試，涵蓋它的測試都在 C 組的檔案裡。

## 5. 發現

**缺口，已補（改壞之後原本所有測試都通過）：**

1. `installTasks.py` 關掉自動語言切換有兩種寫法。只有一般組態啟用時要透過 `config.conf` 寫，否則 NVDA 下一次寫入會把那一節換掉；把這個判斷改成「一律直接寫」，原本沒有測試失敗。新增 `test_core_install.py::test_a_first_install_without_a_profile_survives_nvdas_next_write`。
2. 匯入的清單 `files.json` 如果不是 UTF-8，Python 丟的是另一種錯誤。把 `_read_list` 改成只接 JSON 的錯誤，兩個匯入檔的 199 個測試都通過。新增 `test_archive_import.py::test_a_list_that_is_no_text_is_damaged_too`。
3. `_write_list` 的 `file.flush()` 拿掉後沒有測試失敗：這時要求 Windows 寫入磁碟的清單還是空的。`test_only_the_list_is_flushed_and_it_appears_complete` 只記錄哪個檔案被寫入，沒看內容；現在加一行在那一刻讀檔（沒有新 id）。
4. 新的套件只取代套件資料夾裡的 Python 檔。把 `_in_package` 的 `outer == inner` 拿掉，等待中的匯入若有套件旁邊的 Python 檔（例如 `VE/tools/a.py`）就會被丟掉，原本沒有測試失敗。在 `test_an_earlier_import_goes_when_the_new_one_covers_it` 加一列（`[first11-second11-left11]`）。

**小缺口，沒有補：**

- `discovery.PRE_RENAME_CONTRACT_NAMES` 的 `destroy_core`、`update_settings` 兩項沒有任何測試用到，改掉字串不會有測試失敗。
- 「WorldVoice 記錄」指令呼叫 `confirmEnable(allowCancel=False)`；把 `False` 改成 `True` 沒有測試失敗，因為指令測試的替身不看這個參數。
- 引擎面板詢問是否重新啟動的對話框，按鈕樣式（是、否、取消）沒有測試檢查，測試只看標題。
- `tests/archive_import_harness.py` 的 `contents()` 把每個檔案都當 UTF-8 文字讀，`_import/` 裡的也是。所以上面第 2 項只能寫成獨立的測試，不能加進 `DAMAGED_LISTS`。

**其他：**

- `panels/role.py` 第 291–292 行（選取的索引超出範圍時回傳空字串）沒有測試走得到，正常使用也到不了。
- 沒有發現證明不了任何事的測試，也沒有發現只有測試才走得到的程式或附加元件的錯誤。
- `archive_import.py` 其餘沒被抓到的 12 處自動改壞：9 處改了行為不變，1 處只改訊息文字，1 處只改等待秒數，1 處是沒有測試的防禦性檢查（第 326 行，引擎資料夾的位置上是一個檔案）。

## 6. 執行過的檢查與結果

- 清理前：48 個檔案收集到 1125 個，`1124 passed, 1 skipped in 48.95s`。
- 清理後：48 個檔案 `1072 passed, 1 skipped in 68.32s`（同時記錄涵蓋範圍）。跳過的那一個需要 Windows。
- id：每個 commit 之後都比對收集到的 id。最後和清理前相比消失 64 個、出現 12 個，都列在第 2 節和第 5 節（64 = 移除 54 + 合併的 2 + 改名的 8；12 = 新增 3 + 合併成的 1 + 改名的 8）。
- 涵蓋範圍：C 組的測試在基準的兩輪都執行 6758 條 arc，清理後執行同樣的 6758 條，`lost: 0`。
- 完整的匯入搜尋：`ARCHIVE_IMPORT_SEARCH=full python3 -m pytest -q -p no:cacheprovider tests/test_archive_import_interruptions.py`，`104 passed in 70.82s`。
- `prek run --all-files` 全部 Passed；`git diff --check 0dcb00be..HEAD` 沒有輸出；工作目錄乾淨。
- 自動改壞 14 個模組共 1470 處，每一處都跑相關的測試檔並記下哪些測試失敗：

  | 模組 | 改壞 | 抓到 | 被移除的測試唯一抓到的 |
  |---|---|---|---|
  | `installTasks.py` | 52 | 43 | 0 |
  | `globalSwitches.py` | 34 | 34 | 0 |
  | `globalPlugins/WorldVoice/dialog.py` | 30 | 25 | 0 |
  | `globalPlugins/WorldVoice/__init__.py` | 111 | 106 | 0 |
  | `panels/role.py` | 336 | 280 | 0 |
  | `engineRegistry/discovery.py` | 272 | 261 | 0 |
  | `panels/engine.py` | 73 | 60 | 0 |
  | `panels/log.py` | 61 | 46 | 沒有移除 |
  | `panels/base.py` | 20 | 16 | 沒有移除 |
  | `globalPlugins/WorldVoice/utils.py` | 20 | 18 | 沒有移除 |
  | `panels/detection.py` | 66 | 56 | 沒有移除 |
  | `ui/controls.py` | 70 | 69 | 沒有移除 |
  | `engineRegistry/__init__.py` | 19 | 17 | 沒有移除 |
  | `engineRegistry/archive_import.py` | 306 | 292 | 沒有移除 |

  沒抓到的多半是翻譯字串、版面常數和記錄文字；每一批只跑部分測試檔，所以沒抓到不等於整套測試抓不到。`archive_import.py` 是 `test_archive_import.py` 抓到 290 處，剩下 16 處再加上 `test_archive_import_interruptions.py` 重跑，多抓到 2 處。
- 手寫改壞 57 種。清理前的測試抓到 54 種。清理後的測試抓到 56 種：多了第 5 節第 2 到 4 項補上的 3 種；少的 1 種是 2.6 寫明的 SAPI5 那一種。第 5 節第 1 項的缺口是自動改壞找到的，新測試另外用一處改壞確認會失敗。
- 12 月 30 日 11:40（UTC）我的改壞程序被別組的指令誤停，scratch 副本裡留下一個改壞的 `panels/role.py`。那段時間記下的 10 筆 `discovery.py` 結果已丟棄，`role.py` 和 `discovery.py` 兩批都重跑完成，本紀錄只用重跑後的結果。
- 沒有做的：整套測試（只跑 C 組的 48 個檔案）、引擎套件的測試、Windows 上的檢查。

## 合併三組後的更正

`test_no_workspace_folder_replaces_an_engine_of_worldvoices_own[SAPI5]` 已加回來。少了它，「程式特地排除 SAPI5」這種錯就沒有測試抓得到，而這次清理不能讓測試變弱。上面的數字是加回來之前的，所以 C 組最後是 1,074 個。

複查又找到一個漏洞：上面 2.2 說「設定檔有沒有 `speech` 這一節不影響走的路」，對現在的程式是對的，但清理後，「只有設定檔沒有 `speech` 這一節時才寫錯地方」這種錯就沒有測試抓得到。`[base-no speech section]` 和 `[empty base-no speech section]` 因此加回來。review 也加回三列。C 組最後是 1,079 個。
