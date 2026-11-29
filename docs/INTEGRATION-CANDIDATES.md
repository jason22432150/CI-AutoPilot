# 既有 ChatGPT 對話整合候選評估（2026-11-29）

本文件只評估**受支援且經授權**、可保留既有 Web 對話上下文的整合路徑。不代表已實作或已通過實機驗收。禁止 Cookie／DOM 擷取、未授權自動送出，也不得改用獨立 API Conversation 或本地 Codex Session 取代既有對話。

## 需求對照

| 能力 | 必要性 |
|---|---|
| 開啟指定既有對話 | 已有桌面 `webbrowser`／Extension tabs；可選自動導航 |
| 提交專案設定的續接提示詞 | 尚未有經驗證的授權送出介面 |
| 可靠確認 AI 回覆完成 | 尚未有完成訊號 |
| 取得最終 AUTO 狀態並回傳桌面 | 人工 marker 已驗收；自動通道未完成 |

## 候選 A：Apps SDK `sendFollowUpMessage` / MCP Apps UI

官方文件（[Add UI to your MCP server](https://developers.openai.com/plugins/build/chatgpt-ui)）指出：`window.openai.sendFollowUpMessage` 是 ChatGPT App **widget iframe 內**的相容別名，對應 MCP Apps 的 `ui/message`。

**結論：不能直接作為 Chrome Extension 或桌面 App 對任意 `chatgpt.com/c/...` 送出提示詞的管道。**

- 僅在模型已呼叫工具並渲染 App UI 後，由 widget 觸發 follow-up。
- 無法從 Extension popup／Native Host／外部行程呼叫。
- 建立 ChatGPT App（MCP + UI）可作為**長期**研究方向，但前提是使用者在該既有對話／專案中已安裝並啟用該 App；尚不能證明可無人值守地對任意既有對話送出第一則續接提示詞。
- **狀態：候選，未驗證。** 本里程碑不實作 Apps SDK App。

## 候選 B：模型主動呼叫 MCP 工具回報狀態

若使用者將本機或受控 MCP server 連到該 ChatGPT 專案／對話，模型可在完成回合後呼叫例如 `report_ci_status` 的工具，把 AUTO 狀態送到本機。

**優點**

- 屬文件化、使用者授權的工具呼叫，不是網頁刮取。
- 可保留既有對話的專案設定與其他工具環境（前提是 connector 掛在同一對話／專案）。

**風險與缺口**

- 仍**不能**解決「自動把續接提示詞送進對話」；只解決狀態回傳。
- 本機 MCP 通常需 Secure MCP Tunnel／connector 運作與保活；既有對話在 connector 中斷後可能失去工具目錄（需重連或新對話），見社群與 OpenAI tunnel-client 說明。
- 模型可能漏呼叫工具；未知／缺狀態仍須 fail-closed。
- 引入 MCP SDK 或外部 tunnel 元件需另評估相依與最小權限。

**狀態：候選，未驗證。** 可與 Phase 5 Native Messaging 狀態通道共用 ledger 語意，但本階段不實作 MCP server。

## 候選 C：Native Messaging `report_status`（本階段實作）

延續既有 Python Host／Extension 協定，在桌面 claim 後發放一次性 `turn_id`；Extension 在使用者確認最終 AUTO 標記後，經 Native Messaging 回報桌面。

**能力邊界**

- **不做**自動送出或回覆擷取。
- **做** browser→desktop 的結構化狀態通道、任務輪次關聯、重複／錯對話／未知狀態 fail-closed。
- 保留桌面人工貼 marker 為備援；兩者競爭時以 SQLite 原子領取為準。

**狀態：協定與桌面整合可離線測試；真實 Chrome 實機仍屬 M01／M04 驗收項。**

## 明確排除

- Content Script 讀取 ChatGPT DOM、模擬輸入框送出、讀取 Cookie／localStorage session。
- 以 OpenAI Responses／Assistants／獨立 Codex Session 假裝成既有 Web 對話。
- 未經驗證就宣稱 Apps SDK 或 MCP 已打通無人值守閉環。

## 建議順序

1. 完成並驗收 Native Messaging 狀態回傳（本文件候選 C）。
2. 在受控環境評估候選 B（MCP 工具回報）是否可掛在使用者指定的既有專案對話。
3. 僅在 B 不足且使用者願意安裝 ChatGPT App 時，再驗證候選 A 是否能覆蓋「送出提示詞」。
