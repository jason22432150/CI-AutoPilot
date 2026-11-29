// Native Messaging handshake contract only; no browser permission or connection yet.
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
