"""Offline adapter contract. No remote transport or dispatch authorization."""
from dataclasses import dataclass
from enum import Enum
from typing import Protocol
from ai_events import Source, EventKind, TurnScope, Observation, classify, AIState


@dataclass(frozen=True)
class Capabilities:
    submit: bool = False
    submission_evidence: bool = False
    observe_state: bool = False
    completion_evidence: bool = False
    cancel: bool = False
    manual_fallback: bool = False
    fixture_only: bool = True

    def __post_init__(self):
        if any(type(v) is not bool for v in vars(self).values()):
            raise ValueError("Capabilities must be booleans")
        if not self.fixture_only:
            raise ValueError("Live adapters are not supported by this contract version")
        if self.completion_evidence and not self.observe_state:
            raise ValueError("Completion requires observation")


@dataclass(frozen=True)
class Submission:
    scope: TurnScope
    prompt: str

    def __post_init__(self):
        if type(self.scope) is not TurnScope or not isinstance(self.prompt, str) or not self.prompt.strip():
            raise ValueError("Invalid submission")
        if len(self.prompt.encode("utf-16-le")) > 4000:
            raise ValueError("Prompt too long")


class Outcome(str, Enum):
    MANUAL_REQUIRED = "manual_required"
    UNSUPPORTED = "unsupported"
    UNCERTAIN = "uncertain"


@dataclass(frozen=True)
class SubmissionResult:
    scope: TurnScope
    outcome: Outcome

    def __post_init__(self):
        if type(self.scope) is not TurnScope or type(self.outcome) is not Outcome:
            raise ValueError("Invalid submission result")


class Adapter(Protocol):
    capabilities: Capabilities

    def submit(self, request: Submission) -> SubmissionResult: ...
    def observe(self, scope: TurnScope, event: Observation): ...
    def cancel(self, scope: TurnScope) -> bool: ...


def _request(request):
    if type(request) is not Submission:
        raise ValueError("Invalid submission")


def _scope(scope):
    if type(scope) is not TurnScope:
        raise ValueError("Invalid scope")


class ManualAdapter:
    """Return a handoff requirement, never send or claim remote cancellation."""
    capabilities = Capabilities(manual_fallback=True)

    def submit(self, request):
        _request(request)
        return SubmissionResult(request.scope, Outcome.MANUAL_REQUIRED)

    def observe(self, scope, event):
        _scope(scope)
        if (type(event) is Observation and event.source is Source.MANUAL
                and event.kind in (EventKind.SUBMISSION_CONFIRMED,
                                   EventKind.MANUAL_RESPONSE_CHECKED)):
            return classify(scope, event)
        return classify(scope, None)

    def cancel(self, scope):
        _scope(scope)
        return False


class MockAdapter:
    """Deterministic offline fixture. Never performs external operations."""
    capabilities = Capabilities(submit=True, submission_evidence=True,
                                observe_state=True, completion_evidence=True)

    def submit(self, request):
        _request(request)
        # Invoking a mock submit is not evidence of a real send.
        return SubmissionResult(request.scope, Outcome.UNCERTAIN)

    def observe(self, scope, event):
        _scope(scope)
        if type(event) is Observation and event.source is Source.ADAPTER:
            return classify(scope, event)
        return classify(scope, None)

    def cancel(self, scope):
        _scope(scope)
        return False


def choose_adapter(requested=None):
    """Only explicit fixture selection; unknown names fail closed."""
    if requested is None or requested == "manual":
        return ManualAdapter()
    if requested == "mock":
        return MockAdapter()
    raise ValueError("Unsupported adapter")
