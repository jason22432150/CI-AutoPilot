import unittest
from unittest.mock import Mock, patch
from ai_ci_diagnostic import diagnostic_summary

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
        with patch("ai_ci_diagnostic.collect_failed_steps",return_value=((5,6),)):
            result=diagnostic_summary(self.client,self.cfg,self.key())
        self.assertIn("CI #4",result)
        self.assertIn("Job 5 / Step 6",result)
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
        with patch("ai_ci_diagnostic.collect_failed_steps",return_value=((5,6),)):
            with self.assertRaises(ValueError):
                diagnostic_summary(self.client,self.cfg,self.key())
