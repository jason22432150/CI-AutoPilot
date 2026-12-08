"""Offline turn signal gate; no remote authority or dispatch.

Separate submission evidence from completion. This is a pure fixture
assessment, not a persistent state machine or AUTO authorization.
"""
from dataclasses import dataclass
from ai_events import AIState, Observation, TurnScope, classify


@dataclass(frozen=True)
class SignalResult:
    submitted: bool = False
    completed: bool = False
    submission_evidence: Observation | None = None
    completion_evidence: Observation | None = None


def assess_signals(scope, submission=None, completion=None):
    """Require distinct, scoped submission and completion observations.

    The caller supplies a pair of fixture observations. Event ordering,
    authentication, replay protection and durable transitions are not
    established by this function. No output authorizes another send.
    """
    if type(scope) is not TurnScope:
        raise ValueError("Invalid turn scope")
    sent = classify(scope, submission)
    if sent.state is not AIState.SUBMITTED:
        return SignalResult()
    done = classify(scope, completion)
    if (done.state is not AIState.RESPONSE_VERIFIED
            or done.evidence.event_id == sent.evidence.event_id
            or done.evidence.source is not sent.evidence.source):
        return SignalResult(True, False, sent.evidence)
    return SignalResult(True, True, sent.evidence, done.evidence)
