import tempfile
import unittest
from pathlib import Path
from ledger import Ledger
from projects import new_project, monitor_options

class TestRecovery(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "state.sqlite"
        self.cfg = new_project(dict(repo="a/b", ids="1", url="https://chatgpt.com/c/abc"))

    def test_checkpoint_restart(self):
        db = Ledger(self.path)
        self.assertIsNone(db.load_checkpoint(self.cfg))
        for phase in ("monitoring", "ready", "verifying", "paused", "stopped"):
            db.checkpoint(self.cfg, phase)
            self.assertEqual(Ledger(self.path).load_checkpoint(self.cfg), phase)
        with self.assertRaises(ValueError):
            db.checkpoint(self.cfg, "unknown")

    def test_claim_and_recovery_are_atomic(self):
        db = Ledger(self.path)
        key = ("sha", ((1, 1, "success"),))
        db.checkpoint(self.cfg, "verifying")
        self.assertTrue(db.claim_guarded(self.cfg, key)[0])
        reopened = Ledger(self.path)
        self.assertEqual(reopened.load_checkpoint(self.cfg), "awaiting_response")
        self.assertFalse(reopened.claim_guarded(self.cfg, key)[0])
        self.assertTrue(reopened.contains(self.cfg, key))

    def test_distinct_binding(self):
        db = Ledger(self.path)
        db.checkpoint(self.cfg, "ready")
        self.assertIsNone(db.load_checkpoint({**self.cfg, "branch": "dev"}))

    def test_monitor_options(self):
        self.assertEqual(monitor_options({}), (30, "繼續下一步"))
        self.assertEqual(monitor_options({"poll_interval": "60", "message": "繼續"}), (60, "繼續"))
        for changes in ({"poll_interval": "14"}, {"poll_interval": "301"},
                        {"message": " "}, {"message": "x" * 2001}):
            with self.assertRaises(ValueError):
                monitor_options(changes)
