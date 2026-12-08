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

## M02-T04-R01 — 訊息送出與完整回覆證據（2026-12-07）

M02-T03-R01 SHA be1d921ae2a02620a9d8ad300979ad2ea1c97cd0：Cross-platform CI #117 / 47723576355 / push、#118 / 47723581096 / PR #2，均三平台 3/3 success；本次查詢未返回 attempt。M02-T03 真實工具回報、帳戶能力及對話配對仍未驗收。

### 官方介面比較（文件研究，非實機證據）

| 介面 | 送出證據 | 完成證據 | 指定既有 Chat 對話 |
|---|---|---|---|
| 現有桌面＋Chrome 人工交接 | 使用者核對並手動送出；領取、複製、開啟都不是送出 | 使用者核對原對話的完整回覆與最後 marker | 支援 canonical URL 導航；新版雙向傳輸待 M01-T04 實機驗收 |
| MCP Apps UI | 官方 ui/message，既有相容別名 window.openai.sendFollowUpMessage；限受支援 widget runtime | tool-result 與 widget lifecycle 僅屬工具/UI，不是整輪終止證據 | 需已存在且可用的 widget；無已查證的外部任意對話定址送出契約 |
| MCP Events／Work | 訂閱事件觸發任務，2xx 是 webhook 收件；非同步與 batching | 本次未找到能向本機提供原指定 Chat 輪次終止的契約 | Work／dot 有文件支持；未證實原 Chat thread 延續 |
| MCP Tools 回報 | 模型呼叫工具不代表原提示的送出已驗證 | 候選狀態，不等於完整回覆；見 M02-T03 | 帳戶寫入能力及匿名 session 配對待實測 |
| Responses API／Conversations API | 官方 API request 與 response ID，可自行關聯 | response.completed 等事件可判定該 API response；仍須完成全部工具循環及最終結果驗證 | API 自有 conversation/response ID，未建立與既有 Chat 網頁對話的互通契約 |
| 獨立 Codex CLI／Agent | 既有實驗性 adapter | 自身程序及輸出契約，非 Chat 回覆 | 不符合原指定對話；依已確認需求暫緩 |

