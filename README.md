# CI-AutoPilot

**目前開發方向（2026-11-29）：** 既有 ChatGPT Web 對話的全自動續接優先；本地 Codex Agent 暫緩開發與驗收，保留既有實驗功能。目前完整 Web 閉環尚未實作，仍維持已實機驗收的人工確認模式，並已加入 Chrome Companion、本機交接及可選自動開啟。詳見 [Web-first roadmap](docs/WEB-FIRST.md)。

個人用 GitHub Actions 開發續接工具。Python 3.12 + Tkinter，無外部伺服器或資料庫服務，核心功能無 Python 第三方執行期套件；可選系統匣使用 pystray / Pillow。

## 使用方式

1. 安裝 Python 3.12（含 Tkinter）及 GitHub CLI。
2. 執行 `gh auth login`：登入 GitHub 以取得讀取 Actions 的授權；也可透過環境變數 GH_TOKEN 使用 Actions: read、Contents: read 的 fine-grained token。程式不儲存 token。
3. 可直接使用 GUI「選擇分支與 CI」讀取分支及啟用的 Workflow；也可執行 `gh workflow list -R OWNER/REPO` 手動列出 ID，不會修改專案。
4. 在本專案目錄執行 `python desktop.py`：開啟桌面程式（部分 macOS/Linux 使用 python3）。
5. 點選「新增專案」，各分頁填入 owner/repo、branch、指定 Workflow ID（逗號分隔）及 ChatGPT 對話網址，分別開始監控。
6. 每個分頁獨立以設定間隔（預設 30 秒）檢查目前 branch HEAD 的所有指定 Workflow；同一結果連續兩次確認後通知，成功、失敗、取消均可觸發。
7. 按「複製繼續並開啟對話」，自行貼上並送出；AI 回覆後貼入最後一行狀態標記並確認。若標記為 WAIT_CI 且本機有等待確認的回覆，原子確認後立即查詢 GitHub，之後依設定間隔查詢直到所有指定 Workflow 完成，並經連續兩次一致確認。CONTINUE 表示 AI 可直接續接：僅在本機仍有等待確認的回覆、使用者確認最新完整回覆後，領取一輪並複製續接文字、開啟指定原對話；仍由使用者自行貼上送出。HUMAN_REQUIRED、COMPLETED、CONTEXT_LIMIT、BLOCKED 或無法辨識的標記立即停止。
8. 可儲存設定、移除分頁或全部停止。重新開啟程式會載入專案清單，但不自動啟動監控。舊版單專案設定自動遷移。

## 限制

相同 repo/branch 或 ChatGPT 對話只能有一個活躍任務，避免重複續接。完成通知後暫停輪詢；點擊續接前重新查詢 HEAD 與 CI，狀態變更即暫停。已領取的 CI 事件以本機 SQLite 收據保存（~/.ci-autopilot-receipts.sqlite3），重新啟動或不同程式實例也不重複領取；重新執行 Workflow 產生不同 attempt 時可再次通知。收據在複製前寫入，若後續剪貼簿或瀏覽器失敗，請自行手動續接，避免重複發送。第一次啟動仍會檢查當前 HEAD，即使 CI 已在啟動前完成。只支援 branch HEAD 的 workflow runs，不支援 PR merge SHA 或跨 commit 的下游 workflow。條件式未觸發的指定 workflow 會一直等待。暫時性網路錯誤、分支更新、部分 HTTP 5xx 及限流會依退避時間重試最多 5 次，遵守 Retry-After / RateLimit-Reset；等待超過一小時、憑證錯誤、權限問題或重試耗盡時暫停。分支及 Workflow 選單僅列出目前已啟用的 Workflow，不代表每次 push 都會觸發。
網頁模式只提供使用者確認的續接操作，不擷取網頁輸出、不自動送出訊息。後續優先完成既有 Web 對話的剩餘自動化需求，本地 Agent 暫緩。
尚未完成三平台實機測試；自動打包工作流程已加入，實際產物需待 GitHub Actions 成功。

## Tests

`python -m unittest -v`：執行 CI 判斷、狀態標記、URL 驗證、專案設定與隔離的單元測試，不會連線 GitHub。


### 續接時序

已移除固定五分鐘倒數。僅在使用者啟動監控或確認 WAIT_CI 時開始查詢；監控中的輪詢（預設 30 秒）及 GitHub 限流退避繼續運作。已領取的 CI 不會重複觸發。網頁回覆狀態仍需人工確認。

### 任務續接上限

每個 Repository / Branch / Workflow 集合 / 對話綁定預設最多領取 50 輪 CI 續接，連續 5 輪 CI 非成功後停止下一次領取；可在專案分頁調整。success、neutral、skipped 不算失敗，其餘終止結果視為非成功。同一輪多個 Workflow 只計一次。計數及收據在 SQLite 同一交易寫入，重啟後保留；舊版收據不追溯計入新增計數。停止監控不重設計數，需使用「重設計數」並確認，歷史收據仍保留。計數代表程式領取的 CI 續接，不代表 ChatGPT 實際送出或完成的回合，也無法追蹤使用者自行送出的訊息。首次失敗仍可續接修復，達到設定上限後才阻止下一輪。

### 狀態保存與復原

