"""Read-only desktop diagnostic; never claims a receipt or sends a prompt."""
from autopilot import completed_key, parse_workflow_ids
from ai_ci import CIExpectation, CIObservation, correlate
from ai_ci_success import CompletedCheck
from ai_ci_metadata import collect_failed_steps

def diagnostic_summary(client, cfg, key):
    ids = parse_workflow_ids(cfg["ids"])
    sha, runs = client.snapshot(cfg["repo"], cfg["branch"])
    if completed_key(ids, sha, runs) != key:
        raise ValueError("stale CI")
    selected = [r for r in runs if r.get("head_sha") == sha and r.get("workflow_id") in ids]
    if not 0 < len(selected) <= 20:
        raise ValueError("unsupported run count")
    lines = ["唯讀診斷；不代表根因已確認或已授權修正。"]
    seen = set()
    for run in selected:
        rid, number, attempt = (run.get(k) for k in ("id","run_number","run_attempt"))
        if not all(type(v) is int and v > 0 for v in (rid,number,attempt)) or rid in seen:
            raise ValueError("invalid run identity")
        seen.add(rid)
        expected = CIExpectation.from_config(cfg,"manual-diagnostic",sha,run.get("event"))
        obs = CIObservation(expected.scope,run.get("repository",{}).get("full_name"),
                            run.get("head_branch"),sha,run.get("workflow_id"),
                            run.get("event"),rid,number,attempt)
        if not correlate(expected,obs):
            raise ValueError("unmatched CI")
        conclusion = run.get("conclusion")
        if conclusion not in ("success","failure","cancelled","timed_out","skipped","neutral","action_required","stale","startup_failure"):
            raise ValueError("unknown conclusion")
        lines.append(f"Workflow ID {obs.workflow_id} / CI #{number} / Attempt {attempt}: {conclusion}")
        if conclusion == "failure":
            steps = collect_failed_steps(client,expected,CompletedCheck(obs,"completed","failure"))
            if len(steps) > 20:
                raise ValueError("too many failed steps")
            lines.extend(f"  Job {job} / Step {step}" for job,step in steps)
        elif conclusion != "success":
            lines.append("  需人工核對，不視為程式根因。")
    new_sha, new_runs = client.snapshot(cfg["repo"],cfg["branch"])
    if completed_key(ids,new_sha,new_runs) != key:
        raise ValueError("CI changed")
    return "\n".join(lines)
