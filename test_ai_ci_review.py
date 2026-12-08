import unittest
from dataclasses import replace
from unittest.mock import patch
from ai_ci import CIExpectation, CIObservation
from ai_ci_success import CompletedCheck
from ai_ci_step_logs import StepLogReceipt
from ai_ci_log_hints import LogHints
from ai_ci_review import prepare_failure_review

class TestReview(unittest.TestCase):
    def setUp(self):
        cfg = dict(id="p", repo="Owner/Repo", branch="main", ids="1",
                   url="https://chatgpt.com/c/abc")
        self.expected = CIExpectation.from_config(cfg,"turn-1","a"*40,"push")
        self.check = CompletedCheck(CIObservation(self.expected.scope,"owner/repo",
            "main","a"*40,1,"push",123,4,2),"completed","failure")
        self.receipt = StepLogReceipt(5,3,123,2,LogHints(("test",)))
    def review(self, receipts, snapshots=None, error=None):
        with patch("ai_ci_review.collect_failed_steps",side_effect=snapshots or [((5,3),),((5,3),)]), \
             patch("ai_ci_review.collect_step_log_receipts",return_value=receipts,side_effect=error):
            return prepare_failure_review(None,self.expected,self.check)
    def test_manual_only(self):
        r=self.review((self.receipt,))
        self.assertEqual(r.reason,"manual_root_cause_review")
        self.assertEqual(r.failed_steps,((5,3),))
        self.assertFalse(r.root_cause_verified)
        self.assertFalse(r.automatic_fix_allowed)
    def test_wrong_attempt(self):
        self.assertEqual(self.review((replace(self.receipt,attempt=1),)).reason,"invalid_evidence")
    def test_duplicate(self):
        self.assertEqual(self.review((self.receipt,self.receipt)).reason,"invalid_evidence")
    def test_missing(self):
        self.assertEqual(self.review(()).reason,"incomplete_or_changed_evidence")
    def test_changed(self):
        self.assertEqual(self.review((self.receipt,),[((5,3),),((5,4),)]).reason,"incomplete_or_changed_evidence")
    def test_unavailable(self):
        self.assertEqual(self.review((),error=RuntimeError("secret")).reason,"evidence_unavailable")
    def test_unknown(self):
        self.assertEqual(self.review((replace(self.receipt,hints=LogHints(())),)).reason,"unclassified_failure")
    def test_forged_authorization(self):
        r=replace(self.receipt,hints=LogHints(("test",),automatic_fix_allowed=True))
        self.assertEqual(self.review((r,)).reason,"invalid_evidence")
    def test_unknown_category(self):
        r=replace(self.receipt,hints=LogHints(("secret",)))
        self.assertEqual(self.review((r,)).reason,"invalid_evidence")