每個綁定保存最近任務階段（監控中、CI 就緒、續接驗證中、等待 AI 回覆、停止、暫停）。重啟顯示上次狀態，但不自動開始監控、開啟網頁或操作剪貼簿。使用者可按開始監控重新驗證；若已領取 CI，應先確認對話中是否已送出及取得回覆，避免重複操作。領取事件與等待回覆狀態在同一 SQLite 交易保存。可設定 15–300 秒輪詢間隔及 1–2000 字元續接文字，舊設定自動補預設值。變更綁定（repo、branch、workflow 集合、對話）後視為不同任務；狀態不會跨綁定套用。

### 桌面通知與背景監控

每個專案可開關桌面通知（預設開啟）。CI 就緒、監控暫停、AI 停止或完成時發出簡短通知；通知不包含對話網址、Token、原始 API 錯誤或 AI 文字。macOS 使用 osascript、Windows 使用內建 Windows PowerShell 的 NotifyIcon、Linux 使用 notify-send（需桌面通知服務；部分發行版須另裝 libnotify 工具）。系統通知權限、勿擾模式及桌面環境可能阻擋通知；程式內仍保留狀態與提示音。通知屬 best-effort，尚未實機驗收。最小化後監控繼續；有活躍任務時關閉視窗會詢問最小化或離開。這不是系統匣常駐，關機、睡眠或真正結束程式時不保證繼續監控。

### 下載測試版（開發中）

在 Actions 的 Desktop packages 工作流程中，選擇成功的執行紀錄並下載對應平台 artifact，解壓外層後再解壓內部 zip / tar.gz。macOS 開啟 CI-AutoPilot.app；Windows 保留整個 CI-AutoPilot 資料夾並開啟其中的 exe；Linux 解壓後執行 CI-AutoPilot/CI-AutoPilot。打包內含 Python/Tkinter，不含 GitHub CLI；仍需事先使用 gh auth login 或提供環境變數 GH_TOKEN。Finder 啟動時會額外搜尋標準 Homebrew gh 路徑。Linux 以 Ubuntu 22.04 為基準，其他發行版相容性未驗證。macOS 尚未進行 Developer ID 簽章及 notarization，Windows 未做 Authenticode 簽章，可能出現系統安全警告；不要停用系統安全機制。SHA-256 檔可檢查下載完整性，不等於簽章驗證。

打包提供 macOS arm64/x64、Windows x64、Linux arm64/x64 五種目標。工作流程在每次 main push、版本 tag 或手動執行時觸發，包含文件更新；確保嚴格依 main HEAD 檢查更新的程式有相符產物。這會增加文件更新的 CI 用量。下載後的執行檔包含離線 --self-test，可驗證 Tcl、SQLite、狀態解析；並非 GUI 或真實 GitHub 驗收。

主視窗提供活躍任務數及「專案總覽」，雙擊專案可切回其分頁。

### 本機續接紀錄及預發布

每個專案的「續接紀錄」可查詢最近 200 筆已領取 CI 事件，顯示 UTC 領取時間、Commit SHA、Run ID、Attempt 和結果。不是完整 GitHub Actions 歷史，也不代表 AI 已送出訊息。紀錄只從本機 SQLite 讀取。

版本 tag（v*）觸發五平台打包；全部成功後驗證五份封裝及五份 SHA-256 校驗檔，再建立 GitHub draft prerelease。發布前須確認產物及實機驗收；普通 main push 不會自動建立 Release。尚無正式簽章，網頁模式仍為人工確認續接。

### GUI integration tests

一般 CI 新增真實 Tk 視窗測試：Linux 使用 Xvfb，macOS / Windows 使用 runner 桌面工作階段。驗證多專案視窗、總覽、CI 就緒、續接收據、停止標記、過期事件隔離及未確認回覆的恢復防護；使用暫存設定與 SQLite，模擬瀏覽器及背景 worker，不接觸真實帳號、GitHub 或 ChatGPT。一般 unittest 預設略過需圖形工作階段的測試；CI 明確設定 CI_AUTOPILOT_GUI_TEST=1 執行。已領取事件且尚未確認 AI 回覆時，直接開始監控會被阻擋；確認 WAIT_CI 後才恢復，或使用者明確停止任務。

### Experimental Codex CLI adapter（獨立於 GUI）

新增 codex_adapter.py：使用官方 Codex CLI 的非互動 exec/resume，僅針對指定本機 Git 工作區與明確 Session UUID 執行一輪。預設 preview，不呼叫 AI；加 --execute 才執行。預設 read-only sandbox，--workspace-write 為明確允許工作區寫入，非互動 approval never 不會自動核准升權；需要額外權限時應停止並人工處理。沿用 Codex 自身登入與配置，不收集瀏覽器 Cookie，不讀取或繼承 ChatGPT 網頁對話，不傳遞 GH_TOKEN/GITHUB_TOKEN 給子程序。已配置的 Codex 工具、憑證及權限仍須由使用者檢查；不可假設 sandbox 能約束所有外部工具。每輪有 timeout，逾時或失敗保守停止，應確認子程序及工作區。只解析成功程序產出的最終回覆最後一行。此 adapter 尚未接到 GUI 或 CI 自動迴圈，真實 Codex CLI 尚未驗收；CI 使用模擬子程序。

例如 `python codex_adapter.py --workspace /path/to/repo --session SESSION_UUID` 只預覽，不執行模型；確認工作區及 Session 後才加 `--execute` 以呼叫一輪。需要可修改工作區時才加 `--workspace-write`。Windows 請使用原生 codex.exe，避免 shell wrapper。

