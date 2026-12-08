import unittest
from types import SimpleNamespace
from unittest.mock import patch
from ai_ci_step_logs import collect_step_log_receipts
from ai_ci_log_hints import LogHints
from ai_ci_logs import _read_log
from test_ai_ci_logs import Opener

class TestStepLogs(unittest.TestCase):
    def setUp(self):
        self.client = SimpleNamespace(token="token")
        self.expected = SimpleNamespace(repository="owner/repo")
        self.check = SimpleNamespace(observation=SimpleNamespace(run_id=123, attempt=2))
    def collect(self, snapshots, result=None, error=None):
        with patch("ai_ci_step_logs.collect_failed_steps", side_effect=snapshots), \
             patch("ai_ci_step_logs.github_context"), \
             patch("ai_ci_step_logs.urllib.request.build_opener"), \
             patch("ai_ci_step_logs._read_log", return_value=result, side_effect=error) as reader:
            receipts = collect_step_log_receipts(self.client, self.expected, self.check)
            return receipts, reader.call_args_list
    def test_exact_step_endpoint(self):
        receipts, calls = self.collect([((5,3),(5,4)),((5,3),(5,4))], LogHints(("test",)))
        self.assertEqual([r.step_number for r in receipts], [3,4])
        self.assertEqual(receipts[0].attempt,2)
        self.assertEqual(calls[0].args[1],"/repos/owner/repo/actions/jobs/5/steps/3/logs")
        self.assertEqual(calls[0].kwargs["api_version"],"2026-03-10")
        self.assertFalse(receipts[0].hints.root_cause_verified)
    def test_missing_step_log_no_fallback(self):
        with self.assertRaisesRegex(ValueError,"manual review"):
            self.collect([((5,3),)], error=ValueError("404"))
    def test_changed_metadata(self):
        with self.assertRaisesRegex(ValueError,"metadata changed"):
            self.collect([((5,3),),((5,4),)], LogHints(()))
    def test_no_steps(self):
        with self.assertRaises(ValueError):
            self.collect([()])
    def test_step_limit(self):
        with self.assertRaises(ValueError):
            self.collect([tuple((5,i) for i in range(1,22))])
    def test_missing_hints(self):
        with self.assertRaises(ValueError):
            self.collect([((5,3),)])
    def test_api_version_only_on_api_request(self):
        opener = Opener()
        _read_log(opener,"/repos/o/r/actions/jobs/5/steps/3/logs","token",
                  classify=True,api_version="2026-03-10")
        self.assertEqual(opener.requests[0].get_header("X-github-api-version"),"2026-03-10")
        self.assertIsNone(opener.requests[1].get_header("Authorization"))
        self.assertIsNone(opener.requests[1].get_header("X-github-api-version"))
