"""Offline failed-CI evidence assessment; never fixes code or dispatches turns.

The caller must independently authenticate GitHub API responses and read the
actual job/step logs. Supplied excerpts are untrusted, ephemeral fixtures:
they are never returned, persisted, interpreted as commands, or called proof
of a root cause. This module is not a live GitHub client.
"""
from dataclasses import dataclass

from ai_ci import CIExpectation, correlate
from ai_ci_success import CompletedCheck


@dataclass(frozen=True)
class StepEvidence:
    number: int
    name: str
    status: str
    conclusion: str
    log_excerpt: str


@dataclass(frozen=True)
class JobEvidence:
    run_id: int
    job_id: int
    status: str
    conclusion: str
    steps: tuple[StepEvidence, ...]


@dataclass(frozen=True)
class FailureAssessment:
    failed_run_matched: bool
    diagnostics_ready: bool
    reason: str
    failed_job_ids: tuple[int, ...] = ()
    failed_steps: tuple[tuple[int, int], ...] = ()
    root_cause_verified: bool = False
    automatic_fix_allowed: bool = False


def _positive(value):
    return type(value) is int and value > 0


def _label(value):
    return (type(value) is str and 0 < len(value) <= 256
            and bool(value.strip()) and all(ord(c) >= 32 for c in value))


def _step_valid(step):
    return (type(step) is StepEvidence and _positive(step.number)
            and _label(step.name) and step.status in ("completed", "in_progress", "queued")
            and step.conclusion in (None, "success", "failure", "cancelled",
                                    "skipped", "timed_out", "neutral")
            and type(step.log_excerpt) is str
            and len(step.log_excerpt) <= 2048)


def assess_failure(expected, check, jobs):
    """Fail closed on foreign/ambiguous identities; diagnose only offline.

    This recognizes a matching failed workflow run, not a proven code fault.
    diagnostics_ready means every failed job has a numbered failed step with
    a nonempty caller-supplied log excerpt; a human still determines the cause.
    A timeout never becomes an actionable code failure by default.
    """
    reject = FailureAssessment(False, False, "unmatched_or_invalid")
    if (type(expected) is not CIExpectation or type(check) is not CompletedCheck
            or not correlate(expected, check.observation) or type(jobs) is not tuple):
        return reject
    if check.status != "completed" or check.conclusion not in ("failure", "timed_out"):
        return FailureAssessment(False, False, "not_a_completed_failure")

    if not jobs:
        return FailureAssessment(True, False, "missing_job_evidence")
    seen_jobs = set()
    for job in jobs:
        if (type(job) is not JobEvidence or job.run_id != check.observation.run_id
                or not _positive(job.job_id) or job.job_id in seen_jobs
                or job.status not in ("completed", "queued", "in_progress")
                or job.conclusion not in (None, "success", "failure", "cancelled",
                                           "skipped", "timed_out", "neutral")
                or type(job.steps) is not tuple):
            return reject
        seen_jobs.add(job.job_id)
        step_numbers = set()
        for step in job.steps:
            if not _step_valid(step) or step.number in step_numbers:
                return reject
            step_numbers.add(step.number)

    failed = tuple(job for job in jobs
                   if job.status == "completed" and job.conclusion in ("failure", "timed_out"))
    if not failed:
        return FailureAssessment(True, False, "missing_failed_job")

    ids = tuple(sorted(job.job_id for job in failed))
    if check.conclusion == "timed_out" or any(j.conclusion == "timed_out" for j in failed):
        return FailureAssessment(True, False, "timeout_requires_manual_review", ids)

    found = []
    for job in failed:
        steps = [step for step in job.steps
                 if step.status == "completed" and step.conclusion == "failure"
                 and bool(step.log_excerpt.strip())]
        if not steps:
            return FailureAssessment(True, False, "missing_failed_step_log", ids)
        found.extend((job.job_id, step.number) for step in steps)

    return FailureAssessment(True, True, "root_cause_review_required",
                             ids, tuple(sorted(found)))