官方參考：https://developers.openai.com/blog/codex-as-a-platform

### Experimental bounded Codex CI loop（CLI，非 ChatGPT 網頁）

agent_loop.py 串接指定 GitHub branch HEAD、Workflow ID 與 Codex Session UUID。首次啟動等待當前 CI 完成，連續兩次一致且再次驗證才執行一輪。CONTINUE 可繼續，WAIT_CI 必須看到相對前一輪開始時新增的 SHA 或 Run ID/Attempt 且完成；終止/未知狀態停止。預設最多 10 輪、每次等待 CI 最多 1800 秒，輪數保存在 ~/.ci-autopilot-agent.sqlite3；同一 Session 的綁定不可偷偷改變。執行前驗證本機 Git repository root、branch 和 origin，預設 read-only sandbox。明確 --execute 才執行；未指定不查詢 GitHub、不呼叫 AI。SQLite 原子保留執行權，若程序崩潰後仍為 running，拒絕重播；需要人工檢查，尚無重設工具。等待逾時可以再次啟動；終止狀態不可自動重啟。Ctrl-C 停止控制器，但無法保證外部工具或所有子程序停止。尚未接 GUI、未打包 CLI、未真實 Codex 驗收；CI 模擬 AI/GitHub。這不會自動操作既有 ChatGPT 網頁對話。

預覽：`python agent_loop.py --repo OWNER/REPO --branch main --ids 123 --workspace /path/to/repo --session SESSION_UUID`。此指令不執行任何任務；確認參數後加 --execute 才開始監控及執行 Codex。僅在明確允許修改工作區時加 --workspace-write。請先確認 Codex 本身的工具、授權、sandbox 與成本。

### Agent 停止及連敗保護

Agent CLI 預設最多連續 5 次非成功 CI 續接（--max-failures 可設 1–100），達上限後阻止下一輪；成功/neutral/skipped 組合重設計數，CONTINUE 無新 CI 時不累計。計數與 Session 保留權在同一 SQLite 交易寫入，舊 Session 從零開始累計。CI 二次確認後若重新驗證不一致，停止而非無限重試。新增可取消的子程序執行：POSIX 使用獨立 process group，Windows 嘗試 taskkill /T /F 並直接終止子程序；逾時或 Ctrl-C 也執行清理。無法保證已脫離 process group、遠端服務或外部工具停止；取消後應檢查工作區，不自動重播。GUI 尚未連接取消事件。測試使用本機 Python 子程序，並非真實 Codex 驗收。

### Codex GUI（實驗性）

每個專案分頁新增「Codex Agent 設定／啟動」，可選擇本機 Git 根目錄、指定 Session UUID 及 workspace-write（預設唯讀）。獨立於網頁手動續接按鈕；不需要 ChatGPT 網頁網址。使用專案既有 Workflow、輪詢、續接文字與輪數/連敗設定（Agent 上限各 100）。啟動需明確確認，設定保存於本機；不自動重啟。執行時鎖定設定及網頁狀態輸入，停止先取消並等待背景程序結束，期間不可移除分頁或直接退出。與 CLI 共用 Agent SQLite 狀態；同一 GUI 內阻止同 repo/branch、Agent Session 或工作區重複啟動，不保證不同應用程式實例的不同 Session 工作區隔離。Agent 需要本機 Git、原生 Codex CLI 已安裝且登入；GUI 打包包含 Adapter，不包含 Codex CLI。真實 Codex 執行、權限與跨平台實機仍待驗收；既有 ChatGPT 網頁對話不會被接管。

### Agent 啟動前檢查

GUI 與自動迴圈 CLI 在開始等待 CI 前驗證本機 Git 根目錄、origin、branch、Codex 原生執行檔及 CLI 版本；Finder 啟動時額外搜尋 Homebrew 標準路徑。取得 GitHub token 不等於 API 授權成功，首次查詢才驗證權限。版本檢測只執行 --version，不呼叫模型，不驗證 Codex 登入或 Session 是否存在。GUI 日誌提供失敗階段及輪數、CI 等待、Session 衝突等停止原因，不輸出原始命令 stderr、憑證或 AI 回覆。仍須在真實 Codex 環境完成驗收。

### Windows console compatibility

Agent CLI 的中文輸出使用目前終端機編碼；舊式 CP1252 等無法表示中文時以 Unicode escape 保留內容，避免日誌輸出造成任務停止判斷例外。ASCII 狀態標記保持不變；UTF-8 終端機顯示原始繁體中文。GUI 不受此限制。新增 CP1252、UTF-8 及無 stdout 回歸測試，不依賴 CI 強制設定 UTF-8 掩蓋問題。

終端機輸出回歸測試同時涵蓋 LF、CRLF 與平台預設換行，確認兩種換行皆能正確解析最終狀態標記，不強制改變使用者的終端機設定。

### 應用程式圖示與 Alpha 驗收

圖示由 app_icon.py 確定性生成，無第三方 runtime 依賴；macOS 使用 ICNS bundle、Windows 使用 ICO executable resource、Linux 封裝含 PNG 並設定 Tk 視窗圖示。Linux 不會自動安裝 desktop entry。實機外觀尚待驗收。見 [Alpha 驗收清單](docs/ALPHA-ACCEPTANCE.md)。

### 可選系統匣（Windows / Linux 實驗性）

