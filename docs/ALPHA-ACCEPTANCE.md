# v0.1.0 Alpha 驗收清單（macOS 部分實機驗收）

## 測試版定位

本版本為個人使用的開發預覽，提供 GitHub Actions 監控、人工確認的 ChatGPT Web 續接及實驗性獨立 Codex Agent。**不支援現有 ChatGPT 網頁對話全自動發送或回覆擷取。**

## 下載及啟動

選擇最新成功 Desktop packages 的相符架構 artifact，解壓外層 ZIP 與內部封裝。保留完整資料夾。macOS 為 .app，Windows 為 exe 加依賴資料夾，Linux 為 ELF 加依賴資料夾。SHA-256 用於下載完整性，不代表簽章。

- macOS / Linux：`shasum -a 256 <archive>` 計算封裝雜湊，與同名 .sha256 檔比對。
- Windows PowerShell：`Get-FileHash -Algorithm SHA256 <archive>` 計算封裝雜湊，與校驗檔比對。
- `gh auth status` 檢查 GitHub CLI 登入，不修改 repository；若未登入，`gh auth login` 啟動官方登入。
- Agent 模式另需 `codex --version` 檢查原生 CLI 是否可執行；`codex` 進入官方 CLI 並依其提示登入、建立或恢復獨立 Session。不得以 ChatGPT 網頁 UUID 替代。

macOS 尚未 Developer ID notarization、Windows 尚未 Authenticode 簽章；不要停用系統安全防護。若被阻擋，記錄提示並停止驗收。

## 驗收項目

- [ ] 五平台封裝成功、SHA-256 相符。
- [ ] 啟動視窗、圖示、繁體中文及多專案分頁正常。
- [ ] 使用測試 repository，選擇 branch / workflow，觀察 CI 成功與失敗。
- [ ] CI 未全部完成時不通知，完成後只通知一次；重跑 attempt 可重新觸發。
- [ ] 網頁模式按鈕只複製並開啟指定對話，人工送出；人工輸入停止標記後確實停止。
- [ ] 重開程式保留設定及收據，不自動執行、不重播已領取事件。
- [ ] 最小化時持續監控，關閉前有確認，停止後不再輪詢。
- [ ] 桌面通知在允許通知的環境下正常。
- [ ] Codex Agent 使用獨立測試工作區、唯讀 sandbox、1 輪上限，人工確認啟動；成功取得結果或安全停止。
- [ ] Agent 取消及逾時後確認工作區、Session 與子程序狀態。
- [ ] 達輪數或連敗上限後停止。
- [ ] macOS、Windows、Linux 各自記錄 OS、架構、Commit、測試項目及 PASS/FAIL。

CI 的 mock/GUI/離線 smoke test 不替代上述真實帳號與實機測試。未通過不得宣稱正式穩定版。

## macOS 實機驗收紀錄（2026-11-29，使用者截圖）

- 已觀察：App 啟動、圖示與繁體中文、多專案分頁、GitHub HTTPS、取得分支與 Workflow ID、CI 2/2 完成、WinkTerm 指定開發分支的 CI 1/1 完成以及新 Commit 0/1 尚未完成的狀態變化。
- 尚未證實：新按鈕停用樣式、通知只出現一次、實際 ChatGPT 貼上送出及 AI 狀態回填、重啟恢復、Agent 真實執行、其他平台實機。截圖沒有版本號，不將此紀錄當成最新 Commit 全項驗收。
- 使用者的私人 ChatGPT 對話網址不記入公開 repository。

## macOS 原生選單列實機驗收（2026-11-29，使用者回報）

- 測試版本：`ca1d309296c2ead9e35360a61457dadd79bc15ee`；[一般 CI](https://github.com/jason22432150/CI-AutoPilot/actions/runs/46234729826) 3/3、[五平台打包](https://github.com/jason22432150/CI-AutoPilot/actions/runs/46234729814) 5/5。
- 使用者回報八項全部通過，非 CI 模擬結果。

| 項目 | 結果 |
|---|---|
| 標題列顯示 ca1d309 | PASS |
| 原本專案設定仍存在 | PASS |
| 點擊啟用選單列 | PASS |
| macOS Menu Bar 出現 CI | PASS |
| 最小化主視窗 | PASS |
| 從 Menu Bar 恢復主視窗 | PASS |
| 開始監控測試專案後選單列數字更新 | PASS |
| 從 Menu Bar 停止全部監控 | PASS |

驗收範圍僅限上述操作。未驗證選單列結束程式、通知去重、CI 失敗／重跑 attempt、完整 Web 人工送出及 marker 回填、Codex 真實執行、自動更新替換或 Windows/Linux 實機。不將這次驗收視為全部 Alpha 功能通過。

## 下一階段：核心續接驗收

優先使用可獨立測試的對話及已完成 CI 的測試專案（不修改正式開發工作區）。選擇分支及 Workflow、確認 CI 就緒後按「複製繼續並開啟對話」，核對剪貼簿與指定對話；自行送出測試文字並人工回填最後一行停止 marker，確認停止。重新開啟 App 核對設定與續接收據保留、未自動啟動。這是人工確認流程，不是網頁全自動續接。實驗性 Codex 模式另使用獨立 Session 與唯讀測試工作區驗收，不可將網頁對話 UUID 當 Codex Session。
