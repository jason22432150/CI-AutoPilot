import unittest
from autopilot import normalize_repo, parse_workflow_ids, valid_chat_url, validate

class TestInputValidation(unittest.TestCase):
    def test_repo_urls(self):
        for value in ("owner/repo", " https://github.com/owner/repo/ ",
                      "https://github.com/owner/repo/actions?query=branch%3Amain"):
            self.assertEqual(normalize_repo(value), "owner/repo")
        for value in ("", "https://github.com.evil.test/owner/repo",
                      "https://github.com@evil.test/owner/repo",
                      "https://github.com/owner/repo/issues/1", "../repo", "owner/.."):
            with self.assertRaises(ValueError):
                normalize_repo(value)

    def test_workflow_ids(self):
        self.assertEqual(parse_workflow_ids("1, 2，1"), frozenset({1, 2}))
        for value in ("", " ", "1,", "x", "0", "-1", "1.2"):
            with self.assertRaisesRegex(ValueError, "Workflow"):
                parse_workflow_ids(value)

    def test_project_chat_url(self):
        self.assertTrue(valid_chat_url("https://chatgpt.com/g/g-p-project/c/abc-123"))
        validate("https://github.com/owner/repo", "main", {1},
                 "https://chatgpt.com/g/g-p-project/c/abc-123")
