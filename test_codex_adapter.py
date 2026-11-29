import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import subprocess
from codex_adapter import command, run_turn

SESSION = "0199a213-81c0-7800-8aa1-bbab2a035a53"

class TestCodexAdapter(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.workspace = Path(self.tmp.name)
        (self.workspace / ".git").mkdir()
        self.executable = self.workspace / "codex"
        self.executable.touch()

    def test_command_restricts_target_and_sandbox(self):
        args = command(self.executable, SESSION, "out")
        self.assertIn("read-only", args)
        self.assertEqual(args[-3:], ["resume", SESSION, "-"])
        self.assertIn("workspace-write", command(self.executable, SESSION, "out", True))
        for session in ("--last", "https://chatgpt.com/c/abc"):
            with self.assertRaises(ValueError):
                command(self.executable, session, "out")
        with self.assertRaises(ValueError):
            command("codex.cmd", SESSION, "out")

    def invoke(self, response, returncode=0):
        def fake(args, **kwargs):
            self.assertEqual(kwargs["cwd"], self.workspace.resolve())
            self.assertNotIn("GH_TOKEN", kwargs["env"])
            self.assertIn("繼續", kwargs["input"])
            Path(args[args.index("--output-last-message") + 1]).write_text(response, encoding="utf-8")
            return subprocess.CompletedProcess(args, returncode)
        with patch.dict(os.environ, {"GH_TOKEN": "test-secret"}), patch("codex_adapter.run_cancellable", side_effect=fake):
            return run_turn(self.workspace, SESSION, "繼續", executable=self.executable)

    def test_final_status_only(self):
        self.assertEqual(self.invoke("result\n[AUTO:WAIT_CI]").status, "WAIT_CI")
        self.assertEqual(self.invoke("[AUTO:CONTINUE]\ntrailing text").status, "HUMAN_REQUIRED")
        self.assertEqual(self.invoke("[AUTO:CONTINUE]", 1).status, "HUMAN_REQUIRED")
        self.assertEqual(self.invoke("[AUTO:COMPLETED]").status, "COMPLETED")

    def test_timeout_fails_closed(self):
        with patch("codex_adapter.run_cancellable", side_effect=subprocess.TimeoutExpired("codex", 30)):
            self.assertEqual(run_turn(self.workspace, SESSION, "繼續",
                executable=self.executable, timeout=30).status, "HUMAN_REQUIRED")
