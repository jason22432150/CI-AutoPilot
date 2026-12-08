import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from unittest.mock import patch
from ai_ci import CIExpectation, CIObservation
from ai_ci_success import CompletedCheck, TaskAcceptance
from ai_ci_repair import ReviewAttestation, RepairProposal
from ai_ci_repair_fence import RepairFence
from ai_ci_diff import DiffEvidence, ChangedFile
from ai_ci_repair_flow import assess_repair

class TestRepairFlow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"fixture.db"
        self.fence = RepairFence(self.path)
        self.e = CIExpectation.from_config(
            dict(id="p",repo="Owner/Repo",branch="main",ids="1",
                 url="https://chatgpt.com/c/abc"),"turn-1","a"*40,"push")
        self.o = CIObservation(self.e.scope,"owner/repo","main","a"*40,1,"push",123,4,1)
        self.failed = CompletedCheck(self.o,"completed","failure")
        self.att = ReviewAttestation(self.o,((5,3),),"test",("timing.py",),True)
        self.p = RepairProposal("proposal_requires_explicit_authorization",("timing.py",))
        self.diff = DiffEvidence("owner/repo","main","a"*40,"b"*40,
                                 ("a"*40,),(ChangedFile("timing.py","modified"),),True)
        self.checks = (CompletedCheck(replace(self.o,sha="b"*40,run_id=124,run_number=5),
                                      "completed","success"),)
        self.accept = TaskAcceptance(self.e.scope,"b"*40,True)
    def approve(self):
        self.assertTrue(self.fence.approve(self.e,self.failed,self.p,confirmed=True))
    def assess(self, *, diff=None, proposal=None, checks=None, error=None):
        with patch("ai_ci_repair_flow.propose_repair",return_value=proposal or self.p), \
             patch("ai_ci_repair_flow.collect_diff",return_value=diff or self.diff,side_effect=error):
            return assess_repair(None,self.fence,(self.e,),self.failed,self.att,"b"*40",
                                 self.checks if checks is None else checks,self.accept)
    def test_once_across_restart(self):
        self.approve()
        result=self.assess()
        self.assertTrue(result.candidate)
        self.assertFalse(result.automatic_fix_allowed)
        self.fence=RepairFence(self.path)
        self.assertFalse(self.assess().candidate)
    def test_missing_approval(self):
        self.assertEqual(self.assess().reason,"fixture_approval_unavailable")
    def test_wrong_scope_preserves_marker(self):
        self.approve()
        diff=replace(self.diff,files=(ChangedFile("test_timing.py","modified"),))
        self.assertFalse(self.assess(diff=diff).candidate)
        self.assertTrue(self.assess().candidate)
    def test_failed_new_ci_preserves_marker(self):
        self.approve()
        self.assertFalse(self.assess(checks=(replace(self.checks[0],conclusion="failure"),)).candidate)
        self.assertTrue(self.assess().candidate)
    def test_api_error_preserves_marker(self):
        self.approve()
        self.assertEqual(self.assess(error=RuntimeError("secret")).reason,"evidence_unavailable")
        self.assertTrue(self.assess().candidate)
    def test_review_required(self):
        self.approve()
        self.assertEqual(self.assess(proposal=RepairProposal("review_required")).reason,"review_required")
        self.assertTrue(self.assess().candidate)
    def test_revoked(self):
        self.approve()
        self.assertTrue(self.fence.revoke(self.e,self.failed,self.p))
        self.assertFalse(self.assess().candidate)
