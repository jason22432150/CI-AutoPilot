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

    def enqueue(self, prompt):
        """Append a manual-only fixture item; no trigger execution."""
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
                (item_id,binding,conversation_key,prompt,position)
                VALUES (?,?,?,?,?)""", (item_id, self.scope.binding,
                                         self.scope.conversation_key, prompt, position))
        return item_id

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

    def reserve_next(self):
        """Atomically reserve one manual fixture item, or return None.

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
            # Never skip a pending conditional item; its gate is not implemented.
            row = db.execute("""SELECT item_id,prompt,trigger_kind FROM queue_items
                WHERE binding=? AND conversation_key=? AND state='pending'
                ORDER BY position,item_id LIMIT 1""",
                (self.scope.binding, self.scope.conversation_key)).fetchone()
            if not row or row[2] != "manual":
                return None
            result = db.execute("""UPDATE queue_items SET state='reserved',
                updated_at=CURRENT_TIMESTAMP WHERE item_id=? AND binding=?
                AND conversation_key=? AND state='pending' AND trigger_kind='manual'""",
                (row[0], self.scope.binding, self.scope.conversation_key))
            if result.rowcount != 1:
                raise RuntimeError("Queue reservation changed unexpectedly")
            return QueueItem(row[0], row[1], "reserved")
