import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from ai_ci import CIExpectation, CIObservation
from ai_ci_diagnostic import ManualReview
from ai_ci_review_history import ReviewHistory

class TestReviewHistory(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"history.sqlite3"
        self.cfg=dict(id="p",repo="owner/repo",branch="main",ids="1",url="https://chatgpt.com/c/abc")
        e=CIExpectation.from_config(self.cfg,"manual-review","a"*40,"push")
        o=CIObservation(e.scope,e.repository,e.branch,e.sha,1,"push",123,4,1)
        self.key=(e.sha,((123,1,"failure"),))
        self.review=ManualReview("candidate",("timing.py",),True,(("timing.py","b"*40),),o,"compile",((5,6),))
    def test_restart_duplicate(self):
        self.assertTrue(ReviewHistory(self.path).record(self.cfg,self.key,self.review))
        self.assertFalse(ReviewHistory(self.path).record(self.cfg,self.key,self.review))
    def test_wrong_binding(self):
        with self.assertRaises(ValueError):
            ReviewHistory(self.path).record(dict(self.cfg,url="https://chatgpt.com/c/other"),self.key,self.review)
    def test_not_candidate(self):
        with self.assertRaises(ValueError):
            ReviewHistory(self.path).record(self.cfg,self.key,replace(self.review,candidate=False))
    def test_wrong_blob(self):
        with self.assertRaises(ValueError):
            ReviewHistory(self.path).record(self.cfg,self.key,replace(self.review,blobs=(("timing.py","bad"),)))
