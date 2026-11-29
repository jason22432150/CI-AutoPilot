"""One-shot Chrome Native Messaging handshake (source-mode protocol prototype).

One-shot hello or explicitly authorized desktop handoff. No network,
subprocess, browser content or credential operations.
Installation/registration must separately restrict Chrome allowed_origins.
"""
import json
import re
import struct
import sys
import sqlite3
import time
from pathlib import Path

HOST_NAME = "io.github.jason22432150.ciautopilot"
PROTOCOL = 1
MAX_FRAME = 16 * 1024
ID = re.compile(r"[0-9a-f]{32}")
EXTENSION_ID = re.compile(r"[a-p]{32}")
HEADER = struct.Struct("=I")


class ProtocolError(ValueError):
    pass


def expected_origin(extension_id):
    if not isinstance(extension_id, str) or not EXTENSION_ID.fullmatch(extension_id):
        raise ProtocolError("Invalid extension ID")
    return "chrome-extension://" + extension_id + "/"


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ProtocolError("Duplicate JSON key")
        obj[key] = value
    return obj


def invalid_constant(_):
    raise ProtocolError("Non-finite JSON number")


def read_exact(stream, size, allow_eof=False):
    result = bytearray()
    while len(result) < size:
        chunk = stream.read(size - len(result))
        if not chunk:
            if allow_eof and not result:
                return None
            raise ProtocolError("Truncated frame")
        result.extend(chunk)
    return bytes(result)


def read_frame(stream):
    header = read_exact(stream, HEADER.size, allow_eof=True)
    if header is None:
        return None
    (size,) = HEADER.unpack(header)
    if not 1 <= size <= MAX_FRAME:
        raise ProtocolError("Invalid frame length")
    data = read_exact(stream, size)
    try:
        value = json.loads(data.decode("utf-8"), object_pairs_hook=unique_object,
                           parse_constant=invalid_constant)
    except (ValueError, RecursionError) as exc:
        raise ProtocolError("Invalid JSON frame") from exc
    if not isinstance(value, dict):
        raise ProtocolError("Expected JSON object")
    return value


def write_frame(stream, value):
    data = json.dumps(value, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")
    if not 1 <= len(data) <= MAX_FRAME:
        raise ProtocolError("Invalid response length")
    stream.write(HEADER.pack(len(data)) + data)
    stream.flush()


def handshake(request):
    if (not isinstance(request, dict)
            or set(request) != {"version", "type", "id"}
            or type(request["version"]) is not int
            or request["version"] != PROTOCOL
            or request["type"] != "hello"
            or not isinstance(request["id"], str)
            or not ID.fullmatch(request["id"])):
        raise ProtocolError("Unsupported handshake")
    return {"version": PROTOCOL, "type": "hello_ack", "id": request["id"],
            "host": HOST_NAME, "capabilities": ["hello"]}


HANDOFF_TTL = 180
CONVERSATION = re.compile(r"https://chatgpt\.com(/(?:g/[A-Za-z0-9_-]+/)?c/[A-Za-z0-9-]+)/?(?:\?[^#\s\\]*)?(?:#[^\s\\]*)?")


def canonical_url(url):
    if not isinstance(url, str) or len(url) > 2048 or re.search(r"[\x00-\x1f\x7f]", url):
        raise ProtocolError("Invalid conversation URL")
    match = CONVERSATION.fullmatch(url)
    if not match:
        raise ProtocolError("Invalid conversation URL")
    return "https://chatgpt.com" + match[1]


def handoff_payload(url, message):
    url = canonical_url(url)
    if (not isinstance(message, str) or not message.strip()
            or len(message.encode("utf-16-le")) > 4000):
        raise ProtocolError("Invalid handoff message")
    return url, message.strip()


def take_handoff(path, request):
    if (set(request) != {"version", "type", "id", "url"}
            or type(request["version"]) is not int or request["version"] != PROTOCOL
            or request["type"] != "take_handoff"
            or not isinstance(request["id"], str) or not ID.fullmatch(request["id"])):
        raise ProtocolError("Unsupported handoff request")
    url = canonical_url(request["url"])
    reply = {"version": PROTOCOL, "type": "handoff_result", "id": request["id"],
             "handoff": None}
    path = Path(path)
    # Never create a ledger, follow a final symlink, or accept a path from Chrome.
    if path.is_symlink():
        raise ProtocolError("Unexpected ledger path")
    if not path.is_file():
        return reply
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True, timeout=3)
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='browser_handoffs'").fetchone():
                return reply
            db.execute("DELETE FROM browser_handoffs WHERE expires <= ?", (time.time(),))
            row = db.execute("""SELECT h.binding,h.url,h.message FROM browser_handoffs h
                JOIN checkpoints c ON h.binding=c.binding
                WHERE h.url=? AND c.phase='awaiting_response'""", (url,)).fetchone()
            if row:
                target, message = handoff_payload(row[1], row[2])
                if target != url:
                    raise ProtocolError("Mismatched handoff")
                reply["handoff"] = {"url": target, "message": message}
                # Validate reply before deleting. If the pipe breaks after commit,
                # do not retry or re-publish the claimed CI automatically.
                encoded = json.dumps(reply, ensure_ascii=False, allow_nan=False).encode("utf-8")
                if len(encoded) > MAX_FRAME:
                    raise ProtocolError("Handoff too large")
                db.execute("DELETE FROM browser_handoffs WHERE binding=?", (row[0],))
            return reply
    finally:
        db.close()


def serve(stdin, stdout, extension_id, origin, ledger_path=None):
    if origin != expected_origin(extension_id):
        raise ProtocolError("Unexpected caller origin")
    request = read_frame(stdin)
    if request is not None:
        if request.get("type") == "take_handoff":
            path = ledger_path if ledger_path is not None else Path.home() / ".ci-autopilot-receipts.sqlite3"
            write_frame(stdout, take_handoff(path, request))
        else:
            write_frame(stdout, handshake(request))


def main(argv=None):
    # Prototype launcher must fix extension ID locally, not take it from a
    # message. Chrome passes the caller origin; Windows may add parent-window.
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) not in (3, 4) or args[0] != "--extension-id":
        return 2
    if len(args) == 4 and (sys.platform != "win32" or
                          not re.fullmatch(r"--parent-window=[0-9]+", args[3])):
        return 2
    try:
        if sys.platform == "win32":
            import msvcrt
            import os
            msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
            msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
        serve(sys.stdin.buffer, sys.stdout.buffer, args[1], args[2])
        return 0
    except (ValueError, OSError, sqlite3.Error):
        # stdout is exclusively framed JSON. Never log incoming data.
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
