# 開發進度
日期：2026-12-06。規劃基準 M00-T01-R01：文件記錄，不修改執行程式碼。此準備工作不列入 60 項開發驗收。核心路線 2/60 完成各自定義的驗收（非既有產品完成度）；M01-T01 審查及 M01-T02 fixture 驗收已完成。新增選配 M08-T07：0/1，尚未開始。
## 基準
- main: 524052ec323b68e9f469c9dffeea09cd39b79df3，Cross-platform CI #60 / 46254186030 / attempt 1 / success；Desktop packages #46 / 46254186002 / attempt 1 / success。
- PR #1 feat/native-status-report: 9eac166eb001d99debb7f6362a368d4aed5d7847，未合併；Cross-platform CI #61 / 46260037303 / push / attempt 1 / success，#62 / 46260367989 / pull_request / attempt 1 / success。
- 上述均為既有 CI，不是新文件 commit 的 CI。PR commit 無五平台打包及真實 Chrome 驗收證據。
- 既有 macOS 31 項跨版本操作檢查通過（含重複）；不代表全自動化或所有平台已驗收。
## M01-T01 初步靜態審查
固定 PR head SHA。已閱讀 ledger.py、native_host.py、desktop.py 相關方法、Chrome popup.ts、test_status_report.py。確認既有交易、狀態回報、原點檢查與一次性輪次等基本設計存在；非完整安全稽核，未執行測試。
- 發現 A：popup.ts 26、103–114、119–141，chrome.storage.local 僅一個 activeTurn；領取第二個對話會覆蓋第一個輪次，第一個無法在擴充功能正常回報。應改為每 canonical conversation 獨立記錄，驗證兩個對話及清除行為。人工桌面回填仍為備援。
- 發現 B：desktop.py 806–818 對資料庫例外直接 return；需驗證持續失敗的可見狀態及安全暫停。ledger.py 129–147 先刪 inbox，desktop.py 其後套用狀態，需測試兩步中斷及人工復原，禁止自動重播。這是待驗證風險，不是已實機重現的錯誤。
- 限制：使用者手動輸入 marker 並不證明遠端回覆完整；PR 保留人工路線，不可宣稱已完成自動回覆偵測。實機驗收尚未完成。
## 2026-12-06 M01-T01-R01
- M00-T01-R01（準備工作）文件 CI 驗證完成：SHA 6ac16e2c4c44458ad46b171886a44b4f74e94c81，Cross-platform CI #63 / 47632478710 / push / attempt 1 / success 3/3；#64 / 47632519505 / pull_request #2 / attempt 1 / success 3/3。PR #2 仍未合併。
- M01-T01 靜態審查詳見 [PR-1-REVIEW.md](PR-1-REVIEW.md)，記錄 5 項問題/測試缺口；未執行新測試或修改程式。PR #1 不建議目前合併。
- 本次報告 commit CI 待確認，不沿用 #63/#64 作為新 commit 驗證。
## 2026-12-06 M00-T02-R01 — 新增廣告顯示控制需求
- M01-T01-R01（3dcf03c58f095d82aa5f2abc2ed50add91bdd6c9）：Cross-platform CI #65 / 47634636988 / push / attempt 1 / success、#66 / 47634640112 / PR #2 / attempt 1 / success，兩者三平台 3/3，審查完成。
- PR #1 M01-T02-R01（5c143338276f56ba3d7764b2ece938f3f82fdc53）：Cross-platform CI #67 / 47635124385 / push / attempt 1 / success、#68 / 47635128897 / PR #1 / attempt 1 / success，兩者三平台 3/3。Native Host 歷史 manifest 相容修正及後端隔離測試已通過 CI，實機未驗收；M01-T02 尚未全部完成。
- 使用者要求新增 Block ChatGPT Ads，記入 M08-T07 選配；僅文件，不新增權限或程式。核心 60 項維持不變，選配另計。技術方式尚待驗證，新增文件 commit CI 待查。
## 2026-12-07 — M01 證據同步
- PR #2 M00-T02-R01 SHA 31182892647d6229a5beffa5df220569b8a97e76：Cross-platform CI #69 / 47635417989 / push、#70 / 47635421704 / pull_request，均 success；本次查詢未返回 attempt。
- M01-T02-R09 SHA 5fad8357d5b6dd5c214df627da3e1067747d670a：#85 / 47656682263 / push、#86 / 47656688285 / PR #1，均 success；依 [Native Messaging closeout](https://github.com/jason22432150/CI-AutoPilot/blob/5fad8357d5b6dd5c214df627da3e1067747d670a/docs/NATIVE-MESSAGING.md) 的 fixture 驗收證據計入 M01-T02 完成，非實機驗收。
- M01-T04-R12 SHA 67b9b2ab3be8f4ceade4817a5bfc284bb556586b：#111 / 47676796088 / push、#112 / 47676801804 / PR #1，兩筆三平台 3/3 success；本次查詢未返回 attempt。固定版本 A–H 驗收文件已補齊，仍未收到真實 Chrome 握手或雙向交接結果。PR #1 未合併。M01-T03、T04、T05 尚不計入完成。
- M01：2/5（40%）；核心全路線 2/60（3.33%）；選配 0/1。按任務驗收計數，非工作量或現有產品功能比例。

