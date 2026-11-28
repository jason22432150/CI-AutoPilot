import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from ledger import Ledger
from autopilot import completed_key

class TestLedger(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "ledger.sqlite"
        self.cfg = dict(repo="Owner/Repo", branch="main", ids="2,1",
                        url="https://chatgpt.com/c/abc")
        self.key = ("sha", ((10, 1, "success"), (20, 1, "failure")))

    def test_persisted_and_normalized(self):
        self.assertTrue(Ledger(self.path).claim(self.cfg, self.key))
        other = {**self.cfg, "repo": "owner/repo", "ids": "1, 2",
                 "url": "https://chatgpt.com/g/g-123/c/abc"}
        self.assertTrue(Ledger(self.path).contains(other, self.key))
        self.assertFalse(Ledger(self.path).claim(other, self.key))

    def test_atomic_claim(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: Ledger(self.path).claim(self.cfg, self.key), range(8)))
        self.assertEqual(sum(results), 1)

    def test_new_event_and_conversation(self):
        db = Ledger(self.path)
        self.assertTrue(db.claim(self.cfg, self.key))
        self.assertTrue(db.claim(self.cfg, ("sha", ((10, 2, "success"),))))
        self.assertTrue(db.claim({**self.cfg, "url": "https://chatgpt.com/c/def"}, self.key))

    def test_revalidation(self):
        runs = [dict(workflow_id=1, id=10, head_sha="sha", status="completed",
                     conclusion="success")]
        self.assertIsNotNone(completed_key({1}, "sha", runs))
        self.assertIsNone(completed_key({1}, "new", runs))
        self.assertIsNone(completed_key({1, 2}, "sha", runs))
        runs[0]["status"] = "queued"
        self.assertIsNone(completed_key({1}, "sha", runs))