Windows、Linux 主視窗可點「啟用系統匣」，使用 pystray / Pillow；打包納入這些依賴，來源碼模式未安裝時安全退回最小化。Windows 預計支援開啟、全部停止及結束程式選單；Linux Xorg backend 僅預設開啟動作，部分桌面環境或 Wayland 不顯示圖示。macOS 保留 Dock 最小化，未整合原生 menu bar（Tk 與 Cocoa event loop 相容性尚待驗證）。不使用 withdraw 隱藏唯一視窗，工作列/Dock 仍能恢復。所有 tray callback 經 queue 交給 Tk 主執行緒，退出仍沿用 Agent 清理保護。系統匣不等於開機自啟或關機後常駐；原生外觀及實際桌面行為尚需實機驗收。相關文件：https://pystray.readthedocs.io/en/latest/faq.html

### Agent 跨程序隔離

GUI 與 agent_loop.py 使用同一個本機鎖目錄 ~/.ci-autopilot-agent-locks，依 Repository/Branch、正規化工作區路徑及 Session 分別取得非阻塞 OS 檔案鎖。任務從等待 CI 至結束持有鎖；取得任一鎖失敗會停止並釋放已取得的鎖，程序結束時 OS 釋放，鎖檔不刪除。這是同帳號、同鎖目錄且遵守此協定的控制器之間的 advisory lock；不防止外部 Git/Codex 操作、其他帳號或不同機器，亦不涵蓋獨立單輪 codex_adapter.py。若 Agent 子程序在控制器崩潰後仍執行，仍需人工確認，原 Session running 狀態不會自動重播。

### Alpha 實機回報修正

GitHub 專案欄位接受 owner/repo、完整 HTTPS GitHub 專案首頁及 /actions 網址，正規化為 owner/repo。Workflow ID 可留空直到按「選擇分支與 CI」勾選；開始監控時若未選擇會顯示繁體中文操作提示，而非 Python int() 例外。手動輸入支援中英文逗號，拒絕空白項目、非正整數及不合法網址。ChatGPT 對話欄位仍需完整 https://chatgpt.com/c/... 或 https://chatgpt.com/g/.../c/...。不會自動猜測 Workflow 或改變監控範圍。

### HTTPS 憑證相容性（Alpha 實機回報修復）

GitHub API 連線使用 Python 嚴格 TLS 憑證及主機名稱驗證。預設系統信任庫加上隨 App 封裝的 certifi 公開 CA 集合；如已明確設定 SSL_CERT_FILE/SSL_CERT_DIR，則遵守該設定，不額外加入 certifi。來源碼執行前需 `python -m pip install -r requirements.txt`，用於安裝固定版本的 CA 憑證庫（不修改系統憑證）。PyInstaller 明確收集 certifi 資料；封裝的 --self-test 驗證 CA 可讀，--tls-self-test 在各平台 Runner 實際向 GitHub API 發送不含 Token 的 HTTPS 請求，驗證公開 CA 連線；HTTP 403/429 只代表 TLS 完成，不代表 GitHub 授權成功。憑證錯誤停止，不重試或降級至不安全連線。自訂代理或企業 CA 仍需由使用者核實並信任正確 CA；不得停用憑證驗證。

### 按鈕狀態辨識（實機 UI 改善）

暫時停用的操作按鈕使用淡灰文字（依原生主題支援程度）及明確的「⊘」前綴，停用時不能點擊或透過 Tab 聚焦；恢復可操作時移除前綴。此設計不依賴 macOS Aqua 是否接受自訂顏色。AI 狀態欄空白時確認按鈕停用，避免誤按導致停止監控。GUI 測試涵蓋監控、CI 就緒、停止及空白狀態欄轉換。

### Workflow 監控狀態改善

狀態分母固定為指定 Workflow 數，而非查到的 Run 數。依同一 HEAD SHA 分類：成功、非成功、略過／中立、排隊／等待、執行中、尚未完成、尚無執行紀錄。每個 Workflow 的所有匹配 Run 都完成且有結論才計入完成；缺少紀錄時提示檢查分支及觸發條件，不猜測是否選錯分支，不自動跳過。重複輪詢仍持續更新狀態，但相同連續文字不重複寫入 GUI 日誌。保留二次一致確認及已領取事件去重機制。macOS 部分實機證據已記錄於 Alpha 驗收文件。

### Workflow 名稱與分支提示

主畫面顯示選定 Workflow 名稱（從選擇視窗或目前 SHA 的 Run 名稱取得；只保存在本次應用程式執行期間，重啟後重新取得）。選擇分支與 CI 時額外查詢 repository 最近最多 100 筆 Actions Run，顯示各 Workflow 最近出現的最多兩個分支，並即時提示目前選取分支是否出現在樣本中。資料不足或查詢失敗只顯示提醒，不阻止合法的分支選擇，不推斷 Workflow 的觸發規則，也不自動變更監控設定。

### Alpha 版本識別及手動更新檢查

App 標題顯示 0.1.0-alpha、建置 Commit（CI checkout SHA）及平台。CI 打包會驗證 GITHUB_SHA 與 Git HEAD 一致並嵌入版本資訊；本機或來源碼執行顯示 Commit 未知，不假稱正式建置。按「檢查更新」才透過原有 GitHub 讀取授權查詢本專案 main HEAD、兩個 Workflow 最新匹配 Run 及對應平台未過期 Artifact；已知本機 Commit 時確認 main 為其後代，並在推薦前再次確認 HEAD。若目前 main 尚未通過兩個 Workflow，不推薦較舊封裝。查詢不修改設定、不自動下載、不自動安裝、不啟動程式；使用者明確點「開啟下載頁」才開啟 GitHub。此為 Alpha CI 建置檢查，非正式 Release 自動更新器，仍需實機驗收。

