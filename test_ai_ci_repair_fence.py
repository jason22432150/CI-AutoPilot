from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import sqlite3
from ai_ci import CIExpectation, CIObservation
from ai_ci_success import CompletedCheck
from ai_ci_repair import RepairProposal
from ai_ci_repair_fence import RepairFence

class TestRepairFence(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"fixture.db"
        self.store=RepairFence(self.path)
        cfg=dict(id="p",repo="Owner/Repo",branch="main",ids="1",url="https://chatgpt.com/c/abc")
        self.e=CIExpectation.from_config(cfg,"turn-1","a"*40,"push")
        self.c=CompletedCheck(CIObservation(self.e.scope,"owner/repo","main","a"*40,1,"push",123,4,2),"completed","failure")
        self.p=RepairProposal("proposal_requires_explicit_authorization",("timing.py",))
    def approve(self):
        return self.store.approve(self.e,self.c,self.p,confirmed=True)
    def test_restart_no_replay(self):
        self.assertTrue(self.approve())
        other=RepairFence(self.path)
        self.assertTrue(other.consume(self.e,self.c,self.p))
        self.assertFalse(self.store.consume(self.e,self.c,self.p))
        self.assertFalse(self.approve())
    def test_explicit_confirmation(self):
        self.assertFalse(self.store.approve(self.e,self.c,self.p,confirmed=1))
    def test_revocation(self):
        self.assertTrue(self.approve())
        self.assertTrue(self.store.revoke(self.e,self.c,self.p))
        self.assertFalse(self.store.consume(self.e,self.c,self.p))
        self.assertFalse(self.approve())
    def test_expiry(self):
        with patch("ai_ci_repair_fence.time.time",return_value=100):
            self.assertTrue(self.store.approve(self.e,self.c,self.p,confirmed=True,ttl=5))
        with patch("ai_ci_repair_fence.time.time",return_value=105):
            self.assertFalse(self.store.consume(self.e,self.c,self.p))
        self.assertFalse(self.approve())
    def test_changed_scope(self):
        self.assertTrue(self.approve())
        p=replace(self.p,paths=("notifications.py",))
        self.assertFalse(self.store.consume(self.e,self.c,p))
        self.assertFalse(self.store.approve(self.e,self.c,p,confirmed=True))
    def test_concurrent_consume(self):
        self.assertTrue(self.approve())
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _: RepairFence(self.path).consume(self.e,self.c,self.p),range(2)))
        self.assertEqual(sum(results),1)
    def test_foreign_db(self):
        path=Path(self.tmp.name)/"foreign.db"
        with closing(sqlite3.connect(path)) as db:
            with db:
                db.execute("CREATE TABLE unrelated (id INTEGER)")
        with self.assertRaises(ValueError):
            RepairFence(path)
        # Verify that both the fixture creator and rejected store released the file.
        path.unlink()
        self.assertFalse(path.exists())
    def test_cross_turn_duplicate(self):
        self.assertTrue(self.approve())
        scope=replace(self.e.scope,turn_id="turn-2")
        e=replace(self.e,scope=scope)
        c=replace(self.c,observation=replace(self.c.observation,scope=scope))
        self.assertFalse(self.store.approve(e,c,self.p,confirmed=True))
