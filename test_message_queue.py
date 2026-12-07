"""M03-T02 isolated SQLite reservation fixtures."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from message_queue import MessageQueue
from queue_schema import QueueSchema, QueueMigrationError


class TestMessageQueue(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "queue.sqlite"
        QueueSchema(self.path).migrate()
        self.cfg = dict(id="project-a", repo="Owner/Repo", branch="main",
                        ids="2,1", url="https://chatgpt.com/c/ABC")
        self.queue = MessageQueue(self.path, self.cfg)

    def other(self, **changes):
        return MessageQueue(self.path, {**self.cfg, **changes})

    def test_fifo_and_persistence(self):
        first = self.queue.enqueue("first")
        second = self.queue.enqueue("second")
        self.assertEqual([x.item_id for x in self.other().items()], [first, second])
        self.assertEqual(self.queue.reserve_next().item_id, first)
        self.assertIsNone(self.other().reserve_next())
        self.assertEqual([x.state for x in self.other().items()], ["reserved", "pending"])

    def test_same_binding_different_project_isolated_but_same_chat_locked(self):
        other = self.other(id="project-b", url="https://chatgpt.com/g/g-1/c/abc/?x=1#y")
        a = self.queue.enqueue("a")
        b = other.enqueue("b")
        self.assertEqual([x.item_id for x in other.items()], [b])
        self.assertEqual(self.queue.reserve_next().item_id, a)
        self.assertIsNone(other.reserve_next())

    def test_independent_conversations(self):
        other = self.other(id="project-b", repo="owner/other",
                           url="https://chatgpt.com/c/def")
        a, b = self.queue.enqueue("a"), other.enqueue("b")
        self.assertEqual(self.queue.reserve_next().item_id, a)
        self.assertEqual(other.reserve_next().item_id, b)

    def test_normalized_binding(self):
        self.queue.enqueue("a")
        alias = self.other(repo="owner/repo", ids="1, 2",
                           url="https://chatgpt.com/g/g-1/c/abc/")
        self.assertEqual(alias.items(), self.queue.items())

    def test_changed_binding_not_reused(self):
        self.queue.enqueue("a")
        for change in (dict(branch="dev"), dict(ids="3"), dict(repo="owner/other"),
                       dict(url="https://chatgpt.com/c/other")):
            self.assertEqual(self.other(**change).items(), [])

    def test_concurrent_reservation_same_scope(self):
        for _ in range(8):
            self.queue.enqueue("a")
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: self.other().reserve_next(), range(8)))
        self.assertEqual(sum(x is not None for x in results), 1)

    def test_concurrent_reservation_same_chat_across_projects(self):
        configs = [{**self.cfg, "id": f"p-{i}"} for i in range(8)]
        for cfg in configs:
            MessageQueue(self.path, cfg).enqueue("a")
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda cfg: MessageQueue(self.path, cfg).reserve_next(),
                                    configs))
        self.assertEqual(sum(x is not None for x in results), 1)

    def test_paused_and_uncertain_are_not_replayed(self):
        item = self.queue.enqueue("a")
        self.queue.enqueue("b")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT INTO queue_settings VALUES (?,1)", (self.queue.scope.binding,))
        self.assertIsNone(self.queue.reserve_next())
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE queue_settings SET paused=0")
        self.assertEqual(self.queue.reserve_next().item_id, item)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE queue_items SET state='send_uncertain' WHERE item_id=?", (item,))
        self.assertIsNone(self.other().reserve_next())

    def test_blocked_and_conditional_head_prevent_reservation(self):
        item = self.queue.enqueue("a")
        self.queue.enqueue("b")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE queue_items SET trigger_kind='ci_success' WHERE item_id=?", (item,))
        self.assertIsNone(self.queue.reserve_next())
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE queue_items SET state='blocked' WHERE item_id=?", (item,))
        self.assertIsNone(self.queue.reserve_next())

    def test_invalid_inputs(self):
        for url in ("https://evil.com/c/abc", "https://chatgpt.com/", "https://chatgpt.com/c/a/b"):
            with self.assertRaises(ValueError):
                self.other(url=url)
        for prompt in (" ", None, "x" * 2001):
            with self.assertRaises(ValueError):
                self.queue.enqueue(prompt)
        with self.assertRaises(ValueError):
            self.other(id="")

    def test_no_implicit_migration_or_creation(self):
        missing = self.path.with_name("missing.sqlite")
        with self.assertRaises(sqlite3.OperationalError):
            MessageQueue(missing, self.cfg).items()
        self.assertFalse(missing.exists())
        with closing(sqlite3.connect(missing)):
            pass
        with self.assertRaises(QueueMigrationError):
            MessageQueue(missing, self.cfg).items()

    def test_queue_leaves_legacy_data_unchanged(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE receipts (event TEXT)")
            db.execute("INSERT INTO receipts VALUES ('keep')")
        self.queue.enqueue("a")
        self.queue.reserve_next()
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT event FROM receipts").fetchall(), [("keep",)])


if __name__ == "__main__":
    unittest.main()
