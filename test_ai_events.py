"""Offline state evidence fixtures, no network or real AI sessions."""
import unittest

from ai_events import AIState, EventKind, Source, TurnScope, Observation, classify


class TestAIEvents(unittest.TestCase):
    def setUp(self):
        self.scope = TurnScope("binding-a", "chat-a", "turn-a")

    def event(self, source, kind, **kwargs):
        return Observation(self.scope, "event-a", source, kind, **kwargs)

    def test_supported_nonterminal_observations(self):
        cases = [
            (Source.LOCAL, EventKind.RESERVED, AIState.RESERVED),
            (Source.LOCAL, EventKind.SEND_UNCERTAIN, AIState.SEND_UNCERTAIN),
            (Source.ADAPTER, EventKind.SUBMISSION_CONFIRMED, AIState.SUBMITTED),
            (Source.MANUAL, EventKind.SUBMISSION_CONFIRMED, AIState.SUBMITTED),
            (Source.ADAPTER, EventKind.ACTIVE, AIState.ACTIVE),
            (Source.ADAPTER, EventKind.WAITING_TOOL, AIState.WAITING_TOOL),
            (Source.ADAPTER, EventKind.WAITING_APPROVAL, AIState.WAITING_APPROVAL),
            (Source.TOOL, EventKind.CANDIDATE_REPORT, AIState.PENDING_CONFIRMATION),
            (Source.LOCAL, EventKind.BLOCKED, AIState.BLOCKED),
            (Source.LOCAL, EventKind.STOPPED, AIState.STOPPED),
        ]
        for source, kind, state in cases:
            with self.subTest(source=source, kind=kind):
                event = self.event(source, kind)
                result = classify(self.scope, event)
                self.assertEqual(result.state, state)
                self.assertIs(result.evidence, event)

    def test_no_evidence_or_foreign_scope(self):
        self.assertEqual(classify(self.scope, None).state, AIState.UNKNOWN)
        for scope in (TurnScope("other", "chat-a", "turn-a"),
                      TurnScope("binding-a", "other", "turn-a"),
                      TurnScope("binding-a", "chat-a", "other")):
            event = Observation(scope, "event-a", Source.ADAPTER, EventKind.ACTIVE)
            result = classify(self.scope, event)
            self.assertEqual(result.state, AIState.UNKNOWN)
            self.assertIsNone(result.evidence)

    def test_ack_navigation_unknown_never_verify(self):
        for source in Source:
            for kind in (EventKind.ACK, EventKind.NAVIGATION, EventKind.UNKNOWN):
                event = self.event(source, kind, complete_result=True, no_pending_tools=True)
                self.assertEqual(classify(self.scope, event).state, AIState.UNKNOWN)

    def test_terminal_requires_both_flags_and_correct_source(self):
        for source, kind in ((Source.ADAPTER, EventKind.RESPONSE_COMPLETE),
                             (Source.MANUAL, EventKind.MANUAL_RESPONSE_CHECKED)):
            for complete in (False, True):
                for tools_done in (False, True):
                    event = self.event(source, kind, complete_result=complete,
                                       no_pending_tools=tools_done)
                    expected = AIState.RESPONSE_VERIFIED if complete and tools_done else AIState.UNKNOWN
                    self.assertEqual(classify(self.scope, event).state, expected)
            for wrong in Source:
                if wrong is not source:
                    event = self.event(wrong, kind, complete_result=True, no_pending_tools=True)
                    self.assertEqual(classify(self.scope, event).state, AIState.UNKNOWN)

    def test_tool_report_remains_candidate_even_with_flags(self):
        event = self.event(Source.TOOL, EventKind.CANDIDATE_REPORT,
                           complete_result=True, no_pending_tools=True)
        self.assertEqual(classify(self.scope, event).state, AIState.PENDING_CONFIRMATION)

    def test_invalid_observations(self):
        for value in ("", " ", "bad\n", "x" * 257, None):
            with self.assertRaises(ValueError):
                TurnScope(value, "chat-a", "turn-a")
        with self.assertRaises(ValueError):
            self.event("adapter", EventKind.ACTIVE)
        with self.assertRaises(ValueError):
            self.event(Source.ADAPTER, EventKind.ACTIVE, complete_result=1)
        with self.assertRaises(ValueError):
            Observation(self.scope, "", Source.ADAPTER, EventKind.ACTIVE)