## M02-T01-R01 — Superpower ChatGPT 公開文件研究（平行進行）
日期 2026-12-07。依 TASKS.md 允許文件研究平行進行；不跳過 M01，不新增權限、相依或自動化 adapter。本次僅閱讀產品公開說明與更新紀錄，未安裝第三方擴充功能、未操作其真實帳號、未取得內部程式碼或送出/完成介面證據。

| 公開功能與來源 | CI-AutoPilot 對應 | 設計與驗收要求 |
|---|---|---|
| [Message Queue](https://spchatgpt.com/features/message-queue/) 與 [操作教學](https://spchatgpt.com/tutorials/how-to-queue-prompts-in-chatgpt/)：暫存後續提示、排序、編輯、刪除、暫停及恢復 | M03-T01–T07 | 各專案獨立持久化佇列；僅待執行項可變更；暫停不刪除；恢復前重驗綁定、CI 與未確認輪次；先用模擬 adapter |
| [Prompt Chains](https://spchatgpt.com/features/prompt-chains/)：多步提示工作流程 | M07-T01–T06 | 固定版本的步驟、條件及有限循環；只有可靠完成訊號和相符 AUTO 才可前進；保留人工審查 |
| [Prompt Manager](https://spchatgpt.com/features/prompt-manager/) 與 [功能目錄](https://spchatgpt.com/features/)：提示範本與指示設定檔 | M06-T01–T06 | 本機版本化提示詞、專案隔離、白名單變數、預覽；不擅自修改 ChatGPT 帳戶指示 |
| [回覆完成提醒教學](https://spchatgpt.com/tutorials/how-to-get-alerted-when-chatgpt-finishes-responding/) | M04、M08 | 只依已驗證來源提供狀態與通知；UI 提醒不構成完整回覆或授權證據 |
| [功能目錄](https://spchatgpt.com/features/) 的整理、註記及匯出 | M09 | 從本機已確認的任務、SHA、CI 與決策形成交接摘要；不自動抓取歷史對話 |
| [既有選配 M08-T07](ROADMAP.md) | M08-T07 | 保留原核准路線及驗收限制，不提前實作 |

### 可靠性證據與追加驗收重點（不新增任務編號）
[官方 Release Notes](https://spchatgpt.com/release-notes/) 8.3.8（2026-09-16）記載分頁切換、完成識別與重複提示的修正；8.4.1（2026-09-26）記載關閉 queue 時保留已排入訊息，以及鏈式提示恢復改善。這是第三方廠商發布紀錄，不是對其內部演算法、目前穩定性或授權性的獨立驗證。依既有 M03-T05/T06、M04-T03/T06、M05-T07、M07-T06 納入：
1. 暫停保留未派發項目，恢復必須重新核對；不確定送出不得自動再送。
2. 切換分頁或專案、延遲/重複回報，不得推進別的輪次。
3. 模擬長回覆、工具等待、中途取消與斷線，不能以 ACK 或畫面靜止視為完成。
4. 重啟不自動重新派發 in-flight；先人工核對，保留收據。
5. 佇列關閉及鏈式工作流程取消只阻止新派發，不宣稱已取消遠端工作。

### 後續正常產品操作驗收（尚未執行）
如有使用者授權及獨立測試瀏覽器環境，可用無副作用提示詞，透過產品正常 UI 確認佇列編輯、排序、暫停、恢復和切換對話隔離；觀察未確認項目如何呈現。不得使用正式工作對話、直接修改產品狀態或探查未公開介面。未取得操作證據前 M02-T01 僅「文件研究完成／等待測試」，不計入 60 項完成。第三方功能存在不能證明 OpenAI 支援相同整合方式。

## 下一步
- M01-T04：等待固定版本 macOS Chrome A–H 實機驗收；M01-T03 合併審查與 M01-T05 人工續接回歸仍保留。
- M02-T01-R01：本次文件 commit CI 待確認；M02-T02 可先查閱官方 MCP Events 文件，實際啟用與送出／完成能力驗證仍需符合既有技術關卡。M03 開發依既有相依；不直接啟用無人值守模式。
