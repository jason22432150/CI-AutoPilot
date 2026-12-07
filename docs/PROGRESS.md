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

## M02-T02-R01 — MCP Events 官方介面可行性（2026-12-07）

M02-T01-R01 SHA 5122f2e58c596c8c84ab13aa24c7142e1ac68896：Cross-platform CI #113 / 47678163853 / push、#114 / 47678168608 / PR #2，均三平台 3/3 success；此次查詢未提供 attempt。M02-T01 的第三方正常產品操作仍未驗收。

### 官方文件證據

- [MCP Events](https://developers.openai.com/plugins/build/mcp-events)：自訂 MCP plugin 可公開事件目錄、接收訂閱與取消訂閱，向驗證過的 HTTPS callback 傳送簽署事件。官方測試流程使用 Work 或 dot；事件可批次處理、非同步執行。HTTP 2xx 僅是事件接收確認。
- [ChatGPT Work and Codex](https://help.openai.com/en/articles/20001275-chatgpt-work-and-codex)：符合資格的付費方案可用事件觸發 Work 任務，GitHub 公開列出的例子是 PR 活動，不等同指定 Actions workflow 完成；任務受連線、權限及核准限制。
- [Add custom MCP server](https://developers.openai.com/api/docs/guides/custom-mcp-server)：可透過 custom MCP plugin 連接遠端 MCP 或 Secure MCP Tunnel；實際帳號可用性、安裝與權限仍須驗證。

| 需求 | 官方文件判定 |
|---|---|
| 自訂 CI 完成事件 | 有通用事件協定，可設計候選 ci.completed；尚未實作或實測 |
| 觸發 AI 工作 | Work／dot 有文件支持；須先由使用者訂閱 |
| 觸發指定既有一般 Chat 對話 | 文件未建立可由外部指定任意 conversation URL/ID 的契約；未證實 |
| 保留原專案、工具及完整上下文 | Work 可在專案使用，但未證實事件執行會附加到原指定 Chat thread |
| 一次 CI 對應一次 AI 回合 | 未證實；非同步及 batching 意味著不可將事件與回合直接畫等號 |
| AI 完整回覆／最終 AUTO | 事件送達 ACK 不證明完成；尚缺獨立、可靠且與指定輪次關聯的終止證據 |
| 本機無外部服務 | MCP plugin 連線與訂閱需額外整合；不自動引入新服務、tunnel 或 Work 模式 |

### 候選隔離驗收設計（尚未執行）

若日後獲准使用獨立測試 plugin，事件僅描述已驗證的 CI 事實：binding_id、repo、branch、head_sha、workflow_id、run_id、run_number、run_attempt、conclusion、occurred_at；多 workflow 使用完整已核對的集合。event_id 由固定綁定與 CI 事件集合建立穩定去重識別，不包含憑證、私人對話內容、提示指令或任意命令。先完成 fixture，不接正式帳號。事件接收與回合完成使用不同狀態；若無可靠的對話／輪次關聯則人工停止。

依官方協定測試 discovery、授權訂閱、callback 驗證、簽署投遞、更新／到期、取消、篩選、重複／亂序、重啟與撤權。遵守回呼目的地安全驗證、HTTPS、簽章及有界重試；不記錄 signing secret，不把 GitHub token 交給瀏覽器或 plugin。事件送達不觸發本機自動續接；測試批次／重複投遞不能造成重複操作。驗證應先使用固定無副作用事件及測試對話，記錄實際執行模式、對話識別、是否產生獨立 task/chat，以及完成訊號證據。若平台沒有相符介面，不使用 DOM、未公開端點或 Cookie 替代。

### 決策與阻礙

MCP Events 有正式文件支持的事件觸發能力，值得保留為候選，但不能據此宣告既有 Web 對話全自動化可行。M02-T02 文件研究完成；實際指定對話、事件與回合關聯尚未驗證，標示遇到阻礙，不計入完成。未建立 MCP server、plugin、排程、外部連線或實際訂閱。變更既有 Chat／Work 模式、引入外部服務或建立測試訂閱，需使用者另行同意。既有 Native Messaging 人工路線維持不變。

## M02-T03-R01 — MCP Tools 狀態回報契約（2026-12-07）

M02-T02-R01 SHA 360b4f0e83e732db0850f548f3446c8a112ab516：Cross-platform CI #115 / 47680383409 / push、#116 / 47680387119 / PR #2，兩筆各三平台 3/3 success；本次查詢未返回 attempt。M02-T02 的指定既有對話事件觸發仍未驗證。

### 官方文件及限制
- [Build an MCP server](https://developers.openai.com/plugins/build/mcp-server)、[Authentication](https://developers.openai.com/plugins/build/auth)：工具可接受結構化輸入、傳回有 schema 的結果；讀取私人資料或寫入操作須驗證身分及逐請求授權，不能信任模型代替權限判斷。受保護工具採符合 MCP 規格的 OAuth 2.1。
- [Plugin reference](https://developers.openai.com/plugins/reference)：operation metadata 可提供匿名化 openai/subject、openai/session（對話關聯）及 openai/organization；session 並非 chatgpt.com URL/ID 的公開轉換契約，也非 OAuth 授權或終止訊號。不得以模型自行填寫的 session 或 URL 冒充平台 metadata。缺少必要關聯時停止。
- [Connecting custom MCP servers](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)：目前文件的 FAQ 將完整 MCP 能力列為 Business、Enterprise/Edu，Pro 的自訂 MCP 連線限讀取/擷取；未建立 Plus 個人帳戶可使用自訂 MCP 寫入工具的證據。新 Plugins 流程及舊 Apps 權限可能不同，實際方案與帳號須驗證，不自動升級方案。官方測試流程從新對話開始，不證明已存在專案對話能取得該工具。私人網路可評估 Secure MCP Tunnel，不能直接讓雲端 ChatGPT 連本機 localhost。
- [Managing app permissions](https://help.openai.com/en/articles/20001495-managing-app-permissions-in-chatgpt)：寫入可需確認、遭拒或受帳號限制。不得偽裝成 read-only tool 來避免核准。
- [Connect and test](https://developers.openai.com/plugins/deploy/connect-chatgpt)：先用 Inspector 驗證 schema、授權、錯誤及確認，再於 ChatGPT 執行實際測試。API Playground 成功不能替代指定既有 Chat 對話驗證。

### 候選最小契約（提案，非已實作）
工具 report_ci_status_v1：只允許提交指定輪次的候選報告，不執行 Git 操作、shell 指令或下一輪訊息。readOnlyHint=false；僅新增不可覆寫的候選紀錄時 destructiveHint=false、openWorldHint=false；只有證明相同請求無額外副作用後才宣告 idempotentHint=true。保留平台核准及使用者停止控制。

輸入欄位：
- binding_id：本機核准的不可猜測綁定識別；不直接傳私人對話網址。
- turn_id：本機發放的既有 32 位 hex 輪次識別。
- task_id：符合已知專案任務與修訂（例如 M02-T03-R01），不可由工具改變任務綁定。
- event_id：與發放輪次時的 CI 事件集合關聯；直接續接使用本機發放的獨立關聯識別，不虛構新 CI。
- auto_status：只接受 CONTINUE、WAIT_CI、HUMAN_REQUIRED、COMPLETED、CONTEXT_LIMIT、BLOCKED；未知或缺值不觸發下一步。
- 不接收 GitHub Token、瀏覽器 Cookie、任意 URL、命令、整段 AI 回覆或任意檔案路徑。嚴格 schema、additionalProperties=false、有界長度、拒絕非預期型別。

報告後端核對有效 OAuth principal、授權的 binding、使用者配對且可驗證來源的匿名化 session、待確認輪次、到期與停止狀態、task_id 及 event_id。CI 的實際 SHA、Run ID、Run Number、Attempt、Workflow、Branch、Event 仍由本機獨立核對，不接受模型提供的值當證據。配對方式尚待實測；不得在首次收到未知 session 時自動綁定。工具應回傳有限 structuredContent（accepted、reason_code、receipt_id、confirmation_required），不透露其他綁定是否存在或憑證；ACK 必須在持久化成功後才返回。相同內容重送回傳既有收據但不增加副作用；同一輪次的衝突報告保留原候選、停止派發並需人工核對。未授權、過期、撤權、停止或錯誤輪次拒絕寫入，不自動重試。停用及撤權後不得派發；後端不公開本機資料庫路徑。

### 關鍵狀態區分
現有 Native Messaging 是使用者已核對完整回覆後手動回報；MCP 模型工具可能在回覆生成中呼叫，之後仍可呼叫其他工具或繼續生成。因此不能直接把 MCP accepted 映射為目前 status_inbox 的可套用 AUTO。候選報告應先存在隔離、持久化的 pending_confirmation 狀態，不能被現有桌面輪詢直接消費；只有另有可信完整回覆證據，或使用者明確核對並確認後，才允許經現有 turn_id 交易及 budget/stop 機制轉移。此為未來設計，不更改現有 ledger schema。模型自稱已完成、工具 ACK、OAuth 成功及 openai/session 均不是終止證據。沒有可靠證據時 fail-closed，保留人工模式。

### 驗收計畫（尚未執行）
1. 離線 fixture：合法候選、schema 拒絕、缺少或錯誤 OAuth/session/binding/turn/event/task、逾時、撤權、跨專案、停止、重複及競爭報告、SQLite 寫入失敗、重啟、ACK 遺失。核對沒有新 CI 收據、剪貼簿操作或自動送出；未知/衝突不進入可套用 inbox。
2. 經同意後才建立隔離 MCP server/plugin：Inspector 驗證及帳戶實際權限；測試拒絕核准及工具不可用。使用獨立無副作用對話先驗證工具，再以使用者指定的既有測試對話核對匿名 session 的穩定性、隔離及工具可用性。若不能建立可信關聯，記錄 BLOCKED。
3. 模型回報後再繼續生成、工具呼叫、取消或失敗；證明候選不能提前推進。只有實際終止證據或人工確認才能轉移，重複確認不得消費第二次。自動終止訊號屬 M02-T04；本階段不能宣稱完成閉環。

### 決策
MCP Tools 可作為結構化候選報告通道，不能作為可靠的 AI 回覆結束訊號。M02-T03 文件研究完成；指定既有對話、帳戶寫入能力、OAuth/匿名 session 配對及真實回報仍未驗證，任務未完成。保留 Native Messaging 人工備援；不建立 plugin、MCP server、tunnel 或新帳號，不修改權限、相依、執行程式及 schema，不假稱實測成功。候選欄位與 pending_confirmation 隔離方式為本次提出的設計，待 M02-T06 決策及批准。

## 下一步
- M01-T04 等待 macOS 實機驗收，M01-T03/T05 保留。
- M02-T03-R01 本次文件 CI 待確認；下一任務 M02-T04-R01，對照官方送出/完成訊號及已確認的事件、工具限制，建立可行性驗收矩陣；未通過技術關卡不啟用無人值守。
- 核心 2/60（3.33%），M01 2/5（40%），M02 0/6，選配 0/1；文件研究不代替正式驗收。
