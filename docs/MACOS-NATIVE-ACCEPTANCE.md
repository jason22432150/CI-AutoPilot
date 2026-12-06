# M01-T04 — macOS Native Messaging 實機驗收

## 目標與範圍

本階段先驗證 **Chrome Extension 0.1.4 能否透過真實 Chrome Native Messaging 啟動已註冊的 macOS Host，並完成 Protocol v2 hello 握手**。這是實機安裝與傳輸層驗收，不等於桌面交接或 AUTO 狀態回報已通過。

本階段不啟動 CI 監控、不建立交接、不送出 ChatGPT 訊息、不修改既有任務收據，也不測試自動化。完成握手後，才進入 M01-T04 Step G 的桌面 ↔ Chrome 一次性交接與狀態回報測試。

## 固定驗收版本

| 項目 | 基準 |
|---|---|
| Repository | `jason22432150/CI-AutoPilot` |
| Branch | `feat/native-status-report` |
| Source Commit | `f1ad38f3d0db2b5b48ed0f443e16c3218e1e6d57` |
| Extension | `0.1.4` |
| Native Messaging | Protocol v2 |
| Workflow | Cross-platform CI |
| Push CI | #87 / Run ID `47657477914` / Attempt 1 |
| PR CI | #88 / Run ID `47657484357` / Attempt 1 |
| CI 結果 | 兩筆皆 macOS、Windows、Ubuntu 3/3 成功 |
| Extension Artifact | `CI-AutoPilot-chrome-extension` |
| Artifact ID | `15990319229` |
| Artifact 保留期限 | 2026-12-20 13:52:47 UTC |

只使用以上同一 Commit 的 Extension artifact 與 Host 原始碼。若 Branch 已前進，這份驗收仍固定在上述 SHA；不可混用不同 Commit 的 Extension 與 Host。

## 前置條件

- macOS 與 Google Chrome；目前僅支援 macOS source-mode Host 註冊。
- Git、GitHub CLI（`gh`）且具有此 Repository 的讀取權限。
- Python 3.12；Host 僅使用 Python 標準函式庫。
- 可存取 GitHub Actions #88 的 artifact。
- Chrome 可使用「載入未封裝項目」。
- 不需要 sudo，不需要安裝 Node.js，不需要 npm install，也不需要修改 SIP、Gatekeeper 或 Chrome 安全設定。

如果 Python 3.12、GitHub CLI 或 Repository 權限缺少，先停止並回報，不要在這個驗收階段臨時安裝其他執行環境或降低安全設定。

## Step A：唯讀環境確認

在 macOS「終端機」執行：

```sh
sw_vers
uname -m
python3.12 --version
command -v python3.12
gh auth status
```

用途與預期：

- `sw_vers`：確認 macOS 版本。
- `uname -m`：Apple Silicon 原生環境預期為 `arm64`；若為 `x86_64`，先記錄，不要假設正在原生執行。
- `python3.12 --version`：應顯示 Python 3.12.x。
- `command -v python3.12`：確認安裝器將使用的 Python 執行檔。
- `gh auth status`：確認 GitHub CLI 已登入且可讀取 Repository。

這些指令只讀取系統及登入狀態，不修改設定。若其中任一項失敗，停止，不要繼續安裝。

## Step B：下載並固定 Extension artifact

先建立新的固定資料夾。以下命令不會覆寫既有資料夾：

