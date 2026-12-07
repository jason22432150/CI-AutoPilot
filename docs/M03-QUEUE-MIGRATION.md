# M03-T01-R01 — SQLite 智慧訊息佇列資料模型

日期：2026-12-07。本階段僅建立獨立 `queue_schema.py` Migration API 與 `test_queue_schema.py` 離線測試。**未接入桌面 GUI、Native Host、ChatGPT、CI 派發或自動送出**；保留既有人工續接與 Mock Adapter 安全界線。

## Schema 與相容性

- Queue schema 版本 `1` 由 `queue_schema_meta` 的 `message_queue` 項目獨立追蹤，不修改其他模組的 `PRAGMA user_version`。
- 新增 `queue_items`（item_id、binding、conversation_key、prompt、position、priority、trigger_kind、trigger_payload、state、created_at、updated_at）、`queue_settings`（binding、paused）及索引。
- `conversation_key` 的部分唯一索引禁止同一**已正規化**對話同時存在多筆 reserved／send_uncertain／submitted／awaiting_response 訊息；正規化、跨專案與原子領取由 M03-T02 實作，不能用這個索引代替遠端送出證據。
- 不修改、不刪除或重設 `receipts`、`budgets`、`checkpoints`、`browser_handoffs`，亦不覆寫 PR #1 尚未合併的 `active_turns`、`status_inbox`。
- 新增表、索引與 Schema 版本登記在**同一 SQLite Transaction**；SQL 失敗全部回滾。未知或不完整版本直接停止，不嘗試自動修補。

## 備份及回復原則

已存在其他資料表的 SQLite 資料庫，在 Migration 前**必須指定**不同於來源且尚不存在的 `backup_to` 路徑。透過 SQLite Online Backup API 先建立快照並檢查完整性；不覆寫既有備份。POSIX 以 0600 建立備份，Windows 仍須檢查繼承的 ACL。備份可能含對話資訊、提示詞與 CI 收據，應保存在私有目錄，絕不可提交公開 Repository。

**此模組不提供公開升級或還原指令，亦未於正式 App 啟用。** 未來整合前須先停止桌面程式、Native Host 及其他寫入程序並確保互斥；Online Backup 是單一時間點快照，不是跨程序停止寫入的保證。

Migration 失敗時應保留原 DB 和備份，確認收據及計數未變後停止處理，不自動重播 AI 訊息。成功升級後若要回復舊版，先確實關閉寫入者、將現有 DB 移到私有保留位置，核對備份完整性及新舊資料差異，再人工決定是否還原。**直接回到舊快照會失去備份後新增的所有 CI 收據、佇列資料與狀態**，因此不得由 App 自動覆寫。

## 驗證範圍與後續

11 項暫存 SQLite 測試涵蓋空白新庫、舊六表資料保留、事前備份與重複升級、必須備份、備份不覆寫、相同來源路徑拒絕、中途 SQL 失敗回滾、不支援新版本、不完整索引、`user_version` 不變、同對話防重複執行及無效提示／狀態拒絕。這是離線測試，不是使用者真實 DB、Chrome 或 OS 實機驗收。

下一任務 `M03-T02`：在 Mock Adapter 上建立 queue service、`conversation_key` 正規化、跨專案隔離、原子領取及失敗安全停止；未取得可信原對話送出與完整回覆證據之前，不啟用正式自動派發。
