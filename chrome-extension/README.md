# CI-AutoPilot Web Companion — Alpha 1

Manifest V3 / TypeScript，僅提供使用者確認的既有 ChatGPT 對話切換及剪貼簿續接。沒有 Content Script、網頁擷取、自動送出、Cookie 讀取、主動網路請求、Service Worker 或 Native Messaging host。host_permissions 限定 chatgpt.com，供 Chrome tabs API 查詢相符分頁 URL；不申請 scripting 或 tabs（全站網址）權限。對話網址與續接文字以 chrome.storage.local 保存，不同步，不應填入敏感資訊；清除設定可移除兩者。不支援無痕模式。

## 安裝

從 GitHub Actions 的 Cross-platform CI 成功執行紀錄下載 CI-AutoPilot-chrome-extension artifact，解壓至固定目錄。開啟 Chrome 的 chrome://extensions，啟用開發人員模式，點「載入未封裝項目」，選擇含 manifest.json 的目錄。僅載入自己信任的專案產物；不停用瀏覽器安全防護。尚未發布至 Chrome Web Store。

## 使用

在既有 ChatGPT 對話點擴充功能，可按「使用目前對話」或貼入網址，填入續接文字後儲存。點「複製續接文字並開啟對話」將複製文字並切換唯一相符分頁；若無相符分頁則開啟指定網址。使用者自行核對、貼上及送出。相同網址的多分頁或選定分頁變更時拒絕切換；若剪貼簿已更新，不自動重試。只接受 https://chatgpt.com/c/... 或 https://chatgpt.com/g/.../c/...。不讀取私人對話內容。

## 開發

在本目錄執行 npm install --ignore-scripts：安裝固定版本 TypeScript 編譯器（無執行期套件）。npm test：編譯到 dist 並執行 Node 模擬 Chrome API 測試，不連線 ChatGPT。npm run build：重新產生 dist，供未封裝安裝。

## 下一階段

桌面 Native Messaging host 與 Service Worker 尚未整合。需先設計指定 extension ID 配對、限長及版本化訊息協定、使用者確認與事件收據；不擷取回覆或繞過服務限制。完整 Web 閉環仍須符合 docs/WEB-FIRST.md 的整合條件。本地 Agent 維持暫緩。

## Phase 2 通訊協定（原型）

新增 Python Native Messaging host 與 TypeScript 握手驗證；僅支援 hello，尚未註冊至 Chrome、未申請 nativeMessaging 權限、未接桌面任務。詳見 [通訊規格](../docs/NATIVE-MESSAGING.md)。
