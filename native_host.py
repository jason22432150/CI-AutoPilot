"""One-shot Chrome Native Messaging handshake (source-mode protocol prototype).

No desktop, network, subprocess, browser content or credential operations.
Installation/registration must separately restrict Chrome allowed_origins.
"""
import json
import re
import struct
import sys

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
    data = json.dumps(value, ensure_ascii=True, allow_nan=False,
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


def serve(stdin, stdout, extension_id, origin):
    if origin != expected_origin(extension_id):
        raise ProtocolError("Unexpected caller origin")
    request = read_frame(stdin)
    if request is not None:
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
    except (ProtocolError, OSError):
        # stdout is exclusively framed JSON. Never log incoming data.
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
