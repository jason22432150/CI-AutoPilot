"""Offline CI correlation only. No dispatch or authenticated event ingestion."""
from dataclasses import dataclass
import re
from ai_events import TurnScope
from message_queue import QueueScope
from autopilot import normalize_repo, parse_workflow_ids


def _positive(value):
    return type(value) is int and value > 0


def _sha(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value) is not None


@dataclass(frozen=True)
class CIExpectation:
    scope: TurnScope
    repository: str
    branch: str
    sha: str
    workflow_ids: frozenset
    event: str

    @classmethod
    def from_config(cls, config, turn_id, sha, event):
        queue = QueueScope.from_config(config)
        if not _sha(sha) or event not in ("push", "pull_request"):
            raise ValueError("Invalid expected CI identity")
        ids = frozenset(parse_workflow_ids(config["ids"]))
        if not ids or not all(_positive(v) for v in ids):
            raise ValueError("Invalid required workflow IDs")
        return cls(TurnScope(queue.binding, queue.conversation_key, turn_id),
                   normalize_repo(config["repo"]).lower(), config["branch"],
                   sha, ids, event)


@dataclass(frozen=True)
class CIObservation:
    scope: TurnScope
    repository: str
    branch: str
    sha: str
    workflow_id: int
    event: str
    run_id: int
    run_number: int
    attempt: int


def correlate(expected, observed):
    """A match is a fixture candidate, not permission to schedule or send."""
    if type(expected) is not CIExpectation or type(observed) is not CIObservation:
        return False
    return (type(expected.scope) is TurnScope
            and type(observed.scope) is TurnScope
            and observed.scope == expected.scope
            and isinstance(observed.repository, str)
            and observed.repository.lower() == expected.repository
            and observed.branch == expected.branch
            and _sha(observed.sha) and observed.sha == expected.sha
            and _positive(observed.workflow_id)
            and observed.workflow_id in expected.workflow_ids
            and observed.event in ("push", "pull_request")
            and observed.event == expected.event
            and all(_positive(v) for v in
                    (observed.run_id, observed.run_number, observed.attempt)))
