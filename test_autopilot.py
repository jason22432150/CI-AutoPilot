import unittest
from autopilot import Gate, parse_status, valid_chat_url, validate

def run(workflow, status="completed", conclusion="success", sha="abc", attempt=1):
    return dict(workflow_id=workflow, id=workflow, status=status,
                conclusion=conclusion, head_sha=sha, run_attempt=attempt)

class TestGate(unittest.TestCase):
    def test_missing_and_pending(self):
        g = Gate(frozenset({1, 2}))
        self.assertFalse(g.observe("abc", [run(1)]))
        self.assertFalse(g.observe("abc", [run(1), run(2, "in_progress", None)]))

    def test_failure_and_dedup(self):
        g = Gate(frozenset({1, 2}))
        runs = [run(1), run(2, conclusion="failure")]
        self.assertFalse(g.observe("abc", runs))
        self.assertTrue(g.observe("abc", runs))
        self.assertFalse(g.observe("abc", runs))

    def test_old_sha(self):
        self.assertFalse(Gate(frozenset({1})).observe("abc", [run(1, sha="old")]))

    def test_rerun_resets_stability(self):
        g = Gate(frozenset({1}))
        self.assertFalse(g.observe("abc", [run(1)]))
        self.assertTrue(g.observe("abc", [run(1)]))
        self.assertFalse(g.observe("abc", [run(1, attempt=2)]))
        self.assertTrue(g.observe("abc", [run(1, attempt=2)]))

    def test_cancelled(self):
        g = Gate(frozenset({1}))
        self.assertFalse(g.observe("abc", [run(1, conclusion="cancelled")]))
        self.assertTrue(g.observe("abc", [run(1, conclusion="cancelled")]))

class TestStatus(unittest.TestCase):
    def test_exact_final_line(self):
        self.assertEqual(parse_status("text\n[AUTO:HUMAN_REQUIRED]"), "HUMAN_REQUIRED")
        self.assertIsNone(parse_status("[AUTO:CONTINUE]\nmore text"))
        self.assertIsNone(parse_status("unknown"))

    def test_url(self):
        self.assertTrue(valid_chat_url("https://chatgpt.com/c/abc-123"))
        self.assertFalse(valid_chat_url("https://chatgpt.com.evil.example/c/abc"))
        self.assertFalse(valid_chat_url("https://chatgpt.com@evil.example/c/abc"))
        with self.assertRaises(ValueError):
            validate("invalid", "main", {1}, "https://chatgpt.com/c/abc")

if __name__ == "__main__":
    unittest.main()
