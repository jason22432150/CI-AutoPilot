"""Atomic local receipt ledger, shared across app instances."""
import json
import secrets
import sqlite3
import time
from native_host import HANDOFF_TTL, STATUS_TTL, canonical_url, handoff_payload
from urllib.parse import urlsplit
from pathlib import Path
from projects import limits, monitor_options
from autopilot import normalize_repo, parse_workflow_ids

PHASES = {"monitoring", "ready", "verifying", "awaiting_response", "stopped", "paused"}
_UNCHECKED_TURN = object()
STALE_RESPONSE = "等待確認的 AI 輪次已變更；請核對最新回覆"

def binding(config):
    return json.dumps([
        normalize_repo(config["repo"]).lower(), config["branch"],
        sorted(parse_workflow_ids(config["ids"])),
        urlsplit(config["url"]).path.rstrip("/").rsplit("/", 1)[-1].lower()
    ], separators=(",", ":"))

def event_id(key):
    if key is None:
        raise ValueError("Missing completed CI event")
    return json.dumps(key, separators=(",", ":"))

class Ledger:
    def __init__(self, path):
        self.path = str(path)

    def connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        try:
            db.execute("""CREATE TABLE IF NOT EXISTS receipts (
                binding TEXT NOT NULL, event TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (binding, event))""")
            db.execute("""CREATE TABLE IF NOT EXISTS budgets (
                binding TEXT PRIMARY KEY, rounds INTEGER NOT NULL,
                failures INTEGER NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS checkpoints (
                binding TEXT PRIMARY KEY, phase TEXT NOT NULL,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP)""")
            db.execute("""CREATE TABLE IF NOT EXISTS browser_handoffs (
                binding TEXT PRIMARY KEY, url TEXT NOT NULL UNIQUE,
                message TEXT NOT NULL, expires REAL NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS active_turns (
                binding TEXT PRIMARY KEY, turn_id TEXT NOT NULL UNIQUE,
                url TEXT NOT NULL, expires REAL NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS status_inbox (
                binding TEXT PRIMARY KEY, turn_id TEXT NOT NULL,
                url TEXT NOT NULL, tag TEXT, reported_at REAL NOT NULL)""")
            db.commit()
            return db
        except Exception:
            db.close()
            raise

    @staticmethod
    def _clear_response_channel(db, key):
        db.execute("DELETE FROM browser_handoffs WHERE binding=?", (key,))
        db.execute("DELETE FROM active_turns WHERE binding=?", (key,))
        db.execute("DELETE FROM status_inbox WHERE binding=?", (key,))

    @staticmethod
    def _open_turn(db, config):
        """Issue one turn_id for the awaiting response.

        Do not delete browser_handoffs here; claim_guarded may have just
        inserted a one-shot Chrome payload in the same transaction.
        """
        key = binding(config)
        url = canonical_url(config["url"])
        db.execute("DELETE FROM active_turns WHERE binding=?", (key,))
        db.execute("DELETE FROM status_inbox WHERE binding=?", (key,))
        turn_id = secrets.token_hex(16)
        db.execute("INSERT INTO active_turns(binding,turn_id,url,expires) VALUES (?,?,?,?)",
                   (key, turn_id, url, time.time() + STATUS_TTL))
        return turn_id

    @staticmethod
    def _checkpoint(db, config, phase):
        if phase not in PHASES:
            raise ValueError("Invalid task phase")
        db.execute("""INSERT INTO checkpoints(binding,phase) VALUES (?,?)
            ON CONFLICT(binding) DO UPDATE SET phase=excluded.phase,
            updated_at=CURRENT_TIMESTAMP""", (binding(config), phase))
        if phase != "awaiting_response":
            Ledger._clear_response_channel(db, binding(config))

    def checkpoint(self, config, phase):
        db = self.connect()
        try:
            with db:
                self._checkpoint(db, config, phase)
        finally:
            db.close()

    def load_checkpoint(self, config):
        db = self.connect()
        try:
            row = db.execute("SELECT phase FROM checkpoints WHERE binding=?",
                             (binding(config),)).fetchone()
            return row[0] if row and row[0] in PHASES else None
        finally:
            db.close()

    @staticmethod
    def _response_turn(db, config):
        """Identity remains stable as an active turn becomes a reported turn."""
        row = db.execute("""SELECT c.phase, a.turn_id, s.turn_id FROM checkpoints c
            LEFT JOIN active_turns a ON a.binding=c.binding
            LEFT JOIN status_inbox s ON s.binding=c.binding
            WHERE c.binding=?""", (binding(config),)).fetchone()
        if not row or row[0] != "awaiting_response":
            return False, None
        if row[1] is not None and row[2] is not None:
            raise ValueError("Conflicting response records")
        return True, row[1] or row[2]

    def response_turn(self, config):
        """Snapshot the pending response identity, including legacy manual turns."""
        db = self.connect()
        try:
            return self._response_turn(db, config)
        finally:
            db.close()

    def resume_wait_ci(self, config, *, expected_turn=_UNCHECKED_TURN):
        """Consume one pending response, optionally requiring its exact identity."""
        db = self.connect()
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                if expected_turn is not _UNCHECKED_TURN:
                    pending, current_turn = self._response_turn(db, config)
                    if not pending or current_turn != expected_turn:
                        return False
                result = db.execute("""UPDATE checkpoints SET phase='monitoring',
                    updated_at=CURRENT_TIMESTAMP WHERE binding=? AND phase='awaiting_response'""",
                    (binding(config),))
                if result.rowcount == 1:
                    self._clear_response_channel(db, binding(config))
                return result.rowcount == 1
        finally:
            db.close()

    def stop_response(self, config, phase, *, expected_turn):
        """Stop only the response turn that produced the supplied marker."""
        if phase not in {"stopped", "paused"}:
            raise ValueError("Invalid response stop phase")
        db = self.connect()
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                pending, current_turn = self._response_turn(db, config)
                if not pending or current_turn != expected_turn:
                    return False
                self._checkpoint(db, config, phase)
                return True
        finally:
            db.close()

    def revoke_browser(self, config):
        db = self.connect()
        try:
            with db:
                db.execute("DELETE FROM browser_handoffs WHERE binding=?", (binding(config),))
        finally:
            db.close()

    @staticmethod
    def _pending_status(db, key):
        return db.execute("""SELECT s.tag FROM status_inbox s
            JOIN checkpoints c ON s.binding=c.binding
            WHERE s.binding=? AND c.phase='awaiting_response'""", (key,)).fetchone()

    def peek_status_record(self, config, *, nonblocking=False):
        """Read the tag and its exact turn identity without consuming either."""
        db = (sqlite3.connect(Path(self.path).resolve().as_uri() + "?mode=rw",
                              uri=True, timeout=0)
              if nonblocking else self.connect())
        try:
            row = db.execute("""SELECT s.tag,s.turn_id FROM status_inbox s
                JOIN checkpoints c ON s.binding=c.binding
                WHERE s.binding=? AND c.phase='awaiting_response'""",
                (binding(config),)).fetchone()
            return (True, row[0], row[1]) if row is not None else (False, None, None)
        finally:
            db.close()

    def peek_status(self, config, *, nonblocking=False):
        """Backward-compatible tag-only view of a pending report."""
        accepted, tag, _ = self.peek_status_record(config, nonblocking=nonblocking)
        return accepted, tag

    def consume_status(self, config, *, nonblocking=False):
        """Atomically take one Chrome-reported AUTO tag for this binding.

        Returns (True, tag) once. tag may be None for an unparseable marker
        (desktop must fail-closed). Returns (False, None) when empty.
        Nonblocking GUI polling opens only the existing ledger, skips schema
        creation, and never waits for a SQLite busy lock. Errors propagate.
        """
        key = binding(config)
        db = (sqlite3.connect(Path(self.path).resolve().as_uri() + "?mode=rw",
                              uri=True, timeout=0)
              if nonblocking else self.connect())
        try:
            # Idle polls must not repeatedly request a write lock. Recheck
            # under the transaction before deleting any pending status.
            if nonblocking and self._pending_status(db, key) is None:
                return False, None
            with db:
                db.execute("BEGIN IMMEDIATE")
                row = self._pending_status(db, key)
                if not row:
                    return False, None
                db.execute("DELETE FROM status_inbox WHERE binding=?", (key,))
                db.execute("DELETE FROM active_turns WHERE binding=?", (key,))
                return True, row[0]
        finally:
            db.close()

    def clear_response_channel(self, config):
        """Drop pending turn/status when the desktop marker path wins."""
        db = self.connect()
        try:
            with db:
                self._clear_response_channel(db, binding(config))
        finally:
            db.close()

    def history(self, config, limit=200):
        """Return local claimed events, most recent first; never query GitHub."""
        if not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("Invalid history limit")
        db = self.connect()
        try:
            rows = db.execute("""SELECT event,created_at FROM receipts
                WHERE binding=? ORDER BY created_at DESC, rowid DESC LIMIT ?""",
                (binding(config), limit)).fetchall()
            return [(json.loads(event), created) for event, created in rows]
        finally:
            db.close()

    def contains(self, config, key):
        db = self.connect()
        try:
            return db.execute("SELECT 1 FROM receipts WHERE binding=? AND event=?",
                              (binding(config), event_id(key))).fetchone() is not None
        finally:
            db.close()

    @staticmethod
    def _consumed(db, config, key):
        """Use run identities and monotonic attempts, not mutable conclusions.

        Consult all receipts for the same binding and SHA, not just recent
        history. Removing old runs or changing their conclusions cannot
        authorize another handoff. A regressed attempt is not fresh.
        """
        sha, current = key
        if not current:
            raise ValueError("Missing completed CI runs")
        previous = {}
        for (event,) in db.execute("SELECT event FROM receipts WHERE binding=?",
                                   (binding(config),)):
            old_sha, runs = json.loads(event)
            if old_sha != sha:
                continue
            for run_id, attempt, _ in runs:
                previous[run_id] = max(previous.get(run_id, 0), attempt)
        fresh = False
        for run_id, attempt, _ in current:
            if type(run_id) is not int or run_id <= 0 or type(attempt) is not int or attempt <= 0:
                raise ValueError("Invalid completed CI run identity")
            known = previous.get(run_id, 0)
            if attempt < known:
                return True
            if attempt > known:
                fresh = True
        return not fresh

    def consumed(self, config, key):
        db = self.connect()
        try:
            return self._consumed(db, config, key)
        finally:
            db.close()

    def claim(self, config, key):
        db = self.connect()
        try:
            with db:
                result = db.execute("INSERT OR IGNORE INTO receipts(binding,event) VALUES (?,?)",
                                    (binding(config), event_id(key)))
                return result.rowcount == 1
        finally:
            db.close()

    @staticmethod
    def counters(db, config):
        return db.execute("SELECT rounds,failures FROM budgets WHERE binding=?",
                          (binding(config),)).fetchone() or (0, 0)

    @staticmethod
    def blocked(config, rounds, failures):
        max_rounds, max_failures = limits(config)
        if rounds >= max_rounds:
            return "已達續接輪數上限"
        if failures >= max_failures:
            return "已達連續 CI 非成功上限"
        return None

    def budget(self, config):
        db = self.connect()
        try:
            rounds, failures = self.counters(db, config)
            return rounds, failures, self.blocked(config, rounds, failures)
        finally:
            db.close()

    def reset_budget(self, config):
        """Reset counters only; previously claimed events remain deduplicated."""
        db = self.connect()
        try:
            with db:
                db.execute("DELETE FROM budgets WHERE binding=?", (binding(config),))
        finally:
            db.close()

    def claim_guarded(self, config, key, browser_handoff=False):
        """Check limits and claim an event atomically. Never count duplicates."""
        db = self.connect()
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                if self._consumed(db, config, key):
                    return False, "此 CI 無新增 Run ID 或較新 Attempt，或執行版本已倒退"
                rounds, failures = self.counters(db, config)
                reason = self.blocked(config, rounds, failures)
                if reason:
                    return False, reason
                if browser_handoff:
                    url, message = handoff_payload(config["url"], monitor_options(config)[1])
                    db.execute("DELETE FROM browser_handoffs WHERE expires <= ?", (time.time(),))
                    if db.execute("SELECT 1 FROM browser_handoffs WHERE binding=? OR url=?",
                                  (binding(config), url)).fetchone():
                        return False, "仍有未領取的 Chrome 交接"
                    db.execute("INSERT INTO browser_handoffs(binding,url,message,expires) VALUES (?,?,?,?)",
                               (binding(config), url, message, time.time() + HANDOFF_TTL))
                rounds += 1
                # Neutral/skipped are not failures; cancellation/timeout and other
                # non-success outcomes are conservatively treated as failed rounds.
                failed = any(row[2] not in {"success", "neutral", "skipped"} for row in key[1])
                failures = failures + 1 if failed else 0
                db.execute("INSERT INTO receipts(binding,event) VALUES (?,?)",
                           (binding(config), event_id(key)))
                db.execute("""INSERT INTO budgets(binding,rounds,failures) VALUES (?,?,?)
                    ON CONFLICT(binding) DO UPDATE SET rounds=excluded.rounds,
                    failures=excluded.failures""", (binding(config), rounds, failures))
                self._checkpoint(db, config, "awaiting_response")
                self._open_turn(db, config)
                return True, f"CI 續接 {rounds} 輪；連續非成功 {failures} 輪"
        finally:
            db.close()

    def claim_direct(self, config, *, expected_turn=_UNCHECKED_TURN):
        """Reserve one explicitly confirmed non-CI handoff, preserving CI failures.

        The caller must confirm a fresh final CONTINUE marker with the user.
        There is no remote message identifier in manual Web mode. Do not
        create a fake CI receipt or automatically retry an uncertain handoff.
        """
        db = self.connect()
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                pending, turn_id = self._response_turn(db, config)
                if expected_turn is not _UNCHECKED_TURN and (
                        not pending or turn_id != expected_turn):
                    return False, STALE_RESPONSE
                if not pending:
                    return False, "沒有等待確認的 AI 回覆"
                rounds, failures = self.counters(db, config)
                reason = self.blocked(config, rounds, failures)
                if reason:
                    return False, reason
                # Direct CONTINUE uses the desktop clipboard path; drop any unused
                # Chrome payload from the previous awaiting turn.
                db.execute("DELETE FROM browser_handoffs WHERE binding=?", (binding(config),))
                rounds += 1
                db.execute("""INSERT INTO budgets(binding,rounds,failures) VALUES (?,?,?)
                    ON CONFLICT(binding) DO UPDATE SET rounds=excluded.rounds,
                    failures=excluded.failures""", (binding(config), rounds, failures))
                self._checkpoint(db, config, "awaiting_response")
                self._open_turn(db, config)
                return True, f"直接續接已領取；累計 {rounds} 輪；連續 CI 非成功 {failures} 輪"
        finally:
            db.close()
