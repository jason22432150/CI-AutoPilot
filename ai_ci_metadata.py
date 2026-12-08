"""Read-only, attempt-scoped GitHub failure metadata. No log download or dispatch."""
from ai_ci import correlate
from ai_ci_success import CompletedCheck
from autopilot import normalize_repo

def _same(actual, expected):
    return type(actual) is type(expected) and actual == expected

def collect_failed_steps(client, expected, check):
    """Return only job/step IDs; reject incomplete or stale snapshots.

    The caller supplies the authenticated existing GitHub client. Metadata
    alone is not log evidence and cannot authorize a fix.
    """
    if type(check) is not CompletedCheck or not correlate(expected, check.observation):
        raise ValueError("unmatched CI")
    if check.status != "completed" or check.conclusion != "failure":
        raise ValueError("not a completed failure")
    o = check.observation
    prefix = "/repos/" + normalize_repo(expected.repository) + "/actions/runs/" + str(o.run_id)
    identity = {"id": o.run_id, "run_number": o.run_number, "run_attempt": o.attempt,
                "head_sha": o.sha, "head_branch": o.branch, "workflow_id": o.workflow_id,
                "event": o.event, "status": "completed", "conclusion": "failure"}
    def verify_run():
        run = client.get(prefix)
        if not all(_same(run.get(k), v) for k, v in identity.items()):
            raise ValueError("stale or unmatched run")
        if run.get("repository", {}).get("full_name", "").lower() != expected.repository:
            raise ValueError("unmatched repository")
    verify_run()
    seen = set()
    found = []
    total = None
    for page in range(1, 11):
        data = client.get(prefix + "/attempts/" + str(o.attempt) + "/jobs",
                          {"per_page": 100, "page": page})
        count = data.get("total_count")
        jobs = data.get("jobs")
        if type(count) is not int or not 0 < count <= 1000 or type(jobs) is not list or len(jobs) > 100:
            raise ValueError("invalid jobs page")
        if total is not None and total != count:
            raise ValueError("changing job count")
        total = count
        for job in jobs:
            jid = job.get("id")
            if (type(jid) is not int or jid <= 0 or jid in seen
                    or not all(_same(job.get(k), v) for k, v in {
                        "run_id": o.run_id, "run_attempt": o.attempt,
                        "head_sha": o.sha, "head_branch": o.branch,
                        "status": "completed"}.items())):
                raise ValueError("unmatched job")
            seen.add(jid)
            if job.get("conclusion") not in ("success", "failure", "skipped", "neutral"):
                raise ValueError("job requires manual review")
            if job["conclusion"] != "failure":
                continue
            steps = job.get("steps")
            if type(steps) is not list:
                raise ValueError("missing steps")
            numbers = set()
            failures = []
            for step in steps:
                n = step.get("number")
                if type(n) is not int or n <= 0 or n in numbers or step.get("status") != "completed":
                    raise ValueError("invalid step")
                numbers.add(n)
                if step.get("conclusion") == "failure":
                    failures.append((jid, n))
                elif step.get("conclusion") not in ("success", "skipped", "neutral"):
                    raise ValueError("step requires manual review")
            if not failures:
                raise ValueError("missing failed step")
            found.extend(failures)
        if len(seen) > total:
            raise ValueError("inconsistent jobs count")
        if len(seen) == total:
            break
        if len(jobs) != 100:
            raise ValueError("incomplete jobs page")
    if len(seen) != total or not found:
        raise ValueError("incomplete failure metadata")
    verify_run()
    return tuple(sorted(found))
