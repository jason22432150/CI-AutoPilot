// Local extension-origin storage only. No access to ChatGPT page content.
import { conversationUrl, settings, type Settings } from "./core.js";
import type { HandoffSettings } from "./native-protocol.js";

export const SETTINGS_KEY = "handoffSettings";
const LEGACY_KEY = "activeTurn";
const LOCK_NAME = "ci-autopilot-turn-storage-v1";

export interface Turn {
  url: string;
  turn_id: string;
}
export interface Storage {
  get(key: string | string[]): Promise<Record<string, unknown>>;
  set(items: Record<string, unknown>): Promise<void>;
  remove(key: string | string[]): Promise<void>;
}
// The browser implementation is navigator.locks; injected for fixture tests.
export type Exclusive = <T>(operation: () => Promise<T>) => Promise<T>;

export function exclusiveLock(locks: LockManager | undefined): Exclusive {
  return async <T>(operation: () => Promise<T>): Promise<T> => {
    if (!locks) throw new Error("Web Locks unavailable");
    // Never queue a user action to run later after their popup context changes.
    return await locks.request(LOCK_NAME, {ifAvailable: true}, async lock => {
      if (!lock) throw new Error("Another popup is operating");
      return await operation();
    }) as T;
  };
}

export function turnKey(url: string): string {
  return "activeTurn:" + conversationUrl(url);
}

function validatedTurn(value: unknown): Turn {
  if (!value || typeof value !== "object" || Array.isArray(value))
    throw new Error("Invalid stored turn");
  const r = value as Record<string, unknown>;
  if (Object.keys(r).sort().join(",") !== "turn_id,url" ||
      typeof r.url !== "string" || typeof r.turn_id !== "string" ||
      !/^[0-9a-f]{32}$/.test(r.turn_id) || conversationUrl(r.url) !== r.url)
    throw new Error("Invalid stored turn");
  return {url: r.url, turn_id: r.turn_id};
}
function same(a: Turn | null, b: Turn | null): boolean {
  if (!a || !b) return a === b;
  return a.url === b.url && a.turn_id === b.turn_id;
}

export class TurnStore {
  constructor(private storage: Storage, private exclusive: Exclusive) {}

  // Call only while holding the extension-wide lock. A legacy turn is moved
  // only for the requested conversation, after durable new-key write.
  private async read(target: string): Promise<Turn | null> {
    const key = turnKey(target);
    const data = await this.storage.get([key, LEGACY_KEY]);
    let current: Turn | null = null;
    if (data[key] !== undefined) {
      current = validatedTurn(data[key]);
      if (current.url !== target) throw new Error("Wrong stored conversation");
    }
    let legacy: Turn | null = null;
    if (data[LEGACY_KEY] !== undefined) {
      // Invalid legacy data cannot authorize a report; leave it untouched.
      try { legacy = validatedTurn(data[LEGACY_KEY]); } catch { /* no migration */ }
    }
    if (legacy?.url === target) {
      if (!current) {
        await this.storage.set({[key]: legacy});
        current = legacy;
      }
      // New-format record takes precedence after interrupted migration.
      await this.storage.remove(LEGACY_KEY);
    }
    return current;
  }

  load(url: string): Promise<Turn | null> {
    const target = conversationUrl(url);
    return this.exclusive(() => this.read(target));
  }

  saveSettings(cfg: Settings): Promise<void> {
    const checked = settings(cfg.url, cfg.message);
    return this.exclusive(() => this.storage.set({[SETTINGS_KEY]: checked}));
  }

  take(url: string, receive: () => Promise<HandoffSettings | null>): Promise<HandoffSettings | null> {
    const target = conversationUrl(url);
    return this.exclusive(async () => {
      // Finish any matching legacy migration before the destructive Host call.
      await this.read(target);
      const cfg = await receive();
      if (!cfg) return null;
      const turn = validatedTurn({url: cfg.url, turn_id: cfg.turn_id});
      if (turn.url !== target) throw new Error("Wrong handoff conversation");
      await this.storage.set({
        [SETTINGS_KEY]: settings(cfg.url, cfg.message),
        [turnKey(target)]: turn,
      });
      return cfg;
    });
  }

  report(expected: Turn, send: () => Promise<boolean>): Promise<"accepted" | "rejected" | "stale"> {
    const turn = validatedTurn(expected);
    return this.exclusive(async () => {
      if (!same(await this.read(turn.url), turn)) return "stale";
      if (!await send()) return "rejected";
      // All cooperating popups hold the same lock across the native ACK and
      // deletion. Also compare the record before deletion (never delete newer).
      if (same(await this.read(turn.url), turn))
        await this.storage.remove(turnKey(turn.url));
      return "accepted";
    });
  }

  clear(url: string, expected: Turn | null): Promise<boolean> {
    const target = conversationUrl(url);
    return this.exclusive(async () => {
      if (!same(await this.read(target), expected)) return false;
      const data = await this.storage.get(SETTINGS_KEY);
      const saved = data[SETTINGS_KEY];
      const keys = [turnKey(target)];
      if (saved && typeof saved === "object" &&
          (saved as Record<string, unknown>).url === target)
        keys.push(SETTINGS_KEY);
      await this.storage.remove(keys);
      return true;
    });
  }
}
