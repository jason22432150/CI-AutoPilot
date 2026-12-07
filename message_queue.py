"""M03-T02 offline queue reservations. No adapter, dispatch or remote actions.

Project identity is the persistent project ID plus the existing ledger binding.
A reservation is durable and is NOT evidence of submission. No release or
retry API is supplied: recovery and verified transitions are later tasks.
"""
from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from ledger import binding as ledger_binding
from native_host import canonical_url
from queue_schema import QueueSchema, QueueMigrationError, SCHEMA_VERSION


TRIGGERS = ("manual", "safe_ready", "response_completed", "ci_success",
            "ci_failure", "task_accepted", "human_confirmed")


@dataclass(frozen=True)
class MockGate:
    """Offline fixture evidence only, never remote authorization."""
    binding: str
    conversation_key: str
    item_id: str
    trigger_kind: str
    correlation_key: str
    safe_ready: bool = False
    satisfied: bool = False


@dataclass(frozen=True)
class QueueScope:
    binding: str
    conversation_key: str

    @classmethod
    def from_config(cls, config):
        project_id = config.get("id")
        if (not isinstance(project_id, str) or not project_id.strip()
                or len(project_id) > 128 or any(ord(c) < 32 for c in project_id)):
            raise ValueError("Invalid project ID")
        url = canonical_url(config["url"])
        branch = config["branch"]
        if not isinstance(branch, str) or not branch.strip():
            raise ValueError("Invalid branch")
        key = url.rsplit("/", 1)[-1].lower()
        return cls(json.dumps([project_id, ledger_binding({**config, "url": url})],
                              separators=(",", ":")), key)


@dataclass(frozen=True)
class QueueItem:
    item_id: str
    prompt: str
    state: str


@dataclass(frozen=True)
class QueueDetail:
    item_id: str
    prompt: str
    state: str
    priority: int
    trigger_kind: str


