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
printf 'Extension directory: %s\\n' "$EXT_DIR"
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

## 後續任務

- Step F：Extension 載入、Host 註冊及真實 Chrome Protocol v2 hello。
- Step G：桌面 ↔ Chrome 一次性交接、turn_id、AUTO 狀態回報與桌面轉換。
- Step H：失敗、過期、重複回報及重啟復原實機測試。

依序完成 Step A 至 Step F 後才能開始 Step G；Step G 完成後才能進行 Step H。整個 M01-T04 只有在 Step A 至 Step H 全部驗收完成後才能標記完成；不把 hello 成功宣稱為完整 Web 閉環.
