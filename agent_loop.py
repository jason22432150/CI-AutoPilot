"""Bounded, opt-in Codex CI loop; independent of ChatGPT web and GUI."""
import argparse
import json
import re
import sqlite3
import subprocess
import threading
import time
from contextlib import closing
from pathlib import Path
from autopilot import GitHub, get_token, completed_key, retry_delay, STOP
from codex_adapter import run_turn, find_codex, probe_codex
from console_output import safe_print
from agent_lock import agent_lock, lock_directory, AgentBusy

def validate_binding(repo, branch, ids, workspace, session):
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise ValueError("Expected owner/repo")
    if not branch or not ids or any(i <= 0 for i in ids):
        raise ValueError("Branch and positive workflow IDs required")
    if not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", session):
        raise ValueError("Explicit Codex Session UUID required")
    workspace = Path(workspace).resolve(strict=True)
    def git(*args):
        return subprocess.run(["git", "-C", str(workspace), *args], check=True,
                              capture_output=True, text=True, timeout=15).stdout.strip()
    if Path(git("rev-parse", "--show-toplevel")).resolve() != workspace:
        raise ValueError("Select the repository root")
    if git("symbolic-ref", "--short", "HEAD") != branch:
        raise ValueError("Local branch differs from monitored branch")
    origin = git("remote", "get-url", "origin")
    match = re.fullmatch(r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)", origin)
    if not match or match[1].removesuffix(".git").lower() != repo.lower():
        raise ValueError("Local origin differs from monitored GitHub repository")
    return workspace

def fingerprint(sha, runs, ids):
    return [sha, sorted([r["id"], r.get("run_attempt", 1)] for r in runs
                        if r.get("head_sha") == sha and r.get("workflow_id") in ids)]

def fresh(snapshot, baseline):
    if baseline is None or snapshot[0] != baseline[0]:
        return True
    return bool({tuple(x) for x in snapshot[1]} - {tuple(x) for x in baseline[1]})

