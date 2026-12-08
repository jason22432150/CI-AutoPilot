"""Offline evidence classification; not an authenticated adapter or dispatcher.

Evidence kinds describe fixture observations, not verified remote authority.
A source/kind match is necessary but never sufficient for real authorization.
No state here grants permission to send, consume AUTO, or accept a task.
"""
from dataclasses import dataclass
from enum import Enum


class Source(str, Enum):
    LOCAL = "local"
    MANUAL = "manual"
    ADAPTER = "adapter"
    TOOL = "tool"


class EventKind(str, Enum):
    RESERVED = "reserved"
    SEND_UNCERTAIN = "send_uncertain"
    SUBMISSION_CONFIRMED = "submission_confirmed"
    ACTIVE = "active"
    WAITING_TOOL = "waiting_tool"
    WAITING_APPROVAL = "waiting_approval"
    CANDIDATE_REPORT = "candidate_report"
    RESPONSE_COMPLETE = "response_complete"
    MANUAL_RESPONSE_CHECKED = "manual_response_checked"
    BLOCKED = "blocked"
    STOPPED = "stopped"
    ACK = "ack"
    NAVIGATION = "navigation"
    UNKNOWN = "unknown"


class AIState(str, Enum):
    UNKNOWN = "unknown"
    RESERVED = "reserved"
    SEND_UNCERTAIN = "send_uncertain"
    SUBMITTED = "submitted"
    ACTIVE = "active"
    WAITING_TOOL = "waiting_tool"
    WAITING_APPROVAL = "waiting_approval"
    PENDING_CONFIRMATION = "pending_confirmation"
    RESPONSE_VERIFIED = "response_verified"
    BLOCKED = "blocked"
    STOPPED = "stopped"


def _identifier(value):
    return (isinstance(value, str) and 0 < len(value) <= 256
            and bool(value.strip()) and not any(ord(c) < 32 for c in value))


@dataclass(frozen=True)
class TurnScope:
    binding_id: str
    conversation_id: str
    turn_id: str

    def __post_init__(self):
        if not all(_identifier(v) for v in
                   (self.binding_id, self.conversation_id, self.turn_id)):
            raise ValueError("Invalid turn scope")


@dataclass(frozen=True)
class Observation:
    scope: TurnScope
    event_id: str
    source: Source
    kind: EventKind
    complete_result: bool = False
    no_pending_tools: bool = False

    def __post_init__(self):
        if (type(self.scope) is not TurnScope or not _identifier(self.event_id)
                or type(self.source) is not Source or type(self.kind) is not EventKind
                or type(self.complete_result) is not bool
                or type(self.no_pending_tools) is not bool):
            raise ValueError("Invalid observation")


@dataclass(frozen=True)
class Assessment:
    state: AIState
    evidence: Observation | None = None


_RULES = {
    (Source.LOCAL, EventKind.RESERVED): AIState.RESERVED,
    (Source.LOCAL, EventKind.SEND_UNCERTAIN): AIState.SEND_UNCERTAIN,
    (Source.ADAPTER, EventKind.SUBMISSION_CONFIRMED): AIState.SUBMITTED,
    (Source.MANUAL, EventKind.SUBMISSION_CONFIRMED): AIState.SUBMITTED,
    (Source.ADAPTER, EventKind.ACTIVE): AIState.ACTIVE,
    (Source.ADAPTER, EventKind.WAITING_TOOL): AIState.WAITING_TOOL,
    (Source.ADAPTER, EventKind.WAITING_APPROVAL): AIState.WAITING_APPROVAL,
    (Source.TOOL, EventKind.CANDIDATE_REPORT): AIState.PENDING_CONFIRMATION,
    (Source.LOCAL, EventKind.BLOCKED): AIState.BLOCKED,
    (Source.LOCAL, EventKind.STOPPED): AIState.STOPPED,
    (Source.ADAPTER, EventKind.RESPONSE_COMPLETE): AIState.RESPONSE_VERIFIED,
    (Source.MANUAL, EventKind.MANUAL_RESPONSE_CHECKED): AIState.RESPONSE_VERIFIED,
}


def classify(expected, observation):
    """Classify one matching offline observation, not a state transition.

    Missing, foreign, unsupported or incomplete evidence stays unknown.
    Replay/order checks and authenticated provenance belong to later tasks.
    """
    if (type(expected) is not TurnScope or type(observation) is not Observation
            or observation.scope != expected):
        return Assessment(AIState.UNKNOWN)
    state = _RULES.get((observation.source, observation.kind), AIState.UNKNOWN)
    if state is AIState.RESPONSE_VERIFIED and not (
            observation.complete_result and observation.no_pending_tools):
        state = AIState.UNKNOWN
    return Assessment(state, observation if state is not AIState.UNKNOWN else None)
