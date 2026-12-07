"""M03-T02 isolated SQLite reservation fixtures."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

from message_queue import MessageQueue, MockGate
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


    def test_edit_delete_pending(self):
        a = self.queue.enqueue("a")
        b = self.queue.enqueue("b")
        self.queue.edit(a, "edited")
        self.queue.delete(b)
        self.assertEqual([(i.item_id, i.prompt) for i in self.other().items()],
                         [(a, "edited")])

    def test_reorder_persists_and_drives_fifo(self):
        a, b, c = [self.queue.enqueue(x) for x in ("a", "b", "c")]
        self.queue.reorder([c, a, b])
        self.assertEqual([i.item_id for i in self.other().items()], [c, a, b])
        self.assertEqual(self.other().reserve_next().item_id, c)

    def test_mutations_refuse_reserved_and_foreign_items(self):
        a, b = [self.queue.enqueue(x) for x in ("a", "b")]
        foreign = self.other(id="other")
        c = foreign.enqueue("c")
        self.queue.reserve_next()
        for item in (a, c, "missing"):
            with self.assertRaises(ValueError):
                self.queue.edit(item, "bad")
            with self.assertRaises(ValueError):
                self.queue.delete(item)
            with self.assertRaises(ValueError):
                self.queue.reorder([b, item])
        self.assertEqual([i.state for i in self.queue.items()], ["reserved", "pending"])
        self.assertEqual(foreign.items()[0].prompt, "c")

    def test_reorder_rejects_stale_and_duplicate_sets(self):
        a, b, c = [self.queue.enqueue(x) for x in ("a", "b", "c")]
        for order in ([b, a], [a, a, c], [a, b, "foreign"]):
            with self.assertRaises(ValueError):
                self.queue.reorder(order)
            self.assertEqual([i.item_id for i in self.queue.items()], [a, b, c])

    def test_reorder_leaves_reserved_position_unchanged(self):
        a, b, c = [self.queue.enqueue(x) for x in ("a", "b", "c")]
        self.queue.reserve_next()
        self.queue.reorder([c, b])
        self.assertEqual([i.item_id for i in self.other().items()], [a, c, b])
        self.assertEqual(self.queue.items()[0].state, "reserved")

    def test_invalid_edit_preserves_prompt(self):
        a = self.queue.enqueue("a")
        for prompt in (" ", None, "x" * 2001):
            with self.assertRaises(ValueError):
                self.queue.edit(a, prompt)
        self.assertEqual(self.queue.items()[0].prompt, "a")

    def test_edit_races_reservation(self):
        a = self.queue.enqueue("a")

        def edit():
            try:
                self.other().edit(a, "edited")
                return True
            except ValueError:
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            e = pool.submit(edit)
            r = pool.submit(self.other().reserve_next)
            edited, reserved = e.result(), r.result()
        self.assertEqual(reserved.prompt, "edited" if edited else "a")
        self.assertEqual(self.queue.items()[0].prompt, reserved.prompt)


    def test_priority_fifo(self):
        self.queue.enqueue("low", priority=-1)
        a = self.queue.enqueue("high", priority=2)
        self.queue.enqueue("tie", priority=2)
        self.assertEqual(self.other().reserve_next().item_id, a)

    def test_all_mock_conditions(self):
        for kind in ("safe_ready", "response_completed", "ci_success",
                     "ci_failure", "task_accepted", "human_confirmed"):
            with self.subTest(kind=kind):
                q = self.other(id=kind, url="https://chatgpt.com/c/" + kind.replace("_", "-"))
                a = q.enqueue("a", trigger_kind=kind, trigger_payload="event-1")
                self.assertIsNone(q.reserve_next())
                gate = MockGate(q.scope.binding, q.scope.conversation_key,
                                a, kind, "event-1", True, True)
                self.assertEqual(q.reserve_next(gate=gate).item_id, a)
                self.assertIsNone(q.reserve_next(gate=gate))

    def test_wrong_gate_does_not_skip_head(self):
        a = self.queue.enqueue("conditional", priority=5,
                               trigger_kind="ci_success", trigger_payload="sha-1")
        self.queue.enqueue("manual")
        scope = self.queue.scope
        for gate in (
            MockGate(scope.binding, scope.conversation_key, a, "ci_failure", "sha-1", True, True),
            MockGate(scope.binding, scope.conversation_key, a, "ci_success", "sha-2", True, True),
            MockGate(scope.binding, scope.conversation_key, "other", "ci_success", "sha-1", True, True),
            MockGate("other", scope.conversation_key, a, "ci_success", "sha-1", True, True),
            MockGate(scope.binding, "other", a, "ci_success", "sha-1", True, True),
            MockGate(scope.binding, scope.conversation_key, a, "ci_success", "sha-1", False, True),
            MockGate(scope.binding, scope.conversation_key, a, "ci_success", "sha-1", True, False),
        ):
            self.assertIsNone(self.queue.reserve_next(gate=gate))
        self.assertTrue(all(i.state == "pending" for i in self.queue.items()))

    def test_invalid_condition_inputs(self):
        for kwargs in (dict(priority=True), dict(priority=101),
                       dict(trigger_kind="unknown"),
                       dict(trigger_kind="ci_success"),
                       dict(trigger_payload="unexpected")):
            with self.assertRaises(ValueError):
                self.queue.enqueue("a", **kwargs)
        self.assertEqual(self.queue.items(), [])


    def test_pause_resume_persists_and_is_scoped(self):
        other = self.other(id="other", url="https://chatgpt.com/c/other")
        a = self.queue.enqueue("a")
        b = other.enqueue("b")
        self.queue.pause()
        self.assertTrue(self.other().is_paused())
        self.assertIsNone(self.other().reserve_next())
        self.assertEqual(other.reserve_next().item_id, b)
        self.other().resume()
        self.assertFalse(self.queue.is_paused())
        self.assertEqual(self.queue.reserve_next().item_id, a)

    def test_resume_requires_fresh_gate(self):
        a = self.queue.enqueue("a", trigger_kind="ci_success", trigger_payload="sha-1")
        scope = self.queue.scope
        gate = MockGate(scope.binding, scope.conversation_key, a,
                        "ci_success", "sha-1", True, True)
        self.queue.pause()
        self.assertIsNone(self.queue.reserve_next(gate=gate))
        self.queue.resume()
        self.assertIsNone(self.queue.reserve_next())
        self.assertEqual(self.queue.reserve_next(gate=gate).item_id, a)

    def test_cancel_pending_and_refuse_foreign_or_reserved(self):
        a, b = [self.queue.enqueue(x) for x in ("a", "b")]
        foreign = self.other(id="other").enqueue("foreign")
        self.queue.reserve_next()
        for item in (a, foreign, "missing"):
            with self.assertRaises(ValueError):
                self.queue.cancel(item)
        self.queue.cancel(b)
        with self.assertRaises(ValueError):
            self.queue.cancel(b)
        self.assertEqual([i.state for i in self.other().items()], ["reserved", "cancelled"])

    def test_clear_pending_preserves_evidence_and_other_scope(self):
        a, b, c = [self.queue.enqueue(x) for x in ("a", "b", "c")]
        other = self.other(id="other")
        other.enqueue("foreign")
        self.queue.reserve_next()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE queue_items SET state='send_uncertain' WHERE item_id=?", (a,))
        self.assertEqual(self.queue.clear_pending(), 2)
        self.assertEqual(self.other().clear_pending(), 0)
        self.queue.pause()
        self.queue.resume()
        self.assertEqual([i.state for i in self.queue.items()],
                         ["send_uncertain", "cancelled", "cancelled"])
        self.assertEqual(other.items()[0].state, "pending")
        self.assertIsNone(other.reserve_next())

    def test_cancel_races_reservation(self):
        a = self.queue.enqueue("a")

        def cancel():
            try:
                self.other().cancel(a)
                return True
            except ValueError:
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            c = pool.submit(cancel)
            r = pool.submit(self.other().reserve_next)
            cancelled, reserved = c.result(), r.result()
        self.assertEqual(reserved is None, cancelled)
        self.assertEqual(self.queue.items()[0].state,
                         "cancelled" if cancelled else "reserved")


    def test_restart_recovery_retains_conversation_lock(self):
        a = self.queue.enqueue("first")
        self.queue.enqueue("second")
        other = self.other(id="other")
        other.enqueue("foreign")
        self.queue.reserve_next()
        reopened = self.other()
        self.assertEqual(reopened.recover_interrupted(), 1)
        self.assertEqual(reopened.recover_interrupted(), 0)
        self.assertEqual([(i.item_id, i.state) for i in reopened.unresolved()],
                         [(a, "send_uncertain")])
        self.assertIsNone(reopened.reserve_next())
        self.assertIsNone(other.reserve_next())

    def test_timeout_never_releases_or_replays(self):
        a = self.queue.enqueue("first")
        b = self.queue.enqueue("second")
        self.queue.reserve_next()
        self.queue.mark_timeout(a)
        for item in (a, b, "missing"):
            with self.assertRaises(ValueError):
                self.queue.mark_timeout(item)
        self.queue.pause()
        self.queue.resume()
        self.assertIsNone(self.other().reserve_next())
        self.assertEqual([i.state for i in self.queue.items()],
                         ["send_uncertain", "pending"])

    def test_recovery_and_timeout_are_scoped(self):
        a = self.queue.enqueue("first")
        self.queue.reserve_next()
        other = self.other(id="other")
        self.assertEqual(other.recover_interrupted(), 0)
        with self.assertRaises(ValueError):
            other.mark_timeout(a)
        self.assertEqual(other.unresolved(), [])
        self.assertEqual(self.queue.unresolved()[0].state, "reserved")

    def test_recovery_preserves_confirmed_and_terminal_states(self):
        for state in ("submitted", "awaiting_response", "completed", "cancelled", "blocked"):
            with self.subTest(state=state):
                q = self.other(id=state, url="https://chatgpt.com/c/" + state.replace("_", "-"))
                a = q.enqueue("first")
                with closing(sqlite3.connect(self.path)) as db, db:
                    db.execute("UPDATE queue_items SET state=? WHERE item_id=?", (state, a))
                self.assertEqual(q.recover_interrupted(), 0)
                with self.assertRaises(ValueError):
                    q.mark_timeout(a)
                self.assertEqual(q.items()[0].state, state)

    def test_recovery_races_timeout_without_unlocking(self):
        a = self.queue.enqueue("first")
        self.queue.reserve_next()

        def timeout():
            try:
                self.other().mark_timeout(a)
                return 1
            except ValueError:
                return 0

        with ThreadPoolExecutor(max_workers=2) as pool:
            t = pool.submit(timeout)
            r = pool.submit(self.other().recover_interrupted)
            self.assertEqual(t.result() + r.result(), 1)
        self.assertEqual(self.other().unresolved()[0].state, "send_uncertain")
        self.assertIsNone(self.other().reserve_next())


if __name__ == "__main__":
    unittest.main()