### 手動下載檔完整性驗證

檢查更新後，若 GitHub Artifact API 提供 SHA-256 與合理大小，啟用「驗證下載檔」。先透過「開啟下載頁」下載原始外層 ZIP，保留未解壓檔，再選擇驗證。App 比對 API 的外層大小、SHA-256，再確認外層只有對應平台封裝及校驗檔，逐流讀取內層 SHA-256，不解壓、不執行、不寫入安裝目錄。缺少可信摘要、格式不符或任一校驗失敗即不宣告成功。若瀏覽器自動解壓，需重新下載保留 ZIP。校驗只證明所選檔案符合已查詢的 CI 產物，不是程式碼簽章、安全審查或正式 Release。完成後由使用者停止任務、關閉 App、手動替換，保留原本本機設定；尚未實作自動安裝。驗證資料僅保留於此次更新查詢的記憶體。

### App 內下載並驗證（Alpha）

手動檢查更新後，若取得有效 Artifact ID、大小及 SHA-256，點「下載並驗證」並選擇目錄。使用 GitHub Actions 官方 Artifact ZIP API（https://docs.github.com/en/rest/actions/artifacts#download-an-artifact）；授權只送到 api.github.com，禁止自動轉址，另建不含 Token 的 HTTPS 下載請求，僅接受指定 GitHub/Azure 儲存網域，服務改變時可退回瀏覽器。限制下載大小、網路逾時與總下載時間，顯示進度並允許取消；在選取目錄建立唯一子目錄，先寫 download.part，雙層 SHA-256 通過後才改名為 ZIP。失敗或取消嘗試清理暫存目錄，程序強制終止或磁碟錯誤可能留下 .part。關閉 App 前先取消並等清理完成。下載不中斷監控，不解壓、不安裝、不執行、不自動重啟；仍須使用者確認並手動替換。CI 使用模擬下載服務測試，不代表已驗證真實 Token/短效下載網址或各平台實機。

### Alpha 安裝準備與舊版備份

標準名稱的已封裝 App、已查詢新版 Artifact 且所有專案停止時才啟用「備份並準備安裝」。由使用者選原始 ZIP 與 App 之外的目的地並確認。先保存現有設定，再於唯一目錄重新驗證原始 ZIP、取出已校驗的內層封裝（不解壓 App）、複製目前完整 App 到 old-application（macOS 用 ditto 保留 bundle 資源，Windows/Linux 保留 symlink），建立 PREPARED.json 與繁體中文安裝/復原指引。原 App 不修改；家目錄設定與 SQLite 保持原位，不回復舊收據。失敗嘗試移除新建的準備目錄，絕不刪除原 App。準備期間不可退出；此流程不會自動關閉監控、替換 App、執行新程式或自動回復。備份可供人工回復，但實際安裝、原生簽章與跨版本資料相容性仍待實機測試。更名的 App、來源碼及不符合標準封裝路徑不支援此功能。

### 更新替換核心（內部測試，未接 GUI）

update_swap.py 提供離線替換的內部 primitive：只接受標準 App 名稱及同一檔案系統的獨立 sibling staging 目錄，保留 previous 舊版、寫入狀態紀錄，先檢查 staged tree 再進行兩次 rename；新版驗證失敗時移至 failed 並嘗試恢復舊版，不刪除舊 App。若 OS 拒絕回復，保留可存取的樹及 journal，回報 RecoveryRequired。兩次 rename 各自為檔案系統操作，不是整體原子交易；斷電或強制終止可能需人工復原。此模組尚未整合解壓驗證及 App lifetime process exclusion，不能由執行中的 App 呼叫，也沒有公開安裝指令或 GUI 入口。呼叫者必須先建立可信、正確解壓的 staging tree 並持有排他執行保護。CI 以暫存目錄注入失敗驗證回復邏輯；五平台封裝另外執行 --verify-build <CI SHA>，比對內嵌 Commit 後執行離線 smoke test，不啟動 GUI、不觸碰使用者設定。這不等於完成自動安裝或實機復原。

### 安全解壓核心（內部 CI 驗證）

update_stage.py 僅將已信任的內層 ZIP/TAR.GZ 封裝展開至獨立私有暫存目錄，限制成員數、單檔與總展開大小，拒絕絕對路徑、路徑穿越、重複／大小寫碰撞、非目錄祖先及特殊檔案；Windows 拒絕連結與保留裝置名，Unix 連結限制在 App 樹內，最後解析 symlink chain。五平台打包流程額外解壓真正產出的封裝，再執行精確 Commit 離線 smoke test。macOS 此測試解壓不還原 AppleDouble/resource fork、ACL 或完整原生 metadata，並非正式 macOS 安裝器；尚需原生 metadata/簽章驗收。模組未接 GUI、未整合程序互斥或自動替換。不得將任意未驗證的封裝當成可信輸入。

### 桌面應用程式跨程序互斥

