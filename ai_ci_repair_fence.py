"""Isolated offline repair approval fence; never authorizes execution.

Caller-supplied approval is a fixture, not authenticated user consent.
A consumed record cannot be reopened; a crash never permits replay.
"""
from contextlib import closing, contextmanager
from dataclasses import asdict
import hashlib
import json
import sqlite3
import time
from ai_ci import correlate
from ai_ci_success import CompletedCheck
from ai_ci_repair import RepairProposal, _source_path

class RepairFence:
    _SQL = """CREATE TABLE offline_repair_fence (
        event_key TEXT PRIMARY KEY NOT NULL,
        proposal_key TEXT NOT NULL,
        expires INTEGER NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('approved','consumed','revoked','expired')))"""

    def __init__(self, path):
        self.path = str(path)
        with self._transaction() as db:
            if not self._objects(db):
                db.execute(self._SQL)
            self._validate(db)

    @staticmethod
    def _objects(db):
        return db.execute("SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()

    def _validate(self, db):
        if self._objects(db) != [("table","offline_repair_fence",self._SQL)]:
            raise ValueError("foreign fixture schema")
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("fixture integrity check failed")

    @contextmanager
    def _transaction(self):
        with closing(sqlite3.connect(self.path,timeout=5)) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db

    @staticmethod
    def _keys(expected, check, proposal):
        if (type(check) is not CompletedCheck or not correlate(expected,check.observation)
                or check.status != "completed" or check.conclusion != "failure"
                or type(proposal) is not RepairProposal
                or proposal.reason != "proposal_requires_explicit_authorization"
                or proposal.root_cause_verified is not False
                or proposal.automatic_fix_allowed is not False
                or type(proposal.paths) is not tuple or not 0 < len(proposal.paths) <= 5
                or not all(_source_path(p) for p in proposal.paths)
                or len(set(proposal.paths)) != len(proposal.paths)):
            raise ValueError("invalid fixture proposal")
        o = check.observation
        # Deduplicate the same remote failure even across different turns.
        def digest(value):
            return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        event = digest([o.repository.lower(),o.branch,o.sha,o.workflow_id,o.event,o.run_id,o.run_number,o.attempt])
        proposal_key = digest([event,asdict(o.scope),sorted(proposal.paths)])
        return event,proposal_key

    def approve(self, expected, check, proposal, *, confirmed, ttl=300):
        if confirmed is not True or type(ttl) is not int or not 0 < ttl <= 900:
            return False
        event,key = self._keys(expected,check,proposal)
        with self._transaction() as db:
            self._validate(db)
            try:
                db.execute("INSERT INTO offline_repair_fence VALUES (?,?,?,'approved')",
                           (event,key,int(time.time())+ttl))
            except sqlite3.IntegrityError:
                return False
        return True

    def consume(self, expected, check, proposal):
        """Consume an offline marker only; never permission to edit or send."""
        event,key = self._keys(expected,check,proposal)
        with self._transaction() as db:
            self._validate(db)
            now = int(time.time())
            db.execute("UPDATE offline_repair_fence SET state='expired' WHERE event_key=? AND state='approved' AND expires<=?",(event,now))
            return db.execute("UPDATE offline_repair_fence SET state='consumed' WHERE event_key=? AND proposal_key=? AND state='approved' AND expires>?",(event,key,now)).rowcount == 1

    def revoke(self, expected, check, proposal):
        event,key = self._keys(expected,check,proposal)
        with self._transaction() as db:
            self._validate(db)
            return db.execute("UPDATE offline_repair_fence SET state='revoked' WHERE event_key=? AND proposal_key=? AND state='approved'",(event,key)).rowcount == 1
