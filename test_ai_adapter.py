import unittest

from ai_adapter import (Capabilities, Submission, Outcome, ManualAdapter,
                        MockAdapter, choose_adapter)
from ai_events import TurnScope, Observation, Source, EventKind, AIState


class TestAIAdapter(unittest.TestCase):
    def setUp(self):
        self.scope = TurnScope("project-a", "chat-a", "turn-a")
        self.request = Submission(self.scope, "fixture")

    def test_default_manual_and_no_remote_cancel(self):
        adapter = choose_adapter()
        self.assertIsInstance(adapter, ManualAdapter)
        self.assertFalse(adapter.capabilities.submit)
        self.assertTrue(adapter.capabilities.manual_fallback)
        self.assertEqual(adapter.submit(self.request).outcome, Outcome.MANUAL_REQUIRED)
        self.assertFalse(adapter.cancel(self.scope))

    def test_mock_only_explicit_and_uncertain(self):
        adapter = choose_adapter("mock")
        self.assertIsInstance(adapter, MockAdapter)
        self.assertTrue(adapter.capabilities.fixture_only)
        self.assertEqual(adapter.submit(self.request).outcome, Outcome.UNCERTAIN)
        self.assertFalse(adapter.cancel(self.scope))
        with self.assertRaises(ValueError):
            choose_adapter("live")

    def test_manual_evidence_scope_and_source(self):
        adapter = ManualAdapter()
        event = Observation(self.scope, "e1", Source.MANUAL,
                            EventKind.MANUAL_RESPONSE_CHECKED, True, True)
        self.assertEqual(adapter.observe(self.scope, event).state, AIState.RESPONSE_VERIFIED)
        other = TurnScope("project-a", "chat-b", "turn-a")
        self.assertEqual(adapter.observe(other, event).state, AIState.UNKNOWN)
        forged = Observation(self.scope, "e2", Source.ADAPTER,
                             EventKind.RESPONSE_COMPLETE, True, True)
        self.assertEqual(adapter.observe(self.scope, forged).state, AIState.UNKNOWN)

    def test_mock_ack_not_completion(self):
        adapter = MockAdapter()
        ack = Observation(self.scope, "e1", Source.ADAPTER, EventKind.ACK, True, True)
        self.assertEqual(adapter.observe(self.scope, ack).state, AIState.UNKNOWN)
        done = Observation(self.scope, "e2", Source.ADAPTER,
                           EventKind.RESPONSE_COMPLETE, True, True)
        self.assertEqual(adapter.observe(self.scope, done).state, AIState.RESPONSE_VERIFIED)
        tool = Observation(self.scope, "e3", Source.TOOL, EventKind.CANDIDATE_REPORT)
        self.assertEqual(adapter.observe(self.scope, tool).state, AIState.UNKNOWN)

    def test_invalid_contract_inputs(self):
        for kwargs in ({"submit": 1}, {"fixture_only": False},
                       {"completion_evidence": True}):
            with self.assertRaises(ValueError):
                Capabilities(**kwargs)
        for prompt in ("", " ", "x" * 2001, None):
            with self.assertRaises(ValueError):
                Submission(self.scope, prompt)
        with self.assertRaises(ValueError):
            ManualAdapter().submit(None)
        with self.assertRaises(ValueError):
            MockAdapter().cancel(None)
