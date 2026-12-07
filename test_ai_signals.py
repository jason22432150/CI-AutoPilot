import unittest
from ai_events import TurnScope, Observation, Source, EventKind
from ai_signals import assess_signals


class TestAISignals(unittest.TestCase):
    def setUp(self):
        self.scope = TurnScope("binding-a", "chat-a", "turn-a")
        self.sent = Observation(self.scope, "sent", Source.ADAPTER,
                                EventKind.SUBMISSION_CONFIRMED)
        self.done = Observation(self.scope, "done", Source.ADAPTER,
                                EventKind.RESPONSE_COMPLETE, True, True)

    def test_distinct_submission_and_completion(self):
        result = assess_signals(self.scope, self.sent, self.done)
        self.assertTrue(result.submitted)
        self.assertTrue(result.completed)
        self.assertIs(result.submission_evidence, self.sent)
        self.assertIs(result.completion_evidence, self.done)

    def test_completion_alone_does_not_establish_submission(self):
        result = assess_signals(self.scope, completion=self.done)
        self.assertFalse(result.submitted)
        self.assertFalse(result.completed)

    def test_ack_navigation_and_unknown_are_not_signals(self):
        for kind in (EventKind.ACK, EventKind.NAVIGATION, EventKind.UNKNOWN,
                     EventKind.ACTIVE, EventKind.WAITING_TOOL):
            with self.subTest(kind=kind):
                event = Observation(self.scope, "other", Source.ADAPTER, kind, True, True)
                self.assertFalse(assess_signals(self.scope, event, self.done).submitted)
                result = assess_signals(self.scope, self.sent, event)
                self.assertTrue(result.submitted)
                self.assertFalse(result.completed)
                self.assertIsNone(result.completion_evidence)

    def test_candidate_report_not_completion(self):
        event = Observation(self.scope, "candidate", Source.TOOL,
                            EventKind.CANDIDATE_REPORT, True, True)
        self.assertFalse(assess_signals(self.scope, self.sent, event).completed)

    def test_incomplete_response_not_completion(self):
        for complete, tools_done in ((False, False), (True, False), (False, True)):
            event = Observation(self.scope, "done", Source.ADAPTER,
                                EventKind.RESPONSE_COMPLETE, complete, tools_done)
            self.assertFalse(assess_signals(self.scope, self.sent, event).completed)

    def test_foreign_scope_rejected(self):
        for scope in (TurnScope("other", "chat-a", "turn-a"),
                      TurnScope("binding-a", "other", "turn-a"),
                      TurnScope("binding-a", "chat-a", "other")):
            sent = Observation(scope, "sent", Source.ADAPTER, EventKind.SUBMISSION_CONFIRMED)
            done = Observation(scope, "done", Source.ADAPTER, EventKind.RESPONSE_COMPLETE, True, True)
            self.assertFalse(assess_signals(self.scope, sent, self.done).submitted)
            self.assertFalse(assess_signals(self.scope, self.sent, done).completed)

    def test_same_event_id_and_mixed_source_rejected(self):
        reused = Observation(self.scope, "sent", Source.ADAPTER,
                             EventKind.RESPONSE_COMPLETE, True, True)
        manual = Observation(self.scope, "manual-done", Source.MANUAL,
                             EventKind.MANUAL_RESPONSE_CHECKED, True, True)
        self.assertFalse(assess_signals(self.scope, self.sent, reused).completed)
        self.assertFalse(assess_signals(self.scope, self.sent, manual).completed)

    def test_manual_pair(self):
        sent = Observation(self.scope, "manual-sent", Source.MANUAL,
                           EventKind.SUBMISSION_CONFIRMED)
        done = Observation(self.scope, "manual-done", Source.MANUAL,
                           EventKind.MANUAL_RESPONSE_CHECKED, True, True)
        self.assertTrue(assess_signals(self.scope, sent, done).completed)

    def test_invalid_scope(self):
        with self.assertRaises(ValueError):
            assess_signals(None, self.sent, self.done)