class State:
    """One durable reservation per session; interrupted turns require review."""
    def __init__(self, path, session, binding):
        self.path, self.session = str(path), session.lower()
        self.binding = json.dumps(binding, sort_keys=True)
        with closing(self.connect()) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS agent_sessions(
                session TEXT PRIMARY KEY, binding TEXT NOT NULL, phase TEXT NOT NULL,
                turns INTEGER NOT NULL, baseline TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS agent_failure_counts(
                session TEXT PRIMARY KEY, failures INTEGER NOT NULL)""")
            db.execute("INSERT OR IGNORE INTO agent_sessions VALUES (?,?,?,?,?)",
                       (self.session, self.binding, "waiting", 0, "null"))
            if self.read(db)[0] != self.binding:
                raise ValueError("Session already bound to different settings")

    def connect(self):
        return sqlite3.connect(self.path, timeout=5)

    def read(self, db):
        return db.execute("SELECT binding,phase,turns,baseline FROM agent_sessions WHERE session=?",
                          (self.session,)).fetchone()

    def current(self):
        with closing(self.connect()) as db:
            _, phase, turns, baseline = self.read(db)
            return phase, turns, json.loads(baseline)

    def failures(self):
        with closing(self.connect()) as db:
            row = db.execute("SELECT failures FROM agent_failure_counts WHERE session=?",
                             (self.session,)).fetchone()
            return row[0] if row else 0

    def reserve(self, expected_phase, expected_turns, baseline, limit,
                ci_failed=None, max_failures=5):
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT failures FROM agent_failure_counts WHERE session=?",
                             (self.session,)).fetchone()
            failures = row[0] if row else 0
            if failures >= max_failures:
                return False
            result = db.execute("""UPDATE agent_sessions SET phase='running', turns=turns+1, baseline=?
                WHERE session=? AND phase=? AND turns=? AND turns<?""",
                (json.dumps(baseline), self.session, expected_phase, expected_turns, limit))
            if result.rowcount != 1:
                return False
            if ci_failed is not None:
                failures = failures + 1 if ci_failed else 0
                db.execute("""INSERT INTO agent_failure_counts VALUES (?,?)
                    ON CONFLICT(session) DO UPDATE SET failures=excluded.failures""",
                    (self.session, failures))
            return True

    def finish(self, turns, phase):
        if phase not in STOP | {"waiting", "continue"}:
            raise ValueError("Invalid phase")
        with closing(self.connect()) as db, db:
            result = db.execute("""UPDATE agent_sessions SET phase=?
                WHERE session=? AND phase='running' AND turns=?""",
                (phase, self.session, turns))
            if result.rowcount != 1:
                raise RuntimeError("Session reservation changed")

def wait_ready(snapshot, ids, baseline, cancel, interval, max_wait, clock=time.monotonic):
    deadline = clock() + max_wait
    candidate = None
    errors = 0
    while not cancel.is_set() and clock() < deadline:
        try:
            sha, runs = snapshot()
            errors = 0
            key = completed_key(ids, sha, runs)
            observed = fingerprint(sha, runs, ids)
            if key is not None and fresh(observed, baseline):
                if key == candidate and not cancel.is_set():
                    return key, observed
                candidate = key
            else:
                candidate = None
            delay = interval
        except Exception as exc:
            candidate = None
            errors += 1
            delay = retry_delay(exc, errors)
            if delay is None:
                return None
        remaining = deadline - clock()
        if remaining <= 0 or cancel.wait(min(delay, remaining)):
            break
    return None

def loop(state, snapshot, ids, agent, cancel, *, max_turns=10, interval=30,
         max_wait=1800, max_failures=5, report=safe_print):
    """Run until a terminal marker, bounded wait/turn count, or cancellation."""
    if not 1 <= max_turns <= 100 or not 15 <= interval <= 300 or not 60 <= max_wait <= 86400:
        raise ValueError("Invalid loop limits")
    if not 1 <= max_failures <= 100:
        raise ValueError("Invalid failure limit")
    while not cancel.is_set():
        phase, turns, baseline = state.current()
        if phase in STOP:
            report("Session 已處於終止狀態：" + phase)
            return phase
        if phase not in {"waiting", "continue"}:
            report("上次 Agent 執行尚未確認；禁止自動重播")
            return "HUMAN_REQUIRED"
        if turns >= max_turns:
            report("已達自動續接輪數上限")
            return "HUMAN_REQUIRED"
        if state.failures() >= max_failures:
            report("已達連續 CI 非成功上限")
            return "HUMAN_REQUIRED"
        ci_failed = None
        if phase == "waiting":
            result = wait_ready(snapshot, ids, baseline, cancel, interval, max_wait)
            if result is None:
                report("CI 等待逾時、取消或查詢失敗；請確認 Workflow 狀態")
                return "HUMAN_REQUIRED"
            key, observed = result
            # Revalidate after readiness and immediately before reservation.
            sha, runs = snapshot()
            if completed_key(ids, sha, runs) != key:
                report("CI 在續接前發生變更；已安全停止")
                return "HUMAN_REQUIRED"
            ci_failed = any(row[2] not in {"success", "neutral", "skipped"} for row in key[1])
            before = fingerprint(sha, runs, ids)
        else:
            sha, runs = snapshot()
            before = fingerprint(sha, runs, ids)
        if cancel.is_set() or not state.reserve(phase, turns, before, max_turns,
                                                ci_failed=ci_failed, max_failures=max_failures):
            report("已取消、達上限或 Session 正由另一個程序操作")
            return "HUMAN_REQUIRED"
        # A crash here deliberately leaves a running reservation; do not replay.
        try:
            if cancel.is_set():
                state.finish(turns + 1, "HUMAN_REQUIRED")
                return "HUMAN_REQUIRED"
            result = agent()
            status = result.status
            next_phase = {"WAIT_CI": "waiting", "CONTINUE": "continue"}.get(status, status)
            if next_phase not in STOP | {"waiting", "continue"}:
                next_phase = "HUMAN_REQUIRED"
            if cancel.is_set():
                next_phase = "HUMAN_REQUIRED"
            state.finish(turns + 1, next_phase)
        except Exception:
            state.finish(turns + 1, "HUMAN_REQUIRED")
            return "HUMAN_REQUIRED"
        report(f"Turn {turns + 1}: {status}")
        if next_phase in STOP:
            return next_phase
    return "HUMAN_REQUIRED"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--branch", required=True)
    parser.add_argument("--ids", required=True, help="Comma-separated workflow IDs")
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--session", required=True)
    parser.add_argument("--message", default="繼續下一步")
    parser.add_argument("--max-turns", type=int, default=10)
    parser.add_argument("--max-failures", type=int, default=5)
    parser.add_argument("--interval", type=int, default=30)
    parser.add_argument("--max-wait", type=int, default=1800)
    parser.add_argument("--workspace-write", action="store_true")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute:
        safe_print("Preview only. No GitHub query or Codex execution.")
        return 0
    try:
        ids = frozenset(int(x.strip()) for x in args.ids.split(","))
        workspace = validate_binding(args.repo, args.branch, ids, args.workspace, args.session)
        if not 1 <= args.max_turns <= 100 or not 15 <= args.interval <= 300 or not 60 <= args.max_wait <= 86400:
            raise ValueError("Invalid loop limits")
        if not args.message.strip() or len(args.message) > 2000:
            raise ValueError("Invalid continuation message")
        executable = find_codex()
        safe_print("Codex CLI: " + probe_codex(executable))
        github = GitHub(get_token())
        state_path = Path.home() / ".ci-autopilot-agent.sqlite3"
        with agent_lock(lock_directory(state_path), args.repo, args.branch, workspace, args.session):
            state = State(state_path, args.session,
                          dict(repo=args.repo.lower(), branch=args.branch, ids=sorted(ids),
                               workspace=str(workspace), write=args.workspace_write, message=args.message))
            cancel = threading.Event()
            def agent():
                validate_binding(args.repo, args.branch, ids, workspace, args.session)
                return run_turn(workspace, args.session, args.message,
                                workspace_write=args.workspace_write, cancel=cancel, executable=executable)
            status = loop(state, lambda: github.snapshot(args.repo, args.branch), ids, agent,
                          cancel, max_turns=args.max_turns, interval=args.interval,
                          max_wait=args.max_wait, max_failures=args.max_failures)
    except AgentBusy:
        status = "HUMAN_REQUIRED"
        safe_print("Agent binding is busy; stop the other CI-AutoPilot task first.")
    except (Exception, KeyboardInterrupt):
        status = "HUMAN_REQUIRED"
        safe_print("Stopped; verify repository, credentials, session, and local state before resuming.")
    safe_print(f"[AUTO:{status}]")
    return 0 if status == "COMPLETED" else 2

if __name__ == "__main__":
    raise SystemExit(main())
