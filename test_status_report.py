"""Correlated Chrome → desktop AUTO status reports (fixture only)."""
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ledger import Ledger
from native_host import ProtocolError, report_status, take_handoff
from projects import new_project


class TestStatusReport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "ledger.sqlite"
        self.db = Ledger(self.path)
        self.cfg = new_project(dict(repo="a/b", ids="1", url="https://chatgpt.com/c/abc"))
        self.key = ("sha", ((10, 1, "success"),))
        self.take = {"version": 1, "type": "take_handoff", "id": "a" * 32,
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
            "version": 1, "type": "report_status", "id": "b" * 32,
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

    def test_malicious_report_schema(self):
        turn_id = self._claim_and_take()
        with self.assertRaises(ProtocolError):
            report_status(self.path, {
                "version": 1, "type": "report_status", "id": "b" * 32,
                "url": "https://evil.example/c/abc", "turn_id": turn_id,
                "marker": "[AUTO:WAIT_CI]",
            })
