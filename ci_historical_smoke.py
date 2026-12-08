"""Read-only historical CI smoke test. Never dispatches or repairs anything."""
import os
import sys
from ai_ci import CIExpectation, CIObservation
from ai_ci_success import CompletedCheck
from ai_ci_metadata import collect_failed_steps
from ai_ci_step_logs import collect_step_log_receipts
from autopilot import GitHub

def main():
    token = os.environ.get("GH_TOKEN")
    if not token:
        raise ValueError("missing read authorization")
    repo = "jason22432150/CI-AutoPilot"
    run_id = 47755783348
    sha = "13456fde02f2312b0554d3a4269b4f2dd1439f82"
    branch = "docs/web-first-roadmap"
    client = GitHub(token)
    run = client.get(f"/repos/{repo}/actions/runs/{run_id}")
    workflow_id = run.get("workflow_id")
    if type(workflow_id) is not int or workflow_id <= 0:
        raise ValueError("invalid workflow identity")
    config = dict(id="historical-smoke", repo=repo, branch=branch,
                  ids=str(workflow_id), url="https://chatgpt.com/c/historical-smoke")
    expected = CIExpectation.from_config(config, "historical-only", sha, "pull_request")
    observed = CIObservation(expected.scope, repo.lower(), branch, sha,
                             workflow_id, "pull_request", run_id, 132, 1)
    check = CompletedCheck(observed, "completed", "failure")
    expected_steps = ((146418688216, 6), (146418688444, 6), (146418688505, 6))
    if collect_failed_steps(client, expected, check) != expected_steps:
        raise ValueError("historical metadata mismatch")
    print("Historical metadata: verified", flush=True)
    receipts = collect_step_log_receipts(client, expected, check)
    if tuple((r.job_id, r.step_number) for r in receipts) != expected_steps:
        raise ValueError("historical receipts mismatch")
    print("Historical step log receipts: verified (3/3)", flush=True)
    return 0

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        # No exception text: it may contain credentials or signed URLs.
        print("Historical smoke failed; live log validation remains incomplete", file=sys.stderr)
        sys.exit(1)
