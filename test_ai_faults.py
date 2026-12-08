import unittest
from ai_events import AIState, TurnScope, Observation, Source, EventKind
from ai_faults import FaultKind, assess_fault
from ai_turns import TurnGate


class TestAIFaults(unittest.TestCase):
    def setUp(self):
        self.scope = TurnScope("binding", "chat", "turn-1")
        self.other = TurnScope("binding", "chat", "turn-2")
        self.gate = TurnGate()
        self.assertTrue(self.gate.begin(self.scope))

    def sent(self):
        return Observation(self.scope, "sent", Source.ADAPTER, EventKind.SUBMISSION_CONFIRMED)

    def done(self):
        return Observation(self.scope, "done", Source.ADAPTER,
                           EventKind.RESPONSE_COMPLETE, True, True)

    def test_all_faults_require_review_without_retry(self):
        for kind in FaultKind:
            result = assess_fault(kind)
            self.assertEqual(result.kind, kind)
            self.assertTrue(result.requires_manual_review)
            self.assertFalse(result.automatic_retry)
        for invalid in (None, "network", 1):
            self.assertEqual(assess_fault(invalid).kind, FaultKind.UNKNOWN)

    def test_fault_blocks_reserved_turn(self):
        self.assertTrue(self.gate.report_fault(self.scope, FaultKind.NETWORK))
        self.assertEqual(self.gate.state, AIState.BLOCKED)
        self.assertFalse(self.gate.observe(self.sent(), 1))
        self.assertFalse(self.gate.begin(self.other))
        self.assertIsNone(self.gate.consume(self.scope, "done", "[AUTO:CONTINUE]"))

    def test_fault_after_submission_preserves_pause(self):
        self.assertTrue(self.gate.observe(self.sent(), 1))
        self.assertTrue(self.gate.report_fault(self.scope, FaultKind.TIMEOUT))
        self.assertFalse(self.gate.observe(self.done(), 2))
        self.assertFalse(self.gate.report_fault(self.scope, FaultKind.QUOTA))
        self.assertEqual(self.gate.fault.kind, FaultKind.TIMEOUT)

    def test_fault_after_completion_prevents_consume(self):
        self.assertTrue(self.gate.observe(self.sent(), 1))
        self.assertTrue(self.gate.observe(self.done(), 2))
        self.assertTrue(self.gate.report_fault(self.scope, FaultKind.PERMISSION))
        self.assertIsNone(self.gate.consume(self.scope, "done", "[AUTO:CONTINUE]"))

    def test_foreign_fault_cannot_block_current_turn(self):
        self.assertFalse(self.gate.report_fault(self.other, FaultKind.QUOTA))
        self.assertIsNone(self.gate.fault)
        self.assertEqual(self.gate.state, AIState.RESERVED)

    def test_stop_cannot_clear_fault_latch(self):
        self.assertTrue(self.gate.report_fault(self.scope, FaultKind.UNKNOWN))
        self.assertTrue(self.gate.stop(self.scope))
        self.assertFalse(self.gate.begin(self.other))
        self.assertEqual(self.gate.fault.kind, FaultKind.UNKNOWN)
