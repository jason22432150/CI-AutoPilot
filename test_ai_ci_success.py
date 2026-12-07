import unittest
from dataclasses import replace
from ai_ci import CIExpectation, CIObservation
from ai_ci_success import CompletedCheck, TaskAcceptance, success_candidate


class TestCISuccess(unittest.TestCase):
    def setUp(self):
        cfg = dict(id="project-a", repo="Owner/Repo", branch="main",
                   ids="1,2", url="https://chatgpt.com/c/abc")
        sha = "a"*40
        self.push = CIExpectation.from_config(cfg, "turn-1", sha, "push")
        self.pr = CIExpectation.from_config(cfg, "turn-1", sha, "pull_request")
        self.expected = (self.push, self.pr)
        self.acceptance = TaskAcceptance(self.push.scope, sha, True)
        self.checks = tuple(CompletedCheck(CIObservation(e.scope, e.repository,
            e.branch, sha, wid, e.event, 100+i*2+wid, 10+i*2+wid, 1),
            "completed", "success") for i,e in enumerate(self.expected) for wid in (1,2))

    def test_all_required_checks_and_acceptance(self):
        self.assertTrue(success_candidate(self.expected, self.checks, self.acceptance))

    def test_missing_duplicate_or_empty_checks(self):
        for checks in ((), self.checks[:-1], self.checks+(self.checks[0],)):
            self.assertFalse(success_candidate(self.expected, checks, self.acceptance))

    def test_non_success_or_unfinished(self):
        for conclusion in ("failure","cancelled","skipped","neutral","timed_out",None):
            checks = (replace(self.checks[0], conclusion=conclusion),)+self.checks[1:]
            self.assertFalse(success_candidate(self.expected, checks, self.acceptance))
        checks = (replace(self.checks[0], status="in_progress"),)+self.checks[1:]
        self.assertFalse(success_candidate(self.expected, checks, self.acceptance))

    def test_acceptance_must_match_turn_and_sha(self):
        for a in (None, replace(self.acceptance, accepted=False),
                  replace(self.acceptance, accepted=1), replace(self.acceptance, sha="b"*40),
                  replace(self.acceptance, scope=replace(self.push.scope, turn_id="other"))):
            self.assertFalse(success_candidate(self.expected, self.checks, a))

    def test_foreign_or_ambiguous_ci(self):
        for changes in (dict(branch="dev"), dict(sha="b"*40), dict(attempt=None),
                        dict(run_id=self.checks[1].observation.run_id)):
            c = replace(self.checks[0], observation=replace(self.checks[0].observation, **changes))
            self.assertFalse(success_candidate(self.expected, (c,)+self.checks[1:], self.acceptance))

    def test_invalid_expectation_set(self):
        for expected in ((), (self.push,self.push),
                         (self.push,replace(self.pr,sha="b"*40))):
            self.assertFalse(success_candidate(expected, self.checks, self.acceptance))
