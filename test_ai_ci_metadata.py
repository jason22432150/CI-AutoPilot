import unittest
from copy import deepcopy
from ai_ci import CIExpectation, CIObservation
from ai_ci_success import CompletedCheck
from ai_ci_metadata import collect_failed_steps

class Client:
    def __init__(self, run, jobs):
        self.run = run
        self.jobs = jobs
        self.paths = []
    def get(self, path, params=None):
        self.paths.append(path)
        return deepcopy(self.jobs if path.endswith("/jobs") else self.run)

class TestFailureMetadata(unittest.TestCase):
    def setUp(self):
        cfg = dict(id="p", repo="Owner/Repo", branch="main", ids="1",
                   url="https://chatgpt.com/c/abc")
        self.expected = CIExpectation.from_config(cfg, "turn-1", "a"*40, "push")
        o = CIObservation(self.expected.scope, "owner/repo", "main", "a"*40,
                          1, "push", 123, 4, 2)
        self.check = CompletedCheck(o, "completed", "failure")
        self.run = dict(id=123, run_number=4, run_attempt=2, head_sha="a"*40,
                        head_branch="main", workflow_id=1, event="push",
                        status="completed", conclusion="failure",
                        repository=dict(full_name="Owner/Repo"))
        self.job = dict(id=456, run_id=123, run_attempt=2, head_sha="a"*40,
                        head_branch="main", status="completed", conclusion="failure",
                        steps=[dict(number=3,status="completed",conclusion="failure")])
        self.client = Client(self.run, dict(total_count=1,jobs=[self.job]))
    def collect(self):
        return collect_failed_steps(self.client,self.expected,self.check)
    def test_attempt_scoped(self):
        self.assertEqual(self.collect(), ((456,3),))
        self.assertEqual(self.client.paths[1],
                         "/repos/owner/repo/actions/runs/123/attempts/2/jobs")
        self.assertEqual(self.client.paths[0],self.client.paths[-1])
    def test_stale_run(self):
        self.run["run_attempt"]=3
        with self.assertRaises(ValueError):
            self.collect()
    def test_foreign_job(self):
        self.job["run_attempt"]=1
        with self.assertRaises(ValueError):
            self.collect()
    def test_incomplete_page(self):
        self.client.jobs["total_count"]=2
        with self.assertRaises(ValueError):
            self.collect()
    def test_duplicate_step(self):
        self.job["steps"] *= 2
        with self.assertRaises(ValueError):
            self.collect()
    def test_no_failed_step(self):
        self.job["steps"][0]["conclusion"]="success"
        with self.assertRaises(ValueError):
            self.collect()
    def test_foreign_repository(self):
        self.run["repository"]["full_name"]="other/repo"
        with self.assertRaises(ValueError):
            self.collect()
