"""Offline durable reservation fence. No remote dispatch or recovery authorization."""
from contextlib import closing, contextmanager
import sqlite3
from ai_events import TurnScope, AIState
from ai_turns import TurnGate


class DurableTurns:
    """Use a dedicated, new fixture database, never an existing application DB.

    Every reservation is committed before an in-memory gate can accept events.
    After restart all prior unfinished reservations remain fenced. There is
    intentionally no automatic release, retry, or reconstruction of evidence.
    """
    def __init__(self, path):
        self.path = str(path)
        with self._transaction() as db:
            objects = self._objects(db)
            if not objects:
                db.execute(self._TABLE_SQL)
                db.execute(self._INDEX_SQL)
            self._validate(db)

    _TABLE_SQL = """CREATE TABLE offline_turn_fence (
                    binding TEXT NOT NULL, conversation TEXT NOT NULL, turn TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('reserved','consumed','blocked','stopped')),
                    PRIMARY KEY(binding,conversation,turn))"""
    _INDEX_SQL = """CREATE UNIQUE INDEX offline_turn_active
                    ON offline_turn_fence(conversation) WHERE state != 'consumed'"""

    @staticmethod
    def _objects(db):
        return {(kind, name): sql for kind, name, sql in db.execute(
            "SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")}

    @classmethod
    def _validate(cls, db):
        # Only the exact dedicated fixture schema is supported. Do not
        # normalize quoted literals or silently repair unexpected DDL.
        expected = {("table", "offline_turn_fence"): cls._TABLE_SQL,
                    ("index", "offline_turn_active"): cls._INDEX_SQL}
        if cls._objects(db) != expected:
            raise ValueError("Invalid or foreign fixture schema")
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("Fixture integrity check failed")

    @contextmanager
    def _transaction(self):
        with closing(sqlite3.connect(self.path, timeout=5)) as db:
            with db:
                db.execute("BEGIN IMMEDIATE")
                yield db

    @staticmethod
    def _key(scope):
        if type(scope) is not TurnScope:
            raise ValueError("Invalid scope")
        return scope.binding_id, scope.conversation_id, scope.turn_id

    def begin(self, scope):
        key = self._key(scope)
        gate = TurnGate()
        with self._transaction() as db:
            self._validate(db)
            try:
                db.execute("INSERT INTO offline_turn_fence VALUES (?,?,?,'reserved')", key)
            except sqlite3.IntegrityError:
                return None
        gate.begin(scope)
        return DurableTurn(self, scope, gate)

    def state(self, scope):
        with self._transaction() as db:
            self._validate(db)
            row = db.execute("SELECT state FROM offline_turn_fence WHERE binding=? AND conversation=? AND turn=?",
                             self._key(scope)).fetchone()
            return row[0] if row else None

    def _finish(self, scope, state):
        with self._transaction() as db:
            self._validate(db)
            return db.execute("""UPDATE offline_turn_fence SET state=?
                WHERE binding=? AND conversation=? AND turn=? AND state='reserved'""",
                (state, *self._key(scope))).rowcount == 1


class DurableTurn:
    """Single-process fixture handle; durable fence prevents restart replay."""
    def __init__(self, store, scope, gate):
        from threading import RLock
        self._lock = RLock()
        self._store, self._scope, self._gate = store, scope, gate

    def observe(self, event, sequence):
        with self._lock:
            if self._store.state(self._scope) != "reserved":
                return False
            accepted = self._gate.observe(event, sequence)
            if accepted and self._gate.state in (AIState.STOPPED, AIState.BLOCKED):
                state = "stopped" if self._gate.state is AIState.STOPPED else "blocked"
                return self._store._finish(self._scope, state)
            return accepted

    def consume(self, scope, completion_id, text):
        with self._lock:
            if scope != self._scope or self._store.state(self._scope) != "reserved":
                return None
            tag = self._gate.consume(scope, completion_id, text)
            if tag is None:
                return None
            # Commit the fence before returning a marker. Failure loses the
            # in-memory marker rather than risking a second consumption.
            # Stop tags remain fenced; only a normal fixture completion releases
            # the conversation for a distinct turn.
            state = "consumed" if tag in ("CONTINUE", "WAIT_CI") else "stopped"
            return tag if self._store._finish(scope, state) else None

    def stop(self, scope):
        with self._lock:
            if scope != self._scope or not self._store._finish(scope, "stopped"):
                return False
            return self._gate.stop(scope)

    def report_fault(self, scope, kind):
        with self._lock:
            if scope != self._scope or not self._store._finish(scope, "blocked"):
                return False
            return self._gate.report_fault(scope, kind)
