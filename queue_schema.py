"""M03-T01: additive SQLite queue schema, not a message dispatcher.

This module intentionally does not import or modify Ledger and is not called
on desktop startup. Existing database upgrades require an explicit backup
destination. Never run it while the desktop or host is active: a backup is a
point-in-time snapshot, not a global app lock.
"""

from pathlib import Path
from contextlib import closing
import os
import sqlite3


SCHEMA_VERSION = 1
_COMPONENT = "message_queue"
_LIVE_STATES = ("reserved", "send_uncertain", "submitted", "awaiting_response")
_REQUIRED_COLUMNS = frozenset({"item_id", "binding", "conversation_key", "prompt",
                               "position", "priority", "trigger_kind", "trigger_payload",
                               "state", "created_at", "updated_at"})


class QueueMigrationError(RuntimeError):
    """Unexpected or incompatible schema; do not infer that migration succeeded."""


class QueueSchema:
    def __init__(self, path):
        self.path = Path(path)

    @staticmethod
    def _tables(db):
        return {row[0] for row in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%'")}

    @classmethod
    def _version(cls, db):
        tables = cls._tables(db)
        if "queue_schema_meta" not in tables:
            return 0
        rows = db.execute("SELECT version FROM queue_schema_meta WHERE component=?",
                          (_COMPONENT,)).fetchall()
        if len(rows) != 1 or type(rows[0][0]) is not int:
            raise QueueMigrationError("Missing or invalid queue schema version")
        version = rows[0][0]
        if version != SCHEMA_VERSION:
            raise QueueMigrationError("Unsupported queue schema version")
        if not {"queue_items", "queue_settings"}.issubset(tables):
            raise QueueMigrationError("Queue schema is incomplete")
        columns = {row[1] for row in db.execute("PRAGMA table_info(queue_items)")}
        if not _REQUIRED_COLUMNS.issubset(columns):
            raise QueueMigrationError("Queue item columns are incomplete")
        required_indexes = {"queue_items_pending_idx", "queue_items_one_inflight_idx"}
        indexes = {row[1] for row in db.execute("PRAGMA index_list(queue_items)")}
        if not required_indexes.issubset(indexes):
            raise QueueMigrationError("Queue indexes are incomplete")
        return version

    def _backup(self, db, destination):
        destination = Path(destination)
        if destination.resolve() == self.path.resolve():
            raise ValueError("Backup destination must differ from source database")
        # O_EXCL refuses existing files and symlinks: never clobber prior backups.
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        fd = os.open(destination, flags, 0o600)
        os.close(fd)
        try:
            with closing(sqlite3.connect(destination)) as saved:
                db.backup(saved)
                if saved.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                    raise QueueMigrationError("SQLite backup integrity check failed")
        except BaseException:
            destination.unlink()
            raise

    def migrate(self, *, backup_to=None):
        """Apply version-1 DDL atomically; return True only for a new migration.

        On an existing (non-empty-schema) database, a caller-specified backup is
        mandatory. Call only while app/host are stopped. The original DB is
        never restored automatically: a failed SQL transaction rolls back;
        recovery from a successful migration requires deliberate human action.
        """
        with closing(sqlite3.connect(self.path, timeout=5)) as db:
            version = self._version(db)
            if version == SCHEMA_VERSION:
                return False
            if self._tables(db) and backup_to is None:
                raise QueueMigrationError("Existing SQLite schema requires backup_to")
            if backup_to is not None:
                self._backup(db, backup_to)
            try:
                db.execute("BEGIN IMMEDIATE")
                # No IF NOT EXISTS: unexpected same-named legacy objects must
                # fail and roll back instead of being silently accepted.
                db.execute("""CREATE TABLE queue_schema_meta (
                    component TEXT PRIMARY KEY, version INTEGER NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
                db.execute("""CREATE TABLE queue_items (
                    item_id TEXT PRIMARY KEY NOT NULL,
                    binding TEXT NOT NULL,
                    conversation_key TEXT NOT NULL CHECK(length(conversation_key) > 0),
                    prompt TEXT NOT NULL CHECK(length(trim(prompt)) > 0),
                    position INTEGER NOT NULL CHECK(position >= 0),
                    priority INTEGER NOT NULL DEFAULT 0,
                    trigger_kind TEXT NOT NULL DEFAULT 'manual',
                    trigger_payload TEXT,
                    state TEXT NOT NULL DEFAULT 'pending' CHECK(state IN (
                        'pending', 'reserved', 'send_uncertain', 'submitted',
                        'awaiting_response', 'completed', 'cancelled', 'blocked')),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
                db.execute("""CREATE INDEX queue_items_pending_idx ON queue_items
                    (binding, state, priority DESC, position, item_id)""")
                db.execute("""CREATE UNIQUE INDEX queue_items_one_inflight_idx
                    ON queue_items (conversation_key) WHERE state IN (
                    'reserved', 'send_uncertain', 'submitted', 'awaiting_response')""")
                db.execute("""CREATE TABLE queue_settings (
                    binding TEXT PRIMARY KEY,
                    paused INTEGER NOT NULL DEFAULT 0 CHECK(paused IN (0,1)))""")
                db.execute("INSERT INTO queue_schema_meta(component, version) VALUES (?,?)",
                           (_COMPONENT, SCHEMA_VERSION))
                db.commit()
                return True
            except BaseException:
                db.rollback()
                raise
