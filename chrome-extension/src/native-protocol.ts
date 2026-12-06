// Native Messaging contract: hello, one-shot handoff, correlated status report.
export const HOST = "io.github.jason22432150.ciautopilot";
export const VERSION = 2;
export const CAPABILITIES = ["hello", "report_status", "take_handoff"] as const;
export interface Hello { version: 2; type: "hello"; id: string }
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
      !Array.isArray(value.capabilities))
    throw new Error("Unsupported native handshake");
  const capabilities = value.capabilities;
  if (capabilities.length !== CAPABILITIES.length ||
      CAPABILITIES.some((item, index) => capabilities[index] !== item))
    throw new Error("Unsupported native handshake");
}

import { conversationUrl, settings, type Settings } from "./core.js";
export interface Take { version: 2; type: "take_handoff"; id: string; url: string }
export interface HandoffSettings extends Settings { turn_id: string }
export function take(id: string, url: string): Take {
  if (!validId(id)) throw new Error("Invalid request ID");
  return {version: VERSION, type: "take_handoff", id, url: conversationUrl(url)};
}
export function verifyTake(response: unknown, request: Take): HandoffSettings | null {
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
  if (Object.keys(value).sort().join(",") !== "message,turn_id,url" ||
      value.url !== request.url || !validId(value.turn_id))
    throw new Error("Unexpected conversation");
  const cfg = settings(value.url, value.message);
  return {url: cfg.url, message: cfg.message, turn_id: value.turn_id};
}

export interface Report {
  version: 2; type: "report_status"; id: string; url: string; turn_id: string; marker: string
}
export function report(id: string, url: string, turn_id: string, marker: string): Report {
  if (!validId(id) || !validId(turn_id)) throw new Error("Invalid request ID");
  if (typeof marker !== "string" || !marker.trim() || new TextEncoder().encode(marker).length > 2048)
    throw new Error("Invalid status marker");
  return {
    version: VERSION, type: "report_status", id,
    url: conversationUrl(url), turn_id, marker: marker.trim(),
  };
}
export function verifyReport(response: unknown, request: Report): boolean {
  if (!response || typeof response !== "object" || Array.isArray(response))
    throw new Error("Invalid status response");
  const r = response as Record<string, unknown>;
  if (Object.keys(r).sort().join(",") !== "accepted,id,type,version" ||
      r.version !== VERSION || r.type !== "status_ack" || r.id !== request.id ||
      typeof r.accepted !== "boolean")
    throw new Error("Mismatched status response");
  return r.accepted;
}

// A fresh read-only capability check before every side-effecting request.
export class IncompatibleHost extends Error {}
export async function checkedNativeCall(
  call: (request: unknown) => Promise<unknown>, checkId: string,
  request: Take | Report
): Promise<unknown> {
  try {
    const probe = hello(checkId);
    verifyHello(await call(probe), probe);
  } catch {
    throw new IncompatibleHost("Host version or capabilities not verified; no operation sent");
  }
  // Version 2 is also carried on the operation itself. A host replaced
  // between these two one-shot calls must still reject a mismatched version.
  return await call(request);
}
