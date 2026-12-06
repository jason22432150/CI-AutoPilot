import io
import json
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from native_host import (CAPABILITIES, HEADER, HOST_NAME, MAX_FRAME, ProtocolError,
                         expected_origin, handshake, read_frame, report_status, serve, take_handoff, write_frame)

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


class TestNativeHostLedger(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="native host ledger ")
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "receipts.sqlite3"
        self.url = "https://chatgpt.com/c/conversation-123"
        self.binding = "test-binding"
        db = sqlite3.connect(self.path)
        try:
            db.executescript("""
                CREATE TABLE checkpoints (
                    binding TEXT PRIMARY KEY, phase TEXT NOT NULL
                );
                CREATE TABLE browser_handoffs (
                    binding TEXT PRIMARY KEY, url TEXT NOT NULL UNIQUE,
                    message TEXT NOT NULL, expires REAL NOT NULL
                );
                CREATE TABLE active_turns (
                    binding TEXT PRIMARY KEY, turn_id TEXT NOT NULL UNIQUE,
                    url TEXT NOT NULL, expires REAL NOT NULL
                );
                CREATE TABLE status_inbox (
                    binding TEXT PRIMARY KEY, turn_id TEXT NOT NULL,
                    url TEXT NOT NULL, tag TEXT, reported_at REAL NOT NULL
                );
            """)
            db.commit()
        finally:
            db.close()

    def execute(self, sql, params=()):
        db = sqlite3.connect(self.path)
        try:
            db.execute(sql, params)
            db.commit()
        finally:
            db.close()

    def query(self, sql, params=()):
        db = sqlite3.connect(self.path)
        try:
            return db.execute(sql, params).fetchall()
        finally:
            db.close()

    def add_handoff(self, *, binding=None, url=None, message="請繼續", expires=None,
                    phase="awaiting_response", turn_url=None, turn_id=None):
        binding = binding or self.binding
        url = url or self.url
        turn_url = turn_url or url
        turn_id = turn_id or ("f" * 32)
        expiry = time.time() + 180 if expires is None else expires
        self.execute("INSERT INTO checkpoints(binding,phase) VALUES (?,?)",
                     (binding, phase))
        self.execute("INSERT INTO browser_handoffs(binding,url,message,expires) VALUES (?,?,?,?)",
                     (binding, url, message, expiry))
        self.execute("INSERT INTO active_turns(binding,turn_id,url,expires) VALUES (?,?,?,?)",
                     (binding, turn_id, turn_url, time.time() + 86400))
        return turn_id

    def handoff_request(self, *, url=None, request_id=None):
        return {"version": 2, "type": "take_handoff",
                "id": request_id or ("1" * 32), "url": url or self.url}

    def status_request(self, *, url=None, turn_id=None, marker="[AUTO:WAIT_CI]",
                       request_id=None):
        return {"version": 2, "type": "report_status",
                "id": request_id or ("2" * 32), "url": url or self.url,
                "turn_id": turn_id or ("f" * 32), "marker": marker}

    def test_take_handoff_claims_once_and_preserves_other_binding(self):
        turn = self.add_handoff()
        other = "other-binding"
        self.add_handoff(binding=other, url="https://chatgpt.com/c/other",
                         turn_id="e" * 32)
        reply = take_handoff(self.path, self.handoff_request())
        self.assertEqual(reply["handoff"], {
            "url": self.url, "message": "請繼續", "turn_id": turn})
        self.assertIsNone(take_handoff(self.path, self.handoff_request())["handoff"])
        self.assertEqual(self.query(
            "SELECT binding FROM browser_handoffs"), [(other,)])

    def test_take_handoff_requires_exact_awaiting_turn_and_url(self):
        self.add_handoff(phase="monitoring")
        self.assertIsNone(take_handoff(self.path, self.handoff_request())["handoff"])
        self.assertEqual(self.query(
            "SELECT COUNT(*) FROM browser_handoffs")[0][0], 1)

        self.execute("UPDATE checkpoints SET phase='awaiting_response'")
        self.execute("UPDATE active_turns SET url='https://chatgpt.com/c/other'")
        self.assertIsNone(take_handoff(self.path, self.handoff_request())["handoff"])
        self.assertEqual(self.query(
            "SELECT COUNT(*) FROM browser_handoffs")[0][0], 1)

    def test_take_handoff_expires_stale_rows_and_missing_ledger_is_read_only(self):
        self.add_handoff(expires=time.time() - 1)
        self.assertIsNone(take_handoff(self.path, self.handoff_request())["handoff"])
        self.assertEqual(self.query(
            "SELECT COUNT(*) FROM browser_handoffs")[0][0], 0)

        missing = Path(self.tmp.name) / "not-created.sqlite3"
        self.assertIsNone(take_handoff(missing, self.handoff_request())["handoff"])
        self.assertFalse(missing.exists())

    def test_take_handoff_invalid_payload_rolls_back_claim(self):
        self.add_handoff(message="x" * 3000)
        with self.assertRaises(ProtocolError):
            take_handoff(self.path, self.handoff_request())
        self.assertEqual(self.query(
            "SELECT COUNT(*) FROM browser_handoffs")[0][0], 1)

    def test_concurrent_handoff_claim_has_one_winner(self):
        self.add_handoff()
        requests = [self.handoff_request(request_id="1" * 32),
                    self.handoff_request(request_id="3" * 32)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            replies = list(pool.map(
                lambda request: take_handoff(self.path, request), requests))
        self.assertEqual(sum(reply["handoff"] is not None for reply in replies), 1)
        self.assertEqual(self.query(
            "SELECT COUNT(*) FROM browser_handoffs")[0][0], 0)

    def test_report_status_binds_turn_and_accepts_only_once(self):
        turn = self.add_handoff()
        request = self.status_request(turn_id=turn)
        reply = report_status(self.path, request)
        self.assertTrue(reply["accepted"])
        self.assertEqual(self.query(
            "SELECT turn_id,url,tag FROM status_inbox"),
            [(turn, self.url, "WAIT_CI")])
        self.assertEqual(self.query("SELECT COUNT(*) FROM active_turns")[0][0], 0)
        self.assertFalse(report_status(self.path, request)["accepted"])
        self.assertEqual(self.query(
            "SELECT COUNT(*) FROM status_inbox")[0][0], 1)

    def test_report_status_rejects_wrong_turn_or_conversation_without_consuming(self):
        turn = self.add_handoff()
        wrong_turn = self.status_request(turn_id="a" * 32)
        wrong_url = self.status_request(turn_id=turn,
                                        url="https://chatgpt.com/c/other")
        self.assertFalse(report_status(self.path, wrong_turn)["accepted"])
        self.assertFalse(report_status(self.path, wrong_url)["accepted"])
        self.assertEqual(self.query("SELECT COUNT(*) FROM active_turns")[0][0], 1)
        self.assertTrue(report_status(
            self.path, self.status_request(turn_id=turn))["accepted"])

    def test_report_status_unknown_marker_is_stored_as_null_fail_closed(self):
        turn = self.add_handoff()
        request = self.status_request(turn_id=turn, marker="not an AUTO marker")
        self.assertTrue(report_status(self.path, request)["accepted"])
        self.assertEqual(self.query("SELECT tag FROM status_inbox"), [(None,)])

    def test_report_status_expired_turn_is_rejected_and_removed(self):
        turn = "f" * 32
        self.execute("INSERT INTO checkpoints(binding,phase) VALUES (?,?)",
                     (self.binding, "awaiting_response"))
        self.execute("INSERT INTO active_turns(binding,turn_id,url,expires) VALUES (?,?,?,?)",
                     (self.binding, turn, self.url, time.time() - 1))
        self.assertFalse(report_status(
            self.path, self.status_request(turn_id=turn))["accepted"])
        self.assertEqual(self.query("SELECT COUNT(*) FROM active_turns")[0][0], 0)

    def test_concurrent_status_reports_have_one_winner(self):
        turn = self.add_handoff()
        requests = [self.status_request(turn_id=turn, request_id="2" * 32),
                    self.status_request(turn_id=turn, request_id="4" * 32)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            replies = list(pool.map(
                lambda request: report_status(self.path, request), requests))
        self.assertEqual(sum(reply["accepted"] for reply in replies), 1)
        self.assertEqual(self.query("SELECT COUNT(*) FROM status_inbox")[0][0], 1)

    def test_status_report_missing_ledger_is_read_only(self):
        missing = Path(self.tmp.name) / "not-created.sqlite3"
        self.assertFalse(report_status(
            missing, self.status_request())["accepted"])
        self.assertFalse(missing.exists())

    @unittest.skipIf(sys.platform == "win32", "POSIX symlinks")
    def test_host_refuses_symlink_ledger_path(self):
        link = Path(self.tmp.name) / "ledger-link.sqlite3"
        link.symlink_to(self.path)
        with self.assertRaises(ProtocolError):
            take_handoff(link, self.handoff_request())
        with self.assertRaises(ProtocolError):
            report_status(link, self.status_request())
        self.assertEqual(self.query("SELECT COUNT(*) FROM browser_handoffs")[0][0], 0)
