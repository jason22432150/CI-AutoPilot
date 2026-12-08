"""M02-T06-R01: offline evidence gate prototype, NOT a production adapter.

Decision (2026-12-07): keep the existing manual Native Messaging path. MCP
Events/Tools remain candidates; no verified official external submit and
completion contract for the original Chat thread. No real plugin, API,
network, credentials, storage, GUI, clipboard, or dispatch in this fixture.
M03 mock-only work may proceed under the existing TASKS.md dependency rule.
Synthetic event kinds represent assumed verified inputs, not authentication
or proof that a provider can deliver them. This module is test-only; do not
import it from production. Durability, concurrency, real authorization and
restart recovery remain future acceptance requirements.

M02-T05-R01 ac89fabd6ae7373e902757c46b4395c57db2ee81: CI #121
(47727128667, push), #122 (47727133299, PR #2), both 3/3 success;
attempt unavailable in current lookup. Document acceptance: M02-T05 complete.
Before this prototype's CI: core 3/60, M01 2/5, M02 1/6, optional 0/1.
M02-T01 through T04 live validation and M01-T03/T04/T05 remain outstanding.
"""
from dataclasses import dataclass
from enum import Enum, auto
import unittest


class Kind(Enum):
    ACK = auto()
    SUBMITTED = auto()
    CANDIDATE = auto()
    VERIFIED_FINAL = auto()
    UNCERTAIN = auto()
    STOP = auto()
    FAILED = auto()


TAGS = frozenset({"CONTINUE", "WAIT_CI", "COMPLETED", "HUMAN_REQUIRED",
                  "CONTEXT_LIMIT", "BLOCKED"})


@dataclass(frozen=True)
class Event:
    binding: str
    turn: str
    kind: Kind
    tag: str | None = None


@dataclass
class MockGate:
    binding: str
    turn: str
    submitted: bool = False
    candidate: str | None = None
    final: str | None = None
    stopped: bool = False
    consumed: bool = False

    def observe(self, event: Event) -> bool:
        """Accept matching synthetic evidence; never dispatch a message."""
        if (event.binding, event.turn) != (self.binding, self.turn):
            return False
        if self.stopped or self.consumed:
            return False
        if event.kind in (Kind.UNCERTAIN, Kind.STOP, Kind.FAILED):
            self.stopped = True
            return True
        if event.kind is Kind.ACK:
            return True  # Delivery receipt is neither submission nor completion.
        if event.kind is Kind.SUBMITTED and event.tag is None:
            self.submitted = True
            return True
        if (event.kind not in (Kind.CANDIDATE, Kind.VERIFIED_FINAL)
                or not self.submitted or not isinstance(event.tag, str)
                or event.tag not in TAGS):
            self.stopped = True
            return False
        field = "candidate" if event.kind is Kind.CANDIDATE else "final"
        old = getattr(self, field)
        other = self.final if field == "candidate" else self.candidate
        if (old is not None and old != event.tag) or (other is not None and other != event.tag):
            self.stopped = True
            return False
        setattr(self, field, event.tag)
        return True

    def consume(self) -> str | None:
        """Return one simulated transition decision, not a real side effect."""
        if (self.stopped or self.consumed or not self.submitted
                or self.candidate is None or self.candidate != self.final):
            return None
        self.consumed = True
        return self.final


