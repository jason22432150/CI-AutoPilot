# M01-T01 — PR #1 靜態程式碼與安全性審查

日期：2026-12-06。審查固定 head: 9eac166eb001d99debb7f6362a368d4aed5d7847；base: 524052ec323b68e9f469c9dffeea09cd39b79df3。PR #1 尚未合併。
範圍：18 個變更檔案的 patch、相關 Python/TypeScript 核心、GUI 狀態轉換、安裝器、現有測試及文件。靜態審查，不是完整安全稽核、實機測試或新增測試執行。既有 CI #61/#62 已成功，不能排除以下問題。

## 結論
暫不建議合併。先以 M01-T02 加入具針對性的測試，M01-T03 修正後驗證；真實 Chrome/桌面實機仍屬 M01-T04。以下 P1/P2 僅為本審查優先級。

| ID | 優先 | 狀態 | 問題 |
|---|---|---|---|
| M01-F01 | P1 | 靜態確認 | Chrome 單一 activeTurn 導致跨對話覆蓋 |
| M01-F02 | P1 | 靜態確認 | 新版解除註冊拒絕舊版 manifest |
| M01-F03 | P1 | 靜態確認 | 狀態輪詢忽略 SQLite 例外 |
| M01-F04 | P1 | 靜態確認中斷窗口；後果待測 | 先刪 inbox 再套用 GUI 狀態 |
| M01-F05 | P2 | 測試缺口 | 真正 GUI 回傳流程及協定升級未覆蓋 |

### M01-F01 — 對話輪次隔離
證據：chrome-extension/src/popup.ts:26, 103–114, 119–141。全域 TURN_KEY="activeTurn"，領取 B 後 set 會覆蓋 A，回報成功又直接 remove 同一欄位。單一 popup busy 不提供跨 popup 排他。
影響：多專案交接後舊輪次無法從 Chrome 回傳；人工桌面備援仍可用，不代表 Host 接受錯誤 URL/turn。
驗收：每個 canonical conversation 獨立儲存；以 A/B 領取、切換、各自回報、清除、舊輪次拒絕、並行 popup 及中斷測試。不得讓舊 ACK 刪除新 turn，儲存失敗不自動重領。

### M01-F02 — Native Host 舊版解除註冊
證據：native_install.py:12,52–56,95–105；base description 為 "CI-AutoPilot Web Companion (hello handshake only)"，PR 改成 "CI-AutoPilot Web Companion (hello, handoff, status report)"。uninstall 比較整份 manifest_bytes，故用新程式解除舊版註冊必拒絕。chrome-extension/README.md Phase 5 未清楚區分舊/新版解除註冊工具。
影響：使用既有 0.1.2 Host 的使用者無法依新工具順利升級；拒絕本身是安全防護，不應改成任意覆寫。
驗收：以隔離 temporary home 建立舊版 manifest，再測試明確允許的歷史 manifest 或舊版卸載→新版安裝流程；錯誤 origin、path、額外檔案、symlink、未知 description 仍拒絕，更新文件說明版本與復原。不可要求停用安全防護。

### M01-F03 — 狀態輪詢錯誤可見性
證據：desktop.py:806–818 load_checkpoint/consume_status 的 Exception 直接 return；App.drain 每 200 ms 呼叫 panel.drain，SQLite 連線 timeout 5 秒（ledger.py:30）。
影響：資料庫持續失敗時可能長期無提示；同步等待可能使 GUI 卡頓（尚未量測）。不可把無法讀取解釋為沒有狀態。
驗收：注入讀取/交易失敗及 busy lock，驗證可見錯誤、有限重試或安全暫停、日誌不暴露秘密、GUI 可操作、不得重播。先定義失敗狀態與恢復策略，不任意刪除資料。

### M01-F04 — 領取與套用不是一個持久化轉換
證據：ledger.py:129–149 在 BEGIN IMMEDIATE 中刪除 inbox 並提交，desktop.py:816–818 隨後 apply_status_tag。WAIT_CI 後續可能在 save/start/resume_wait_ci 失敗（482–529）；CONTINUE 仍需使用者確認（766–804）；stop 也可能無法寫入 checkpoint。兩步之間程序崩潰會遺失已回報的 tag，checkpoint 可能仍是 awaiting_response。
影響：恢復時依人工確認，不等於自動重播；目前不能保證已 ACK 狀態可復原。24h TTL 只限制尚未 report 的 active_turn；inbox 已接收後的延遲消費政策需要明確定義，不自行宣告過期。
驗收：故障注入於 inbox 領取前後、狀態轉換前後、使用者取消、持久化失敗及程序重啟；保留可稽核的待套用/不確定狀態，或在同交易完成可持久化轉換；禁止自動重送。桌面人工與 Chrome 回報競爭只允許一次有效轉換；保留人工復原。

### M01-F05 — 整合測試與協定相容性
證據：test_status_report.py 有 7 項 fixture 測試（重複、錯 URL/turn、未知、停止、清除競爭、並行及非法 URL）；test_desktop_gui.py 的 PR 修改只增加 handoff turn_id 檢查，沒有新 GUI inbox→AUTO 分支測試。native-protocol.ts verifyHello/verifyTake 嚴格要求新 capability/payload，但 protocol VERSION 仍 1；舊 host 可能先領取一次性交接，再由新版 extension 拒絕回覆。
驗收：確認相容版本及 capability 才允許具副作用的領取，測試新舊組合及不確定 ACK；實測 GUI 的 WAIT_CI、CONTINUE 確認/取消、COMPLETED、BLOCKED、未知、停止後遲到回報。使用者手動輸入 marker 不是遠端完整回覆證明；不新增 DOM 擷取或自動送出。

## 已確認的既有防護
- Native framing 限長、嚴格 JSON、request ID、canonical URL、指定 extension origin、單次回報及交易、未知 marker 安全停止。
- 本機 origin 引數不是對同 UID 惡意程序的獨立認證；既有信任邊界應維持明確。
- Chrome host permission 限 chatgpt.com，無 content script，沒有網頁擷取或登入憑證存取；不宣稱無人值守。
- 手動續接、CI receipts/budget/checkpoint 不應因修正而失效。
## 後續
M01-T02 先補 regression fixtures（F01–F05），M01-T03 實作必要修正。通過相符 SHA 的 CI 後再進行 M01-T04 實機。此文件不是 PR 批准或合併授權。
