"""Offline repair review proposal. No authorization, execution or persistence.

A reviewer attestation is not independently verified root cause evidence.
The caller must never treat a proposal as permission to dispatch or edit.
"""
from dataclasses import dataclass
import re
from ai_ci import correlate, CIObservation
from ai_ci_success import CompletedCheck
from ai_ci_review import prepare_failure_review, CATEGORIES

@dataclass(frozen=True)
class ReviewAttestation:
    observation: CIObservation
    failed_steps: tuple[tuple[int, int], ...]
    category: str
    paths: tuple[str, ...]
    independently_reviewed: bool

@dataclass(frozen=True)
class RepairProposal:
    reason: str
    paths: tuple[str, ...] = ()
    root_cause_verified: bool = False
    automatic_fix_allowed: bool = False

def _source_path(path):
    # Conservative initial scope: top-level Python production modules only.
    # Never include tests, CI, dependencies, security policies or config.
    return (type(path) is str and len(path) <= 128
            and re.fullmatch(r"[a-z][a-z0-9_]*\.py", path) is not None
            and not path.startswith(("test", "ci_", "ai_ci", "github_", "artifact_", "update_", "native_", "build_", "agent_lock", "desktop_lock", "queue_schema"))
            and path not in ("setup.py", "conftest.py", "autopilot.py"))

def propose_repair(client, expected, check, attestation):
    if (type(check) is not CompletedCheck or not correlate(expected, check.observation)
            or check.status != "completed" or check.conclusion != "failure"):
        return RepairProposal("unmatched_failure")
    if (type(attestation) is not ReviewAttestation
            or attestation.observation != check.observation
            or attestation.independently_reviewed is not True):
        return RepairProposal("review_required")
    if (type(attestation.category) is not str
            or attestation.category not in CATEGORIES
            or attestation.category not in ("compile", "test")):
        return RepairProposal("manual_specialist_review")
    paths = attestation.paths
    if (type(paths) is not tuple or not 0 < len(paths) <= 5
            or not all(_source_path(p) for p in paths)
            or len(set(paths)) != len(paths)):
        return RepairProposal("scope_requires_review")
    review = prepare_failure_review(client, expected, check)
    if (review.reason != "manual_root_cause_review"
            or type(attestation.failed_steps) is not tuple
            or review.failed_steps != attestation.failed_steps
            or review.categories != (attestation.category,)):
        return RepairProposal("evidence_requires_review")
    return RepairProposal("proposal_requires_explicit_authorization", tuple(sorted(paths)))
