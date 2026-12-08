"""Read-only smoke of current direct-parent commit metadata."""
import os
import sys
from ai_ci import CIExpectation
from ai_ci_diff_live import collect_diff
from autopilot import GitHub

def main():
    repo = "jason22432150/CI-AutoPilot"
    branch = "docs/web-first-roadmap"
    if os.environ.get("GITHUB_REPOSITORY","").lower() != repo.lower():
        raise ValueError("unexpected repository")
    if os.environ.get("GITHUB_REF") != "refs/heads/" + branch:
        raise ValueError("unexpected branch")
    client = GitHub(os.environ["GH_TOKEN"])
    head = os.environ["GITHUB_SHA"]
    expected = CIExpectation.from_config(
        dict(id="diff-smoke",repo=repo,branch=branch,ids="1",
             url="https://chatgpt.com/c/diff-smoke"),
        "smoke-only","e122b94b659ea1d24fc2523e128333b8c9be01e9","push")
    diff = collect_diff(client,expected,head)
    expected_files = {
        ("ci_diff_smoke.py","added"),
        (".github/workflows/ci-diff-smoke.yml","added"),
        ("docs/PROGRESS.md","modified"),
    }
    if not diff.complete or {(f.path,f.status) for f in diff.files} != expected_files:
        raise ValueError("unexpected file metadata")
    print("Live commit identity, parent, pagination and file metadata verified (3/3)")
    return 0

if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        print("Live diff smoke failed; evidence remains unverified",file=sys.stderr)
        sys.exit(1)
