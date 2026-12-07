import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from ai_events import TurnScope, Observation, Source, EventKind
from ai_faults import FaultKind
from ai_turn_store import DurableTurns


class TestDurableTurns(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "fixture.sqlite"
        self.store = DurableTurns(self.path)
        self.a = TurnScope("a", "chat-a", "turn-1")
        self.b = TurnScope("b", "chat-b", "turn-1")

    def complete(self, handle, scope):
        self.assertTrue(handle.observe(Observation(scope, "sent", Source.ADAPTER,
                                                   EventKind.SUBMISSION_CONFIRMED), 1))
        self.assertTrue(handle.observe(Observation(scope, "done", Source.ADAPTER,
                                                   EventKind.RESPONSE_COMPLETE, True, True), 2))

    def test_parallel_conversations_and_foreign_events(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = list(pool.map(self.store.begin, (self.a, self.b)))
        self.assertIsNotNone(a)
        self.assertIsNotNone(b)
        self.assertFalse(a.observe(Observation(self.b, "foreign", Source.ADAPTER,
                                               EventKind.SUBMISSION_CONFIRMED), 1))
        self.complete(a, self.a)
        self.complete(b, self.b)
        self.assertIsNone(a.consume(self.b, "done", "[AUTO:CONTINUE]"))
        self.assertEqual(a.consume(self.a, "done", "[AUTO:CONTINUE]"), "CONTINUE")
        self.assertEqual(b.consume(self.b, "done", "[AUTO:CONTINUE]"), "CONTINUE")

    def test_concurrent_reservations_same_conversation(self):
        scopes = [TurnScope(str(i), "shared", str(i)) for i in range(12)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda s: DurableTurns(self.path).begin(s), scopes))
        self.assertEqual(sum(r is not None for r in results), 1)

    def test_restart_fences_unfinished_and_faulted(self):
        a = self.store.begin(self.a)
        b = self.store.begin(self.b)
        self.assertTrue(b.report_fault(self.b, FaultKind.NETWORK))
        reopened = DurableTurns(self.path)
        self.assertEqual(reopened.state(self.a), "reserved")
        self.assertEqual(reopened.state(self.b), "blocked")
        for scope in (self.a, self.b):
            self.assertIsNone(reopened.begin(scope))
            self.assertIsNone(reopened.begin(TurnScope(scope.binding_id, scope.conversation_id, "new")))

    def test_consumed_turn_cannot_replay_after_restart(self):
        a = self.store.begin(self.a)
        self.complete(a, self.a)
        self.assertEqual(a.consume(self.a, "done", "[AUTO:CONTINUE]"), "CONTINUE")
        reopened = DurableTurns(self.path)
        self.assertIsNone(reopened.begin(self.a))
        new = TurnScope("a", "chat-a", "turn-2")
        handle = reopened.begin(new)
        self.assertIsNotNone(handle)
        self.assertFalse(handle.observe(Observation(self.a, "late", Source.ADAPTER,
                                                     EventKind.RESPONSE_COMPLETE, True, True), 3))

    def test_stop_races_consumption(self):
        a = self.store.begin(self.a)
        self.complete(a, self.a)
        with ThreadPoolExecutor(max_workers=2) as pool:
            stop = pool.submit(a.stop, self.a)
            consume = pool.submit(a.consume, self.a, "done", "[AUTO:CONTINUE]")
            stopped, marker = stop.result(), consume.result()
        self.assertNotEqual(stopped, marker is not None)
        self.assertIn(self.store.state(self.a), ("stopped", "consumed"))

    def test_terminal_marker_remains_fenced(self):
        a = self.store.begin(self.a)
        self.complete(a, self.a)
        self.assertEqual(a.consume(self.a, "done", "[AUTO:BLOCKED]"), "BLOCKED")
        self.assertIsNone(DurableTurns(self.path).begin(TurnScope("a", "chat-a", "next")))

    def test_foreign_database_not_modified(self):
        import sqlite3
        from contextlib import closing
        path = Path(self.tmp.name) / "legacy.sqlite"
        with closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE legacy (value TEXT)")
            db.commit()
        with self.assertRaises(ValueError):
            DurableTurns(path)
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(),
                             [("legacy",)])
