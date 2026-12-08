import unittest
from dataclasses import replace

from ai_ci import CIExpectation, CIObservation
from ai_ci_success import CompletedCheck
from ai_ci_failure import StepEvidence, JobEvidence, assess_failure


class TestFailedCIEvidence(unittest.TestCase):
    def setUp(self):
        cfg = dict(id="project-a", repo="Owner/Repo", branch="main",
                   ids="1,2", url="https://chatgpt.com/c/abc")
        self.expected = CIExpectation.from_config(cfg, "turn-1", "a" * 40, "push")
        self.observed = CIObservation(self.expected.scope, "owner/repo", "main",
                                      "a" * 40, 1, "push", 1234, 57, 1)
        self.check = CompletedCheck(self.observed, "completed", "failure")
        self.failed_step = StepEvidence(2, "Unit tests", "completed", "failure",
                                        "AssertionError: fixture mismatch")
        self.job = JobEvidence(1234, 5678, "completed", "failure",
                               (StepEvidence(1, "Checkout", "completed", "success", ""),
                                self.failed_step))

    def assess(self, check=None, jobs=None, expected=None):
        return assess_failure(self.expected if expected is None else expected,
                              self.check if check is None else check,
                              (self.job,) if jobs is None else jobs)

    def test_matching_failure_is_not_an_automatic_fix(self):
        result = self.assess()
        self.assertTrue(result.failed_run_matched)
        self.assertTrue(result.diagnostics_ready)
        self.assertEqual(result.failed_job_ids, (5678,))
        self.assertEqual(result.failed_steps, ((5678, 2),))
        self.assertEqual(result.reason, "root_cause_review_required")
        self.assertFalse(result.root_cause_verified)
        self.assertFalse(result.automatic_fix_allowed)
        self.assertNotIn("AssertionError", str(result))

    def test_reject_foreign_run_and_scope(self):
        for changes in (dict(sha="b" * 40), dict(branch="other"),
                        dict(event="pull_request"), dict(run_id=0),
                        dict(attempt=None), dict(workflow_id=9),
                        dict(scope=replace(self.expected.scope, turn_id="turn-2"))):
            check = replace(self.check, observation=replace(self.observed, **changes))
            with self.subTest(changes=changes):
                self.assertEqual(self.assess(check=check).reason, "unmatched_or_invalid")

    def test_nonfailure_does_not_trigger_triage(self):
        for conclusion in ("success", "skipped", "cancelled", "neutral", None):
            self.assertEqual(self.assess(check=replace(self.check, conclusion=conclusion)).reason,
                             "not_a_completed_failure")
        self.assertEqual(self.assess(check=replace(self.check, status="in_progress")).reason,
                         "not_a_completed_failure")

    def test_missing_or_foreign_jobs(self):
        self.assertEqual(self.assess(jobs=()).reason, "missing_job_evidence")
        for jobs in ((replace(self.job, run_id=999),), (self.job, self.job),
                     (replace(self.job, job_id=True),), (replace(self.job, steps=[]),)):
            self.assertEqual(self.assess(jobs=jobs).reason, "unmatched_or_invalid")

    def test_failed_workflow_must_have_failed_job(self):
        ok = replace(self.job, conclusion="success")
        self.assertEqual(self.assess(jobs=(ok,)).reason, "missing_failed_job")

    def test_failed_job_requires_numbered_failure_and_log(self):
        for step in (replace(self.failed_step, log_excerpt="  "),
                     replace(self.failed_step, conclusion="skipped"),
                     replace(self.failed_step, status="in_progress")):
            job = replace(self.job, steps=(step,))
            self.assertEqual(self.assess(jobs=(job,)).reason, "missing_failed_step_log")
        duplicate = replace(self.job, steps=(self.failed_step, self.failed_step))
        self.assertEqual(self.assess(jobs=(duplicate,)).reason, "unmatched_or_invalid")

    def test_timeout_never_infers_source_code_fault(self):
        result = self.assess(check=replace(self.check, conclusion="timed_out"))
        self.assertEqual(result.reason, "timeout_requires_manual_review")
        self.assertFalse(result.diagnostics_ready)
        self.assertFalse(result.automatic_fix_allowed)

    def test_all_failed_jobs_need_log_evidence(self):
        other = JobEvidence(1234, 5679, "completed", "failure", ())
        self.assertEqual(self.assess(jobs=(self.job, other)).reason,
                         "missing_failed_step_log")
        logged = replace(other, steps=(replace(self.failed_step, number=4),))
        result = self.assess(jobs=(self.job, logged))
        self.assertEqual(result.failed_steps, ((5678, 2), (5679, 4)))
        self.assertTrue(result.diagnostics_ready)

    def test_bad_input_fails_closed(self):
        for expected, check, jobs in ((None, self.check, (self.job,)),
                                      (self.expected, None, (self.job,)),
                                      (self.expected, self.check, [self.job])):
            self.assertEqual(assess_failure(expected, check, jobs).reason,
                             "unmatched_or_invalid")


if __name__ == "__main__":
    unittest.main()
