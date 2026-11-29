import { conversationUrl, handoff, settings, type Browser, type Tab } from "./core.js";
declare const chrome: {
  tabs: {
    query(query: {url?: string; active?: boolean; currentWindow?: boolean}): Promise<Tab[]>;
    get(id: number): Promise<Tab>;
    update(id: number, properties: {active: boolean}): Promise<Tab>;
    create(properties: {url: string; active: boolean}): Promise<Tab>;
  };
  windows: {update(id: number, properties: {focused: boolean}): Promise<unknown>};
  storage: {local: {
    get(key: string): Promise<Record<string, unknown>>;
    set(items: Record<string, unknown>): Promise<void>;
    remove(key: string): Promise<void>;
  }};
  extension: {inIncognitoContext: boolean};
};
const $ = <T extends HTMLElement>(id: string): T => document.getElementById(id) as T;
const url = $<HTMLInputElement>("url");
const message = $<HTMLTextAreaElement>("message");
const status = $("status");
const controls = Array.from(document.querySelectorAll<HTMLButtonElement>("button"));
const KEY = "handoffSettings";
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
  url.disabled = message.disabled = value;
}
function report(text: string) { status.textContent = text; }
function bind(id: string, action: () => Promise<void>) {
  $(id).addEventListener("click", async () => {
    if (busy) return;
    setBusy(true);
    try { await action(); }
    catch {
      report("操作未完成，請確認網址、分頁是否重複及剪貼簿權限；若已複製請勿重複送出。");
    } finally { setBusy(false); }
  });
}
bind("current", async () => {
  const [tab] = await chrome.tabs.query({active:true, currentWindow:true});
  if (!tab || tab.incognito || tab.pendingUrl) throw new Error("Unavailable active tab");
  url.value = conversationUrl(tab.url);
  report("已填入目前對話網址；儲存後下次可使用。");
});
bind("save", async () => {
  const cfg = settings(url.value, message.value);
  await chrome.storage.local.set({[KEY]: cfg});
  url.value = cfg.url;
  message.value = cfg.message;
  report("設定已儲存於本機 Chrome。");
});
bind("clear", async () => {
  await chrome.storage.local.remove(KEY);
  url.value = "";
  message.value = "繼續下一步";
  report("已清除擴充功能設定；不影響桌面 App。");
});
bind("open", async () => {
  await handoff(browser, settings(url.value, message.value), false);
  report("已開啟指定對話。");
});
bind("copy", async () => {
  await handoff(browser, settings(url.value, message.value), true);
  report("已複製並開啟對話；請自行確認、貼上並送出。");
});
async function init() {
  setBusy(true);
  if (chrome.extension.inIncognitoContext) {
    report("不支援無痕模式。");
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
    report("只會在點擊時操作分頁與剪貼簿；不會自動送出。");
  } catch { report("無法讀取設定；請重新填寫。"); }
  finally { setBusy(false); }
}
void init();
