import unittest
from dataclasses import replace
from ai_ci import CIExpectation, CIObservation, correlate
from ai_events import TurnScope


class TestCICorrelation(unittest.TestCase):
    def setUp(self):
        self.config = dict(id="project-a", repo="Owner/Repo", branch="main",
                           ids="2,1", url="https://chatgpt.com/c/ABC")
        self.sha = "a" * 40
        self.expected = CIExpectation.from_config(self.config, "turn-1", self.sha, "push")
        self.observed = CIObservation(self.expected.scope, "owner/repo", "main",
                                      self.sha, 1, "push", 100, 10, 1)

    def test_matching_identity(self):
        self.assertTrue(correlate(self.expected, self.observed))
        self.assertTrue(correlate(self.expected, replace(self.observed, workflow_id=2)))

    def test_foreign_identity_rejected(self):
        for changes in (dict(repository="owner/other"), dict(branch="dev"),
                        dict(sha="b"*40), dict(workflow_id=3), dict(event="pull_request")):
            with self.subTest(changes=changes):
                self.assertFalse(correlate(self.expected, replace(self.observed, **changes)))

    def test_foreign_scope_rejected(self):
        for changes in (dict(id="project-b"), dict(url="https://chatgpt.com/c/def"),
                        dict(ids="1"), dict(branch="other")):
            other = CIExpectation.from_config({**self.config, **changes}, "turn-1", self.sha, "push")
            self.assertFalse(correlate(other, self.observed))
        scope = replace(self.expected.scope, turn_id="turn-2")
        self.assertFalse(correlate(self.expected, replace(self.observed, scope=scope)))

    def test_run_identity_never_defaults(self):
        for field in ("run_id", "run_number", "attempt", "workflow_id"):
            for value in (None, 0, -1, True, "1"):
                self.assertFalse(correlate(self.expected, replace(self.observed, **{field: value})))

    def test_normalized_binding(self):
        cfg = {**self.config, "repo": "owner/repo", "ids": "1, 2",
               "url": "https://chatgpt.com/g/g-1/c/abc/"}
        other = CIExpectation.from_config(cfg, "turn-1", self.sha, "push")
        self.assertEqual(other, self.expected)

    def test_invalid_expected_identity(self):
        for sha, event in (("short", "push"), (self.sha, "unknown")):
            with self.assertRaises(ValueError):
                CIExpectation.from_config(self.config, "turn-1", sha, event)
        self.assertFalse(correlate(self.expected, None))
