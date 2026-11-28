# CI-AutoPilot

個人用 GitHub Actions 開發續接工具。Python 3.12 + Tkinter，無外部伺服器或資料庫服務，無 Python 第三方執行期套件。

## 使用方式

1. 安裝 Python 3.12（含 Tkinter）及 GitHub CLI。
2. 執行 `gh auth login`：登入 GitHub 以取得讀取 Actions 的授權；也可透過環境變數 GH_TOKEN 使用 Actions: read、Contents: read 的 fine-grained token。程式不儲存 token。
3. 可直接使用 GUI「選擇分支與 CI」讀取分支及啟用的 Workflow；也可執行 `gh workflow list -R OWNER/REPO` 手動列出 ID，不會修改專案。
4. 在本專案目錄執行 `python desktop.py`：開啟桌面程式（部分 macOS/Linux 使用 python3）。
5. 點選「新增專案」，各分頁填入 owner/repo、branch、指定 Workflow ID（逗號分隔）及 ChatGPT 對話網址，分別開始監控。
6. 每個分頁獨立每 30 秒檢查目前 branch HEAD 的所有指定 Workflow；同一結果連續兩次確認後通知，成功、失敗、取消均可觸發。
7. 按「複製繼續並開啟對話」，自行貼上並送出；AI 回覆後貼入最後一行狀態標記並確認。若標記為 CONTINUE 或 WAIT_CI，程式立即開始可取消的 300 秒倒數；倒數結束才查詢 GitHub，之後每 30 秒查詢直到所有指定 Workflow 完成，並經連續兩次一致確認。HUMAN_REQUIRED、COMPLETED、CONTEXT_LIMIT、BLOCKED 或無法辨識的標記立即停止。首次手動開始監控不需要等待 5 分鐘。
8. 可儲存設定、移除分頁或全部停止。重新開啟程式會載入專案清單，但不自動啟動監控。舊版單專案設定自動遷移。

## 限制

相同 repo/branch 或 ChatGPT 對話只能有一個活躍任務，避免重複續接。完成通知後暫停輪詢；點擊續接前重新查詢 HEAD 與 CI，狀態變更即暫停。已領取的 CI 事件以本機 SQLite 收據保存（~/.ci-autopilot-receipts.sqlite3），重新啟動或不同程式實例也不重複領取；重新執行 Workflow 產生不同 attempt 時可再次通知。收據在複製前寫入，若後續剪貼簿或瀏覽器失敗，請自行手動續接，避免重複發送。第一次啟動仍會檢查當前 HEAD，即使 CI 已在啟動前完成。只支援 branch HEAD 的 workflow runs，不支援 PR merge SHA 或跨 commit 的下游 workflow。條件式未觸發的指定 workflow 會一直等待。暫時性網路錯誤、分支更新、部分 HTTP 5xx 及限流會依退避時間重試最多 5 次，遵守 Retry-After / RateLimit-Reset；等待超過一小時、憑證錯誤、權限問題或重試耗盡時暫停。分支及 Workflow 選單僅列出目前已啟用的 Workflow，不代表每次 push 都會觸發。
網頁模式只提供使用者確認的續接操作，不擷取網頁輸出、不自動送出訊息。後續另行整合官方 Agent 無人值守模式。
尚未完成三平台實機測試與安裝包。

## Tests

`python -m unittest -v`：執行 CI 判斷、狀態標記、URL 驗證、專案設定與隔離的單元測試，不會連線 GitHub。

### 五分鐘續接規則

等待時間從使用者確認 AI 回覆狀態開始計算，而非從瀏覽器實際生成結束時間計算；目前沒有自動偵測 ChatGPT 網頁回覆結束。倒數不發出 GitHub API 查詢，停止或移除任務可取消倒數。已領取的 CI 結果不會再次觸發，即使 AI 回覆 CONTINUE；若該回合不產生新 CI，需人工續接。後續官方 Agent adapter 可共用此等待邏輯。
