import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch
from codex_adapter import find_codex, probe_codex

class TestPreflight(unittest.TestCase):
    def test_version_only(self):
        with patch("codex_adapter.subprocess.run", return_value=subprocess.CompletedProcess(
                [], 0, stdout="codex-cli 0.123.0\n", stderr="")) as run:
            self.assertEqual(probe_codex(Path("codex")), "0.123.0")
            self.assertEqual(run.call_args.args[0], ["codex", "--version"])

    def test_missing_cli(self):
        with patch("codex_adapter.shutil.which", return_value=None), patch("codex_adapter.sys.platform", "linux"):
            with self.assertRaises(RuntimeError):
                find_codex()

    def test_failure_does_not_expose_raw_output(self):
        with patch("codex_adapter.subprocess.run", return_value=subprocess.CompletedProcess(
                [], 1, stdout="secret-token", stderr="private details")):
            with self.assertRaises(RuntimeError) as ctx:
                probe_codex("codex")
            self.assertNotIn("secret", str(ctx.exception))
            self.assertNotIn("private", str(ctx.exception))

    def test_timeout(self):
        with patch("codex_adapter.subprocess.run", side_effect=subprocess.TimeoutExpired("codex", 10)):
            with self.assertRaises(RuntimeError):
                probe_codex("codex")
