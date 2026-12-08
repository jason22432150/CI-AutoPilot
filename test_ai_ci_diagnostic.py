import unittest
from unittest.mock import Mock, patch
from ai_ci_diagnostic import diagnostic_summary, manual_review
from ai_ci_repair import RepairProposal
from ai_ci_review import ReviewCandidate

class TestDiagnostic(unittest.TestCase):
    def setUp(self):
        self.cfg=dict(id="p",repo="owner/repo",branch="main",ids="1",url="https://chatgpt.com/c/abc")
        self.sha="a"*40
        self.run=dict(id=123,run_number=4,run_attempt=1,head_sha=self.sha,head_branch="main",
                      workflow_id=1,event="push",status="completed",conclusion="failure",
                      repository={"full_name":"owner/repo"})
        self.client=Mock()
        self.client.snapshot.return_value=(self.sha,[self.run])
    def key(self):
        return self.sha,((123,1,self.run["conclusion"]),)
    def test_failure(self):
        with patch("ai_ci_diagnostic.collect_failed_steps",return_value=((5,6),)), patch("ai_ci_diagnostic.prepare_failure_review",return_value=ReviewCandidate("manual_root_cause_review",((5,6),),("compile",))):
            result=diagnostic_summary(self.client,self.cfg,self.key())
        self.assertIn("CI #4",result)
        self.assertIn("Job 5 / Step 6",result)
        self.assertIn("編譯／語法",result)
    def test_cancelled(self):
        self.run["conclusion"]="cancelled"
        with patch("ai_ci_diagnostic.collect_failed_steps") as steps:
            self.assertIn("cancelled",diagnostic_summary(self.client,self.cfg,self.key()))
            steps.assert_not_called()
    def test_stale(self):
        with self.assertRaises(ValueError):
            diagnostic_summary(self.client,self.cfg,("b"*40,self.key()[1]))
    def test_changed(self):
        self.client.snapshot.side_effect=[(self.sha,[self.run]),("b"*40,[])]
        with patch("ai_ci_diagnostic.collect_failed_steps",return_value=((5,6),)), patch("ai_ci_diagnostic.prepare_failure_review",return_value=ReviewCandidate("evidence_unavailable")):
            with self.assertRaises(ValueError):
                diagnostic_summary(self.client,self.cfg,self.key())

    def test_unavailable_log_preserves_metadata(self):
        with patch("ai_ci_diagnostic.collect_failed_steps",return_value=((5,6),)), patch("ai_ci_diagnostic.prepare_failure_review",return_value=ReviewCandidate("evidence_unavailable")):
            result=diagnostic_summary(self.client,self.cfg,self.key())
        self.assertIn("Job 5 / Step 6",result)
        self.assertIn("日誌證據不足",result)
    def test_reject_untrusted_categories(self):
        with patch("ai_ci_diagnostic.collect_failed_steps",return_value=((5,6),)), patch("ai_ci_diagnostic.prepare_failure_review",return_value=ReviewCandidate("manual_root_cause_review",((5,6),),("secret raw log",))):
            result=diagnostic_summary(self.client,self.cfg,self.key())
        self.assertNotIn("secret raw log",result)
        self.assertIn("日誌證據不足",result)
    def test_one_log_review_per_diagnostic(self):
        second=dict(self.run,id=124,run_number=5)
        self.client.snapshot.return_value=(self.sha,[self.run,second])
        key=(self.sha,((123,1,"failure"),(124,1,"failure")))
        with patch("ai_ci_diagnostic.collect_failed_steps",return_value=((5,6),)), patch("ai_ci_diagnostic.prepare_failure_review",return_value=ReviewCandidate("unclassified_failure",((5,6),))) as review:
            result=diagnostic_summary(self.client,self.cfg,key)
        review.assert_called_once()
        self.assertIn("其他失敗 Run",result)

    def test_manual_review_candidate(self):
        self.client.get.side_effect=[{"sha":self.sha,"tree":{"sha":"c"*40}}, {"sha":"c"*40,"truncated":False,"tree":[{"path":"timing.py","mode":"100644","type":"blob","sha":"d"*40}]}]
        with patch("ai_ci_diagnostic.collect_failed_steps",return_value=((5,6),)), patch("ai_ci_diagnostic.propose_repair",return_value=RepairProposal("proposal_requires_explicit_authorization",("timing.py",))):
            result=manual_review(self.client,self.cfg,self.key(),123,"compile",("timing.py",))
        self.assertTrue(result.candidate)
        self.assertIn("尚未授權",result.summary)
        self.assertEqual(result.blobs,(("timing.py","d"*40),))
        self.assertEqual(self.client.get.call_count,2)
    def test_manual_review_protected_path(self):
        with self.assertRaises(ValueError):
            manual_review(self.client,self.cfg,self.key(),123,"compile",("test_timing.py",))
        self.client.snapshot.assert_not_called()
    def test_manual_review_missing_evidence(self):
        with patch("ai_ci_diagnostic.collect_failed_steps",return_value=((5,6),)), patch("ai_ci_diagnostic.propose_repair",return_value=RepairProposal("evidence_requires_review")):
            result=manual_review(self.client,self.cfg,self.key(),123,"compile",("timing.py",))
        self.assertFalse(result.candidate)
        self.client.get.assert_not_called()
    def test_manual_review_stale(self):
        with self.assertRaises(ValueError):
            manual_review(self.client,self.cfg,("b"*40,self.key()[1]),123,"compile",("timing.py",))

    def test_manual_review_rejects_nonregular_or_truncated_tree(self):
        for mode, truncated in (("120000",False),("160000",False),("100755",False),("100644",True)):
            with self.subTest(mode=mode,truncated=truncated):
                self.client.get.side_effect=[{"sha":self.sha,"tree":{"sha":"c"*40}},
                    {"sha":"c"*40,"truncated":truncated,"tree":[{"path":"timing.py","mode":mode,"type":"blob","sha":"d"*40}]}]
                with patch("ai_ci_diagnostic.collect_failed_steps",return_value=((5,6),)), patch("ai_ci_diagnostic.propose_repair",return_value=RepairProposal("proposal_requires_explicit_authorization",("timing.py",))):
                    with self.assertRaises(ValueError):
                        manual_review(self.client,self.cfg,self.key(),123,"compile",("timing.py",))