class MessageQueue:
    def __init__(self, path, config):
        self.path = Path(path)
        self.scope = QueueScope.from_config(config)

    def _connect(self):
        # No implicit migration or database creation.
        db = sqlite3.connect(self.path.resolve().as_uri() + "?mode=rw",
                             uri=True, timeout=5)
        try:
            if QueueSchema._version(db) != SCHEMA_VERSION:
                raise QueueMigrationError("Queue schema must be migrated explicitly")
            return db
        except BaseException:
            db.close()
            raise

    def enqueue(self, prompt, *, priority=0, trigger_kind="manual", trigger_payload=None):
        """Append a fixture item with a bounded priority and explicit condition."""
        if type(priority) is not int or not -100 <= priority <= 100:
            raise ValueError("Invalid priority")
        if trigger_kind not in TRIGGERS:
            raise ValueError("Unknown trigger")
        if trigger_kind == "manual":
            if trigger_payload is not None:
                raise ValueError("Manual item cannot have a condition key")
        elif not isinstance(trigger_payload, str) or not trigger_payload.strip() or len(trigger_payload) > 256:
            raise ValueError("Condition requires an explicit correlation key")
        if (not isinstance(prompt, str) or not prompt.strip()
                or len(prompt.encode("utf-16-le")) > 4000):
            raise ValueError("Invalid prompt")
        item_id = uuid4().hex
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            position = db.execute(
                "SELECT COALESCE(MAX(position), -1) + 1 FROM queue_items WHERE binding=?",
                (self.scope.binding,)).fetchone()[0]
            db.execute("""INSERT INTO queue_items
                (item_id,binding,conversation_key,prompt,position,priority,trigger_kind,trigger_payload)
                VALUES (?,?,?,?,?,?,?,?)""", (item_id, self.scope.binding,
                                         self.scope.conversation_key, prompt, position, priority, trigger_kind, trigger_payload))
        return item_id

    def details(self):
        """Read scoped display metadata without changing queue state."""
        with closing(self._connect()) as db:
            rows = db.execute("""SELECT item_id,prompt,state,priority,trigger_kind
                FROM queue_items WHERE binding=? AND conversation_key=?
                ORDER BY position,item_id""",
                (self.scope.binding, self.scope.conversation_key)).fetchall()
            return [QueueDetail(*row) for row in rows]

    def items(self):
        with closing(self._connect()) as db:
            rows = db.execute("""SELECT item_id,prompt,state FROM queue_items
                WHERE binding=? AND conversation_key=?
                ORDER BY position,item_id""",
                (self.scope.binding, self.scope.conversation_key)).fetchall()
            return [QueueItem(*row) for row in rows]

    def edit(self, item_id, prompt):
        """Edit a pending item in this scope; refuse stale or foreign IDs."""
        if (not isinstance(prompt, str) or not prompt.strip()
                or len(prompt.encode("utf-16-le")) > 4000):
            raise ValueError("Invalid prompt")
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            result = db.execute("""UPDATE queue_items SET prompt=?,
                updated_at=CURRENT_TIMESTAMP WHERE item_id=? AND binding=?
                AND conversation_key=? AND state='pending'""",
                (prompt, item_id, self.scope.binding, self.scope.conversation_key))
            if result.rowcount != 1:
                raise ValueError("Item is not pending in this scope")

    def delete(self, item_id):
        """Delete only a pending item; never remove in-flight evidence."""
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            result = db.execute("""DELETE FROM queue_items WHERE item_id=?
                AND binding=? AND conversation_key=? AND state='pending'""",
                (item_id, self.scope.binding, self.scope.conversation_key))
            if result.rowcount != 1:
                raise ValueError("Item is not pending in this scope")

    def reorder(self, item_ids):
        """Reorder the exact pending set, retaining non-pending positions.

        A stale snapshot, duplicate, foreign ID or missing item is rejected
        atomically; no partial reorder is committed.
        """
        if not isinstance(item_ids, (list, tuple)):
            raise ValueError("Expected ordered pending IDs")
        ids = tuple(item_ids)
        if any(not isinstance(i, str) for i in ids) or len(set(ids)) != len(ids):
            raise ValueError("Invalid or duplicate pending IDs")
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute("""SELECT item_id,position FROM queue_items
                WHERE binding=? AND conversation_key=? AND state='pending'
                ORDER BY position,item_id""",
                (self.scope.binding, self.scope.conversation_key)).fetchall()
            if set(ids) != {row[0] for row in rows}:
                raise ValueError("Pending set changed or contains foreign IDs")
            for item_id, (_, position) in zip(ids, rows):
                result = db.execute("""UPDATE queue_items SET position=?,
                    updated_at=CURRENT_TIMESTAMP WHERE item_id=? AND binding=?
                    AND conversation_key=? AND state='pending'""",
                    (position, item_id, self.scope.binding, self.scope.conversation_key))
                if result.rowcount != 1:
                    raise RuntimeError("Pending item changed unexpectedly")

    def is_paused(self):
        with closing(self._connect()) as db:
            row = db.execute("SELECT paused FROM queue_settings WHERE binding=?",
                             (self.scope.binding,)).fetchone()
            return bool(row and row[0])

    def _set_paused(self, paused):
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""INSERT INTO queue_settings(binding,paused) VALUES (?,?)
                ON CONFLICT(binding) DO UPDATE SET paused=excluded.paused""",
                (self.scope.binding, int(paused)))

    def pause(self):
        """Stop new local reservations; leave existing reservations intact."""
        self._set_paused(True)

    def resume(self):
        """Allow fresh reservation checks, never replay or dispatch an item."""
        self._set_paused(False)

    def cancel(self, item_id):
        """Cancel a pending local item only, not a remote operation."""
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            result = db.execute("""UPDATE queue_items SET state='cancelled',
                updated_at=CURRENT_TIMESTAMP WHERE item_id=? AND binding=?
                AND conversation_key=? AND state='pending'""",
                (item_id, self.scope.binding, self.scope.conversation_key))
            if result.rowcount != 1:
                raise ValueError("Item is not pending in this scope")

    def clear_pending(self):
        """Cancel all currently pending local items, retaining their records."""
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            result = db.execute("""UPDATE queue_items SET state='cancelled',
                updated_at=CURRENT_TIMESTAMP WHERE binding=?
                AND conversation_key=? AND state='pending'""",
                (self.scope.binding, self.scope.conversation_key))
            return result.rowcount

    def recover_interrupted(self):
        """Explicit offline recovery after the previous writer has stopped.

        A reservation is not evidence of a send. Conservatively retain the
        conversation lock by marking it uncertain. Submitted/awaiting items
        retain their known states. Never release or replay a reservation.
        """
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            result = db.execute("""UPDATE queue_items SET state='send_uncertain',
                updated_at=CURRENT_TIMESTAMP WHERE binding=?
                AND conversation_key=? AND state='reserved'""",
                (self.scope.binding, self.scope.conversation_key))
            return result.rowcount

    def mark_timeout(self, item_id):
        """Record an ambiguous offline send timeout, without unlocking it.

        A timeout is not proof of non-delivery. Only a reserved item can
        transition here; confirmed submission states remain intact.
        """
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            result = db.execute("""UPDATE queue_items SET state='send_uncertain',
                updated_at=CURRENT_TIMESTAMP WHERE item_id=? AND binding=?
                AND conversation_key=? AND state='reserved'""",
                (item_id, self.scope.binding, self.scope.conversation_key))
            if result.rowcount != 1:
                raise ValueError("Item is not reserved in this scope")

    def unresolved(self):
        """Read durable in-flight records for inspection, not replay."""
        with closing(self._connect()) as db:
            rows = db.execute("""SELECT item_id,prompt,state FROM queue_items
                WHERE binding=? AND conversation_key=? AND state IN
                ('reserved','send_uncertain','submitted','awaiting_response','blocked')
                ORDER BY position,item_id""",
                (self.scope.binding, self.scope.conversation_key)).fetchall()
            return [QueueItem(*row) for row in rows]

    def reserve_next(self, *, gate=None):
        """Atomically reserve one fixture item, or return None.

        Any live item in the same conversation (including another project)
        prevents reservation. A blocked item in this scope also stops new
        work until explicit recovery is implemented. Errors propagate.
        """
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            paused = db.execute("SELECT paused FROM queue_settings WHERE binding=?",
                                (self.scope.binding,)).fetchone()
            if paused and paused[0]:
                return None
            if db.execute("""SELECT 1 FROM queue_items WHERE
                (conversation_key=? AND state IN
                 ('reserved','send_uncertain','submitted','awaiting_response'))
                OR (binding=? AND state='blocked') LIMIT 1""",
                (self.scope.conversation_key, self.scope.binding)).fetchone():
                return None
            # Highest priority first; ties retain FIFO. Never skip an unmet head.
            row = db.execute("""SELECT item_id,prompt,trigger_kind,trigger_payload FROM queue_items
                WHERE binding=? AND conversation_key=? AND state='pending'
                ORDER BY priority DESC,position,item_id LIMIT 1""",
                (self.scope.binding, self.scope.conversation_key)).fetchone()
            if not row or row[2] not in TRIGGERS:
                return None
            if row[2] != "manual":
                if (type(gate) is not MockGate or gate.safe_ready is not True
                        or gate.satisfied is not True or not isinstance(row[3], str)
                        or not row[3].strip() or len(row[3]) > 256
                        or (gate.binding, gate.conversation_key, gate.item_id,
                            gate.trigger_kind, gate.correlation_key) !=
                           (self.scope.binding, self.scope.conversation_key,
                            row[0], row[2], row[3])):
                    return None
            elif row[3] is not None:
                return None
            result = db.execute("""UPDATE queue_items SET state='reserved',
                updated_at=CURRENT_TIMESTAMP WHERE item_id=? AND binding=?
                AND conversation_key=? AND state='pending' AND trigger_kind=?""",
                (row[0], self.scope.binding, self.scope.conversation_key, row[2]))
            if result.rowcount != 1:
                raise RuntimeError("Queue reservation changed unexpectedly")
            return QueueItem(row[0], row[1], "reserved")