正式桌面入口啟動時先取得家目錄的 .ci-autopilot-desktop.lock，再讀取設定與開啟 SQLite；同一使用者的不同安裝位置或版本（支援此鎖的版本）共用鎖。第二個執行個體無法取得鎖時提示返回原視窗，不會初始化 App 或寫入專案資料。保留 lock 檔本身，OS 在程序退出（含異常終止）時釋放鎖。來源碼 GUI 測試可直接建立 App 使用隔離資料，不屬正式入口；離線 --self-test、--verify-build、--tls-self-test 不取得桌面鎖，也不讀寫使用者任務。此鎖僅保護遵守同一鎖協定的桌面程序，不阻止舊版或其他 CLI 直接存取資料，也不構成完整的自動安裝器。未整合 offline swap 與獨立 updater，不得在 App 執行中使用內部替換核心。跨程序測試涵蓋互斥、正常退出、異常退出及鎖不可用。

### 離線安裝整合核心（內部測試）

update_install.py 串接 desktop lifetime lock、重新查詢可信 GitHub CI/Artifact metadata、原始 ZIP 雙層驗證、獨立 staging、舊版與新版 Commit 健康檢查、目錄切換及復原 journal。只接受已知舊 Commit 與指定新版 Commit，不信任本機 receipt 的 hash，更新候選改變時中止。鎖在查詢前取得並持有至切換／回復完成。測試使用隔離暫存目錄及模擬 GitHub/健康檢查，不會替換實際 App；尚未封裝獨立安裝器或接 GUI、尚未完成真實新版啟動驗收。內部核心僅允許 Windows/Linux 目標，macOS 原生 metadata、簽章及公證未完成前拒絕安裝。舊版或其他不遵守鎖協定的程序必須先由呼叫者確認關閉，不可從正在執行的 App 呼叫此函式。

### macOS 原生封裝驗證（CI）

macOS 兩種架構的打包流程在既有安全解壓測試通過後，對本機 CI 自己建立的 ZIP 額外執行原生 ditto 解壓。比較原始及解壓 App 的目錄結構、資料分支 SHA-256、相對 symlink、執行位元；對兩份 App 執行 codesign --verify --deep --strict，最後執行解壓後的 Commit 健康檢查。單元測試另外使用原生工具驗證測試檔的 Resource Fork 與自訂 extended attribute 能往返保存。嚴格簽章完整性檢查不代表已取得 Developer ID 或 Apple notarization。原生解壓函式僅供 CI 自產封裝驗證，不接收使用者下載的任意 ZIP；目前 macOS 自動安裝仍停用，不修改現有 App，也不宣告所有 ACL/metadata 已比對。

### macOS 離線安裝核心整合（尚無公開安裝器）

離線安裝核心現在接受五個原生平台。macOS 只在重新查詢 GitHub 候選並完成外層及內層 SHA-256 後，對私有封裝執行 bounded reference extraction 與 native ditto extraction；兩份樹的資料分支、連結及執行位元必須一致，原生還原的 App 必須通過 strict codesign 驗證。CI 以實際自產封裝走相同 native staging 路徑。切換前後健康檢查均包含簽章完整性驗證，失敗沿用既有復原 journal。保留 quarantine、不重新簽章、不繞過 Gatekeeper；沒有 Developer ID 或公證證明，無法保證實機可直接啟動。此核心仍只供內部測試，未提供使用者安裝命令、獨立安裝器或 GUI 操作；先前「macOS 停用」的說明僅適用先前版本，GUI 自動安裝仍停用。

### 獨立更新器執行入口（內部 Alpha）

update_helper.py 會將目前完整 App 複製到獨立的 CI-AutoPilot-updater-* 目錄，建立不含 Token 的 plan.json；原 App 不修改。內部 --run-offline-update 僅允許 frozen 的獨立複本，核對計畫位置、平台、複本內嵌舊 Commit、安裝目錄及新 Commit，且每個計畫只能執行一次（started 保留，崩潰後不重播）。核心持有 desktop lifetime lock，重新取得 GitHub 授權及 CI/Artifact 資料，再進行更新交易。result.json 只記錄結果、Commit 及必要復原位置，不保存原始例外或 Token。五平台打包使用完整複製 App 的 --updater-self-test 驗證獨立執行環境與 Commit；單元測試模擬更新成功、忙碌、失敗、重播與錯誤計畫。尚未提供 GUI 啟動或自動關閉／重啟、未驗證真實安裝交易；計畫中斷或結果寫入失敗需人工檢查 journal。舊版及不遵守鎖協定的程序仍須先退出。不提供一般使用者自行執行內部安裝命令。

### 實驗性 GUI 更新交接

已知 CI Commit 的標準封裝 App、候選平台相符且所有專案停止時，才啟用「退出並安裝更新（實驗）」。先選原始 Artifact 與獨立更新器目錄，確認準備；背景驗證封裝及複製完整 App。完成後再次確認、重新檢查任務狀態並儲存設定，啟動獨立複本成功才退出 GUI。更新器等待原 PID 退出（Windows 使用 process handle，Unix 輪詢 PID，最多 60 秒），再取得 lifetime lock 及重新驗證 GitHub 候選。若等待逾時或鎖不可用，停止且不自動重試。結果以提示視窗及 result.json 呈現，需手動啟動新版，不會自動恢復監控。舊版／其他不遵守互斥的程序須由使用者先關閉；本功能尚未實機驗收，仍可選擇人工安裝。取消後獨立複本保留於所選目錄，可人工清理；不要刪除仍在執行的更新器或復原備份。

### 更新成功後選擇重啟