```sh
mkdir -p "$HOME/Applications"
EXT_DIR="$(mktemp -d "$HOME/Applications/CI-AutoPilot-WebCompanion-0.1.4.XXXXXX")"
gh run download 47657484357 --repo jason22432150/CI-AutoPilot --name CI-AutoPilot-chrome-extension --dir "$EXT_DIR"

# Verify every file against the SHA-256 values measured from CI #88 artifact 15990319229.
if ! (
  cd "$EXT_DIR" &&
  shasum -a 256 -c <<'SHA256'
542659c0376b95f6a390e0ca24bc5779d052c36dfef18bbe0a55f44c53f874a1  core.js
b28ecc58965c0abac2b24c154f30a54b4b75b738b253e1a38934b370773ef8ad  manifest.json
344c3e0c4458e12dbe9e6d726bebaf26fdc8ccd59944e8d1888056e9477fd697  native-protocol.js
6e86795457d09452515eb28ef616d7e5e8005312b4f60c500b956d061109d5f2  popup.css
9ffafad9a10fda461985f8df6d55d599ff8e36e00d776bc8e97ea4a517ed758e  popup.html
45e881e9305e0a0a9bc116d3d2be4bd147e608b8699902728ad9e93e36229818  popup.js
e7e87bf89cb529e31532b082acab84f9624be9c67f8752ac56f2787863742578  turn-storage.js
SHA256
); then
  echo "Artifact SHA-256 verification failed; do not load this extension."
  exit 1
fi

test -f "$EXT_DIR/manifest.json"
python3.12 - "$EXT_DIR/manifest.json" <<'PY'
import json, sys
from pathlib import Path
m = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
assert m["manifest_version"] == 3
assert m["version"] == "0.1.4"
assert set(m["permissions"]) == {"storage", "clipboardWrite", "nativeMessaging"}
assert m["host_permissions"] == ["https://chatgpt.com/*"]
print("Extension manifest verified:", m["version"])
print("Permissions:", ", ".join(m["permissions"]))
PY
printf 'Extension directory: %s\n' "$EXT_DIR"
```

預期結果：七個檔案全部顯示 `OK`，接著顯示 `Extension manifest verified: 0.1.4`，並輸出 Extension 固定目錄。

SHA-256 清單是從 GitHub Actions CI #88 的 Artifact ID `15990319229` 實際下載後計算。任何一個檔案不符，命令會立即停止；不可略過驗證、手動修改檔案或載入未通過驗證的 Extension。

此命令只建立新的下載資料夾及下載 CI artifact，不會修改桌面 App 設定或 SQLite。若目錄建立、下載、雜湊或 manifest 驗證失敗，停止；不要手動修改 manifest 讓驗證通過。

請記下終端機輸出的 `EXT_DIR`。之後不可移動、重新命名或刪除此資料夾，否則未封裝 Extension 的 ID 可能改變。

## Step C：載入 Chrome Extension 並取得 ID

1. 開啟 Google Chrome，前往 `chrome://extensions`。
2. 開啟「開發人員模式」。
3. 點選「載入未封裝項目」，選擇 Step B 輸出的 `EXT_DIR`。
4. 確認 Extension 名稱為 CI-AutoPilot Web Companion、版本為 0.1.4，且沒有載入錯誤。
5. 點開 Extension popup，按「複製 Extension ID」。
6. 將剪貼簿中的 ID 暫時貼到本機終端機變數；不要把私人 ChatGPT 對話網址或其他個人資料貼到回報。

Extension ID 必須為 32 個小寫字母 `a` 至 `p`。請勿自行猜測或手動產生 ID。

## Step D：取得相同 Commit 的 Native Host 原始碼

使用 GitHub CLI 下載 Repository 到一個全新的目錄：

```sh
mkdir -p "$HOME/Developer"
gh repo clone jason22432150/CI-AutoPilot "$HOME/Developer/CI-AutoPilot-M01-T04"
cd "$HOME/Developer/CI-AutoPilot-M01-T04"
git checkout --detach f1ad38f3d0db2b5b48ed0f443e16c3218e1e6d57
test "$(git rev-parse HEAD)" = "f1ad38f3d0db2b5b48ed0f443e16c3218e1e6d57"
python3.12 --version
```

若目標目錄已存在，`gh repo clone` 會拒絕覆寫；請停止並改用另一個新目錄，不要刪除或覆蓋現有 Repository。

預期結果：`git rev-parse HEAD` 完全等於上述 SHA。這能確保 `native_install.py` 和 `native_host.py` 與 Extension artifact 同版。

## Step E：註冊 macOS Native Host

將剛剛從 Chrome popup 複製的 Extension ID 貼入下列變數，再執行：

```sh
cd "$HOME/Developer/CI-AutoPilot-M01-T04"
EXTENSION_ID='在此貼上 Chrome 顯示的 32 字元 Extension ID'
if [[ ! "$EXTENSION_ID" =~ ^[a-p]{32}$ ]]; then
  echo "Extension ID 格式錯誤；未安裝。"
  exit 1
fi
python3.12 native_install.py install --extension-id "$EXTENSION_ID"
```

