import tempfile
import unittest
from pathlib import Path
from ledger import Ledger
from projects import new_project

class TestHistory(unittest.TestCase):
    def test_history_is_local_scoped_and_limited(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Ledger(Path(directory) / "ledger.sqlite")
            cfg = new_project(dict(repo="a/b", ids="1", url="https://chatgpt.com/c/abc"))
            other = {**cfg, "branch": "dev"}
            a = ("sha1", ((1, 1, "failure"),))
            b = ("sha2", ((2, 2, "success"),))
            self.assertEqual(db.history(cfg), [])
            self.assertTrue(db.claim_guarded(cfg, a)[0])
            self.assertTrue(db.claim_guarded(cfg, b)[0])
            self.assertFalse(db.claim_guarded(cfg, b)[0])
            self.assertTrue(db.claim_guarded(other, a)[0])
            records = db.history(cfg)
            self.assertEqual(len(records), 2)
            self.assertEqual(records[0][0], ["sha2", [[2, 2, "success"]]])
            self.assertTrue(records[0][1])
            self.assertEqual(len(db.history(cfg, 1)), 1)
            self.assertEqual(len(db.history(other)), 1)
            for limit in (0, 1001, "1"):
                with self.assertRaises(ValueError):
                    db.history(cfg, limit)