更新器僅在更新交易與結果寫入均成功時提供「立即開啟新版」確認。重啟前再次核對 plan/result 的舊新版 Commit 與離線健康檢查，以獨立 native runtime 啟動原安裝位置的新版，不啟動備份、不帶入續接參數、不自動恢復監控。使用者可拒絕重啟，失敗時提示手動檢查。更新器複本與 journal 不自動刪除：請先確認新版正常開啟且不再需要復原，再人工清理已退出的更新器目錄；保留舊版備份直到實機驗收完成。成功啟動程序不等於已驗證 GUI 正常呈現。

### GitHub API 授權轉址隔離

一般 API 查詢與 Artifact 下載均禁止 urllib 自動 HTTP redirect。一般查詢若收到 3xx（包含同站重新命名／搬移）會安全停止，請確認專案名稱，不向轉址目的地傳送 Bearer Token；Artifact API 仍僅接受預期 302，再以沒有 Authorization 的獨立請求存取允許的 HTTPS 儲存主機。額外拒絕空 userinfo、反斜線與控制字元。測試使用模擬 HTTPS 回應及實際 redirect handler，不連線外部測試站點；TLS 驗證策略不變。

### macOS 原生 Menu Bar（實驗性）

macOS 新增「啟用選單列」，使用 PyObjC Cocoa NSStatusBar，保留 Dock 與 Tk 主視窗。選單列顯示 CI 活躍／就緒數量，選單顯示總專案數、開啟主視窗、全部停止、結束程式；不顯示私人 repo 名稱或對話網址。Cocoa action 只寫入事件佇列，Tk 主執行緒沿用既有停止／退出保護，不啟動第二個 Cocoa event loop。原生 backend 無法初始化時退回 Dock 最小化。macOS 打包包含固定版本 pyobjc-core / pyobjc-framework-Cocoa 12.2.2；來源碼模式可選用 requirements-macos.txt。原生 GUI CI 驗證 status item 建立、計數、action dispatch、重複啟用及移除；封裝 smoke test 檢查 backend 可載入。此為可選功能，不是開機自動啟動或睡眠後持續監控；macOS Commit ca1d309 的選單列啟用、最小化、恢復、監控數字更新及全部停止已獲使用者實機回報通過（8/8），詳見 [Alpha 驗收清單](docs/ALPHA-ACCEPTANCE.md)。結束程式與其餘未回報項目仍待驗收。Windows/Linux 原有系統匣不變。

### macOS 核心續接實機驗收

ca1d309 的使用者回報兩階段共 16/16 項通過，包括 Menu Bar 基本操作、CI 全部完成判斷、剪貼簿與指定 ChatGPT 對話、人工送出與 COMPLETED 回填、重啟保留續接紀錄且不自動續接。詳見 [Alpha 驗收清單](docs/ALPHA-ACCEPTANCE.md)。Codex Agent、全自動網頁續接、自動更新交易與其他平台實機仍未驗收。網頁全自動續接目前未實現。

### macOS 圖示顯示修正

依使用者回報的小尺寸圖示異常，改為較粗、對比鮮明的 CI 流程與完成標記，透明圓角、無小字。macOS 不再手動組合 ICNS resource tags，而使用原生 iconutil 產出 16/32/128/256/512 logical size 及各 @2x 表示；sips 實際解碼檢查，打包後核對 Info.plist 指向的圖示與來源檔完全相同並再解碼。Windows ICO 與 Linux PNG 同步使用新圖案，無新增第三方依賴。新增小尺寸透明度及可見色彩回歸測試；原始異常究竟來自編碼或 Finder/Dock 快取尚未確定，但 ba6523d 已取得使用者實機回報 6/6 通過，包含 Finder、Dock、Launchpad／啟動器圖示及 Menu Bar；詳見 [Alpha 驗收清單](docs/ALPHA-ACCEPTANCE.md)。此修正不變更使用者資料、AI 續接邏輯或 Gatekeeper 設定。

### Web 人工確認的直接續接（CONTINUE）

回填 CONTINUE 不再直接停止任務。只允許等待確認回覆的綁定，使用者確認最新完整回覆後，SQLite 交易檢查續接輪數與連敗上限、累計一輪且保留 CI 連敗數，維持 awaiting_response，再複製續接文字與開啟原對話。此輪不產生虛假的 CI 收據；「本機 CI 續接紀錄」仍只顯示 CI 事件，輪數上限則包含直接續接。取消確認不領取，不開啟瀏覽器；錯誤時不自動重播。手動輸入無法驗證遠端回覆 ID 或防止使用者重貼舊 marker，每次必須自行確認最新回覆。仍非 Web 全自動續接，無 DOM 擷取、無自動送出、無本地 Agent 變更。

### Web CI 事件去重強化

CI 收據仍保留完整 SHA / Run ID / Attempt / Conclusion 供歷史查詢，但續接資格改為同一綁定、同一 SHA 的歷史 Run ID 與最高 Attempt；只變更 Conclusion、部分舊 Run 從回應消失、或既有 Run Attempt 倒退，不能觸發續接。只有全數指定 Workflow 完成、兩次一致觀察、至少一筆新增 Run ID 或較新 Attempt 且沒有已知 Attempt 倒退，才允許領取；點擊後再驗證完整事件，SQLite 交易內再次比對歷史並套用上限。新 SHA 仍可有新 CI 事件，已領取 SHA 的舊紀錄不因重啟或重設計數而失效。未引入額外 schema 或新資料庫；既有收據直接生效。此為人工確認 Web 模式的安全強化，不會自動送出或取得 ChatGPT 回覆。測試涵蓋結果變化、消失的 Run、重跑、Attempt 倒退、重啟及並行競爭。

