"""Offline success assessment. Never authorizes real dispatch."""
from dataclasses import dataclass
from ai_ci import CIExpectation, CIObservation, correlate
from ai_events import TurnScope


@dataclass(frozen=True)
class CompletedCheck:
    observation: CIObservation
    status: str
    conclusion: str


@dataclass(frozen=True)
class TaskAcceptance:
    scope: TurnScope
    sha: str
    accepted: bool


def success_candidate(expectations, checks, acceptance):
    """Require one successful check per required workflow/event.

    Expectations and acceptance are trusted only as offline fixture inputs.
    Ambiguous duplicates are rejected, not resolved by guessing recency.
    """
    if type(expectations) is not tuple or not expectations or type(checks) is not tuple:
        return False
    if any(type(e) is not CIExpectation for e in expectations):
        return False
    first = expectations[0]
    if (type(first.scope) is not TurnScope or type(acceptance) is not TaskAcceptance
            or acceptance.scope != first.scope or acceptance.sha != first.sha
            or acceptance.accepted is not True):
        return False
    required = {}
    for e in expectations:
        if (e.scope != first.scope or e.sha != first.sha
                or e.repository != first.repository or e.branch != first.branch
                or e.workflow_ids != first.workflow_ids
                or not e.workflow_ids or e.event not in ("push", "pull_request")):
            return False
        for wid in e.workflow_ids:
            key = (e.event, wid)
            if key in required:
                return False
            required[key] = e
    seen, run_ids = set(), set()
    for check in checks:
        if type(check) is not CompletedCheck or type(check.observation) is not CIObservation:
            return False
        obs = check.observation
        if not isinstance(obs.event, str) or type(obs.workflow_id) is not int:
            return False
        key = (obs.event, obs.workflow_id)
        if (key not in required or key in seen or not correlate(required[key], obs)
                or obs.run_id in run_ids or check.status != "completed"
                or check.conclusion != "success"):
            return False
        seen.add(key)
        run_ids.add(obs.run_id)
    return seen == set(required)
