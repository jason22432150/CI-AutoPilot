import unittest
from autopilot import workflow_summary, completed_key

def run(workflow, status, conclusion=None, sha="abcdef12", run_id=1):
    return dict(workflow_id=workflow, head_sha=sha, status=status, conclusion=conclusion, id=run_id)

class TestWorkflowSummary(unittest.TestCase):
    def test_missing_counts_required_not_observed(self):
        result = workflow_summary({1, 2}, "abcdef12", [])
        self.assertIn("完成 0/2", result)
        self.assertIn("尚無執行紀錄 2", result)
        self.assertIsNone(completed_key({1, 2}, "abcdef12", []))

    def test_queued_running_and_completed(self):
        runs = [run(1, "queued"), run(2, "in_progress"), run(3, "completed", "success")]
        result = workflow_summary({1, 2, 3, 4}, "abcdef12", runs)
        for text in ("完成 1/4", "排隊／等待 1", "執行中 1", "成功 1", "尚無執行紀錄 1"):
            self.assertIn(text, result)

    def test_multiple_runs_one_workflow_and_old_sha(self):
        runs = [run(1, "completed", "success"), run(1, "in_progress", run_id=2),
                run(2, "completed", "success", sha="old")]
        result = workflow_summary({1, 2}, "abcdef12", runs)
        self.assertIn("完成 0/2", result)
        self.assertIn("執行中 1", result)
        self.assertIn("尚無執行紀錄 1", result)

    def test_non_success_and_neutral(self):
        runs = [run(1, "completed", "failure"), run(2, "completed", "skipped")]
        result = workflow_summary({1, 2}, "abcdef12", runs)
        self.assertIn("完成 2/2", result)
        self.assertIn("非成功 1", result)
        self.assertIn("略過／中立 1", result)
        self.assertIsNotNone(completed_key({1, 2}, "abcdef12", runs))

    def test_completed_without_conclusion_is_not_done(self):
        result = workflow_summary({1}, "abcdef12", [run(1, "completed")])
        self.assertIn("完成 0/1", result)
        self.assertIn("尚未完成 1", result)
