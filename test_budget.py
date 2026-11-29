import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from ledger import Ledger
from projects import new_project, limits

class TestBudget(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Ledger(Path(self.tmp.name) / "test.sqlite")
        self.cfg = new_project(dict(repo="a/b", ids="1", url="https://chatgpt.com/c/abc",
                                    max_rounds="3", max_failures="2"))

    def key(self, n, conclusion="success"):
        return (str(n), ((n, 1, conclusion),))

    def test_duplicate_does_not_count(self):
        self.assertTrue(self.db.claim_guarded(self.cfg, self.key(1))[0])
        self.assertFalse(self.db.claim_guarded(self.cfg, self.key(1))[0])
        self.assertEqual(self.db.budget(self.cfg), (1, 0, None))

    def test_failure_limit_and_reset(self):
        for n in (1, 2):
            self.assertTrue(self.db.claim_guarded(self.cfg, self.key(n, "failure"))[0])
        self.assertFalse(self.db.claim_guarded(self.cfg, self.key(3))[0])
        self.db.reset_budget(self.cfg)
        self.assertFalse(self.db.claim_guarded(self.cfg, self.key(1, "failure"))[0])
        self.assertTrue(self.db.claim_guarded(self.cfg, self.key(3))[0])

    def test_success_resets_failure_and_round_limit(self):
        for n, result in enumerate(("cancelled", "success", "timed_out"), 1):
            self.assertTrue(self.db.claim_guarded(self.cfg, self.key(n, result))[0])
        self.assertEqual(self.db.budget(self.cfg)[:2], (3, 1))
        self.assertFalse(self.db.claim_guarded(self.cfg, self.key(4))[0])

    def test_atomic_limit(self):
        cfg = {**self.cfg, "max_rounds": "1"}
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda n: self.db.claim_guarded(cfg, self.key(n))[0], range(1, 9)))
        self.assertEqual(sum(results), 1)

    def test_default_and_invalid_limits(self):
        self.assertEqual(limits(new_project()), (50, 5))
        for value in ("0", "x", "10001"):
            with self.assertRaises(ValueError):
                limits({**self.cfg, "max_rounds": value})

    def test_direct_requires_pending_response_and_preserves_failure_count(self):
        self.assertFalse(self.db.claim_direct(self.cfg)[0])
        self.assertTrue(self.db.claim_guarded(self.cfg, self.key(1, "failure"))[0])
        self.assertTrue(self.db.claim_direct(self.cfg)[0])
        self.assertEqual(self.db.budget(self.cfg), (2, 1, None))
        self.assertEqual(self.db.load_checkpoint(self.cfg), "awaiting_response")
        self.assertEqual(len(self.db.history(self.cfg)), 1)
        self.assertTrue(self.db.claim_direct(self.cfg)[0])
        self.assertFalse(self.db.claim_direct(self.cfg)[0])
        self.assertEqual(self.db.budget(self.cfg)[:2], (3, 1))
        self.assertFalse(self.db.claim_guarded(self.cfg, self.key(2))[0])

    def test_direct_cannot_bypass_ci_failure_limit_or_stopped_phase(self):
        for n in (1, 2):
            self.assertTrue(self.db.claim_guarded(self.cfg, self.key(n, "failure"))[0])
        self.assertFalse(self.db.claim_direct(self.cfg)[0])
        self.db.reset_budget(self.cfg)
        self.db.checkpoint(self.cfg, "stopped")
        self.assertFalse(self.db.claim_direct(self.cfg)[0])
