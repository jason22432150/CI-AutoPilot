import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from agent_loop import State, loop, wait_ready, fingerprint, fresh
from codex_adapter import TurnResult

class FakeCancel:
    def __init__(self):
        self.elapsed = 0
    def is_set(self):
        return False
    def wait(self, seconds):
        self.elapsed += seconds
        return False

def snapshot(sha="sha", attempt=1, status="completed"):
    return sha, [dict(head_sha=sha, workflow_id=1, id=10, run_attempt=attempt,
                      status=status, conclusion="success" if status=="completed" else None)]

class TestLoop(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "agent.sqlite"
        self.state = State(self.path, "session", {"repo":"a/b"})
        self.cancel = FakeCancel()
        self.ids = frozenset({1})

    def test_wait_requires_new_run_and_two_polls(self):
        baseline = fingerprint(*snapshot(), self.ids)
        self.assertFalse(fresh(baseline, baseline))
        self.assertTrue(fresh(fingerprint(*snapshot(attempt=2), self.ids), baseline))
        results = iter([snapshot(), snapshot(attempt=2), snapshot(attempt=2)])
        key, _ = wait_ready(lambda: next(results), self.ids, baseline, self.cancel,
                            15, 60, clock=lambda: self.cancel.elapsed)
        self.assertEqual(key[1][0][1], 2)

    def test_old_ci_times_out(self):
        baseline = fingerprint(*snapshot(), self.ids)
        self.assertIsNone(wait_ready(snapshot, self.ids, baseline, self.cancel,
                        15, 60, clock=lambda: self.cancel.elapsed))

    def test_continue_and_stop(self):
        statuses = iter(["CONTINUE", "COMPLETED"])
        with patch("agent_loop.wait_ready", return_value=(
            ("sha", ((10, 1, "success"),)), fingerprint(*snapshot(), self.ids))):
            result = loop(self.state, snapshot, self.ids,
                          lambda: TurnResult(next(statuses)), self.cancel, report=lambda _: None)
        self.assertEqual(result, "COMPLETED")
        self.assertEqual(self.state.current()[:2], ("COMPLETED", 2))

    def test_crash_reservation_blocks_replay(self):
        self.assertTrue(self.state.reserve("waiting", 0, ["sha", []], 10))
        reopened = State(self.path, "session", {"repo":"a/b"})
        self.assertFalse(reopened.reserve("waiting", 0, ["sha", []], 10))
        self.assertEqual(loop(reopened, snapshot, self.ids,
                              lambda: self.fail("must not run"), self.cancel), "HUMAN_REQUIRED")
        with self.assertRaises(ValueError):
            State(self.path, "session", {"repo":"other/repo"})

    def test_limit(self):
        self.assertTrue(self.state.reserve("waiting", 0, ["sha", []], 1))
        self.state.finish(1, "continue")
        self.assertEqual(loop(self.state, snapshot, self.ids,
                              lambda: self.fail("must not run"), self.cancel, max_turns=1), "HUMAN_REQUIRED")

    def test_failure_count_persists_and_blocks(self):
        self.assertTrue(self.state.reserve("waiting", 0, ["sha", []], 10,
                                           ci_failed=True, max_failures=2))
        self.state.finish(1, "waiting")
        self.assertTrue(self.state.reserve("waiting", 1, ["sha2", []], 10,
                                           ci_failed=True, max_failures=2))
        self.state.finish(2, "continue")
        reopened = State(self.path, "session", {"repo":"a/b"})
        self.assertEqual(reopened.failures(), 2)
        self.assertEqual(loop(reopened, snapshot, self.ids,
                              lambda: self.fail("must not run"), self.cancel,
                              max_failures=2), "HUMAN_REQUIRED")

    def test_success_resets_and_continue_does_not_increment(self):
        self.assertTrue(self.state.reserve("waiting", 0, ["sha", []], 10, ci_failed=True))
        self.state.finish(1, "continue")
        self.assertTrue(self.state.reserve("continue", 1, ["sha", []], 10))
        self.assertEqual(self.state.failures(), 1)
        self.state.finish(2, "waiting")
        self.assertTrue(self.state.reserve("waiting", 2, ["new", []], 10, ci_failed=False))
        self.assertEqual(self.state.failures(), 0)