### WAIT_CI 狀態轉換防護

只有同一綁定的本機 checkpoint 為 awaiting_response 時，回填 WAIT_CI 才能啟動監控。SQLite 原子條件更新將其轉為 monitoring；重複確認、已停止、暫停、就緒、驗證中或沒有待確認回覆時不會啟動／重啟 worker，也不會修改原 checkpoint。首次啟動請使用「開始監控」。重啟後待確認回覆仍可手動回填；若程式在狀態轉換後中斷，依 monitoring 恢復提示手動開始。新增跨程序競爭與 GUI 回歸測試。此機制僅驗證本機狀態，無法驗證遠端回覆是否為最新，仍需使用者確認且不構成 Web 全自動續接。

### Web 續接整合實機驗收

56e8a45 已取得使用者回報 9/9 通過：指定對話開啟、CONTINUE 確認後直接續接、WAIT_CI 恢復及重複確認防護、CI 收據去重、COMPLETED 停止、重啟不自動續接及版本辨識。與先前 22 項合計 31 項操作通過（跨版本且包含重複操作）。詳見 [Alpha 驗收清單](docs/ALPHA-ACCEPTANCE.md)。人工確認流程已完成上述實機驗收；仍非無人值守 Web 閉環。下一步依 [WEB-FIRST.md](docs/WEB-FIRST.md) 的官方整合條件，不以其他功能擴充替代核心目標。本地 Agent 暫緩。

### Chrome Extension：Web Companion 第一階段

新增 [chrome-extension](chrome-extension/README.md)，Manifest V3 + TypeScript，明確點擊才選擇目前對話、儲存本機網址與續接文字、複製文字及切換唯一相符分頁。無相符分頁才開啟指定網址，不讀網頁內容、不自動送出、不存登入憑證。一般 CI 的 Linux job 編譯、執行模擬分頁測試並上傳獨立 Chrome artifact。尚未接桌面 Native Messaging、尚未在真實 Chrome 驗收；既有桌面功能不變。完整 Web 自動化尚未實作，剩餘需求見 WEB-FIRST.md。無需本地 Agent。

### Native Messaging 第二階段：通訊原型

新增 native_host.py 的二進位 framing、指定 Extension ID／origin 驗證、16 KiB 限制、版本化 hello 握手，以及 TypeScript 回覆驗證。三平台 Python subprocess 測試與 Linux Node→Python 真實 pipe 相容性測試；尚未安裝原生 host、未連線實際 Chrome、未傳輸任務或操作對話。下一步為明確的本機配對、註冊及卸載，完整規格見 [Native Messaging](docs/NATIVE-MESSAGING.md)。

### Native Messaging 第三階段：macOS 配對與註冊

新增 native_install.py，目前帳號的 Chrome 原生主機註冊與解除註冊，固定 Extension ID、絕對 Python 路徑及私有複本，不覆蓋同名 Host。Chrome Extension 0.1.1 新增 nativeMessaging 權限及「複製 Extension ID／測試本機 Host」。測試僅版本化 hello；未交換桌面任務或 ChatGPT 回覆，尚待真實 Chrome 驗收。詳見 [安裝說明](chrome-extension/README.md) 及 [通訊規格](docs/NATIVE-MESSAGING.md)。

### Chrome 一次性桌面交接（Phase 4）

macOS 新增「交給 Chrome（一次性）」，沿用 CI 再驗證與原子收據交易，在同一 ledger 增加 browser_handoffs 表。有效期三分鐘、指定 canonical URL、僅 pending 回覆狀態可原子領取一次，停止或回填 WAIT_CI 撤銷未領取資料。Chrome Extension **0.1.4（Native Messaging Protocol v2）** 的明確領取按鈕透過已配對 Host 取得續接文字、網址與 turn_id，並依 canonical 對話網址分別保存輪次；使用者可載入指定輪次、核對最新完整回覆、貼入最終 AUTO 標記並回報桌面。桌面會比對回報 turn_id 後才執行 CONTINUE／WAIT_CI／停止轉換。仍不自動送出、不擷取對話、不自動判定回覆完成。原桌面人工續接路徑保留；新舊 Host 必須配對更新，舊版需依文件安全解除註冊並重新安裝。Native Messaging 與資料庫交易的跨程序中斷仍需人工核對；真實 Chrome／Host／桌面實機驗收尚未完成。詳見 [Native Messaging](docs/NATIVE-MESSAGING.md) 與 [整合候選評估](docs/INTEGRATION-CANDIDATES.md)。

### CI 就緒自動開啟指定對話（可選）

專案分頁新增預設關閉的「CI 就緒時自動開啟指定對話（僅本次工作階段）」；明確勾選後，既有監控判定全部指定 Workflow 就緒時，以系統預設瀏覽器開啟正規化指定 ChatGPT 對話網址，同一監控階段同一事件只嘗試一次。若希望使用 Chrome，請將 Chrome 設為系統預設瀏覽器。停止、暫停或重啟 App 不保留勾選；正常 WAIT_CI 續接保留本次工作階段選擇。不領取 CI、不寫入剪貼簿、不送出訊息、不讀取回覆；瀏覽器開啟失敗不影響人工續接按鈕。自動開啟僅是導航，不代表 Web 自動續接完成。
