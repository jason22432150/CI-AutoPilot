import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from ledger import Ledger
from native_host import take_handoff, ProtocolError
from projects import new_project


class TestBrowserHandoff(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "ledger.sqlite"
        self.db = Ledger(self.path)
        self.cfg = new_project(dict(repo="a/b", ids="1", url="https://chatgpt.com/c/abc"))
        self.key = ("sha", ((10, 1, "success"),))
        self.request = {"version": 2, "type": "take_handoff", "id": "a"*32,
                        "url": self.cfg["url"]}

    def test_claim_and_take_once(self):
        self.assertTrue(self.db.claim_guarded(self.cfg, self.key, browser_handoff=True)[0])
        self.assertTrue(self.db.contains(self.cfg, self.key))
        self.assertEqual(self.db.load_checkpoint(self.cfg), "awaiting_response")
        self.assertIsNone(take_handoff(self.path, {**self.request, "url":"https://chatgpt.com/c/other"})["handoff"])
        with ThreadPoolExecutor(max_workers=4) as pool:
            replies = list(pool.map(lambda _: take_handoff(self.path, self.request)["handoff"], range(8)))
        self.assertEqual(sum(reply is not None for reply in replies), 1)
        taken = next(reply for reply in replies if reply is not None)
        self.assertEqual(taken["url"], self.cfg["url"])
        self.assertEqual(taken["message"], self.cfg["message"])
        self.assertRegex(taken["turn_id"], r"^[0-9a-f]{32}$")
        self.assertFalse(self.db.claim_guarded(self.cfg,self.key,browser_handoff=True)[0])

    def test_legacy_request_cannot_consume_pending_handoff(self):
        self.assertTrue(self.db.claim_guarded(self.cfg,self.key,browser_handoff=True)[0])
        for version in (1, 3, True):
            with self.subTest(version=version), self.assertRaises(ProtocolError):
                take_handoff(self.path, {**self.request, "version": version})
        self.assertIsNotNone(take_handoff(self.path,self.request)["handoff"])
        self.assertIsNone(take_handoff(self.path,self.request)["handoff"])

    def test_stop_and_wait_ci_revoke(self):
        self.assertTrue(self.db.claim_guarded(self.cfg,self.key,browser_handoff=True)[0])
        self.db.checkpoint(self.cfg,"stopped")
        self.assertIsNone(take_handoff(self.path,self.request)["handoff"])
        self.assertTrue(self.db.claim_guarded(self.cfg,("next",((11,1,"success"),)),browser_handoff=True)[0])
        self.assertTrue(self.db.resume_wait_ci(self.cfg))
        self.assertIsNone(take_handoff(self.path,self.request)["handoff"])

    def test_expiry_and_invalid_target(self):
        self.assertIsNone(take_handoff(self.path,self.request)["handoff"])
        self.assertFalse(self.path.exists())
        self.assertTrue(self.db.claim_guarded(self.cfg,self.key,browser_handoff=True)[0])
        db=self.db.connect()
        try:
            with db:
                db.execute("UPDATE browser_handoffs SET expires=0")
        finally:
            db.close()
        self.assertIsNone(take_handoff(self.path,self.request)["handoff"])
        with self.assertRaises(ProtocolError):
            take_handoff(self.path,{**self.request,"url":"https://evil.example/c/abc"})
        self.assertTrue(self.db.contains(self.cfg,self.key))

    def test_unapproved_manual_route_has_no_browser_handoff(self):
        self.assertTrue(self.db.claim_guarded(self.cfg,self.key)[0])
        self.assertIsNone(take_handoff(self.path,self.request)["handoff"])