class TestM02EvidencePrototype(unittest.TestCase):
    def setUp(self):
        self.gate = MockGate("test-binding", "test-turn")

    def emit(self, kind, tag=None, *, binding="test-binding", turn="test-turn"):
        return self.gate.observe(Event(binding, turn, kind, tag))

    def ready(self, tag="CONTINUE"):
        self.assertTrue(self.emit(Kind.SUBMITTED))
        self.assertTrue(self.emit(Kind.CANDIDATE, tag))
        self.assertTrue(self.emit(Kind.VERIFIED_FINAL, tag))

    def test_ack_is_not_submission_or_completion(self):
        self.assertTrue(self.emit(Kind.ACK))
        self.assertFalse(self.gate.submitted)
        self.assertIsNone(self.gate.consume())

    def test_candidate_is_not_final(self):
        self.emit(Kind.SUBMITTED)
        self.emit(Kind.CANDIDATE, "WAIT_CI")
        self.emit(Kind.ACK)
        self.assertIsNone(self.gate.consume())
        self.emit(Kind.VERIFIED_FINAL, "WAIT_CI")
        self.assertEqual(self.gate.consume(), "WAIT_CI")

    def test_final_without_candidate_cannot_transition(self):
        self.emit(Kind.SUBMITTED)
        self.emit(Kind.VERIFIED_FINAL, "COMPLETED")
        self.assertIsNone(self.gate.consume())
        self.emit(Kind.CANDIDATE, "COMPLETED")
        self.assertEqual(self.gate.consume(), "COMPLETED")

    def test_all_tags_consume_once(self):
        for tag in sorted(TAGS):
            with self.subTest(tag=tag):
                self.gate = MockGate("test-binding", "test-turn")
                self.ready(tag)
                self.assertTrue(self.emit(Kind.VERIFIED_FINAL, tag))
                self.assertEqual(self.gate.consume(), tag)
                self.assertIsNone(self.gate.consume())
                self.assertFalse(self.emit(Kind.CANDIDATE, tag))

    def test_cross_binding_and_stale_turn_ignored(self):
        self.emit(Kind.SUBMITTED)
        self.assertFalse(self.emit(Kind.CANDIDATE, "COMPLETED", binding="other"))
        self.assertFalse(self.emit(Kind.VERIFIED_FINAL, "COMPLETED", turn="old"))
        self.assertIsNone(self.gate.consume())
        self.assertFalse(self.gate.stopped)
        self.emit(Kind.CANDIDATE, "WAIT_CI")
        self.emit(Kind.VERIFIED_FINAL, "WAIT_CI")
        self.assertEqual(self.gate.consume(), "WAIT_CI")

    def test_report_before_submission_blocks(self):
        self.assertFalse(self.emit(Kind.CANDIDATE, "CONTINUE"))
        self.assertTrue(self.gate.stopped)
        self.assertFalse(self.emit(Kind.SUBMITTED))
        self.assertIsNone(self.gate.consume())

    def test_unknown_or_malformed_tag_blocks(self):
        for tag in (None, "UNKNOWN", "continue", 1, ["CONTINUE"]):
            with self.subTest(tag=tag):
                self.gate = MockGate("test-binding", "test-turn")
                self.emit(Kind.SUBMITTED)
                self.assertFalse(self.emit(Kind.CANDIDATE, tag))
                self.assertTrue(self.gate.stopped)
                self.assertIsNone(self.gate.consume())

    def test_conflicting_report_blocks(self):
        self.emit(Kind.SUBMITTED)
        self.emit(Kind.CANDIDATE, "CONTINUE")
        self.assertFalse(self.emit(Kind.CANDIDATE, "WAIT_CI"))
        self.assertTrue(self.gate.stopped)
        self.assertEqual(self.gate.candidate, "CONTINUE")
        self.assertIsNone(self.gate.consume())

    def test_final_conflicts_with_candidate(self):
        self.emit(Kind.SUBMITTED)
        self.emit(Kind.CANDIDATE, "CONTINUE")
        self.assertFalse(self.emit(Kind.VERIFIED_FINAL, "COMPLETED"))
        self.assertTrue(self.gate.stopped)
        self.assertIsNone(self.gate.consume())

    def test_late_stop_failure_or_uncertainty_prevents_consumption(self):
        for kind in (Kind.STOP, Kind.FAILED, Kind.UNCERTAIN):
            with self.subTest(kind=kind):
                self.gate = MockGate("test-binding", "test-turn")
                self.ready()
                self.assertTrue(self.emit(kind))
                self.assertIsNone(self.gate.consume())
                self.assertFalse(self.emit(Kind.SUBMITTED))
                self.assertFalse(self.emit(Kind.VERIFIED_FINAL, "CONTINUE"))

    def test_two_independent_gates(self):
        other = MockGate("other-binding", "other-turn")
        self.ready()
        self.assertFalse(other.observe(Event("test-binding", "test-turn", Kind.STOP)))
        self.assertEqual(self.gate.consume(), "CONTINUE")
        self.assertIsNone(other.consume())
        self.assertFalse(other.stopped)


if __name__ == "__main__":
    unittest.main()
