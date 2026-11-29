import unittest
from unittest.mock import Mock
from urllib.error import HTTPError, URLError
import ssl
from autopilot import GitHub, BranchMoved, retry_delay

def http(code, headers=None):
    return HTTPError("https://api.github.com", code, "test", headers or {}, None)

class TestRetry(unittest.TestCase):
    def test_network_and_transient_http(self):
        self.assertEqual(retry_delay(URLError("offline"), 1), 15)
        self.assertEqual(retry_delay(http(503), 2), 30)
        self.assertEqual(retry_delay(BranchMoved(), 1), 15)
        self.assertIsNone(retry_delay(http(503), 6))

    def test_permanent(self):
        for code in (401, 403, 404, 422):
            self.assertIsNone(retry_delay(http(code), 1))
        self.assertIsNone(retry_delay(URLError(ssl.SSLError("TLS")), 1))

    def test_limits(self):
        self.assertEqual(retry_delay(http(429, {"Retry-After": "90"}), 1), 90)
        self.assertEqual(retry_delay(http(403, {"X-RateLimit-Remaining": "0",
                                                 "X-RateLimit-Reset": "1200"}), 1, now=1000), 201)
        self.assertIsNone(retry_delay(http(429, {"Retry-After": "7200"}), 1))

class TestDiscovery(unittest.TestCase):
    def test_discovery(self):
        github = GitHub("unused")
        github.get = Mock(side_effect=[
            [{"name": "main"}, {"name": "dev"}],
            {"workflows": [{"id": 2, "name": "Build", "state": "active"},
                           {"id": 3, "name": "Disabled", "state": "disabled_manually"}]}
        ])
        branches, workflows = github.discover("owner/repo")
        self.assertEqual(branches, ["dev", "main"])
        self.assertEqual([w["id"] for w in workflows], [2])
        with self.assertRaises(ValueError):
            github.discover("bad/repo/extra")

    def test_recent_workflow_branches_is_bounded_sample(self):
        github = GitHub("unused")
        github.get = Mock(return_value={"workflow_runs": [
            {"workflow_id": 2, "head_branch": "dev"},
            {"workflow_id": 2, "head_branch": "dev"},
            {"workflow_id": 2, "head_branch": "main"},
            {"workflow_id": 3, "head_branch": None},
        ]})
        self.assertEqual(github.recent_workflow_branches("owner/repo"), {2: ["dev", "main"]})
        github.get.assert_called_once_with("/repos/owner/repo/actions/runs", {"per_page": 100, "page": 1})

    def test_branch_advice_does_not_claim_unsupported_branch(self):
        from autopilot import branch_advice
        self.assertIn("不代表無法觸發", branch_advice("master", {1}, {1: ["dev"]}))
        self.assertIn("不保證", branch_advice("dev", {1}, {1: ["dev"]}))
        self.assertIn("無法取得", branch_advice("dev", {1}, None))
        self.assertIn("至少", branch_advice("dev", set(), {}))
