"""Read-only desktop diagnostic; never claims a receipt or sends a prompt."""
from autopilot import completed_key, parse_workflow_ids
from ai_ci import CIExpectation, CIObservation, correlate, _sha
from ai_ci_success import CompletedCheck
from ai_ci_metadata import collect_failed_steps
from ai_ci_review import prepare_failure_review, ReviewCandidate, CATEGORIES
from ai_ci_repair import ReviewAttestation, propose_repair, _source_path
from dataclasses import dataclass
from autopilot import normalize_repo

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


@dataclass(frozen=True)
class ManualReview:
    summary: str
    paths: tuple[str, ...] = ()
    candidate: bool = False
    blobs: tuple[tuple[str, str], ...] = ()
    observation: CIObservation | None = None
    category: str = ""
    steps: tuple[tuple[int, int], ...] = ()

def manual_review(client, cfg, key, run_id, category, paths):
    """Explicit human review input, not authorization or verified root cause."""
    if (type(run_id) is not int or run_id <= 0 or category not in ("compile", "test")
            or type(paths) is not tuple or not 0 < len(paths) <= 5
            or not all(_source_path(p) for p in paths) or len(set(paths)) != len(paths)):
        raise ValueError("unsupported review scope")
    ids = parse_workflow_ids(cfg["ids"])
    sha, runs = client.snapshot(cfg["repo"], cfg["branch"])
    if completed_key(ids, sha, runs) != key:
        raise ValueError("stale CI")
    selected = [r for r in runs if r.get("id") == run_id and r.get("head_sha") == sha
                and r.get("workflow_id") in ids]
    if len(selected) != 1:
        raise ValueError("ambiguous CI")
    run = selected[0]
    expected = CIExpectation.from_config(cfg,"manual-review",sha,run.get("event"))
    obs = CIObservation(expected.scope,run.get("repository",{}).get("full_name"),
                        run.get("head_branch"),sha,run.get("workflow_id"),
                        run.get("event"),run_id,run.get("run_number"),run.get("run_attempt"))
    check = CompletedCheck(obs,run.get("status"),run.get("conclusion"))
    if not correlate(expected,obs) or check.status != "completed" or check.conclusion != "failure":
        raise ValueError("unmatched failure")
    steps = collect_failed_steps(client,expected,check)
    proposal = propose_repair(client,expected,check,ReviewAttestation(obs,steps,category,paths,True))
    if proposal.reason != "proposal_requires_explicit_authorization":
        return ManualReview("證據或範圍不符合；請人工核對。")
    # Contents API may dereference symlinks; inspect the exact root tree.
    prefix = "/repos/" + normalize_repo(expected.repository)
    commit = client.get(prefix + "/git/commits/" + sha)
    tree_sha = commit.get("tree", {}).get("sha")
    if commit.get("sha") != sha or not _sha(tree_sha):
        raise ValueError("commit tree mismatch")
    tree = client.get(prefix + "/git/trees/" + tree_sha)
    entries = tree.get("tree")
    if (tree.get("sha") != tree_sha or tree.get("truncated") is not False
            or type(entries) is not list or len(entries) > 10000):
        raise ValueError("incomplete tree")
    blobs = []
    for path in proposal.paths:
        matches = [entry for entry in entries if entry.get("path") == path]
        if len(matches) != 1:
            raise ValueError("ambiguous or missing path")
        entry = matches[0]
        if (entry.get("mode") != "100644" or entry.get("type") != "blob"
                or not _sha(entry.get("sha"))):
            raise ValueError("unsupported file mode")
        blobs.append((path,entry["sha"]))
    latest_sha, latest_runs = client.snapshot(cfg["repo"],cfg["branch"])
    if completed_key(ids,latest_sha,latest_runs) != key:
        raise ValueError("CI changed")
    return ManualReview(f"CI #{obs.run_number} / Attempt {obs.attempt} / Run ID {run_id}\n"
                        f"Commit: {sha}\n人工審查範圍候選；尚未授權修正。",
                        proposal.paths, True, tuple(blobs), obs, category, steps)
