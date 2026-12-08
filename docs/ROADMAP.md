# CI-AutoPilot Web-first 擴充路線
日期：2026-12-06。基於既有 [WEB-FIRST.md](WEB-FIRST.md)，不覆寫其限制；採用本文件的規劃記錄不代表批准未驗證的自動化技術或重大架構變更。

## 目標及範圍
既有 ChatGPT 專案對話中的 CI 驅動續接；參考 Superpower ChatGPT 的公開產品功能：Message Queue、回覆完成通知、續接、暫停/恢復、Prompt Chains、Instruction Profiles、Prompt Manager、通知、摘要與交接。獨立實作，不複製專有程式碼，不以獨立 Codex Session 取代既有對話。Codex 功能保留且暫緩。

保留 Python 3.12、Tkinter、SQLite、TypeScript、MV3、Native Messaging、GitHub Actions、PyInstaller。桌面負責 CI、調度、持久化、安全控制；瀏覽器負責現有人工交接；任何新 ChatGPT adapter 必須驗證授權介面與完成證據。不得讀取 Cookie、憑證或未授權擷取輸出、規避服務限制。不得把 GitHub token 給擴充功能。無外部服務是現行基準；新服務/模式/對話須同意。

## 路線
| 階段 | 內容 | 子任務 | 建議版本 |
|---|---|---:|---|
| M01 | 既有功能收尾與驗收 | 5 | 0.1.x Alpha |
| M02 | ChatGPT 整合技術驗證 | 6 | 0.2.x Alpha |
| M03 | 智慧訊息佇列 | 7 | 0.3.x Alpha |
| M04 | AI 回覆與執行狀態 | 6 | 0.3.x Alpha |
| M05 | CI 自動開發閉環 | 8 | 0.4.x Alpha |
| M06 | 提示詞與指示設定檔 | 6 | 0.5.x Alpha |
| M07 | 智慧提示詞鏈 | 6 | 0.6.x Alpha |
| M08 | 智慧通知與控制中心 | 6 | 0.7.x Alpha |
| M09 | 自動摘要與開發交接 | 5 | 0.8.x Alpha |
| M10 | 安全相容性及正式驗收 | 5 | 0.9.x Beta |
v1.0.0 需完成正式驗收。版本僅提案，不代表發布。任務細節：[TASKS.md](TASKS.md)，進度：[PROGRESS.md](PROGRESS.md)。

## 技術關卡
M02 優先驗證 MCP Events、MCP Tools、MCP Apps UI 的官方文件、帳戶/模式支援、指定既有對話與回覆完整性。上述僅候選，不能推定一般 Chat 對話可使用、MCP event 等同回覆完成，或接受 ACK 就能續接。不符需求時保留人工確認模式，標記阻礙，不用獨立 session 假裝達成。
M03 可在模擬 adapter 上開發，M04/M05 不得在 M02 無可靠送出與完成證據時開啟無人值守。M05 優先交付，不先投入無關 UI。
## 安全與調度
沿用 50 輪、連續 5 次非成功、30 秒輪詢的現行預設。並行 2 個、AI 等待 60 分鐘只是提議，未視為正式採用或已實作。每個對話最多一個 in-flight turn。原子領取及持久化；未知、過期、取消、權限/額度及不確定操作安全停止，不自動重播。CI success 不等於功能驗收。必要 workflow 的 skipped/neutral 不得視為成功驗收；與既有連敗計數語意分開處理，不擅改舊預設。
AUTO：CONTINUE、WAIT_CI、HUMAN_REQUIRED、COMPLETED、CONTEXT_LIMIT、BLOCKED、未知停止。必要 CI 以 SHA、workflow、branch、event、run ID、run number、attempt 核對。停止僅保證本機不新派發，不聲稱取消遠端動作。
## 開發規範
Commit title: [Mxx-Txx-Rxx] type: description，同任務修訂增加 R。必要 CI 必須與本次 SHA 對應，實機測試另記。進度按 TASKS.md 的驗收計算。既有文件保留，後續在相關任務新增具體設計，不先建立空泛模組。

## 選配功能：Block ChatGPT Ads（M08-T07）
使用者於 2026-12-06 新增需求，參考 Superpower ChatGPT 的公開功能 https://spchatgpt.com/features/block-chatgpt-ads/ 。目標是降低 ChatGPT 網頁工作介面的廣告干擾；優先整合官方廣告控制入口及說明，評估僅針對明確標示的 sponsored 卡片進行可逆、本機、使用者選擇的顯示控制。候選實作須先確認適用服務條款、可靠識別方式及 Chrome 權限影響，不複製第三方原始碼，不攔截服務請求、偽造廣告互動、改變方案/額度、隱藏必要通知或規避服務限制。預設關閉；不影響 CI、AUTO、回覆完成判斷或桌面控制，未知版型不處理。若無可靠或適用的實作方式，僅保留官方控制入口並記錄阻礙，不宣稱封鎖已完成。既有無 content script / scripting 的權限基準不在此文件 commit 變更；任何新增權限與頁面整合須另行評估與核准。參考官方說明：https://help.openai.com/zh-hant/articles/20001047-ads-in-chatgpt ；Chrome：https://developer.chrome.com/docs/extensions/reference/manifest/content-scripts 。不搶占 M01–M05 核心關鍵路徑，依 M08 階段處理；原 60 項核心驗收不重新編號，另計 1 項選配。