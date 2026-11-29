// Native Messaging handshake contract; no task transfer.
export const HOST = "io.github.jason22432150.ciautopilot";
export const VERSION = 1;
export interface Hello { version: 1; type: "hello"; id: string }
const validId = (id: unknown): id is string =>
  typeof id === "string" && /^[0-9a-f]{32}$/.test(id);
export function hello(id: string): Hello {
  if (!validId(id)) throw new Error("Invalid request ID");
  return {version: VERSION, type: "hello", id};
}
export function verifyHello(response: unknown, request: Hello): void {
  if (!response || typeof response !== "object" || Array.isArray(response))
    throw new Error("Invalid native response");
  const value = response as Record<string, unknown>;
  if (Object.keys(value).sort().join(",") !== "capabilities,host,id,type,version" ||
      value.version !== VERSION || value.type !== "hello_ack" ||
      value.host !== HOST || !validId(request.id) || value.id !== request.id ||
      !Array.isArray(value.capabilities) || value.capabilities.length !== 1 ||
      value.capabilities[0] !== "hello")
    throw new Error("Unsupported native handshake");
}

import { conversationUrl, settings, type Settings } from "./core.js";
export interface Take { version: 1; type: "take_handoff"; id: string; url: string }
export function take(id: string, url: string): Take {
  if (!validId(id)) throw new Error("Invalid request ID");
  return {version: VERSION, type: "take_handoff", id, url: conversationUrl(url)};
}
export function verifyTake(response: unknown, request: Take): Settings | null {
  if (!response || typeof response !== "object" || Array.isArray(response))
    throw new Error("Invalid handoff response");
  const r = response as Record<string, unknown>;
  if (Object.keys(r).sort().join(",") !== "handoff,id,type,version" ||
      r.version !== VERSION || r.type !== "handoff_result" || r.id !== request.id)
    throw new Error("Mismatched handoff response");
  if (r.handoff === null) return null;
  if (!r.handoff || typeof r.handoff !== "object" || Array.isArray(r.handoff))
    throw new Error("Invalid handoff");
  const value = r.handoff as Record<string, unknown>;
  if (Object.keys(value).sort().join(",") !== "message,url" || value.url !== request.url)
    throw new Error("Unexpected conversation");
  return settings(value.url, value.message);
}
