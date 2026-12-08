"""Bounded, read-only GitHub job log retrieval. Raw logs never leave this module.

Job logs are not step-specific evidence. Return only a receipt and fixed-category hints indicating
that a nonempty job log was obtained; never infer a root cause or dispatch.
"""
from dataclasses import dataclass
import time
import urllib.error
import urllib.request

from ai_ci_metadata import collect_failed_steps
from ai_ci_log_hints import classify_job_log, LogHints
from artifact_download import allowed_storage
from autopilot import normalize_repo
from github_tls import NoRedirect, github_context

MAX_BYTES = 2 * 1024 * 1024
MAX_JOBS = 20

@dataclass(frozen=True)
class LogReceipt:
    job_id: int
    run_id: int
    attempt: int
    received: bool
    hints: LogHints | None = None

def _read_log(opener, path, token, *, classify=False, api_version="2022-11-28"):
    request = urllib.request.Request("https://api.github.com" + path, headers={
        "Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": api_version,
        "User-Agent": "CI-AutoPilot"})
    try:
        with opener.open(request, timeout=15):
            raise ValueError("expected log redirect")
    except urllib.error.HTTPError as exc:
        try:
            if exc.code != 302:
                raise ValueError("log authorization failed") from None
            url = exc.headers.get("Location", "")
        finally:
            exc.close()
    if not allowed_storage(url):
        raise ValueError("untrusted log storage")
    request = urllib.request.Request(url, headers={
        "User-Agent": "CI-AutoPilot", "Accept-Encoding": "identity"})
    deadline = time.monotonic() + 60
    size = 0
    nonempty = False
    chunks = []
    try:
        with opener.open(request, timeout=15) as response:
            if response.status != 200 or response.headers.get("Content-Encoding", "identity").lower() != "identity":
                raise ValueError("unexpected log response")
            length = response.headers.get("Content-Length")
            if length is not None and not 0 < int(length) <= MAX_BYTES:
                raise ValueError("invalid log size")
            while True:
                if time.monotonic() >= deadline:
                    raise ValueError("log deadline exceeded")
                block = response.read(min(65536, MAX_BYTES - size + 1))
                if time.monotonic() >= deadline:
                    raise ValueError("log deadline exceeded")
                if not block:
                    break
                size += len(block)
                if size > MAX_BYTES:
                    raise ValueError("log exceeds limit")
                nonempty = nonempty or bool(block.strip())
                if classify:
                    chunks.append(block)
            if length is not None and size != int(length):
                raise ValueError("incomplete log")
            if not nonempty:
                raise ValueError("empty log")
            if classify:
                return classify_job_log(b"".join(chunks))
    except Exception:
        # Storage exceptions can contain the signed URL; never propagate them.
        raise ValueError("job log retrieval failed") from None

def collect_log_receipts(client, expected, check):
    """Use the existing authenticated client for identity checks, not dispatch."""
    steps = collect_failed_steps(client, expected, check)
    jobs = sorted({job for job, _ in steps})
    if not jobs or len(jobs) > MAX_JOBS:
        raise ValueError("job count requires manual review")
    token = client.token
    if not isinstance(token, str) or not token.strip():
        raise ValueError("GitHub authorization required")
    opener = urllib.request.build_opener(
        NoRedirect(), urllib.request.HTTPSHandler(context=github_context()))
    prefix = "/repos/" + normalize_repo(expected.repository) + "/actions/jobs/"
    receipts = []
    for job in jobs:
        try:
            hints = _read_log(opener, prefix + str(job) + "/logs", token, classify=True)
        except Exception:
            raise ValueError("job log retrieval failed") from None
        receipts.append(LogReceipt(job, check.observation.run_id,
                                   check.observation.attempt, True, hints))
    if collect_failed_steps(client, expected, check) != steps:
        raise ValueError("failure metadata changed")
    return tuple(receipts)
