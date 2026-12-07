import unittest
from concurrent.futures import ThreadPoolExecutor
from ai_events import AIState, TurnScope, Observation, Source, EventKind
from ai_turns import TurnGate


class TestTurnGate(unittest.TestCase):
    def setUp(self):
        self.scope = TurnScope("binding", "chat", "turn-1")
        self.gate = TurnGate()
        self.assertTrue(self.gate.begin(self.scope))

    def event(self, key, kind, source=Source.ADAPTER, scope=None, **kwargs):
        return Observation(scope or self.scope, key, source, kind, **kwargs)

    def sent(self):
        return self.event("sent", EventKind.SUBMISSION_CONFIRMED)

    def done(self):
        return self.event("done", EventKind.RESPONSE_COMPLETE,
                          complete_result=True, no_pending_tools=True)

    def complete(self):
        self.assertTrue(self.gate.observe(self.sent(), 1))
        self.assertTrue(self.gate.observe(self.done(), 2))

    def test_requires_submission_and_matching_completion(self):
        self.assertFalse(self.gate.observe(self.done(), 1))
        self.assertIsNone(self.gate.consume(self.scope, "done", "[AUTO:CONTINUE]"))
        self.complete()
        self.assertIsNone(self.gate.consume(self.scope, "other", "[AUTO:CONTINUE]"))
        self.assertEqual(self.gate.consume(self.scope, "done", "[AUTO:CONTINUE]"), "CONTINUE")
        self.assertIsNone(self.gate.consume(self.scope, "done", "[AUTO:CONTINUE]"))

    def test_duplicate_and_late_events(self):
        self.assertTrue(self.gate.observe(self.sent(), 2))
        self.assertFalse(self.gate.observe(self.sent(), 3))
        self.assertFalse(self.gate.observe(self.done(), 1))
        self.assertFalse(self.gate.observe(self.done(), True))
        self.assertTrue(self.gate.observe(self.done(), 3))
        self.assertFalse(self.gate.observe(self.done(), 4))

    def test_foreign_scope_and_old_turn(self):
        other = TurnScope("binding", "other", "turn-1")
        self.assertFalse(self.gate.observe(self.event("foreign", EventKind.SUBMISSION_CONFIRMED,
                                                      scope=other), 1))
        self.assertFalse(self.gate.begin(other))
        self.complete()
        self.assertIsNone(self.gate.consume(other, "done", "[AUTO:CONTINUE]"))
        self.assertEqual(self.gate.consume(self.scope, "done", "[AUTO:WAIT_CI]"), "WAIT_CI")
        self.assertTrue(self.gate.begin(other))
        self.assertFalse(self.gate.observe(self.done(), 9))
        self.assertFalse(self.gate.begin(self.scope))

    def test_candidate_and_ack_not_completion(self):
        self.assertTrue(self.gate.observe(self.sent(), 1))
        self.assertFalse(self.gate.observe(self.event("ack", EventKind.ACK), 2))
        self.assertTrue(self.gate.observe(self.event("candidate", EventKind.CANDIDATE_REPORT,
                                                    Source.TOOL), 3))
        self.assertEqual(self.gate.state, AIState.PENDING_CONFIRMATION)
        self.assertIsNone(self.gate.consume(self.scope, "candidate", "[AUTO:CONTINUE]"))

    def test_stop_and_block(self):
        self.assertTrue(self.gate.stop(self.scope))
        self.assertFalse(self.gate.observe(self.sent(), 1))
        other = TurnScope("binding", "chat", "turn-2")
        self.assertTrue(self.gate.begin(other))
        self.assertTrue(self.gate.observe(self.event("block", EventKind.BLOCKED, Source.LOCAL,
                                                    scope=other), 1))
        self.assertFalse(self.gate.begin(self.scope))
        self.assertFalse(self.gate.observe(self.event("s", EventKind.SUBMISSION_CONFIRMED,
                                                     scope=other), 2))

    def test_invalid_marker_and_concurrent_consumption(self):
        self.complete()
        self.assertIsNone(self.gate.consume(self.scope, "done", "[AUTO:INVALID]"))
        self.assertIsNone(self.gate.consume(self.scope, "done", "[AUTO:CONTINUE]\ntrailing"))
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: self.gate.consume(
                self.scope, "done", "[AUTO:CONTINUE]"), range(12)))
        self.assertEqual(results.count("CONTINUE"), 1)
        self.assertEqual(results.count(None), 11)
