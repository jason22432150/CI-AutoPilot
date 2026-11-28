# CI-AutoPilot

個人用 GitHub Actions 開發續接工具，目標支援 macOS、Windows、Linux。

## MVP
- 指定 GitHub repository、branch、workflow 與 ChatGPT 對話 URL。
- 以 GitHub REST API 輪詢 CI，不需架設伺服器。
- 只在目前 commit 的指定 workflows 全部完成後通知；成功、失敗及其他終止結果均視為完成。
- 網頁模式提供開啟指定對話、複製「繼續下一步」及人工確認；不擷取 ChatGPT 網頁內容或規避服務限制。
- 自動無人值守模式預留官方 Agent 介面，後續整合 Codex。
- AI 狀態標記：CONTINUE、WAIT_CI、HUMAN_REQUIRED、COMPLETED、CONTEXT_LIMIT、BLOCKED。無法辨識時停止。
- 本機設定及狀態；不需要帳號系統、伺服器、資料庫服務或容器。

目前為開發中，尚未完成三平台實機驗收。
