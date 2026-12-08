"""Offline composition of repair evidence and one-shot fixture approval.

This is a post-change assessment, not pre-edit authorization. No authenticated
user consent, Git writes, message dispatch or semantic safety proof.
"""
from dataclasses import dataclass
from ai_ci import CIExpectation, correlate
from ai_ci_success import CompletedCheck
from ai_ci_repair import propose_repair
from ai_ci_repair_fence import RepairFence
from ai_ci_diff_live import collect_diff
from ai_ci_diff import replacement_ci_candidate

@dataclass(frozen=True)
class RepairAssessment:
    reason: str
    candidate: bool = False
    automatic_fix_allowed: bool = False

def assess_repair(client, fence, expectations, failed, attestation,
                  head_sha, checks, acceptance):
    if (type(fence) is not RepairFence or type(expectations) is not tuple
            or not expectations or any(type(e) is not CIExpectation for e in expectations)
            or type(failed) is not CompletedCheck):
        return RepairAssessment("invalid_input")
    matching = [e for e in expectations if correlate(e, failed.observation)]
    if len(matching) != 1:
        return RepairAssessment("unmatched_failure")
    expected = matching[0]
    try:
        proposal = propose_repair(client, expected, failed, attestation)
        if proposal.reason != "proposal_requires_explicit_authorization":
            return RepairAssessment("review_required")
        diff = collect_diff(client, expected, head_sha)
        if not replacement_ci_candidate(expectations, failed, proposal, diff, checks, acceptance):
            return RepairAssessment("replacement_not_verified")
        if not fence.consume(expected, failed, proposal):
            return RepairAssessment("fixture_approval_unavailable")
    except Exception:
        return RepairAssessment("evidence_unavailable")
    return RepairAssessment("offline_candidate_only", True)
