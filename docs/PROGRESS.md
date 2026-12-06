# 開發進度
日期：2026-12-06。規劃基準 M00-T01-R01：文件記錄，不修改執行程式碼。此準備工作不列入 60 項開發驗收。核心路線 1/60 完成正式驗收（非既有產品完成度）；M01-T01 審查已完成。新增選配 M08-T07：0/1，尚未開始。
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
## 下一步
M01-T02-R02：Chrome 多對話輪次隔離及回歸測試。後續 M01-T03 修正剩餘問題，M01-T04 實機驗收。M08-T07 不提前中斷核心路線。
