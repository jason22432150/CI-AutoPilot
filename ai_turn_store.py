"""Offline durable reservation fence. No remote dispatch or recovery authorization."""
from contextlib import closing, contextmanager
import sqlite3
from ai_events import TurnScope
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
            tables = {r[0] for r in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            if not tables:
                db.execute("""CREATE TABLE offline_turn_fence (
                    binding TEXT NOT NULL, conversation TEXT NOT NULL, turn TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('reserved','consumed','blocked','stopped')),
                    PRIMARY KEY(binding,conversation,turn))""")
                db.execute("""CREATE UNIQUE INDEX offline_turn_active
                    ON offline_turn_fence(conversation) WHERE state != 'consumed'""")
            elif tables != {"offline_turn_fence"}:
                raise ValueError("Dedicated fixture database required")
            else:
                columns = {r[1] for r in db.execute("PRAGMA table_info(offline_turn_fence)")}
                indexes = {r[1] for r in db.execute("PRAGMA index_list(offline_turn_fence)")}
                if columns != {"binding","conversation","turn","state"} or "offline_turn_active" not in indexes:
                    raise ValueError("Invalid fixture schema")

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
            try:
                db.execute("INSERT INTO offline_turn_fence VALUES (?,?,?,'reserved')", key)
            except sqlite3.IntegrityError:
                return None
        gate.begin(scope)
        return DurableTurn(self, scope, gate)

    def state(self, scope):
        with self._transaction() as db:
            row = db.execute("SELECT state FROM offline_turn_fence WHERE binding=? AND conversation=? AND turn=?",
                             self._key(scope)).fetchone()
            return row[0] if row else None

    def _finish(self, scope, state):
        with self._transaction() as db:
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
            return self._gate.observe(event, sequence)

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
