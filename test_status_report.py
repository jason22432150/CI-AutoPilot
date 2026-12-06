"""Correlated Chrome → desktop AUTO status reports (fixture only)."""
import sqlite3
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from ledger import Ledger
from native_host import STATUS_TTL, ProtocolError, report_status, take_handoff
from projects import new_project


class TestStatusReport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "ledger.sqlite"
        self.db = Ledger(self.path)
        self.cfg = new_project(dict(repo="a/b", ids="1", url="https://chatgpt.com/c/abc"))
        self.key = ("sha", ((10, 1, "success"),))
        self.take = {"version": 2, "type": "take_handoff", "id": "a" * 32,
                     "url": self.cfg["url"]}

    def _claim_and_take(self):
        self.assertTrue(self.db.claim_guarded(self.cfg, self.key, browser_handoff=True)[0])
        handoff = take_handoff(self.path, self.take)["handoff"]
        self.assertIsNotNone(handoff)
        self.assertEqual(handoff["url"], self.cfg["url"])
        self.assertEqual(handoff["message"], self.cfg["message"])
        self.assertRegex(handoff["turn_id"], r"^[0-9a-f]{32}$")
        return handoff["turn_id"]

    def _report(self, turn_id, marker="[AUTO:WAIT_CI]", url=None):
        return report_status(self.path, {
            "version": 2, "type": "report_status", "id": "b" * 32,
            "url": url or self.cfg["url"], "turn_id": turn_id, "marker": marker,
        })

    def test_report_once_and_consume(self):
        turn_id = self._claim_and_take()
        self.assertTrue(self._report(turn_id)["accepted"])
        self.assertFalse(self._report(turn_id)["accepted"])
        accepted, tag = self.db.consume_status(self.cfg)
        self.assertTrue(accepted)
        self.assertEqual(tag, "WAIT_CI")
        self.assertFalse(self.db.consume_status(self.cfg)[0])

    def test_wrong_url_or_turn_rejected(self):
        turn_id = self._claim_and_take()
        self.assertFalse(self._report(turn_id, url="https://chatgpt.com/c/other")["accepted"])
        self.assertFalse(self._report("c" * 32)["accepted"])
        self.assertFalse(self.db.consume_status(self.cfg)[0])
        self.assertTrue(self._report(turn_id, marker="[AUTO:COMPLETED]")["accepted"])
        self.assertEqual(self.db.consume_status(self.cfg), (True, "COMPLETED"))

    def test_unknown_marker_fail_closed_payload(self):
        turn_id = self._claim_and_take()
        self.assertTrue(self._report(turn_id, marker="not-a-marker")["accepted"])
        self.assertEqual(self.db.consume_status(self.cfg), (True, None))

    def test_stop_revokes_turn(self):
        turn_id = self._claim_and_take()
        self.db.checkpoint(self.cfg, "stopped")
        self.assertFalse(self._report(turn_id)["accepted"])

    def test_desktop_clear_beats_inbox(self):
        turn_id = self._claim_and_take()
        self.assertTrue(self._report(turn_id)["accepted"])
        self.db.clear_response_channel(self.cfg)
        self.assertFalse(self.db.consume_status(self.cfg)[0])

    def test_concurrent_report_once(self):
        turn_id = self._claim_and_take()
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(
                lambda _: self._report(turn_id, marker="[AUTO:CONTINUE]")["accepted"],
                range(8)))
        self.assertEqual(sum(results), 1)
        self.assertEqual(self.db.consume_status(self.cfg), (True, "CONTINUE"))

    def test_two_project_handoffs_and_statuses_are_isolated(self):
        first = self._claim_and_take()
        other = new_project(dict(repo="other/repo", ids="2",
                                 url="https://chatgpt.com/g/g-test/c/second"))
        other_key = ("other-sha", ((20, 1, "success"),))
        self.assertTrue(self.db.claim_guarded(other, other_key, browser_handoff=True)[0])
        second = take_handoff(self.path, {**self.take, "url": other["url"]})["handoff"]
        self.assertIsNotNone(second)
        self.assertNotEqual(first, second["turn_id"])
        self.assertFalse(self._report(first, url=other["url"])["accepted"])
        self.assertFalse(self._report(second["turn_id"])["accepted"])
        self.assertTrue(self._report(second["turn_id"], "[AUTO:COMPLETED]",
                                     url=other["url"])["accepted"])
        self.assertTrue(self._report(first)["accepted"])
        # Consuming one binding must not erase the other's pending report.
        self.assertEqual(self.db.consume_status(other), (True, "COMPLETED"))
        self.assertEqual(self.db.consume_status(self.cfg), (True, "WAIT_CI"))
        self.assertEqual(self.db.consume_status(other), (False, None))
        self.assertEqual(self.db.consume_status(self.cfg), (False, None))

    def test_expired_turn_cannot_report_or_create_inbox(self):
        turn = self._claim_and_take()
        with patch("native_host.time.time", return_value=time.time() + STATUS_TTL + 1):
            self.assertFalse(self._report(turn)["accepted"])
        self.assertEqual(self.db.consume_status(self.cfg), (False, None))
        self.assertEqual(self.db.load_checkpoint(self.cfg), "awaiting_response")

    def test_old_turn_cannot_report_after_new_ci_handoff(self):
        old = self._claim_and_take()
        self.assertTrue(self._report(old)["accepted"])
        self.assertEqual(self.db.consume_status(self.cfg), (True, "WAIT_CI"))
        self.assertTrue(self.db.resume_wait_ci(self.cfg))
        next_key = ("next-sha", ((11, 1, "success"),))
        self.assertTrue(self.db.claim_guarded(self.cfg, next_key, browser_handoff=True)[0])
        new = take_handoff(self.path, self.take)["handoff"]
        self.assertIsNotNone(new)
        self.assertNotEqual(old, new["turn_id"])
        self.assertFalse(self._report(old, "[AUTO:COMPLETED]")["accepted"])
        self.assertTrue(self._report(new["turn_id"], "[AUTO:BLOCKED]")["accepted"])
        self.assertEqual(self.db.consume_status(self.cfg), (True, "BLOCKED"))

    def test_nonblocking_poll_preserves_inbox_on_lock(self):
        turn = self._claim_and_take()
        self.assertTrue(self._report(turn)["accepted"])
        writer = sqlite3.connect(self.path)
        try:
            writer.execute("BEGIN IMMEDIATE")
            with self.assertRaises(sqlite3.OperationalError) as error:
                self.db.consume_status(self.cfg, nonblocking=True)
            self.assertEqual(error.exception.sqlite_errorcode & 0xff, sqlite3.SQLITE_BUSY)
        finally:
            writer.rollback()
            writer.close()
        self.assertEqual(self.db.consume_status(self.cfg, nonblocking=True), (True, "WAIT_CI"))
        self.assertEqual(self.db.consume_status(self.cfg, nonblocking=True), (False, None))

    def test_idle_nonblocking_poll_does_not_request_write_lock(self):
        self._claim_and_take()
        writer = sqlite3.connect(self.path)
        try:
            writer.execute("BEGIN IMMEDIATE")
            self.assertEqual(self.db.consume_status(self.cfg, nonblocking=True), (False, None))
        finally:
            writer.rollback()
            writer.close()

    def test_nonblocking_poll_does_not_create_missing_ledger(self):
        missing = Path(self.tmp.name) / "absent.sqlite"
        with self.assertRaises(sqlite3.OperationalError):
            Ledger(missing).consume_status(self.cfg, nonblocking=True)
        self.assertFalse(missing.exists())

    def test_peek_survives_reopen_and_wait_ci_transition(self):
        turn = self._claim_and_take()
        self.assertTrue(self._report(turn)["accepted"])
        self.assertEqual(self.db.peek_status(self.cfg, nonblocking=True), (True, "WAIT_CI"))
        reopened = Ledger(self.path)
        self.assertEqual(reopened.peek_status(self.cfg), (True, "WAIT_CI"))
        self.assertTrue(reopened.resume_wait_ci(self.cfg))
        self.assertFalse(reopened.resume_wait_ci(self.cfg))
        self.assertEqual(reopened.peek_status(self.cfg), (False, None))

    def test_peek_unknown_and_direct_claim_failure_preserve_report(self):
        turn = self._claim_and_take()
        self.assertTrue(self._report(turn, "unknown")["accepted"])
        self.assertEqual(self.db.peek_status(self.cfg), (True, None))
        capped = {**self.cfg, "max_rounds": "1"}
        self.assertFalse(self.db.claim_direct(capped)[0])
        self.assertEqual(self.db.peek_status(self.cfg), (True, None))
        self.db.checkpoint(self.cfg, "stopped")
        self.assertEqual(self.db.peek_status(self.cfg), (False, None))

    def test_peek_does_not_take_write_lock(self):
        turn = self._claim_and_take()
        self.assertTrue(self._report(turn)["accepted"])
        writer = sqlite3.connect(self.path)
        try:
            writer.execute("BEGIN IMMEDIATE")
            self.assertEqual(self.db.peek_status(self.cfg, nonblocking=True),
                             (True, "WAIT_CI"))
        finally:
            writer.rollback()
            writer.close()
        self.assertEqual(self.db.peek_status(self.cfg), (True, "WAIT_CI"))

    def test_legacy_status_request_cannot_consume_active_turn(self):
        turn = self._claim_and_take()
        request = {"version": 1, "type": "report_status", "id": "b" * 32,
                   "url": self.cfg["url"], "turn_id": turn, "marker": "[AUTO:WAIT_CI]"}
        for version in (1, 3, True):
            with self.subTest(version=version), self.assertRaises(ProtocolError):
                report_status(self.path, {**request, "version": version})
        self.assertEqual(self.db.peek_status(self.cfg), (False, None))
        self.assertTrue(self._report(turn)["accepted"])
        self.assertEqual(self.db.peek_status(self.cfg), (True, "WAIT_CI"))

    def test_response_identity_survives_report_and_reopen(self):
        turn = self._claim_and_take()
        self.assertEqual(self.db.response_turn(self.cfg), (True, turn))
        self.assertTrue(self._report(turn, "[AUTO:CONTINUE]")["accepted"])
        reopened = Ledger(self.path)
        self.assertEqual(reopened.response_turn(self.cfg), (True, turn))
        self.assertTrue(reopened.claim_direct(self.cfg, expected_turn=turn)[0])
        pending, next_turn = reopened.response_turn(self.cfg)
        self.assertTrue(pending)
        self.assertNotEqual(next_turn, turn)
        self.assertFalse(reopened.claim_direct(self.cfg, expected_turn=turn)[0])
        self.assertEqual(reopened.budget(self.cfg)[:2], (2, 0))
        self.assertEqual(reopened.response_turn(self.cfg), (True, next_turn))

    def test_competing_direct_claims_same_turn_only_one_succeeds(self):
        turn = self._claim_and_take()
        self.assertTrue(self._report(turn, "[AUTO:CONTINUE]")["accepted"])
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: Ledger(self.path).claim_direct(
                self.cfg, expected_turn=turn)[0], range(8)))
        self.assertEqual(sum(results), 1)
        self.assertEqual(self.db.budget(self.cfg)[:2], (2, 0))
        self.assertEqual(self.db.peek_status(self.cfg), (False, None))

    def test_legacy_manual_snapshot_cannot_claim_new_turn(self):
        self.db.checkpoint(self.cfg, "awaiting_response")
        self.assertEqual(self.db.response_turn(self.cfg), (True, None))
        self.assertTrue(self.db.claim_direct(self.cfg, expected_turn=None)[0])
        self.assertFalse(self.db.claim_direct(self.cfg, expected_turn=None)[0])
        self.assertEqual(self.db.budget(self.cfg)[:2], (1, 0))

    def test_wait_ci_rejects_report_from_replaced_turn(self):
        old_turn = self._claim_and_take()
        self.assertTrue(self._report(old_turn, "[AUTO:WAIT_CI]")["accepted"])
        self.assertTrue(self.db.claim_direct(self.cfg, expected_turn=old_turn)[0])
        new_pending, new_turn = self.db.response_turn(self.cfg)
        self.assertTrue(new_pending)
        self.assertNotEqual(old_turn, new_turn)
        self.assertFalse(self.db.resume_wait_ci(self.cfg, expected_turn=old_turn))
        self.assertEqual(self.db.load_checkpoint(self.cfg), "awaiting_response")
        self.assertEqual(self.db.response_turn(self.cfg), (True, new_turn))

    def test_stop_rejects_report_from_replaced_turn(self):
        old_turn = self._claim_and_take()
        self.assertTrue(self._report(old_turn, "[AUTO:COMPLETED]")["accepted"])
        self.assertTrue(self.db.claim_direct(self.cfg, expected_turn=old_turn)[0])
        new_pending, new_turn = self.db.response_turn(self.cfg)
        self.assertTrue(new_pending)
        self.assertNotEqual(old_turn, new_turn)
        self.assertFalse(self.db.stop_response(self.cfg, "stopped", expected_turn=old_turn))
        self.assertEqual(self.db.load_checkpoint(self.cfg), "awaiting_response")
        self.assertEqual(self.db.response_turn(self.cfg), (True, new_turn))

    def test_malicious_report_schema(self):
        turn_id = self._claim_and_take()
        with self.assertRaises(ProtocolError):
            report_status(self.path, {
                "version": 2, "type": "report_status", "id": "b" * 32,
                "url": "https://evil.example/c/abc", "turn_id": turn_id,
                "marker": "[AUTO:WAIT_CI]",
            })
