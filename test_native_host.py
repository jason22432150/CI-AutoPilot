import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from native_host import (CAPABILITIES, HEADER, HOST_NAME, MAX_FRAME, ProtocolError,
                         expected_origin, handshake, read_frame, serve, write_frame)

EXT = "a" * 32
ORIGIN = expected_origin(EXT)
REQUEST = {"version": 2, "type": "hello", "id": "0123456789abcdef" * 2}


def frame(value):
    buf = io.BytesIO()
    write_frame(buf, value)
    return buf.getvalue()


class ShortRead(io.BytesIO):
    def read(self, size=-1):
        return super().read(min(size, 2))


class TestNativeHost(unittest.TestCase):
    def test_fragmented_frame_and_clean_eof(self):
        stream = ShortRead(frame(REQUEST))
        self.assertEqual(read_frame(stream), REQUEST)
        self.assertIsNone(read_frame(stream))

    def test_bounds_and_truncation(self):
        for bad in (b"\x01", HEADER.pack(0), HEADER.pack(MAX_FRAME + 1),
                    HEADER.pack(9) + b"{}"):
            with self.subTest(bad=bad), self.assertRaises(ProtocolError):
                read_frame(io.BytesIO(bad))
        with self.assertRaises(ProtocolError):
            write_frame(io.BytesIO(), {"x": "x" * MAX_FRAME})

    def test_strict_json(self):
        for bad in (b'{"id":1,"id":2}', b'{"x":NaN}', b'{"x":Infinity}',
                    b'\xff', b'[]', b'null', b'{}{}'):
            with self.subTest(bad=bad), self.assertRaises(ProtocolError):
                read_frame(io.BytesIO(HEADER.pack(len(bad)) + bad))

    def test_origin_and_schema_fail_closed(self):
        for wrong in ("", "a"*31, "q"*32, "A"*32):
            with self.assertRaises(ProtocolError):
                expected_origin(wrong)
        for origin in ("https://chatgpt.com/", "chrome-extension://"+"b"*32+"/",
                       ORIGIN+"extra"):
            out = io.BytesIO()
            with self.assertRaises(ProtocolError):
                serve(io.BytesIO(frame(REQUEST)), out, EXT, origin)
            self.assertEqual(out.getvalue(), b"")
        for change in ({"version": True}, {"version": 1}, {"version": 3}, {"type": "execute"},
                       {"id": "bad"}, {"payload": "anything"}):
            with self.assertRaises(ProtocolError):
                handshake({**REQUEST, **change})

    def test_one_shot_response(self):
        out = io.BytesIO()
        serve(io.BytesIO(frame(REQUEST) * 2), out, EXT, ORIGIN)
        out.seek(0)
        self.assertEqual(read_frame(out), {
            "version": 2, "type": "hello_ack", "id": REQUEST["id"],
            "host": HOST_NAME, "capabilities": list(CAPABILITIES)})
        self.assertIsNone(read_frame(out))

    def test_real_process_binary_pipes(self):
        script = Path(__file__).resolve().with_name("native_host.py")
        args = [sys.executable, str(script), "--extension-id", EXT, ORIGIN]
        if sys.platform == "win32":
            args.append("--parent-window=0")
        proc = subprocess.run(args, input=frame(REQUEST), capture_output=True, timeout=10)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stderr, b"")
        self.assertEqual(read_frame(io.BytesIO(proc.stdout)), handshake(REQUEST))
        bad = subprocess.run(args[:4] + ["https://example.com"], input=frame(REQUEST),
                             capture_output=True, timeout=10)
        self.assertNotEqual(bad.returncode, 0)
        self.assertEqual(bad.stdout, b"")
