// Pure URL and tab policy; no page content, network requests or cookies.
export function conversationUrl(input: unknown): string {
  if (typeof input !== "string") throw new Error("Invalid conversation URL");
  const raw = input.trim();
  const match = /^https:\/\/chatgpt\.com(\/(?:g\/[A-Za-z0-9_-]+\/)?c\/[A-Za-z0-9-]+)\/?(?:\?[^#\s\\]*)?(?:#[^\s\\]*)?$/.exec(raw);
  if (!match || /[\u0000-\u001f\u007f]/.test(raw) || raw.length > 2048)
    throw new Error("Invalid conversation URL");
  return "https://chatgpt.com" + match[1];
}
export interface Settings { url: string; message: string }
export function settings(url: unknown, message: unknown): Settings {
  if (typeof message !== "string" || !message.trim() || message.trim().length > 2000)
    throw new Error("Invalid continuation text");
  return {url: conversationUrl(url), message: message.trim()};
}
export interface Tab {
  id?: number; windowId: number; url?: string; pendingUrl?: string; incognito?: boolean;
}
function matches(url: unknown, target: string): boolean {
  try { return conversationUrl(url) === target; } catch { return false; }
}
export function selectTab(tabs: Tab[], target: string): Tab | undefined {
  const exact = conversationUrl(target);
  const candidates = tabs.filter(t => Number.isInteger(t.id) && t.id! >= 0 &&
    Number.isInteger(t.windowId) && t.windowId >= 0 && !t.incognito &&
    matches(t.url, exact) && (!t.pendingUrl || matches(t.pendingUrl, exact)));
  if (candidates.length > 1) throw new Error("Ambiguous conversation tabs");
  return candidates[0];
}
export interface Browser {
  query(): Promise<Tab[]>;
  get(id: number): Promise<Tab>;
  activate(id: number): Promise<unknown>;
  focus(windowId: number): Promise<unknown>;
  create(url: string): Promise<unknown>;
  copy(message: string): Promise<void>;
}
// Explicit popup action only. Never send a message.
export async function handoff(browser: Browser, cfg: Settings, copy: boolean): Promise<"focused" | "opened"> {
  const target = settings(cfg.url, cfg.message);
  const tab = selectTab(await browser.query(), target.url);
  if (tab) {
    async function verify() {
      const current = await browser.get(tab!.id!);
      if (!selectTab([current], target.url) || current.id !== tab!.id || current.windowId !== tab!.windowId)
        throw new Error("Conversation tab changed");
    }
    await verify();
    if (copy) await browser.copy(target.message);
    await verify();
    await browser.activate(tab.id!);
    await browser.focus(tab.windowId);
    return "focused";
  }
  if (copy) await browser.copy(target.message);
  await browser.create(target.url);
  return "opened";
}
