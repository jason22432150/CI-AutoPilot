import json
import tempfile
import unittest
from pathlib import Path
from projects import load_projects, save_projects, new_project, binding_conflict

class TestProjects(unittest.TestCase):
    def test_round_trip_and_no_token(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "config.json"
            a, b = new_project({"repo": "a/b"}), new_project({"repo": "a/c"})
            save_projects(path, [{**a, "token": "secret"}, b])
            self.assertEqual(load_projects(path), [a, b])
            self.assertNotIn("secret", path.read_text())

    def test_legacy_migration(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "config.json"
            path.write_text(json.dumps({"repo": "a/b", "branch": "dev", "ids": "1"}))
            projects = load_projects(path)
            self.assertEqual(projects[0]["repo"], "a/b")
            self.assertEqual(projects[0]["branch"], "dev")
            save_projects(path, projects)
            self.assertEqual(load_projects(path), projects)

    def test_invalid_config_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "config.json"
            path.write_text("{")
            with self.assertRaises(ValueError):
                load_projects(path)
            self.assertEqual(path.read_text(), "{")

    def test_duplicate_id(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "config.json"
            p = new_project()
            save_projects(path, [p, p])
            with self.assertRaises(ValueError):
                load_projects(path)

    def test_binding_conflicts(self):
        a = new_project({"repo": "Owner/Repo", "url": "https://chatgpt.com/c/abc"})
        same_repo = new_project({"repo": "owner/repo", "url": "https://chatgpt.com/c/def"})
        same_chat = new_project({"repo": "owner/other", "url": "https://chatgpt.com/g/g-p/c/abc"})
        distinct = new_project({"repo": "owner/other", "url": "https://chatgpt.com/c/def"})
        self.assertTrue(binding_conflict([a], same_repo))
        self.assertTrue(binding_conflict([a], same_chat))
        self.assertFalse(binding_conflict([a], distinct))

if __name__ == "__main__":
    unittest.main()
