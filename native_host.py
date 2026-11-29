"""One-shot Chrome Native Messaging handshake (source-mode protocol prototype).

One-shot hello, explicitly authorized desktop handoff, or correlated AUTO
status report. No network, subprocess, browser content or credential
operations. Installation/registration must separately restrict Chrome
allowed_origins.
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
# Sorted capability list advertised by hello_ack; keep TypeScript in sync.
CAPABILITIES = ["hello", "report_status", "take_handoff"]
HANDOFF_TTL = 180
# Turn correlation outlives the three-minute clipboard handoff window.
STATUS_TTL = 24 * 60 * 60
CONVERSATION = re.compile(r"https://chatgpt\.com(/(?:g/[A-Za-z0-9_-]+/)?c/[A-Za-z0-9-]+)/?(?:\?[^#\s\\]*)?(?:#[^\s\\]*)?")
# Keep marker parsing local so the copied macOS host stays dependency-free.
STATUS_TAGS = {"CONTINUE", "WAIT_CI", "HUMAN_REQUIRED", "COMPLETED", "CONTEXT_LIMIT", "BLOCKED"}
STATUS_LINE = re.compile(r"\[AUTO:([A-Z_]+)\]")


def parse_marker(text):
    """Mirror autopilot.parse_status without importing desktop modules."""
    lines = text.strip().splitlines()
    if not lines:
        return None
    match = STATUS_LINE.fullmatch(lines[-1].strip())
    return match[1] if match and match[1] in STATUS_TAGS else None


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
            "host": HOST_NAME, "capabilities": list(CAPABILITIES)}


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
            for table in ("browser_handoffs", "active_turns", "checkpoints"):
                if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                                  (table,)).fetchone():
                    return reply
            now = time.time()
            db.execute("DELETE FROM browser_handoffs WHERE expires <= ?", (now,))
            db.execute("DELETE FROM active_turns WHERE expires <= ?", (now,))
            row = db.execute("""SELECT h.binding,h.url,h.message,t.turn_id FROM browser_handoffs h
                JOIN checkpoints c ON h.binding=c.binding
                JOIN active_turns t ON h.binding=t.binding
                WHERE h.url=? AND t.url=? AND c.phase='awaiting_response'""",
                             (url, url)).fetchone()
            if row:
                target, message = handoff_payload(row[1], row[2])
                turn_id = row[3]
                if target != url or not isinstance(turn_id, str) or not ID.fullmatch(turn_id):
                    raise ProtocolError("Mismatched handoff")
                reply["handoff"] = {"url": target, "message": message, "turn_id": turn_id}
                # Validate reply before deleting. If the pipe breaks after commit,
                # do not retry or re-publish the claimed CI automatically.
                encoded = json.dumps(reply, ensure_ascii=False, allow_nan=False).encode("utf-8")
                if len(encoded) > MAX_FRAME:
                    raise ProtocolError("Handoff too large")
                db.execute("DELETE FROM browser_handoffs WHERE binding=?", (row[0],))
            return reply
    finally:
        db.close()


def report_status(path, request):
    """Accept one correlated AUTO marker for an awaiting turn; never scrape chat."""
    if (set(request) != {"version", "type", "id", "url", "turn_id", "marker"}
            or type(request["version"]) is not int or request["version"] != PROTOCOL
            or request["type"] != "report_status"
            or not isinstance(request["id"], str) or not ID.fullmatch(request["id"])
            or not isinstance(request["turn_id"], str) or not ID.fullmatch(request["turn_id"])
            or not isinstance(request["marker"], str)
            or len(request["marker"].encode("utf-8")) > 2048):
        raise ProtocolError("Unsupported status report")
    url = canonical_url(request["url"])
    turn_id = request["turn_id"]
    # Unknown / unparseable markers are accepted as an empty tag so desktop
    # fail-closes; do not reject the transport acknowledgement for that case.
    tag = parse_marker(request["marker"])
    reply = {"version": PROTOCOL, "type": "status_ack", "id": request["id"],
             "accepted": False}
    path = Path(path)
    if path.is_symlink():
        raise ProtocolError("Unexpected ledger path")
    if not path.is_file():
        return reply
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True, timeout=3)
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            now = time.time()
            for table in ("active_turns", "status_inbox", "checkpoints"):
                if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                                  (table,)).fetchone():
                    return reply
            db.execute("DELETE FROM active_turns WHERE expires <= ?", (now,))
            row = db.execute("""SELECT t.binding FROM active_turns t
                JOIN checkpoints c ON t.binding=c.binding
                WHERE t.turn_id=? AND t.url=? AND c.phase='awaiting_response'""",
                             (turn_id, url)).fetchone()
            if not row:
                return reply
            binding = row[0]
            if db.execute("SELECT 1 FROM status_inbox WHERE binding=?", (binding,)).fetchone():
                return reply
            payload = {"version": PROTOCOL, "type": "status_ack", "id": request["id"],
                       "accepted": True}
            encoded = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
            if len(encoded) > MAX_FRAME:
                raise ProtocolError("Status reply too large")
            db.execute("""INSERT INTO status_inbox(binding,turn_id,url,tag,reported_at)
                VALUES (?,?,?,?,?)""", (binding, turn_id, url, tag, now))
            db.execute("DELETE FROM active_turns WHERE binding=?", (binding,))
            return payload
    finally:
        db.close()


def serve(stdin, stdout, extension_id, origin, ledger_path=None):
    if origin != expected_origin(extension_id):
        raise ProtocolError("Unexpected caller origin")
    request = read_frame(stdin)
    if request is not None:
        path = ledger_path if ledger_path is not None else Path.home() / ".ci-autopilot-receipts.sqlite3"
        kind = request.get("type")
        if kind == "take_handoff":
            write_frame(stdout, take_handoff(path, request))
        elif kind == "report_status":
            write_frame(stdout, report_status(path, request))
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
