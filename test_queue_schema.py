"""M03-T01 SQLite migration and backup regression tests (all local fixtures)."""

from contextlib import closing
import os
from pathlib import Path
import sqlite3
import stat
import tempfile
import unittest

from queue_schema import QueueMigrationError, QueueSchema


class TestQueueSchema(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / "receipts.sqlite3"
        self.backup = self.root / "pre-queue.sqlite3"

    def seed_legacy(self):
        # Fixture includes the tables from both main and the unmerged PR #1.
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("""
                CREATE TABLE receipts (binding TEXT, event TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY(binding,event));
                CREATE TABLE budgets (binding TEXT PRIMARY KEY, rounds INTEGER, failures INTEGER);
                CREATE TABLE checkpoints (binding TEXT PRIMARY KEY, phase TEXT);
                CREATE TABLE browser_handoffs (binding TEXT PRIMARY KEY, url TEXT,
                    message TEXT, expires REAL);
                CREATE TABLE active_turns (binding TEXT PRIMARY KEY, turn_id TEXT);
                CREATE TABLE status_inbox (binding TEXT PRIMARY KEY, turn_id TEXT);
                INSERT INTO receipts(binding,event) VALUES ('project-a','ci-event');
                INSERT INTO budgets VALUES ('project-a',42,3);
                INSERT INTO checkpoints VALUES ('project-a','awaiting_response');
                INSERT INTO browser_handoffs VALUES ('project-a','url','message',123);
                INSERT INTO active_turns VALUES ('project-a','turn-7');
                INSERT INTO status_inbox VALUES ('project-a','turn-7');
            """)

    def snapshot(self, path):
        with closing(sqlite3.connect(path)) as db, db:
            tables = ("receipts", "budgets", "checkpoints", "browser_handoffs",
                      "active_turns", "status_inbox")
            return {table: db.execute(f"SELECT * FROM {table}").fetchall()
                    for table in tables}

    def test_fresh_database_migrates_without_backup(self):
        self.assertTrue(QueueSchema(self.path).migrate())
        self.assertFalse(QueueSchema(self.path).migrate())
        with closing(sqlite3.connect(self.path)) as db, db:
            self.assertEqual(db.execute("SELECT version FROM queue_schema_meta").fetchone(), (1,))
            self.assertEqual(db.execute("SELECT count(*) FROM queue_items").fetchone(), (0,))

    def test_legacy_backup_upgrade_and_idempotency(self):
        self.seed_legacy()
        original = self.snapshot(self.path)
        self.assertTrue(QueueSchema(self.path).migrate(backup_to=self.backup))
        self.assertEqual(self.snapshot(self.path), original)
        self.assertEqual(self.snapshot(self.backup), original)
        with closing(sqlite3.connect(self.backup)) as db, db:
            self.assertNotIn("queue_items", QueueSchema._tables(db))
        self.assertFalse(QueueSchema(self.path).migrate())
        with closing(sqlite3.connect(self.path)) as db, db:
            self.assertEqual(db.execute("SELECT count(*) FROM receipts").fetchone(), (1,))
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone(), ("ok",))
        if os.name == "posix":
            self.assertEqual(stat.S_IMODE(self.backup.stat().st_mode) & 0o077, 0)

    def test_existing_schema_requires_backup(self):
        self.seed_legacy()
        with self.assertRaisesRegex(QueueMigrationError, "backup_to"):
            QueueSchema(self.path).migrate()
        with closing(sqlite3.connect(self.path)) as db, db:
            self.assertNotIn("queue_schema_meta", QueueSchema._tables(db))

    def test_backup_file_never_overwritten(self):
        self.seed_legacy()
        self.backup.write_text("keep-existing-backup", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            QueueSchema(self.path).migrate(backup_to=self.backup)
        self.assertEqual(self.backup.read_text(encoding="utf-8"), "keep-existing-backup")
        self.assertFalse(self.has_queue())

    def test_backup_same_path_rejected(self):
        self.seed_legacy()
        with self.assertRaises(ValueError):
            QueueSchema(self.path).migrate(backup_to=self.path)
        self.assertEqual(self.snapshot(self.path)["receipts"][0][0], "project-a")
        self.assertFalse(self.has_queue())

    def has_queue(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            return "queue_items" in QueueSchema._tables(db)

    def test_sql_error_rolls_back_all_queue_ddl(self):
        self.seed_legacy()
        original = self.snapshot(self.path)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE collision (x TEXT)")
            db.execute("CREATE INDEX queue_items_pending_idx ON collision(x)")
        with self.assertRaises(sqlite3.OperationalError):
            QueueSchema(self.path).migrate(backup_to=self.backup)
        self.assertEqual(self.snapshot(self.path), original)
        self.assertEqual(self.snapshot(self.backup), original)
        with closing(sqlite3.connect(self.path)) as db, db:
            self.assertNotIn("queue_schema_meta", QueueSchema._tables(db))
            self.assertNotIn("queue_items", QueueSchema._tables(db))
            self.assertNotIn("queue_settings", QueueSchema._tables(db))
            self.assertIn("queue_items_pending_idx", {
                row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='index'")})

    def test_unknown_newer_version_fails_closed(self):
        self.seed_legacy()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE queue_schema_meta (component TEXT, version INTEGER)")
            db.execute("INSERT INTO queue_schema_meta VALUES ('message_queue', 99)")
        with self.assertRaisesRegex(QueueMigrationError, "Unsupported"):
            QueueSchema(self.path).migrate(backup_to=self.backup)
        self.assertFalse(self.backup.exists())
        self.assertEqual(self.snapshot(self.path)["budgets"], [("project-a", 42, 3)])

    def test_index_prevents_two_live_turns_same_conversation(self):
        QueueSchema(self.path).migrate()
        with closing(sqlite3.connect(self.path)) as db, db:
            for item_id, binding in (("id-a", "project-a"), ("id-b", "project-b")):
                db.execute("INSERT INTO queue_items(item_id,binding,conversation_key,prompt,position) "
                           "VALUES (?,?,?,?,0)", (item_id, binding, "chat-1", "fixture"))
            db.execute("UPDATE queue_items SET state='reserved' WHERE item_id='id-a'")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE queue_items SET state='reserved' WHERE item_id='id-b'")
            db.execute("UPDATE queue_items SET state='send_uncertain' WHERE item_id='id-a'")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE queue_items SET state='submitted' WHERE item_id='id-b'")
            db.execute("UPDATE queue_items SET state='completed' WHERE item_id='id-a'")
            db.execute("UPDATE queue_items SET state='reserved' WHERE item_id='id-b'")

    def test_incomplete_versioned_schema_is_not_trusted(self):
        QueueSchema(self.path).migrate()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("DROP INDEX queue_items_one_inflight_idx")
        with self.assertRaisesRegex(QueueMigrationError, "indexes"):
            QueueSchema(self.path).migrate()

    def test_never_overwrites_existing_user_version(self):
        self.seed_legacy()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA user_version=73")
        QueueSchema(self.path).migrate(backup_to=self.backup)
        with closing(sqlite3.connect(self.path)) as db, db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (73,))
        with closing(sqlite3.connect(self.backup)) as db, db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone(), (73,))

    def test_schema_rejects_invalid_states_and_empty_prompt(self):
        QueueSchema(self.path).migrate()
        with closing(sqlite3.connect(self.path)) as db, db:
            for prompt, state in ((" ", "pending"), ("valid", "unknown")):
                with self.assertRaises(sqlite3.IntegrityError):
                    db.execute("""INSERT INTO queue_items
                        (item_id, binding, conversation_key, prompt, position, state)
                        VALUES ('invalid','project','chat',?,0,?)""", (prompt, state))
            self.assertEqual(db.execute("SELECT count(*) FROM queue_items").fetchone(), (0,))


if __name__ == "__main__":
    unittest.main()
