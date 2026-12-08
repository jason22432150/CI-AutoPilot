"""Offline diff scope and replacement CI identity checks.

Inputs are fixtures, not authenticated Git objects. Path checks cannot prove
that a change preserves security or test semantics. Never dispatch or edit.
"""
from dataclasses import dataclass, replace
from ai_ci import correlate, _sha
from ai_ci_success import CompletedCheck, TaskAcceptance, success_candidate
from ai_ci_repair import RepairProposal, _source_path

@dataclass(frozen=True)
class ChangedFile:
    path: str
    status: str

@dataclass(frozen=True)
class DiffEvidence:
    repository: str
    branch: str
    base_sha: str
    head_sha: str
    parents: tuple[str, ...]
    files: tuple[ChangedFile, ...]
    complete: bool

def review_diff(expected, failed, proposal, diff):
    if (type(failed) is not CompletedCheck or not correlate(expected, failed.observation)
            or failed.status != "completed" or failed.conclusion != "failure"
            or type(proposal) is not RepairProposal
            or proposal.reason != "proposal_requires_explicit_authorization"
            or proposal.root_cause_verified is not False
            or proposal.automatic_fix_allowed is not False
            or type(proposal.paths) is not tuple or not 0 < len(proposal.paths) <= 5
            or not all(_source_path(p) for p in proposal.paths)
            or len(set(proposal.paths)) != len(proposal.paths)
            or type(diff) is not DiffEvidence or diff.complete is not True
            or diff.repository != expected.repository or diff.branch != expected.branch
            or diff.base_sha != expected.sha or not _sha(diff.head_sha)
            or diff.head_sha == diff.base_sha or diff.parents != (diff.base_sha,)
            or type(diff.files) is not tuple or not diff.files):
        return False
    paths = set()
    for item in diff.files:
        if (type(item) is not ChangedFile or not _source_path(item.path)
                or item.status != "modified" or item.path not in proposal.paths
                or item.path in paths):
            return False
        paths.add(item.path)
    return True

def replacement_ci_candidate(expectations, failed, proposal, diff, checks, acceptance):
    """Require new SHA and fresh run IDs; still only an offline candidate."""
    if type(expectations) is not tuple or not expectations or type(checks) is not tuple:
        return False
    if type(failed) is not CompletedCheck:
        return False
    if not any(review_diff(e, failed, proposal, diff) for e in expectations):
        return False
    old = failed.observation
    for e in expectations:
        if (type(e) is not type(expectations[0]) or e.scope != old.scope
                or e.repository != diff.repository or e.branch != diff.branch
                or e.sha != diff.base_sha):
            return False
    if any(type(c) is not CompletedCheck or c.observation.run_id == old.run_id
           for c in checks):
        return False
    return success_candidate(tuple(replace(e, sha=diff.head_sha) for e in expectations),
                             checks, acceptance)
