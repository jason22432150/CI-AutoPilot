import { conversationUrl, handoff, settings, type Browser, type Tab } from "./core.js";
import { HOST, hello, verifyHello, take, verifyTake, report, verifyReport } from "./native-protocol.js";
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
const KEY = "handoffSettings";
const TURN_KEY = "activeTurn";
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
  reportStatus("已填入目前對話網址；儲存後下次可使用。");
});
bind("save", async () => {
  const cfg = settings(url.value, message.value);
  await chrome.storage.local.set({[KEY]: cfg});
  url.value = cfg.url;
  message.value = cfg.message;
  reportStatus("設定已儲存於本機 Chrome。");
});
bind("clear", async () => {
  await chrome.storage.local.remove([KEY, TURN_KEY]);
  url.value = "";
  message.value = "繼續下一步";
  marker.value = "";
  reportStatus("已清除擴充功能設定；不影響桌面 App。");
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
    const cfg = verifyTake(await nativeCall(request), request);
    if (!cfg) { reportStatus("此對話沒有有效的桌面交接。"); return; }
    url.value = cfg.url;
    message.value = cfg.message;
    await chrome.storage.local.set({
      [KEY]: settings(cfg.url, cfg.message),
      [TURN_KEY]: {url: cfg.url, turn_id: cfg.turn_id},
    });
    reportStatus("已一次性領取；請核對內容，再點複製並開啟。尚未送出。");
  } catch {
    reportStatus("交接結果不確定；請回桌面確認，不要自動重試。");
  }
});
bind("report-status", async () => {
  try {
    const stored = (await chrome.storage.local.get(TURN_KEY))[TURN_KEY];
    if (!stored || typeof stored !== "object") {
      reportStatus("沒有可回報的 turn；請先領取桌面交接。");
      return;
    }
    const turn = stored as Record<string, unknown>;
    if (typeof turn.url !== "string" || typeof turn.turn_id !== "string")
      throw new Error("Invalid stored turn");
    const request = report(crypto.randomUUID().replace(/-/g, ""), turn.url, turn.turn_id, marker.value);
    if (request.url !== conversationUrl(url.value)) {
      reportStatus("對話網址與領取時不一致；已停止回報。");
      return;
    }
    const accepted = verifyReport(await nativeCall(request), request);
    if (!accepted) {
      reportStatus("桌面未接受此狀態（可能已逾時、已回報或任務已變更）。");
      return;
    }
    await chrome.storage.local.remove(TURN_KEY);
    marker.value = "";
    reportStatus("狀態已回報桌面；請確認 App 已套用，不要重複送出。");
  } catch {
    reportStatus("狀態回報不確定；請回桌面以人工標記確認，不要自動重試。");
  }
});
async function init() {
  setBusy(true);
  if (chrome.extension.inIncognitoContext) {
    reportStatus("不支援無痕模式。");
    return;
  }
  try {
    const data = (await chrome.storage.local.get(KEY))[KEY];
    if (data && typeof data === "object") {
      const value = data as Record<string, unknown>;
      const cfg = settings(value.url, value.message);
      url.value = cfg.url;
      message.value = cfg.message;
    }
    reportStatus("只會在點擊時操作分頁、剪貼簿與狀態回報；不會自動送出。");
  } catch { reportStatus("無法讀取設定；請重新填寫。"); }
  finally { setBusy(false); }
}
void init();