來源（查閱日期 2026-12-07）：
- [MCP Apps UI](https://developers.openai.com/plugins/build/chatgpt-ui)、[Plugin reference](https://developers.openai.com/plugins/reference)：ui/message 與相容 API 屬 plugin UI，不能視為外部桌面通用接口。
- [MCP Events](https://developers.openai.com/plugins/build/mcp-events)：事件交付及工作執行分離；可能批次、亂序。
- [ChatGPT scheduled tasks](https://help.openai.com/en/articles/10291617-scheduled-tasks-in-chatgpt)、[Work and Codex](https://help.openai.com/en/articles/20001275-chatgpt-work-and-codex)：事件觸發任務屬 Work；內建 GitHub 支援例子為 PR 活動，未證明 Actions 完成或指定一般 Chat 對話的相同契約。
- [Responses streaming events](https://developers.openai.com/api/reference/resources/responses/streaming-events)、[Conversation state](https://developers.openai.com/api/docs/guides/conversation-state)、[Function calling](https://developers.openai.com/api/docs/guides/function-calling)：API 完成事件只證明該 API response 已完成；若有待執行工具，仍有後續請求及最終回覆，不能直接認定整個開發任務完成。獨立 API 不替代原 Chat。

### 候選狀態及證據門檻（設計，不變更既有狀態機）

| 狀態 | 進入所需證據 | 禁止推論 |
|---|---|---|
| reserved | 本機交易領取 CI/直接輪次、發放唯一 turn_id | 已送出 |
| send_uncertain | 已嘗試外部送出但無可靠結果，或中途斷線 | 自動再送；逾時等於未送出 |
| submitted | 授權介面明確確認指定對話的訊息，或人工核對 | 回覆已完成 |
| active / waiting_tool / waiting_approval | 相符來源明確提供該狀態；沒有訊號則 unknown | 依文字靜止、時間或 UI 外觀猜測 |
| pending_confirmation | 收到相符候選 AUTO，但尚無完整回覆證據 | 直接套用 AUTO |
| response_verified | 同一綁定及輪次的可信終止訊號、完整結果且無待處理工具；或明確人工核對 | 任務驗收成功 |
| transition_committed | 本機交易比對預期 turn_id、狀態、收據、budget 及停止條件，並套用合法 AUTO | 已送出下一輪 |
| blocked / stopped | 未知、衝突、失敗、權限、逾時、使用者停止 | 自動重播或宣稱遠端工作已取消 |

新名稱是未來 adapter 契約提案，不是 SQLite migration、現有 GUI 狀態或正式技術選型。若只具人工證據，必須保持人工路線，不能將其包裝為無人值守。終止訊號只能確認相符的回覆範圍；CI、任務驗收與 AUTO 是分離的判斷。

### 驗收矩陣（尚未執行）
- V01 正確指定對話：記錄使用者核准 binding 與受支援的對話關聯；送出唯一無副作用測試提示；確認原對話收到一次，沒有建立替代對話。無官方定址契約即 BLOCKED。
- V02 送出不確定：模擬 ACK 遺失、網路斷線、重啟；保留不確定狀態與收據，不重送。
- V03 長回覆與工具：分段生成、工具回報後仍在工作、等待核准；不得將 tool ACK 或中間 marker 提升為完整回覆。
- V04 終止：同一 turn 的可驗證最終回覆及合法 AUTO 才能進入轉移。失敗、取消、incomplete、未知、缺 marker 或衝突停止；不因 timeout 判定完成。
- V05 關聯：舊事件、亂序、跨對話/專案、重複 terminal、同輪次競爭；零額外派發，不修改其他綁定。
- V06 停止與復原：本機停止阻止新派發；重啟不自動消費未確認回覆。無遠端取消證據不宣稱遠端已停止。
- V07 真實驗收：經授權、相符帳戶/模式、獨立測試環境、使用者指定既有測試對話；同時驗證送出、完整回覆、關聯與 AUTO 轉移。離線 fixture、CI 或 API 獨立會話均不能代替。

### 結論與停止條件
截至查閱日，尚未找到同時滿足外部 CI 觸發、原指定 Chat thread、可靠送出及可靠終止訊號的已驗證官方契約。M02-T04 文件研究及驗收矩陣完成，技術驗收 BLOCKED，不計入完成。保留現有 Native Messaging 人工模式，不建立排程、不切換 Work、不新增 API 成本、不操作正式對話。M02-T05 評估權限與條款，M02-T06 必須給出明確可行/不可行決策與可獨立驗證的原型範圍；若條件不成立，不反覆增加無法解除阻礙的文件修訂。需使用者批准的替代路線另行列出；不擅自改變原需求。

## M02-T05-R01 — 權限、服務條款與資料安全評估（2026-12-07）

M02-T04-R01 SHA 9d1b3ffbd0a7b8739adc62ed93f95405526f7801：Cross-platform CI #119 / 47725639721 / push、#120 / 47725646283 / PR #2，均三平台 3/3 success；本次查詢未提供 run attempt。M02-T04 的指定既有對話送出與可信完成訊號仍 BLOCKED。

### 官方規範及適用範圍
- [OpenAI 個人服務使用條款](https://openai.com/policies/terms-of-use/)：個人 ChatGPT 不得自動／程式化擷取資料或輸出，不得繞過額度、存取限制或保護措施，亦不得共享登入憑證。官方授權介面應依其專屬文件及條款使用。API／企業服務另適用其 [Services Agreement](https://openai.com/policies/services-agreement/) 等適用契約；不以其他產品的能力推定一般 Chat 網頁的授權。
- [自訂 MCP 連線](https://help.openai.com/zh-hant/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)：官方列明 Business、Enterprise/Edu 網頁版的完整 MCP 支援；Pro 自訂 MCP 為 read/fetch。未建立 Plus 個人帳戶自訂寫入工具的證據；實際帳號、地區、模式、管理員、工具及提供者權限須分別確認。安裝 plugin 或取得 OAuth 授權不等於所有動作均獲准。
- [App permissions](https://help.openai.com/en/articles/20001495-managing-app-permissions-in-chatgpt)、[Connected apps](https://help.openai.com/en/articles/11487775-connected-apps-in-chatgpt)：尊重使用者核准、workspace 限制及外部服務授權；提供者另有資料處理規範。不得偽裝唯讀、代按核准或以自動化迴避確認。
- [Plugin security & privacy](https://developers.openai.com/plugins/guides/security-privacy)、[Plugin guidelines](https://developers.openai.com/plugins/plugin-guidelines)、[Authentication](https://developers.openai.com/plugins/build/auth)：最小權限、窄化 schema、每次授權核對、資料保留與刪除政策、日誌遮蔽、提示注入防護。若日後引入 MCP，採文件化 OAuth 流程，不索取使用者密碼、API key、Cookie 或完整聊天紀錄。傳輸層驗證與使用者身分／資源授權不可互相替代。
- [Chrome Native Messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging)、[Declare permissions](https://developer.chrome.com/docs/extensions/develop/concepts/declare-permissions)、[Storage](https://developer.chrome.com/docs/extensions/reference/api/storage)：限定必要 manifest 權限、單一 allowed_origins，敏感資料不置於持久化 extension storage。Chrome 原點限制不代表能隔離同一 OS 使用者下所有惡意程序。
- [GitHub fine-grained PAT permissions](https://docs.github.com/en/rest/authentication/permissions-required-for-fine-grained-personal-access-tokens)、[Workflow runs](https://docs.github.com/en/rest/actions/workflow-runs)：CI 監控按實際查詢 endpoint 使用限定 repository 的 Actions:read、Contents:read 等必要唯讀權限；不因開發 agent 可寫入 GitHub 就授予監控程式 repo write、workflow write 或管理員權限。監控程式與開發 agent 的授權分開。

查閱日期：2026-12-07。上述為技術與條款適用性評估，非法律意見、帳戶權限實測或對任一第三方產品的違規認定。

### 資料流與現行實作抽查
固定 feature SHA 67b9b2ab3be8f4ceade4817a5bfc284bb556586b，抽查 manifest.json、turn-storage.ts、projects.py、ledger.py、native_install.py、native_host.py。
| 區域 | 允許的資料及現況 | 限制與後續要求 |
|---|---|---|
| Desktop / GitHub API | repo、branch、workflow、SHA、run ID/number/attempt、conclusion；本機 gh 或環境授權 | Token 不傳給瀏覽器或 MCP；必要 TLS 驗證不關閉，日誌遮蔽，拒絕超出 repository 的操作 |
| Chrome Extension 0.1.4 | 現行 storage、clipboardWrite、nativeMessaging；host_permissions 僅 https://chatgpt.com/*；無 content scripts、scripting、cookies、全域 tabs | 僅明確人工領取、複製、導航、回報；維持現有權限基線，任何新權限另作需求與同意評估 |
| 本機設定與 Extension storage | 設定 JSON 保存綁定、對話 URL、提示及既有 agent 設定；Chrome 分對話儲存 turn_id 和 URL、最近設定 | projects.py 使用 mkstemp、fsync、replace；不宣稱靜態加密或完整跨平台 ACL 保護；提示與 URL 可能敏感，不填憑證、不匯出未遮蔽資料 |
| Native Host／SQLite | ledger 包含 binding、receipts、budgets、checkpoints、handoffs、active_turns、status_inbox；Host 以既定 ledger 路徑操作，handoff 180 秒、turn admission 24 小時 | Host 安裝檔有 0600/0700 與精確原點限制；SQLite connect 路徑未見獨立加密或統一強制檔案 ACL；須驗證 DB、journal/WAL、備份與同帳號威脅。TTL 是接收期限，不保證立即清除磁碟殘留，accepted pending report 可跨期限保存供人工復原 |
| 候選 MCP | 僅必要的 opaque binding_id、turn_id、task_id、event_id、AUTO 與驗證用平台 metadata | 不傳原始 URL、完整對話、GitHub 憑證、任意命令。每次驗證 principal/scope/binding/session/turn；回報先隔離，不因工具成功或 metadata 判定完整回覆。無實作、無外部連線 |

資料保留：現有 SQLite 收據用於去重及復原，不任意刪除或重設；目前未確認完整保留期限、備份 ACL、加密及安全刪除能力。候選外部服務需在開通前明定最短合理保留、撤權及刪除流程，與本機防重播證據分離；不為通過測試而刪除有效收據。新服務、額外成本與資料出境範圍須先取得同意。不將本機儲存描述成端對端加密或同 UID 隔離。

### 安全驗收追蹤（不新增任務編號）
| 編號 | 驗收重點 | 歸屬 |
|---|---|---|
| S01 | 實際帳戶、模式、受支援平台與最小權限；拒絕核准與撤權立即停止新派發 | M02-T06／M04-T05 |
| S02 | manifest 與 Host 安裝檔、原點、版本、schema、限長、未知命令與錯誤對話 | M01-T04／M10-T01 |
| S03 | 測試設定、SQLite、journal/WAL、備份的權限與資料殘留；記錄各 OS 差異；不破壞收據或用弱化安全設定修正 | M10-T01–T04 |
| S04 | 以假 secret 驗證日誌、通知、交接、匯出及錯誤回傳無憑證或完整聊天紀錄；無正式憑證測試 | M09-T04／M10-T01 |
| S05 | 若核准 MCP：錯 scope、錯帳戶、錯 session、重放、提示注入、逾時、停止及重啟；候選報告不得越權派發 | M02-T06／M04-T06／M05-T07 |
| S06 | 廣告控制 M08-T07 只依已記錄的選配邊界，先驗證官方控制可用性與適用條款；不得攔截服務、偽造互動或繞過限制 | M08-T07 |

### 決策與狀態
本次完成 M02-T05 的文件評估與驗收追蹤，等待本 commit CI。未進行完整資安稽核或真實帳戶測試，不新增權限、不修改程式、不建立 plugin/server、不改動帳戶或付費方案。M02-T05 的文件型驗收與 M02-T02/T03/T04 的實際整合驗收分離；本次 CI 確認前不增加核心完成計數。下一任務 M02-T06 必須明確作出技術決策，避免重複撰寫同類研究文件；原需求無支援證據時維持人工模式，僅考慮可隔離驗證的本機原型，不擅自改採獨立 AI Session。

## 下一步
- M01-T04：等待真實 macOS Chrome A–H 驗收；M01-T03/T05 保留。
- M02-T05-R01：本次 CI 待確認；M02-T06-R01 技術決策與原型範圍。若必要權限／介面未證實，標記 BLOCKED；不得啟用無人值守。重大變更另請使用者決定。
- 核心 2/60（3.33%），M01 2/5（40%），M02 0/6，選配 0/1；M02-T05 文件驗收待 CI。

## M02-T06-R01 驗證回填與 M03-T01-R01 — SQLite 智慧訊息佇列 Migration（2026-12-07）

- M02-T06-R01：SHA fab2390dccf8aa3fb4c9e973518656b1030ae480，Cross-platform CI #123（Run ID 47728947340、push、Attempt 1）及 #124（Run ID 47728952501、pull_request #2、Attempt 1），均 success。獨立 MockGate 11/11 測試通過；但沒有真實指定 ChatGPT 對話的送出、完整回覆與自動續接證據，故 M02-T06 的原型成功**不等於** M02 閉環整合驗收完成；仍保留人工模式。
- 本次 M03-T01-R01：新增獨立 `queue_schema.py`，建立 v1 `queue_items`、`queue_settings`、`queue_schema_meta`；不變更既有 Ledger／PR #1 的 receipts、budgets、checkpoints、turn、inbox；不修改既有 `PRAGMA user_version`。含部分唯一索引禁止同一正規化 conversation_key 有兩筆執行中項目。此索引不取代後續對話鍵正規化與原子 claim。
- 升級既有 DB 強制顯式事前備份（獨立檔、不得覆寫），SQLite backup 完整性檢查；DDL/版本在單一交易中，失敗回滾，未知版本安全拒絕。沒有公開 CLI，也未在正式 GUI 或 Native Host 啟動自動 Migration；操作真實使用者 DB 尚未驗收。備份／還原資料遺失風險詳見 [M03-QUEUE-MIGRATION.md](M03-QUEUE-MIGRATION.md)。
- 本機只對新模組執行 `python -m unittest -v test_queue_schema.py`：11/11 success；另執行 Python compileall 通過。新增 CI 編譯檢查 queue_schema.py，等待三平台完整測試。
- 本次 GitHub Commit 與實際 CI Run 在提交完成後核對；未取得前不宣稱驗證成功。M03-T01 標記「等待 CI」；M03-T02 佇列服務與跨專案隔離尚未開始。M01-T04 Chrome/macOS A–H 實機驗收、PR #1 合併審查及 M02 原 Chat 對話自動閉環仍未完成。
- 本次提交前按已驗收任務計數：核心 3/60（5%），M01 2/5、M02 1/6、M03 0/7，選配 0/1；M03-T01 於三平台必要 CI 成功及驗收條件再評估是否計入，不以原型替代正式整合。

## M03-T02-R01 — 獨立佇列與原子保留
- M03-T01-R01 SHA 6a21e1d853ba2237e7a8d129987a51209e889873：Cross-platform CI #125 (47731278738, push, attempt 1) 與 #126 (47731283007, PR #2, attempt 1)，均 success，三平台各 3/3。M03-T01 離線 Migration 驗收完成；核心 4/60，M03 1/7，選配 0/1。
- 新增 message_queue.py：持久專案 ID + 既有 ledger binding 隔離；沿用 canonical_url 與既有對話 ID 大小寫正規化；同一對話跨專案共用 in-flight 限制。BEGIN IMMEDIATE 交易保留一筆手動 fixture，未確認保留跨重啟阻止再領取；未知條件、暫停、blocked 停止新保留。
- 12 項離線回歸測試：持久化、FIFO、跨專案及對話別名、並行競爭、錯誤輸入、暫停、不確定狀態、既有資料保留。尚未取得本 commit CI，不先宣告成功。
- 僅內部 API，不接 GUI、Native Host、真實 ChatGPT 或 CI 派發。現有 ledger 不改動。與手動舊模式共同運行的跨機制排他、可信完成、停止、復原、條件及優先級調度仍待後續任務；不得將 reserved 視為送出或自動清除。M03-T03 待開始；M01 真實驗收及 M02 原對話整合阻礙不變。

## M03-T03-R01 — 新增、編輯、刪除及排序
- M03-T02-R01 SHA b29ab762e854045a8cc9beebc18187f121d321fd：Cross-platform CI #127 (47733359394, push) 與 #128 (47733366019, pull_request)，皆 success，三平台各 3/3；run attempt 未取得。核心 5/60，M03 2/7。
- 依 TASKS.md，T03 僅操作 pending 項目。新增 edit/delete/reorder；同一 SQLite BEGIN IMMEDIATE 交易內核對 scope/state，排序要求完整 pending ID 集合，保留非 pending 位置。未改 schema、ledger 或正式派送。
- 新增七項離線回歸測試，包含持久化排序、跨專案拒絕、保留狀態、無效輸入、並行編輯及原子領取。尚未執行測試或取得本 commit CI；等待 CI 驗收。下一任務 M03-T04（優先級及條件觸發）。

## M03-T04-R01 — 優先級及條件觸發（離線）
- M03-T03-R01 SHA 640b8ca541cdd3404ba5dd90146a1a1923fc6012：CI #129 (47755352789, push) / #130 (47755358258, pull_request) 均成功，6/6 jobs；attempt 未取得。核心 6/60，M03 3/7。
- 使用既有 priority、trigger_kind、trigger_payload 欄位，不改 schema。優先級 -100 至 100，同級 FIFO；高優先級條件未滿足時不跳過。條件以離線 MockGate 綁定 scope、conversation、item、kind、correlation key，要求安全就緒及條件滿足，未知條件拒絕。manual 保留原本離線 API。
- MockGate 不是可信遠端證據，沒有連線、實際派發、證據時效驗證或真實 CI/回覆驗證；正式整合仍阻礙。新增四項回歸測試，尚未執行，等待本 commit CI。下一任務 M03-T05。

## M03-T04-R02 — 修正離線條件測試 fixture
- R01 SHA 13456fde02f2312b0554d3a4269b4f2dd1439f82：CI #131 (47755776753, push) / #132 (47755783348, pull_request)，六個 Job 均在 Unit tests 失敗；attempt 未取得。Linux 日誌 250 tests, errors=6, skipped=30；六個子測試均因 conversation ID 包含底線被 canonical_url 拒絕，尚未進入條件驗證。
- 僅將六種 trigger kind 的 fixture URL 中底線替換為連字號，保留原有條件測試、正式 URL 驗證及安全限制。未修改正式程式或 CI；本修訂測試待 CI。核心 6/60，M03 3/7；下一任務仍為 M03-T05，須先驗收本任務。

## M03-T05-R01 — 暫停、恢復、取消、清除（離線）
- M03-T04-R02 SHA 95d7ae9099e9bf6de69d14fde677baab3b82655b：CI #133 (47760630821, push) / #134 (47760639295, pull_request) 均成功，6/6 jobs；attempt 未取得。核心 7/60，M03 4/7（離線驗收）。
- 新增 pause/resume/is_paused、cancel、clear_pending；持久化暫停，恢復不派發，下一次領取仍重新核對條件。取消與清除僅將 pending 標記 cancelled，保留紀錄及 in-flight 證據，無遠端取消。全部寫入使用 BEGIN IMMEDIATE，維持 scope 隔離。
- 新增五項測試：暫停持久化、恢復條件重驗、取消範圍、清除保留不確定證據、並行取消/領取。未執行本地測試，等待 CI。MockGate 時效與正式證據驗證仍未實作；下一任務 M03-T06。

## M03-T06-R01 — 去重、逾時、重啟復原（離線）
- M03-T05-R01 SHA 5d75de5be79b1c0dc4807fbdb90590f815547ec1：CI #135 (47768665906, push) / #136 (47768672976, pull_request) 均成功，6/6 jobs；attempt 未取得。核心 8/60，M03 5/7（離線驗收）。
- 沿用原子領取及對話唯一 in-flight 索引。新增顯式 recover_interrupted、mark_timeout、unresolved；只將 reserved 改為 send_uncertain，保留對話鎖與資料，不推斷未送出、不重播、不釋放；submitted/awaiting_response/terminal 不改動。復原僅供已停止舊 writer 的離線 fixture 呼叫，未自動接入啟動流程。逾時由呼叫者報告，未建立計時器或可信遠端證據。
- 新增五項離線測試：重啟、逾時、跨專案、已知狀態保留、並行復原。未執行本地測試，等待 CI。正式派發與跨機制排他仍未驗證；下一任務 M03-T07。

## M03-T07-R01 — 本機佇列 GUI（第一批）
- M03-T06-R01 af57aa8a52a4e27945587fdbc51cc10b6ce928e5：CI #137 (47771252079 push) / #138 (47771260485 pull_request) 均成功，6/6 jobs；attempt 未取得。核心 9/60，M03 6/7。
- 新增獨立 Tk 視窗、專案入口、唯讀 metadata、手動新增/編輯/取消/排序/暫停/恢復；使用設定檔同目錄獨立 message-queue.sqlite3，不遷移 Ledger。僅本機管理，不接派發。新增隔離 GUI 測試；尚未執行本地測試，等待 CI。刪除、清除及完整生命週期 GUI 驗收仍待完成；不增加完成計數。

## M03-T07-R02 — GUI 生命週期補強
- R01 be83d6c11315373ad5bc4b0c6d98bd8882208922：CI #139 (47790003879 push) / #140 (47790014847 pull_request) 均成功，6/6 jobs；attempt 未取得。
- 新增確認後刪除 pending、批次取消 pending、依選取狀態停用操作、保留重新整理選取；錯誤提示後要求重新整理。新增 GUI 生命週期測試，涵蓋新增、編輯、取消確認、刪除、清除、重開、暫停與不確定狀態保留。未執行本地測試，等待 CI；核心仍 9/60、M03 6/7。未接正式派發。

## M03-T07-R02 驗收與 M04-T01-R01 — 離線狀態事件模型
- M03-T07-R02 SHA 879b2cf293af26dc48ac94420e5fd26b16aff147：CI #141 (47790457144 push) / #142 (47790472306 pull_request) 均 success，6/6 jobs；#142 原 macOS Job 146531182133 取消，針對 Job 重跑後 146547671873 成功，attempt 實際數值未取得，取消根因未確認。M03 離線驗收 7/7；核心 10/60。正式派發與跨機制排他仍未驗收。
- M04-T01 新增 ai_events.py：不可變 scope/observation/assessment、來源與事件種類白名單、缺少或錯綁定證據保持 unknown、工具回報僅 pending_confirmation，ACK/導航不能證明完成；離線完整回覆分類需對應來源及兩個明確旗標。不是可信授權、不是狀態轉移器，不接 GUI、Ledger、Adapter 或遠端。未實作重播/順序/持久化/真實來源驗證；後續 M04 任務處理。新增六項離線測試，未執行本機測試，等待本 commit CI。核心仍 10/60、M04 0/6。

## M04-T02-R01 — 統一 Adapter 離線契約
- M04-T01-R01 d0be92d87fcd62122826b421f0cee95b494af00e：CI #143 (47799387544 push) / #144 (47799395613 pull_request) 均 success，6/6 jobs；attempt 未取得。核心 11/60，M04 1/6。
- 新增 ai_adapter.py：型別化能力宣告、提交與結果、Protocol、預設 ManualAdapter、明確選取 MockAdapter；未知 adapter 拒絕，正式 adapter 禁止。人工提交只回傳需人工操作，mock 提交不確定；取消不宣稱遠端成功，觀察沿用 scope/source 分類。能力為離線契約而非平台授權。不接 GUI、Ledger、既有 Codex 或任何網路；未實作真實來源驗證、去重、順序及持久化。新增五項測試及編譯檢查，未執行本機測試，等待 CI。下一任務 M04-T03。

## M04-T03-R01 — 離線送出與完成訊號
- M04-T02-R01 3ce2c79b6711ece44e4d8bd0cad4fb43cf39b68c：CI #145 (47812796933 push) / #146 (47812805519 pull_request) 均 success，6/6 jobs；attempt 未取得。核心 12/60，M04 2/6。
- 新增 ai_signals.py：分別分類同 scope 的送出及完成證據，完成要求先有送出證據、同來源、不同 event_id、完整結果且無待處理工具。ACK/導航/未知/候選回報不能確認完成；人工與 mock 均為離線 fixture。保守拒絕混合來源，不代表真實平台授權。此純函式不驗證真實時序、來源認證、跨呼叫重播或持久化，不接正式派發；後續 M04-T04/T06 處理。新增九項測試與編譯檢查，未執行本機測試，等待 CI。

## M04-T04-R01 — 離線 AUTO 與輪次驗證
- M04-T03-R01 0352dc8a7de4ccea1c3b05306c3293e59d661424：CI #147 (47814689232 push) / #148 (47814703817 pull_request) 均 success，6/6 jobs；attempt 未取得。核心 13/60，M04 3/6。
- 新增 ai_turns.py：單一記憶體 gate、scope/turn 綁定、單調 fixture sequence、重複 event_id 拒絕、送出先於完成、停止及 blocked 防護、沿用 parse_status、鎖保護單次消費。六項離線測試。回報文字由 fixture 呼叫者提供，未與真實回覆證據做可信綁定；序號非遠端可信時序，重啟無持久化，未連 Ledger/GUI/真實派發。不得將回傳 marker 當作正式派發授權。未執行本機測試，等待 CI。下一任務 M04-T05。

## M04-T05-R01 — 離線異常安全暫停
- M04-T04-R01 65d7bdf7c77e3206b6c7315c202d4a2cee472c04：CI #149 (47815940951 push) / #150 (47815952242 pull_request) 均 success，6/6 jobs；attempt 未取得。核心 14/60，M04 4/6。
- 新增 ai_faults.py 與 TurnGate fault latch：未知/逾時/網路/權限/額度均需人工審查，不自動重試；同 scope 異常阻止新輪、事件及 AUTO 消費，已完成未消費也阻止；停止不解除 latch，保留第一個異常。六項測試；未接真實異常來源、計時器、重啟持久化或解除流程，不宣稱取消遠端工作。未執行本機測試，等待 CI。下一任務 M04-T06。

## M04-T06-R01 — 離線多對話與持久化 fence
- M04-T05-R01 9ad9a0276b30e3210c8cc8bd5c9898436c77982a：CI #151 (47818130787 push) / #152 (47818149240 pull_request) 均 success，6/6 jobs；attempt 未取得。核心 15/60，M04 5/6。
- 新增獨立 fixture SQLite reservation fence，BEGIN IMMEDIATE、同對話未完成唯一索引、輪次永久去重；重啟保留 reserved/blocked/stopped，不自動解除；僅 CONTINUE/WAIT_CI fixture 消費釋放對話，先提交再回傳 marker。七項整合測試涵蓋多對話、競爭、重啟、遲到、停止、終止標記、既有資料庫拒絕。未接 Ledger/GUI 或正式派發；無真實證據認證、故障原因持久化、人工復原或完整 schema 防篡改，後續仍需驗證。未執行本機測試，等待 CI，不先計入完成。

## M04-T06-R02 — 持久化安全補強
- R01 cbec421cd2031e124fe496261452e42987b8ee75：CI #153 (47823703127 push) / #154 (47823714844 pull_request) 均 success，6/6 jobs；attempt 未取得。核心 15/60，M04 5/6，待補強驗收。
- 限定原始 fixture DDL，交易內核對 table/index 定義及 quick_check，拒絕錯誤主鍵、索引與額外物件；本機 terminal observation 持久化。新增六項測試：spawn 跨程序競爭、錯誤索引、錯誤主鍵、異常競爭、寫入失敗、終止事件。沒有 migration、正式資料庫寫入、遠端派發或自動解鎖。異常詳細原因仍未持久化；本機 schema 檢查非防惡意資料修改。未執行本機測試，等待 CI。

## M05-T01-R01 — 離線 CI 關聯
- M04-T06-R02 de40499da7af15828b70dfeeae5f81c7ffac2bce：CI #155 (47845598439 push) 重跑後 success / #156 (47845618072 pull_request) success，6/6 jobs；實際 attempt 未取得，前兩次 macOS 取消根因未確認。M04 離線 6/6，核心 16/60。
- 新增 ai_ci.py，沿用 QueueScope/TurnScope 及既有 repo/workflow 解析，檢查專案、對話、輪次、repo、branch、SHA、workflow、event 與正整數 run ID/number/attempt，缺值不推算。六項測試。僅關聯 fixture candidate，不驗證真實事件來源、完成結果、必要 workflow 集合的整體成功、PR head、run 新舊或授權；不接正式派發，既有 completed_key 預設 attempt 行為未修改。M01/M02 正式整合未驗收。未執行本機測試，等待 CI。

## M05-T02-R01 — 離線 CI 成功續接候選
- M05-T01-R01 725a13f825309c7fa57c3d489bca0feacb0e5ec8：CI #157 (47875640503 push) / #158 (47875659811 pull_request) success，6/6 jobs，attempt 未取得；核心 17/60，M05 1/8（離線）。
- 新增 ai_ci_success.py：明確要求 workflow/event 集合、各項唯一且 completed/success、同 scope/SHA 任務驗收；拒絕缺失、取消、跳過、中立、重複、跨 scope 及不明 attempt。六項單元測試。僅 fixture 判斷，不接正式調度；必要檢查集合與任務驗收由呼叫端提供，未驗證真實 job 明細、事件認證、最新 run 或持久去重（後續任務）。未執行本機測試，等待 CI。

## M05-T03-R01 — 離線 CI 失敗證據審查（2026-12-08）
- M05-T02-R01 SHA 648b4bb01c777ea31c0ba275ff6ba9838dd8e53b：Cross-platform CI #159 / 47880180663 / push / attempt 1 與 #160 / 47880194404 / PR #2 / attempt 1，皆 completed/success，各三平台 3/3。M05-T02 的**離線候選**驗收完成；M05 2/8，核心 18/60（30%），選配 0/1；不代表正式 ChatGPT 自動續接。
- 新增 `ai_ci_failure.py`：對應預期綁定、SHA、workflow、event、run id/number/attempt 的失敗候選，拒絕非失敗狀態、跨專案/輪次、不同 run、重複 Job/Step 及無效資料。要求 Job/Step 日誌摘要的離線 fixture 證據；回傳僅含 Job ID/Step 編號，不回傳原始日誌內容。timeout 不推定為程式錯誤。
- 新增 `test_ai_ci_failure.py` 九項離線測試及 CI 編譯檢查。所有根因仍需從真實、相符 GitHub Actions Job/Step 日誌確認；不讀取機密、未連正式 CI 查詢或派發、不進行自動修正，也不跳過測試與安全檢查。此次新 commit 的 CI 尚待核對。M05-T03 **開發中、不計完成**；下一步驗證此次 CI，並擴充經授權的真實失敗診斷與有根因證據的修正。

## M05-T03-R02 — GitHub attempt-scoped failure metadata
- R01 fe20cdd825cc9a6a8813c94569a39f967b94e043: CI #161 (47883081523 push) / #162 (47883095646 PR #2), attempt 1, both success, 6/6 jobs. R01 offline tests verified; full T03 remains incomplete, core 18/60, M05 2/8.
- Add read-only failure metadata collection using existing authenticated client, exact run identity, attempt-specific job endpoint, bounded pagination and final run recheck. Return IDs only; no log redirect, download, root-cause inference or dispatch. Seven mocked tests and compile check; live failure path and local execution not verified. Next: CI verification, then safe log retrieval design. No progress increment.

## M05-T03-R03 — bounded job log retrieval
- R02 06f0338553632847d2c2d5828e61548346ed3d35: CI #163 (47970879903 push) / #164 (47970887741 PR #2), attempt 1, both success, 6/6 jobs. Core 18/60, M05 2/8 unchanged.
- Add ai_ci_logs.py: verified TLS, single approved storage redirect, fresh credential-free request, bounded job count and bytes, deadline, final metadata recheck. Raw logs discarded; only job-level receipt returned, no step attribution, redaction claim, root-cause inference or dispatch. Seven mock tests plus compile check. No local test execution or live failure log validation. Next: CI verification and safe step-specific evidence extraction.

## M05-T03-R04 — fixed-vocabulary job log hints
- R03 c36072094d5f2b23dfb10ccb15f3973baa99c4e1: CI #165 (47983850085 push) / #166 (47983858601 PR #2), attempt 1, both success, 6/6 jobs. Core 18/60, M05 2/8 unchanged.
- Add fixed-category job-level hints for test, compile, dependency, security and infrastructure patterns. Raw text never returned; no claim of full redaction, step attribution, root cause, or dispatch. Integrate with bounded retrieval and final metadata recheck. Six mock/unit tests and compile check; no local or real failed log validation. Step-level attribution requires independent reliable evidence; next verify CI and investigate supported step log evidence.

## M05-T03-R05 — selective step log retrieval
- R04 6374d9d3e21f691ece4acb9d0ac1748d595966ba: CI #167 (48003384374 push) / #168 (48003392650 PR #2), attempt 1, both success, 6/6 jobs. Core 18/60, M05 2/8 unchanged.
- GitHub REST workflow jobs docs (https://docs.github.com/en/rest/actions/workflow-jobs) document GET /repos/{owner}/{repo}/actions/jobs/{job_id}/steps/{step_number}/logs with API version 2026-03-10. Add selective read-only retrieval using exact failed step identities, bounded 20 steps, existing TLS/redirect/byte limits and final metadata recheck. No fallback to job logs, no raw text output, no root cause or automatic dispatch claim. Seven mock tests and compile check; live endpoint and local tests not verified. Next verify CI, then validate actual failed step endpoint and root cause review contract.

## M05-T03-R06 — fail-closed review contract
- R05 c660213e741ac3337dc6f9c3fe50b8e0b87ada52: CI #169 (48005557260 push) / #170 (48005565632 PR #2), attempt 1, both success, 6/6 jobs. Core 18/60, M05 2/8 unchanged.
- Historical CI #132 (47755783348 attempt 1, SHA 13456fde02f2312b0554d3a4269b4f2dd1439f82) returned three failed Unit tests steps #6 via job API; connector rejected step log endpoint, not proof of API failure. No live log validation or root cause claim.
- Add review contract requiring exact failed step coverage, current attempt, fixed vocabulary, repeated metadata verification, manual review only. Nine mock tests, compile check; no local execution. Next verify CI and obtain authorized real step log evidence; no automatic dispatch or fix.

## M05-T03-R07 — isolated historical log smoke
- R06 9314fd22b3bb2ecdc1cd983b691643d14af58896: CI #171 (48010419144 push) / #172 (48010429378 PR #2), attempt 1, both success, 6/6 jobs. Core 18/60, M05 2/8 unchanged.
- Add isolated push-only historical smoke on the development branch, using ephemeral GitHub Actions token with contents/actions read only. Fixed historical CI #132 and three failed step identities; no raw logs or exception text, no dispatch or repair. Workflow fails visibly if real log retrieval fails. No production permissions changed, no historical run re-executed. Historical fixture is not evidence of current failure. Await CI and live smoke; root cause review remains manual.

## M05-T03-R08 — conservative repair proposal
- R07 8478ec22e1b1adb922e95b187b2eb5aca986c7d5: Cross-platform CI #173 (48015406631 push) / #174 (48015414592 PR #2) and Historical CI log smoke #1 (48015406229 push), attempt 1, all success, 7/7 jobs. Historical step log receipt smoke 3/3 verified. Core 18/60, M05 2/8 unchanged.
- Add offline repair proposal contract: match reviewer attestation to exact CI identity and refreshed complete step evidence; only unambiguous compile/test category and conservative top-level production Python path scope. Other categories and protected paths require manual review. Attestation is caller supplied, not independent root cause proof; no authorization, persistence, dispatch, edits or post-fix verification. Eight mock tests and compile check. Local tests not run. Next verify CI and design durable explicit authorization and post-fix correlation; full T03 remains incomplete.

## M05-T03-R09 — offline durable repair fence
- R08 7208c2383a49c38a20072ce87998da52118a57db: CI #175 (48020082913 push) / #176 (48020089926 PR #2), attempt 1, both success, 6/6 jobs. Core 18/60, M05 2/8 unchanged.
- Add isolated SQLite fixture fence with exact schema validation, hashed event/proposal identity, explicit fixture confirmation, expiry, revocation and atomic one-time consumption. Cross-turn duplicate prevention; no production DB migration, no authenticated consent or dispatch. Wall-clock expiry is not rollback-resistant; actual authorization and diff review remain pending. Eight tests including concurrent consumption and restart. No local execution. Await CI.

## M05-T03-R10 — Windows fixture connection cleanup
- R09 0dbd3bd32b6652be497d4e82a007dd942b27a960: Cross-platform CI #177 (48021377228 push) / #178 (48021387451 PR #2), attempt 1, both failure; Linux/macOS passed, Windows Unit tests step #6 failed in jobs 147323025234 and 147323057902. Actual logs show test_foreign_db cleanup PermissionError WinError 32, 380 tests, one error, 34 skipped. Python sqlite connection context commits/rolls back but does not close; fixture retained open connection. Use closing plus transaction context and explicitly unlink after rejection to test resource release. No production or workflow changes, no suppressed errors. Local tests not run; await new CI. Core 18/60, M05 2/8 unchanged. Defer planned diff review until repair CI passes.

## M05-T03-R11 — offline diff and replacement CI candidate
- R10 19dc7cad164c825c54f51567e5455aa33a1a1232: CI #179 (48032309606 push) attempt 1 success; #180 (48032321773 PR #2) attempt 1 macOS cancelled, logs unavailable, attempt 2 success. Verified all three platform jobs and required steps in each successful attempt. Core 18/60, M05 2/8 unchanged.
- Add offline diff scope and replacement CI correlation: exact base/head, direct parent, complete modified-file list, proposal scope, distinct new run IDs and required workflow/event acceptance. Eight fixture tests. No authenticated Git diff ingestion, semantic safety proof, production authorization or dispatch. Local tests not run. Next verify CI, then live read-only diff integration.

## M05-T03-R12 — read-only commit file evidence
- R11 71331d354fd352a474eb2fe5bfbec740d3418819: CI #181 (48042544760 push) / #182 (48042555606 PR #2), attempt 1, both success, 6/6 jobs. Core 18/60, M05 2/8 unchanged.
- Add read-only commit file metadata collector with exact SHA, single parent, branch head recheck, bounded five-file scope, empty second page check and duplicate rejection. Seven mock tests and compile check. Actual R11 commit metadata inspected via connector; new collector not yet exercised against real API. No patch content semantic review, authorization or dispatch. Await CI; next isolated live API smoke and integration.

## M05-T03-R13 — isolated live commit diff smoke
- R12 e122b94b659ea1d24fc2523e128333b8c9be01e9: CI #183 (48043449067 push) / #184 (48043456162 PR #2), attempt 1, both success, 6/6 jobs. Core 18/60, M05 2/8 unchanged.
- Add isolated push-only smoke using contents:read ephemeral token to exercise actual collect_diff against R13 commit, fixed R12 parent and exact three expected file/status entries. No raw patch output, no real repair approval, no edits or dispatch from runtime. No local execution. Await live smoke and cross-platform CI. This validates metadata only; integrated repair/authorization and semantic review remain pending.

## M05-T03-R14 — compose offline repair assessment
- R13 1d0451912c67c7a3c59021cd9ce7181e02d2153e: Cross-platform CI #185 (48044091482 push) / #186 (48044102570 PR #2), Commit diff smoke #1 (48044091487 push), attempt 1, all success, 7/7 jobs, live metadata step success. Core 18/60, M05 2/8 unchanged.
- Compose refreshed proposal, live diff collector, replacement CI candidate and atomic SQLite fixture marker consumption. Consume only after all checks pass. Seven fixture tests; no local execution. This is post-change offline assessment, NOT pre-edit approval, authenticated consent, semantic review or actual dispatch. Existing marker expiry and rollback limitations remain. Next verify CI and assess actual integration gaps before adding more abstractions.

## M05-T03-R15 — repair test syntax
- R14 303ee55bdea460dafb5838d02ba06d2f4399753c: CI #187 (48050016181 push) / #188 (48050029517 PR #2), attempt 1, both failure; all six jobs failed Unit tests step #6. Linux job 147421040518 and Windows job 147421085035 logs confirm SyntaxError unterminated string literal at test_ai_ci_repair_flow.py line 36. Remove stray quote; preserve all seven tests and workflow checks. No production changes. Await new CI; defer integration audit to R16. Core 18/60, M05 2/8 unchanged.

## M05-T03-R16 — production integration audit
- R15 69826ac34fba91bf8560a7a697a3542d9c523797: CI #189 (48051297339 push) / #190 (48051305936 PR #2), attempt 1, both success, 6/6 jobs; all required steps passed. Core offline candidate count 18/60, M05 2/8 unchanged.
- Audit actual desktop, ledger, native host, extension and adapter against WEB-FIRST.md. See M05-INTEGRATION-AUDIT.md. No production code changes or live browser claims. Next implement explicit manual failed-CI diagnostic handoff on existing guarded path, with current identity checks, no raw log transmission, no automatic repair; preserve accepted manual continuation. Automatic exact-conversation transport remains a separate unresolved prerequisite.

## M05-T03-R17 — desktop read-only CI diagnostic
- R16 2b4dd6c750e1558d0aafa40fa668bf856a76396d: CI #191 (48053677939 push) / #192 (48053689521 PR), attempt 1, success, 6/6 jobs and required steps. Core offline candidate 18/60, M05 2/8 unchanged.
- Add explicit desktop diagnostic button for non-success ready events. Background read-only snapshot and attempt-scoped failed Job/Step IDs, current event recheck, generation guard, bounded counts; no raw logs, receipt consumption, browser dispatch or automatic fix. Preserve manual continuation. Four unit tests and one Tk GUI integration test; local execution unavailable, await CI. Next integrate safe Step receipt hints into diagnostic, manual review remains required.

## M05-T03-R18 — desktop step-log classification
- R17 878cee5d737b04596ef7d61160488bd101b75b24: CI #193 (48055277529 push) / #194 (48055289681 PR), attempt 1, both success, 6/6 jobs and required steps. Core offline candidate 18/60, M05 2/8 unchanged.
- Integrate existing prepare_failure_review in desktop diagnostic. Fixed Chinese category labels only; validate receipt summary and matching steps; preserve metadata when log review unavailable. At most one failed run log review per diagnostic, existing 20-step cap; other runs manual. Three new unit tests and updated existing mocks. No raw log output, repair authorization or dispatch. No local execution; await CI. Next explicit human review path with current evidence and bounded scope.

## M05-T03-R19 — desktop explicit manual review candidate
- R18 698ac3451c1aec5bb72f9e472a0f5abef09e22ff: CI #195 (48057744290 push) / #196 (48057759904 PR), attempt 1, both success, 6/6 jobs and required steps. Core offline candidate 18/60, M05 2/8 unchanged.
- Add explicit desktop human review dialog selecting failed Run ID, compile/test category and up to five existing source paths; revalidate current CI, evidence, file metadata and generation. Candidate only, no persistent approval or dispatch; GitHub contents metadata alone does not prove regular file mode or semantic safety. Four new mock tests. Local tests not run. Next validate CI and integrate durable pre-edit consent only after exact content and authenticated transport requirements are resolved.

## M05-T03-R20 — bind candidate scope to Git tree blobs
- R19 fbec81d8d52c60539f1aecd58671ae10315e5b10: CI #197 (48058572274 push) / #198 (48058589353 PR), attempt 1, both success, 6/6 jobs and required steps. Core offline candidate 18/60, M05 2/8 unchanged.
- Replace Contents metadata with exact Git commit/root tree validation; require unique 100644 blob entries and record candidate blob SHA. Reject truncated tree, symlinks, executable files and submodules. Updated mock test plus four subcases. No durable consent or dispatch; actual API path and local tests not exercised. Await CI.

## M05-T03-R21 — persist historical human review evidence
- R20 506e02fd7cdc3719a33217e5e75d03fbe28d504a: CI #199 (48063035542 push) / #200 (48063047793 PR), attempt 1, both success, 6/6 jobs and required steps. Core offline candidate 18/60, M05 2/8 unchanged.
- Persist candidate evidence after generation/key check in desktop UI, isolated review-history.sqlite3, exact schema, atomic duplicate suppression per repository/run/attempt; store scope, SHA, category, steps, blob IDs and event. No token or raw log. Four tests; no local execution. Historical record only; no expiry, revocation, authenticated consent or dispatch. Existing ledger unchanged. Next verify CI and address actual authorized transport and pre-edit consent gaps rather than treating history as permission.
