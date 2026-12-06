# CI-AutoPilot Web Companion — Alpha 0.1.4

## 目前功能與安全邊界

Manifest V3 / TypeScript。使用者可在既有 ChatGPT 對話中明確領取桌面一次性交接、載入該 canonical 對話的輪次、手動輸入最終 AUTO 標記，再透過 Native Messaging Protocol v2 回報桌面。Native Host 是獨立安裝於 macOS 使用者帳號的 Python 程式，不包含在 Extension 套件內；Extension 與 Host 必須使用相符版本。

不使用 Content Script、DOM 擷取、Cookie 讀取或自動送出；不會自動判斷 AI 回覆是否完整，也不會自動重送不確定的 Native Messaging 操作。沒有 Service Worker 或背景自動化。host_permissions 限定 chatgpt.com；權限僅包含 storage、clipboardWrite、nativeMessaging，沒有 scripting 或全站 tabs 權限。對話網址、續接文字及每個對話的 turn_id 保存在 chrome.storage.local，不同步，不應填入敏感資訊。不支援無痕模式。

## 安裝

請依照 [macOS Native Messaging 實機驗收指南](../docs/MACOS-NATIVE-ACCEPTANCE.md) 安裝相符版本。M01-T04 基準為 Commit `f1ad38f3d0db2b5b48ed0f443e16c3218e1e6d57`、Extension 0.1.4、Cross-platform CI #88 的 `CI-AutoPilot-chrome-extension` artifact。下載後解壓至固定且不移動的目錄，再以 Chrome `chrome://extensions` 的「載入未封裝項目」載入含 `manifest.json` 的目錄。Native Host 必須從同一 Commit 的原始碼註冊，且使用 Extension 顯示的實際 ID。僅載入自己信任的專案產物；不停用瀏覽器安全防護。尚未發布至 Chrome Web Store。

## 使用

在既有 ChatGPT 對話點擴充功能，可按「使用目前對話」或貼入網址，填入續接文字後儲存。點「複製續接文字並開啟對話」將複製文字並切換唯一相符分頁；若無相符分頁則開啟指定網址。使用者自行核對、貼上及送出。相同網址的多分頁或選定分頁變更時拒絕切換；若剪貼簿已更新，不自動重試。只接受 https://chatgpt.com/c/... 或 https://chatgpt.com/g/.../c/...。不讀取私人對話內容。

## 開發

在本目錄執行 npm install --ignore-scripts：安裝固定版本 TypeScript 編譯器（無執行期套件）。npm test：編譯到 dist 並執行 Node 模擬 Chrome API 測試，不連線 ChatGPT。npm run build：重新產生 dist，供未封裝安裝。

## 目前限制與後續工作

macOS source-mode Native Messaging Host 已與 Extension 整合，提供一次性交接及人工 AUTO 狀態回報。Windows／Linux 的 Host 註冊與實機驗收尚未完成。完整 Web 閉環仍缺少受支援且經授權的既有對話提示詞送出介面，以及可靠的 AI 完整回覆訊號；不得以 DOM 擷取、Cookie 讀取或獨立對話替代。後續技術研究見 [Web-first roadmap](../docs/WEB-FIRST.md) 與 [整合候選評估](../docs/INTEGRATION-CANDIDATES.md)。本地 Agent 維持暫緩。

## Phase 2（歷史：Protocol v1 原型）

早期版本僅實作 Python Native Messaging host 與 TypeScript hello 握手，當時尚未註冊 Chrome，也沒有桌面交接或狀態回報。此段為歷史背景；目前版本已使用 Protocol v2，提供一次性交接及 turn_id 關聯的人工 AUTO 狀態回報。詳見 [目前通訊規格](../docs/NATIVE-MESSAGING.md) 與 [macOS 實機驗收指南](../docs/MACOS-NATIVE-ACCEPTANCE.md)。

## Phase 3（歷史：macOS Host 註冊與握手，0.1.1）

0.1.1 首次新增「複製 Extension ID」與「測試本機 Host」。目前 0.1.4 必須依照下方 Protocol v2 指南使用同一版本的 Extension 與 Host。以下命令格式保留供歷史安裝說明參考；新安裝請優先依照 [macOS 實機驗收指南](../docs/MACOS-NATIVE-ACCEPTANCE.md)。

`python3 native_install.py install --extension-id YOUR_EXTENSION_ID`

