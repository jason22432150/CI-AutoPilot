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
