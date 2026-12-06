import { conversationUrl, handoff, settings, type Browser, type Tab } from "./core.js";
import { HOST, hello, verifyHello, take, verifyTake, report, verifyReport, checkedNativeCall, IncompatibleHost } from "./native-protocol.js";
import { TurnStore, SETTINGS_KEY, exclusiveLock, type Turn } from "./turn-storage.js";
declare const chrome: {
  runtime: {id: string; sendNativeMessage(host: string, request: unknown): Promise<unknown>};
  tabs: {
    query(query: {url?: string; active?: boolean; currentWindow?: boolean}): Promise<Tab[]>;
    get(id: number): Promise<Tab>;
    update(id: number, properties: {active: boolean}): Promise<Tab>;
    create(properties: {url: string; active: boolean}): Promise<Tab>;
  };
  windows: {update(id: number, properties: {focused: boolean}): Promise<unknown>};
  storage: {local: {
    get(key: string | string[]): Promise<Record<string, unknown>>;
    set(items: Record<string, unknown>): Promise<void>;
    remove(key: string | string[]): Promise<void>;
  }};
  extension: {inIncognitoContext: boolean};
};
const $ = <T extends HTMLElement>(id: string): T => document.getElementById(id) as T;
const url = $<HTMLInputElement>("url");
const message = $<HTMLTextAreaElement>("message");
const marker = $<HTMLTextAreaElement>("marker");
const status = $("status");
const controls = Array.from(document.querySelectorAll<HTMLButtonElement>("button"));
const store = new TurnStore(chrome.storage.local, exclusiveLock(navigator.locks));
const turnInfo = $("turn-info");
let selectedTurn: Turn | null = null;
function selectTurn(turn: Turn | null) {
  selectedTurn = turn;
  marker.value = "";
  turnInfo.textContent = turn ? "已載入輪次：" + turn.turn_id : "尚未載入輪次；請領取或載入指定對話輪次。";
}
url.addEventListener("input", () => selectTurn(null));
const browser: Browser = {
  query: () => chrome.tabs.query({url: "https://chatgpt.com/*"}),
  get: id => chrome.tabs.get(id),
  activate: id => chrome.tabs.update(id, {active: true}),
  focus: id => chrome.windows.update(id, {focused: true}),
  create: target => chrome.tabs.create({url: target, active: true}),
  copy: text => navigator.clipboard.writeText(text),
};
let busy = true;
function setBusy(value: boolean) {
  busy = value;
  for (const control of controls) control.disabled = value;
  url.disabled = message.disabled = marker.disabled = value;
}
function reportStatus(text: string) { status.textContent = text; }
function bind(id: string, action: () => Promise<void>) {
  $(id).addEventListener("click", async () => {
    if (busy) return;
    setBusy(true);
    try { await action(); }
    catch {
      reportStatus("操作未完成，請確認網址、分頁是否重複及剪貼簿權限；若已複製請勿重複送出。");
    } finally { setBusy(false); }
  });
}
async function nativeCall(request: unknown): Promise<unknown> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([
      chrome.runtime.sendNativeMessage(HOST, request),
      new Promise<never>((_, reject) => { timer = setTimeout(() => reject(new Error("timeout")), 5000); })
    ]);
  } finally { if (timer !== undefined) clearTimeout(timer); }
}
bind("current", async () => {
  const [tab] = await chrome.tabs.query({active:true, currentWindow:true});
  if (!tab || tab.incognito || tab.pendingUrl) throw new Error("Unavailable active tab");
  url.value = conversationUrl(tab.url);
  selectTurn(null);
  selectTurn(await store.load(url.value));
  reportStatus("已填入目前對話網址並查詢輪次；請核對最新完整回覆。");
});
bind("save", async () => {
  const cfg = settings(url.value, message.value);
  await store.saveSettings(cfg);
  url.value = cfg.url;
  message.value = cfg.message;
  reportStatus("設定已儲存於本機 Chrome。");
});
bind("load-turn", async () => {
  selectTurn(null);
  selectTurn(await store.load(url.value));
  reportStatus(selectedTurn ? "已載入指定對話輪次；請核對最新完整回覆，再輸入標記。"
                            : "此對話沒有已儲存的輪次。");
});
bind("clear", async () => {
  if (!await store.clear(url.value, selectedTurn)) {
    selectTurn(null);
    reportStatus("輪次已變更；請先重新載入並核對，不清除其他輪次。");
    return;
  }
  url.value = "";
  message.value = "繼續下一步";
  selectTurn(null);
  reportStatus("已清除此對話的本機輪次及相符設定；其他對話與桌面 App 不受影響。");
});
bind("open", async () => {
  await handoff(browser, settings(url.value, message.value), false);
  reportStatus("已開啟指定對話。");
});
bind("copy", async () => {
  await handoff(browser, settings(url.value, message.value), true);
  reportStatus("已複製並開啟對話；請自行確認、貼上並送出。");
});
bind("copy-id", async () => {
  await navigator.clipboard.writeText(chrome.runtime.id);
  reportStatus("已複製 Extension ID；請用此 ID 註冊本機 Host。");
});
bind("test-host", async () => {
  reportStatus("測試本機 Native Messaging Host…");
  try {
    const request = hello(crypto.randomUUID().replace(/-/g, ""));
    verifyHello(await nativeCall(request), request);
    reportStatus("Native Messaging 握手成功。");
  } catch {
    reportStatus("Host 未連線或握手失敗；請核對 Extension ID 與本機註冊。");
  }
});
bind("take-handoff", async () => {
  try {
    const request = take(crypto.randomUUID().replace(/-/g, ""), url.value);
    selectTurn(null);
    const cfg = await store.take(request.url, async () => verifyTake(await checkedNativeCall(nativeCall, crypto.randomUUID().replace(/-/g, ""), request), request));
    if (!cfg) { reportStatus("此對話沒有有效的桌面交接；可另行載入既有輪次。"); return; }
    url.value = cfg.url;
    message.value = cfg.message;
    selectTurn({url: cfg.url, turn_id: cfg.turn_id});
    reportStatus("已一次性領取；請核對內容，再點複製並開啟。尚未送出。");
  } catch (error) {
    reportStatus(error instanceof IncompatibleHost
      ? "Host 版本或能力未確認；未送出領取請求。請安裝相符版本並核對桌面。"
      : "交接結果不確定；請回桌面確認，不要自動重試。");
  }
});
bind("report-status", async () => {
  try {
    const turn = selectedTurn;
    if (!turn || turn.url !== conversationUrl(url.value)) {
      selectTurn(null);
      reportStatus("沒有相符輪次；請先領取或載入指定對話輪次。");
      return;
    }
    const request = report(crypto.randomUUID().replace(/-/g, ""), turn.url, turn.turn_id, marker.value);
    const result = await store.report(turn, async () => verifyReport(await checkedNativeCall(nativeCall, crypto.randomUUID().replace(/-/g, ""), request), request));
    selectTurn(null);
    if (result === "stale") {
      reportStatus("輪次已變更；未送出回報。請核對對話、重新載入輪次。");
      return;
    }
    if (result !== "accepted") {
      reportStatus("桌面未接受此狀態（可能已逾時、已回報或任務已變更）。請回桌面確認。");
      return;
    }
    reportStatus("狀態已回報桌面；請確認 App 已套用，不要重複送出。");
  } catch (error) {
    selectTurn(null);
    reportStatus(error instanceof IncompatibleHost
      ? "Host 版本或能力未確認；未送出狀態回報。請安裝相符版本並核對桌面。"
      : "狀態回報不確定；請回桌面以人工標記確認，不要自動重試。");
  }
});
async function init() {
  setBusy(true);
  if (chrome.extension.inIncognitoContext) {
    reportStatus("不支援無痕模式。");
    return;
  }
  try {
    const data = (await chrome.storage.local.get(SETTINGS_KEY))[SETTINGS_KEY];
    if (data && typeof data === "object") {
      const value = data as Record<string, unknown>;
      const cfg = settings(value.url, value.message);
      url.value = cfg.url;
      message.value = cfg.message;
      // Do not migrate or authorize a turn implicitly on startup.
    }
    selectTurn(null);
    reportStatus("只會在點擊時操作分頁、剪貼簿與狀態回報；請先載入輪次，不會自動送出。");
  } catch { reportStatus("無法讀取設定；請重新填寫。"); }
  finally { setBusy(false); }
}
void init();
