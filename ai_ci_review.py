"""Fail-closed review contract for current failed CI evidence."""
from dataclasses import dataclass
from ai_ci import correlate
from ai_ci_success import CompletedCheck
from ai_ci_metadata import collect_failed_steps
from ai_ci_step_logs import collect_step_log_receipts, StepLogReceipt
from ai_ci_log_hints import LogHints

CATEGORIES = frozenset(("compile", "dependency", "infrastructure", "security", "test"))

@dataclass(frozen=True)
class ReviewCandidate:
    reason: str
    failed_steps: tuple[tuple[int, int], ...] = ()
    categories: tuple[str, ...] = ()
    root_cause_verified: bool = False
    automatic_fix_allowed: bool = False

def prepare_failure_review(client, expected, check):
    if type(check) is not CompletedCheck or not correlate(expected, check.observation):
        return ReviewCandidate("unmatched_ci")
    if check.status != "completed" or check.conclusion != "failure":
        return ReviewCandidate("not_completed_failure")
    try:
        steps = collect_failed_steps(client, expected, check)
        receipts = collect_step_log_receipts(client, expected, check)
        if type(receipts) is not tuple or not steps:
            return ReviewCandidate("incomplete_evidence")
        seen = set()
        categories = set()
        for receipt in receipts:
            if (type(receipt) is not StepLogReceipt
                    or type(receipt.job_id) is not int
                    or type(receipt.step_number) is not int
                    or type(receipt.run_id) is not int
                    or type(receipt.attempt) is not int
                    or receipt.run_id != check.observation.run_id
                    or receipt.attempt != check.observation.attempt
                    or type(receipt.hints) is not LogHints):
                return ReviewCandidate("invalid_evidence")
            key = (receipt.job_id, receipt.step_number)
            hints = receipt.hints
            if (key in seen or key not in steps or type(hints.categories) is not tuple
                    or any(type(c) is not str or c not in CATEGORIES for c in hints.categories)
                    or hints.root_cause_verified is not False
                    or hints.automatic_fix_allowed is not False
                    or hints.step_attribution_verified is not False):
                return ReviewCandidate("invalid_evidence")
            seen.add(key)
            categories.update(hints.categories)
        if seen != set(steps) or collect_failed_steps(client, expected, check) != steps:
            return ReviewCandidate("incomplete_or_changed_evidence")
    except Exception:
        return ReviewCandidate("evidence_unavailable")
    reason = "manual_root_cause_review" if categories else "unclassified_failure"
    return ReviewCandidate(reason, tuple(sorted(seen)), tuple(sorted(categories)))