安裝器會：

- 在目前 macOS 使用者的 `~/Library/Application Support/Google/Chrome/NativeMessagingHosts/` 建立精確 Extension origin 的 Host manifest。
- 在 `~/Library/Application Support/CI-AutoPilot-NativeHost/` 複製 `native_host.py` 並建立 launcher。
- 將目前 `python3.12` 的絕對路徑寫入 launcher，並以 Python isolated mode 啟動 Host。
- 不修改 Chrome 安全設定，不安裝系統服務，不需要 sudo。

預期結果：`Native host registered for this Chrome extension.`

**重要風險與停止條件：**

- 安裝器遇到既有 manifest、Host 目錄、符號連結或非預期檔案會拒絕覆寫。若安裝失敗，請保留原檔並回報錯誤；不要直接執行 uninstall，也不要手動刪除檔案。
- Host 依賴目前 Python 執行檔的絕對路徑。日後移除或搬動該 Python 版本會令 Host 無法啟動。
- 本階段不會刪除或修改 `~/.ci-autopilot-receipts.sqlite3`、`~/.ci-autopilot.json` 或任何 Git 專案資料。

## Step F：由真實 Chrome 驗證 Native Messaging

1. 回到 `chrome://extensions`，必要時按 Extension 的重新載入。
2. 開啟 CI-AutoPilot Web Companion popup。
3. 按「測試本機 Host」。
4. 等待 popup 顯示「Native Messaging 握手成功」。

這是本階段唯一的實機通過條件。它會由 Chrome 的 `chrome.runtime.sendNativeMessage` 真正啟動已註冊的 Host，並驗證 Protocol v2 的版本、Host 名稱、request ID 與完整 capabilities。

此 hello 操作不會建立或領取交接、不會連線 GitHub、不會開啟 ChatGPT、不會讀寫 SQLite，也不會啟動桌面監控。

若失敗：

- 不要連續重試，不要刪除 Host。
- 確認 Extension ID 與 manifest 的 `allowed_origins` 完全一致。
- 確認 Extension 仍從 Step B 的固定資料夾載入。
- 確認 Host launcher 使用的 Python 執行檔仍存在。
- 記錄 popup 顯示的錯誤、macOS 版本、CPU 架構及 Python 版本；不要貼出私人對話網址或憑證。

## Step A–F 驗收紀錄格式

只回報以下非機密資訊：

- macOS 版本：
- CPU 架構：
- Python 版本：
- Extension 版本：預期 0.1.4
- Extension ID：可遮蔽末 8 碼
- Host 註冊命令：成功／失敗
- Chrome「測試本機 Host」：成功／失敗
- popup 顯示訊息：
- Chrome Extension 錯誤：無／有（附錯誤文字，不含個資）

**只有 Step F 在真實 Chrome 顯示握手成功，才能標記「Native Messaging 傳輸層驗收通過」。** 這不代表整個 M01-T04 完成，仍須完成 Step G 與 Step H。GitHub Actions 及 Python subprocess 測試不能替代這一步。

## 復原方式

若決定撤銷安裝，先停止 CI-AutoPilot 桌面監控、確認沒有待領取或待回報的交接，再於相同 Commit 的原始碼目錄使用同一 Extension ID：

```sh
python3.12 native_install.py uninstall --extension-id '原本的 Extension ID'
```

預期只移除本專案的 Chrome Host manifest、launcher、Host 原始碼及專用目錄；不刪除桌面設定、SQLite 收據或 Extension 下載資料夾。若卸載器拒絕，停止並保留檔案，勿以 `rm` 強制清除。

## Step G：桌面 ↔ Chrome 一次性交接與狀態回報

前置：同一 macOS 使用者及 Chrome profile 已完成 A–F；Extension、已安裝 Host 與桌面來源皆固定在本文件的 Source Commit。不要用 main 的舊桌面封裝搭配本版 Extension。下列是驗收計畫，尚無實機 PASS 證據。

