# CI-AutoPilot

個人用 GitHub Actions 開發續接工具。Python 3.12 + Tkinter，無外部伺服器、無資料庫、無 Python 第三方執行期套件。

## 初版使用方式

1. 安裝 Python 3.12（含 Tkinter）及 GitHub CLI。
2. 執行 `gh auth login`：登入 GitHub 以取得讀取 Actions 的授權；也可透過環境變數 GH_TOKEN 使用 Actions: read、Contents: read 的 fine-grained token。程式不儲存 token。
3. 執行 `gh workflow list -R OWNER/REPO`：列出可監控的 Workflow 與 ID，不會修改專案。
4. 在本專案目錄執行 `python desktop.py`：開啟桌面程式（部分 macOS/Linux 使用 python3）。
5. 填入 owner/repo、branch、指定 Workflow ID（逗號分隔）及 ChatGPT 對話網址，開始監控。
6. 每 30 秒檢查目前 branch HEAD 的所有指定 Workflow；同一結果連續兩次確認後通知，成功、失敗、取消均可觸發。
7. 按「複製繼續並開啟對話」，自行貼上並送出；AI 回覆後可貼入最後一行狀態標記。

## 限制

初版單視窗單任務，完成後暫停輪詢；重新啟動會重新檢查目前 HEAD，未實作持久化去重。只支援 branch HEAD 的 workflow runs，不支援 PR merge SHA 或跨 commit 的下游 workflow。條件式未觸發的指定 workflow 會一直等待，請選擇確定會觸發的 workflow。API 錯誤時暫停，避免錯誤觸發。
網頁模式只提供使用者確認的續接操作，不擷取網頁輸出、不自動送出訊息。後續另行整合官方 Agent 無人值守模式。
尚未完成三平台實機測試、安裝包及多任務管理。

## Tests

`python -m unittest -v`：執行 CI 判斷、狀態標記與 URL 驗證的單元測試，不會連線 GitHub。
