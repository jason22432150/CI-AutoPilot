import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from version_info import check_update, check_update_candidate, write_build_info, build_label, PREFIX, VERSION

OLD = "a" * 40
NEW = "b" * 40

def response_run(id, sha=NEW, conclusion="success", status="completed"):
    return {"id": id, "head_sha": sha, "head_branch": "main",
            "status": status, "conclusion": conclusion}

def client(*responses):
    return Mock(get=Mock(side_effect=responses))

def head(sha=NEW):
    return {"commit": {"sha": sha}}

def artifact(expired=False):
    return {"artifacts": [{"id": 45, "name": "CI-AutoPilot-macos-arm64",
                          "expired": expired, "size_in_bytes": 100}]}

class TestVersionInfo(unittest.TestCase):
    def setUp(self):
        self.info = dict(version=VERSION, commit=OLD, target="macos-arm64")

    def test_local_metadata_does_not_claim_commit(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"GITHUB_ACTIONS": "false"}):
            data = json.loads(write_build_info(directory, "macos-arm64").read_text())
            self.assertIsNone(data["commit"])
            self.assertIn("本機", build_label(data))

    def test_ci_identity_checks_checkout(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
                "GITHUB_ACTIONS": "true", "GITHUB_SHA": NEW}), patch(
                "version_info.subprocess.run", return_value=Mock(stdout=NEW+"\n")):
            data = json.loads(write_build_info(directory, "macos-arm64").read_text())
            self.assertEqual(data["commit"], NEW)
            self.assertIn(NEW[:8], build_label(data))
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
                "GITHUB_ACTIONS": "true", "GITHUB_SHA": NEW}), patch(
                "version_info.subprocess.run", return_value=Mock(stdout=OLD)):
            with self.assertRaises(RuntimeError):
                write_build_info(directory, "macos-arm64")

    def test_verified_candidate(self):
        gh = client(head(), {"status": "ahead"}, {"workflow_runs": [response_run(10)]},
                    {"workflow_runs": [response_run(20)]}, artifact(), head())
        message, url = check_update(gh, self.info)
        self.assertIn("較新", message)
        self.assertEqual(url, "https://github.com/jason22432150/CI-AutoPilot/actions/runs/20/artifacts/45")

    def test_current_and_diverged(self):
        self.assertIsNone(check_update(client(head(OLD)), self.info)[1])
        self.assertIsNone(check_update(client(head(), {"status": "diverged"}), self.info)[1])

    def test_latest_failure_does_not_use_older_success(self):
        gh = client(head(), {"status": "ahead"}, {"workflow_runs": [
            response_run(10), response_run(11, conclusion="failure")]},
            {"workflow_runs": [response_run(20)]})
        self.assertIsNone(check_update(gh, self.info)[1])

    def test_expired_or_head_changed(self):
        for asset, final in ((artifact(True), head()), (artifact(), head("c"*40))):
            gh = client(head(), {"status": "ahead"}, {"workflow_runs": [response_run(10)]},
                        {"workflow_runs": [response_run(20)]}, asset, final)
            self.assertIsNone(check_update(gh, self.info)[1])

    def test_local_unknown_version_is_not_claimed_newer(self):
        gh = client(head(), {"workflow_runs": [response_run(10)]},
                    {"workflow_runs": [response_run(20)]}, artifact(), head())
        message, url = check_update(gh, {**self.info, "commit": None})
        self.assertIn("未知", message)
        self.assertIsNotNone(url)

    def test_candidate_carries_api_digest(self):
        asset = artifact()
        asset["artifacts"][0]["digest"] = "sha256:" + "c"*64
        gh = client(head(), {"status": "ahead"}, {"workflow_runs": [response_run(10)]},
                    {"workflow_runs": [response_run(20)]}, asset, head())
        _, candidate = check_update_candidate(gh, self.info)
        self.assertEqual(candidate["digest"], "sha256:" + "c"*64)
        self.assertEqual(candidate["commit"], NEW)
        self.assertEqual(candidate["size"], 100)