### G0：隔離測試範圍及啟動桌面

桌面與已安裝 Host 使用目前使用者的標準本機設定及 ledger。優先在專用 macOS 測試帳號完成整套 A–H；如果 A–F 已在日常帳號完成，可使用該帳號，但先停止並正常退出既有桌面程式，確認所有正式任務沒有待確認回覆，保留既有設定與 SQLite 檔，不移除或重設任何正式綁定。若無法隔離，先停止驗收。不要藉由修改 HOME 或手動變更 SQLite 達成隔離。

每個測試案例使用獨立、已存在的測試 ChatGPT 對話網址（非本開發對話或其他工作對話），及使用者已授權讀取、具有完成 CI 的測試 Repository/Branch/Workflow。不同案例使用不同對話綁定，以免重用已領取 CI；不需要修改遠端程式或重跑 CI。若沒有適當測試對話或 CI，記錄 BLOCKED，不拿正式工作取代。

在 Step D 的來源目錄執行（以下命令置於同一終端機，逐條成功才繼續）：

```sh
cd "$HOME/Developer/CI-AutoPilot-M01-T04" &&
test "$(git rev-parse HEAD)" = "f1ad38f3d0db2b5b48ed0f443e16c3218e1e6d57" &&
python3.12 -c 'import tkinter, sqlite3; print("Tkinter and SQLite available")' &&
python3.12 desktop.py
```

用途：驗證精確 SHA 與 Python GUI/SQLite 模組，再啟動同版來源桌面。若 Step D 採其他目錄，僅替換 cd 的目錄。預期 GUI 開啟且顯示「交給 Chrome（一次性）」及「查看待處理回報」。不需 sudo；不會啟動監控或送出訊息，但桌面啟動會使用並可能初始化本機設定/ledger。若缺少 Tkinter、TLS 依賴或其他啟動條件，記錄錯誤並停止；不要降低 TLS 或其他安全設定。正常退出測試 GUI 即可停止，保留測試紀錄供核對。

### G1：COMPLETED 正向路徑

1. 在桌面新增獨立測試專案，填入測試 Repo/Branch/Workflow ID、精確對話網址。續接文字設為「這是傳輸驗收測試，請勿使用工具、修改檔案或執行命令，只回覆一行 [AUTO:COMPLETED]」。續接上限 2、連敗上限 1；不要啟動 Codex Agent；取消 CI 就緒自動開啟。
2. 點「開始監控」，等待同一 HEAD 的指定 CI 兩次一致完成。記錄 SHA、Workflow、Run ID/Attempt 與結論。只選已成功的測試 CI；不手動變更 GitHub 內容。
3. 點「交給 Chrome（一次性）」。桌面應在重新查詢及領取後提示三分鐘內交接。確認「續接紀錄」僅新增這一次 CI 事件。
4. 在指定測試對話開啟 popup，按「使用目前對話」，核對網址，再按「領取桌面交接（指定對話）」。預期「已一次性領取；請核對內容，再點複製並開啟。尚未送出。」及已載入 32 字元 hex 輪次。記錄遮蔽後的 turn_id；核對續接文字完整一致。
5. 在同一對話再次點領取，預期「此對話沒有有效的桌面交接」；不能出現第二筆 CI 收據或覆蓋原輪次。必要時按「載入此對話輪次」核對原 turn_id。若初次領取結果不確定，不能用再次領取作為恢復手段，停止並核對。
6. 點「複製續接文字並開啟對話」，人工核對正確測試對話與剪貼簿，手動貼上並送出一次。等待真實完整回覆；不得將串流中、舊回覆或本文件範例當成完成證據。
7. 回到 popup，核對網址與輪次，將真實完整回覆的最後一行貼入「最終 AUTO 狀態標記」，按「回報狀態至桌面」一次。預期 popup 顯示「狀態已回報桌面；請確認 App 已套用，不要重複送出。」桌面應顯示「已停止：Chrome 回報：COMPLETED」且不再調度。
8. 重新載入該對話輪次應沒有已儲存輪次；桌面「查看待處理回報」應無待處理報告，續接紀錄不增加。無待處理報告不是未送出的證明。

