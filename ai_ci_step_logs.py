"""Selective step log retrieval using the documented GitHub REST endpoint.

No fallback to whole-job logs: a missing step log is not evidence.
Only fixed-vocabulary hints are returned, never raw log text.
"""
from dataclasses import dataclass
import urllib.request

from ai_ci_metadata import collect_failed_steps
from ai_ci_logs import _read_log, MAX_JOBS
from ai_ci_log_hints import LogHints
from autopilot import normalize_repo
from github_tls import NoRedirect, github_context

MAX_STEPS = 20

@dataclass(frozen=True)
class StepLogReceipt:
    job_id: int
    step_number: int
    run_id: int
    attempt: int
    hints: LogHints

def collect_step_log_receipts(client, expected, check):
    steps = collect_failed_steps(client, expected, check)
    if (not steps or len(steps) > MAX_STEPS
            or len({job for job, _ in steps}) > MAX_JOBS):
        raise ValueError("step count requires manual review")
    token = client.token
    if not isinstance(token, str) or not token.strip():
        raise ValueError("GitHub authorization required")
    opener = urllib.request.build_opener(
        NoRedirect(), urllib.request.HTTPSHandler(context=github_context()))
    prefix = "/repos/" + normalize_repo(expected.repository) + "/actions/jobs/"
    receipts = []
    for job, step in steps:
        try:
            hints = _read_log(opener, prefix + str(job) + "/steps/" + str(step) + "/logs",
                              token, classify=True, api_version="2026-03-10")
            if type(hints) is not LogHints:
                raise ValueError("missing hints")
        except Exception:
            raise ValueError("step log unavailable; manual review required") from None
        receipts.append(StepLogReceipt(job, step, check.observation.run_id,
                                       check.observation.attempt, hints))
    if collect_failed_steps(client, expected, check) != steps:
        raise ValueError("failure metadata changed")
    return tuple(receipts)
