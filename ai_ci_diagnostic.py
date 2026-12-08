"""Read-only desktop diagnostic; never claims a receipt or sends a prompt."""
from autopilot import completed_key, parse_workflow_ids
from ai_ci import CIExpectation, CIObservation, correlate
from ai_ci_success import CompletedCheck
from ai_ci_metadata import collect_failed_steps
from ai_ci_review import prepare_failure_review, ReviewCandidate, CATEGORIES

_LABELS = dict(compile='編譯／語法', dependency='相依套件', infrastructure='基礎設施', security='安全稽核', test='測試')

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
    log_reviewed = False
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
            check = CompletedCheck(obs,"completed","failure")
            steps = collect_failed_steps(client,expected,check)
            if len(steps) > 20:
                raise ValueError("too many failed steps")
            lines.extend(f"  Job {job} / Step {step}" for job,step in steps)
            # Limit expensive log retrieval to one failed run per diagnostic.
            if log_reviewed:
                lines.append("  日誌分類未執行：其他失敗 Run 需人工核對。")
                continue
            log_reviewed = True
            review = prepare_failure_review(client,expected,check)
            if (type(review) is ReviewCandidate
                    and review.reason in ("manual_root_cause_review","unclassified_failure")
                    and review.failed_steps == steps
                    and review.root_cause_verified is False
                    and review.automatic_fix_allowed is False
                    and type(review.categories) is tuple
                    and all(type(c) is str and c in CATEGORIES for c in review.categories)):
                labels = "、".join(_LABELS[c] for c in sorted(set(review.categories)))
                lines.append("  日誌分類提示：" + (labels or "未分類") + "；需人工確認根因。")
            else:
                lines.append("  日誌證據不足或不可用；需人工核對。")
        elif conclusion != "success":
            lines.append("  需人工核對，不視為程式根因。")
    new_sha, new_runs = client.snapshot(cfg["repo"],cfg["branch"])
    if completed_key(ids,new_sha,new_runs) != key:
        raise ValueError("CI changed")
    return "\n".join(lines)