若回覆不是預期 marker、任何版本不符或 ACK 遺失，記錄實際結果並停止，不人工偽造 marker、不重送。

### G2：WAIT_CI 正向路徑

以全新測試對話重做 G1，將測試提示的唯一預期 marker 改為 [AUTO:WAIT_CI]。桌面應恢復監控，不能因同一已領取的 CI 立即再次交接或送出。核對同一 SHA/Run/Attempt 在後續至少兩次輪詢仍沒有新領取收據。完成後按「停止」，不需要建立新 CI 或修改遠端 Repo。新 CI 觸發不在此案例的通過範圍內。

## Step H：異常、逾時、重複與重啟

每項使用新測試綁定；記錄實際前後狀態及收據數，避免測試彼此污染。所有提示均限制為無副作用的一行回覆。不要改系統時間、注入 DOM、直接修改 SQLite 或以真實任務製造故障。

| 案例 | 操作 | 預期與判定 |
|---|---|---|
| H1 錯對話與重複領取 | 桌面核准測試 A 的交接後，先在不同測試對話 B 領取，再在 A 正常領取；依 G1 驗證重複領取。 | B 無交接且不取得 A 的文字或輪次；A 仍可在有效期內取得一次。 |
| H2 未領取逾時 | 核准交接後不領取；等待超過三分鐘，再在原測試對話領取一次。 | 無有效交接；收據不因逾時被刪除，不自動再派發。核對未送出並人工停止；不能重設收據重試。 |
| H3 停止後的舊輪次 | 領取後不送出提示，在桌面按「停止」。此案例只驗證停止後傳輸拒絕，可在原輪次明確輸入測試標記 [AUTO:COMPLETED]，回報一次；不得視為 AI 真實回覆。 | Host 拒絕舊輪次，桌面仍停止，無新收據。若 popup 保留本機輪次，核對後僅清除此測試對話設定。 |
| H4 CONTINUE 取消與復原 | 依 G1 正常送出並等待真實 [AUTO:CONTINUE]（先更改測試提示），回報一次；桌面出現「確認直接續接」時選否。查看待處理回報，再正常退出（選否結束，不點停止），重開同版桌面。 | 取消後不領取新一輪、不複製或送出；重啟顯示未套用回報或待確認提示且不自動恢復；查看待處理回報應仍為 CONTINUE。人工核對後選擇停止，不再送出。 |
| H5 重啟已停止任務 | G1 或 H3 完成後正常退出並重開。 | 不自動監控、領取、開啟對話或送出；收據保留。 |

H3 是刻意的負向協定測試，不需向 ChatGPT 送出任何訊息。H4 的正常退出不同於程序崩潰；24 小時狀態 admission TTL、程序強制中止、資料庫故障及真正重複 report_status 傳輸競爭另列延伸實機案例，已有 fixture 覆蓋不代表實機 PASS。正常 popup 在成功 ACK 後移除輪次，不能藉由重建舊 ID 或直接向 Host 注入報告來假稱真實 Chrome 重複傳輸測試。若這些必要驗收沒有安全的測試方式，保留 BLOCKED，不宣告 M01-T04 完成。

### G–H 驗收紀錄（逐案填寫）

- 固定 Source SHA／Extension 版本／Protocol／macOS、Chrome、Python 版本。
- G0、G1、G2、H1–H5 及延伸案例：PASS / FAIL / BLOCKED / NOT RUN。
- 每案的 CI SHA、Run ID、Attempt（若適用）；以遮蔽的測試對話代號與 turn_id 區分案例。
- popup 與桌面實際訊息、前後收據數及是否出現意外送出或自動恢復。
- 失敗時保留原資料與版本，記錄錯誤後停止；不貼 Token、完整私人對話網址、帳號資訊或私人回覆。

## 後續任務與驗收門檻

依序完成 A–F、G、H。真實回報尚未取得；任何 CI 成功只證明對應 commit 的自動化檢查。只有所有必要實機案例有證據且無未解決阻礙才可標記 M01-T04 完成。文件更新不改變固定驗收 SHA、Extension artifact 或 Host。M01-T05 人工續接回歸另行驗收，不提前合併 PR #1。