將 YOUR_EXTENSION_ID 換成擴充功能複製的 32 字元 ID。此命令只在目前 macOS 帳號註冊 Chrome Host、建立固定本機 launcher 及 host 程式，不需要 sudo，不操作 ChatGPT、不安裝 Agent。接著點「測試本機 Host」。若失敗，確認 ID、來源版本與 Python 路徑；不要停用 Chrome 安全設定。卸載使用 `python3 native_install.py uninstall --extension-id YOUR_EXTENSION_ID`，只移除相符的本專案 Host。安裝使用當前 Python 的絕對路徑，請勿刪除或移動該 Python；暫不支援 Windows/Linux 註冊或 frozen App 內建 host。舊版 Alpha 1 的無 Native Messaging 說明適用於原版。此階段仍須實際 Chrome 驗收，僅 hello，沒有桌面任務交換。

## Phase 4（桌面一次性交接，0.1.2）

macOS 桌面 App 在 CI 就緒後可選「交給 Chrome（一次性）」。重新驗證 CI 後，與原續接收據同一 SQLite 交易建立指定對話交接，3 分鐘內有效。Chrome 填入相同對話網址，再點「領取桌面交接」，只填入擴充功能自己的欄位，核對後再點複製並開啟、手動送出。已領取或逾時不自動重試，停止任務撤銷尚未領取資料。若先前已註冊 Phase 3 Host，先用同一 ID 解除註冊，再從本 Commit 來源重新註冊（見 Phase 3 命令）。不讀取 AI 回覆，不執行任意命令，不自動送出；尚待實機整合驗收。

## Phase 5（狀態回報，0.1.3 歷史版本；目前 0.1.4 / Protocol v2）

領取桌面交接時一併取得 `turn_id`。使用者在 ChatGPT 完成回覆後，將最終一行 `[AUTO:…]` 貼入擴充功能，點「回報狀態至桌面」。Host 只接受相符對話與 turn 的一次性回報；桌面套用既有 CONTINUE／WAIT_CI／停止邏輯。未知標記會讓桌面安全停止。仍不自動送出、不擷取網頁。更新前先停止所有監控並確認沒有尚未完成的交接，再使用相符新版來源解除註冊及重新安裝 Native Host。新版解除註冊接受完整相符的目前格式與已知 0.1.1／0.1.2 manifest；不接受其他描述、路徑、origin 或額外檔案，不覆寫既有註冊。解除註冊只移除 Host 註冊與私有 Host 檔案，不會刪除桌面設定或 SQLite 紀錄；若失敗，保留現有檔案並停止升級。若新版安裝失敗，可從已備份的原版本來源重新註冊相同 Extension ID，不停用安全防護。實機升級仍待驗收。Apps SDK／MCP 送出路徑見 [INTEGRATION-CANDIDATES.md](../docs/INTEGRATION-CANDIDATES.md)。

### 多對話輪次隔離（M01-T02-R02）

各完整 canonical 對話網址分別保存 turn_id；設定仍保存最近一次使用的網址及續接文字。重新開啟 popup 或手動改網址後，先點「載入此對話輪次」；「使用目前對話」亦會載入該對話的輪次。核對指定對話最新完整回覆後才填 marker。更換網址、重新載入、領取新輪次或回報後清空舊 marker。清除僅影響目前對話及相符的最近使用設定，不會清除其他對話或桌面紀錄。舊 activeTurn 僅在其相符對話明確載入時遷移；中斷時優先保留新版紀錄。跨 popup 使用 extension-origin Web Locks 排他操作；若鎖不可用或已有操作，不自動排隊或重試，請回桌面核對。此機制未新增權限，仍需真實 Chrome 驗收。瀏覽器關閉或 Native ACK 遺失不保證 Host 取消，請勿重複送出。

### Protocol v2（M01-T02-R06，Extension 0.1.4）

本版 Host 與 Extension 必須配對更新；舊協定 v1 不相容。更新前先停止監控、處理待確認交接、備份原版本來源。使用既有安全解除註冊與重新安裝流程，不覆寫現有 Host。每次領取／回報前重新驗證 hello 的版本、ID、Host 名稱與完整能力；驗證失敗不送出該操作。操作本身亦要求 v2，避免兩次 one-shot 呼叫間換成舊版 Host。操作已送出但 ACK 遺失仍是不確定狀態，不自動重試。未新增權限，不改變資料庫格式。仍須實際 Chrome 測試。
