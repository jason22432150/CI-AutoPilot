import unittest
from dataclasses import replace
from unittest.mock import patch
from ai_ci import CIExpectation, CIObservation
from ai_ci_success import CompletedCheck
from ai_ci_review import ReviewCandidate
from ai_ci_repair import ReviewAttestation, propose_repair

class TestRepairProposal(unittest.TestCase):
    def setUp(self):
        cfg = dict(id="p",repo="Owner/Repo",branch="main",ids="1",
                   url="https://chatgpt.com/c/abc")
        self.expected = CIExpectation.from_config(cfg,"turn-1","a"*40,"push")
        obs = CIObservation(self.expected.scope,"owner/repo","main","a"*40,1,"push",123,4,2)
        self.check = CompletedCheck(obs,"completed","failure")
        self.attestation = ReviewAttestation(obs,((5,3),),"test",("timing.py",),True)
    def proposal(self, attestation=None, review=None, check=None):
        with patch("ai_ci_repair.prepare_failure_review",return_value=review or
                   ReviewCandidate("manual_root_cause_review",((5,3),),("test",))):
            return propose_repair(None,self.expected,check or self.check,attestation or self.attestation)
    def test_proposal_never_authorizes(self):
        r=self.proposal()
        self.assertEqual(r.reason,"proposal_requires_explicit_authorization")
        self.assertEqual(r.paths,("timing.py",))
        self.assertFalse(r.root_cause_verified)
        self.assertFalse(r.automatic_fix_allowed)
    def test_wrong_attempt(self):
        a=replace(self.attestation,observation=replace(self.check.observation,attempt=1))
        self.assertEqual(self.proposal(a).reason,"review_required")
    def test_review_required(self):
        self.assertEqual(self.proposal(replace(self.attestation,independently_reviewed=False)).reason,"review_required")
    def test_specialist_categories(self):
        for category in ("security","dependency","infrastructure"):
            self.assertEqual(self.proposal(replace(self.attestation,category=category)).reason,"manual_specialist_review")
    def test_scope(self):
        for path in ("test_timing.py",".github/workflows/ci.yml","../timing.py","requirements.txt","github_tls.py","ai_ci_review.py"):
            self.assertEqual(self.proposal(replace(self.attestation,paths=(path,))).reason,"scope_requires_review")
    def test_ambiguous_categories(self):
        self.assertEqual(self.proposal(review=ReviewCandidate("manual_root_cause_review",((5,3),),("compile","test"))).reason,"evidence_requires_review")
    def test_changed_steps(self):
        self.assertEqual(self.proposal(review=ReviewCandidate("manual_root_cause_review",((5,4),),("test",))).reason,"evidence_requires_review")
    def test_success_rejected(self):
        self.assertEqual(self.proposal(check=replace(self.check,conclusion="success")).reason,"unmatched_failure")
