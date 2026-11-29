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

    def test_old_run_sets_and_mutable_conclusions_are_not_new_events(self):
        cfg = {**self.cfg, "ids": "1,2"}
        first = ("sha", ((10, 1, "success"), (20, 1, "success")))
        self.assertTrue(self.db.claim_guarded(cfg, first)[0])
        for stale in (("sha", ((10, 1, "failure"), (20, 1, "success"))),
                      ("sha", ((10, 1, "success"),)),
                      ("sha", ((20, 1, "success"),))):
            self.assertTrue(self.db.consumed(cfg, stale))
            self.assertFalse(self.db.claim_guarded(cfg, stale)[0])
        self.assertEqual(self.db.budget(cfg), (1, 0, None))
        self.assertEqual(len(self.db.history(cfg)), 1)

    def test_new_run_and_monotonic_rerun_with_restart(self):
        cfg = {**self.cfg, "max_rounds": "20"}
        self.assertTrue(self.db.claim_guarded(cfg, ("sha", ((10, 1, "success"),)))[0])
        self.assertTrue(self.db.claim_guarded(cfg, ("sha", ((10, 2, "success"),)))[0])
        reopened = Ledger(self.db.path)
        # Even with another new run, a known run cannot regress to an older attempt.
        stale = ("sha", ((10, 1, "success"), (30, 1, "success")))
        self.assertTrue(reopened.consumed(cfg, stale))
        self.assertFalse(reopened.claim_guarded(cfg, stale)[0])
        fresh = ("sha", ((10, 2, "success"), (30, 1, "success")))
        self.assertFalse(reopened.consumed(cfg, fresh))
        self.assertTrue(reopened.claim_guarded(cfg, fresh)[0])
        self.assertTrue(reopened.consumed(cfg, ("sha", ((10, 2, "failure"),))))
        self.assertTrue(reopened.claim_guarded(cfg, ("sha", ((30, 2, "success"),)))[0])
        self.assertTrue(reopened.claim_guarded(cfg, ("other-sha", ((40, 1, "success"),)))[0])

    def test_concurrent_changed_conclusions_cannot_double_claim(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda conclusion: self.db.claim_guarded(
                self.cfg, ("sha", ((10, 1, conclusion),)))[0], ("success", "failure")))
        self.assertEqual(sum(results), 1)
        self.assertEqual(len(self.db.history(self.cfg)), 1)
