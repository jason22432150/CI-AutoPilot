import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from desktop_lock import DesktopBusy
from update_helper import prepare_helper, read_plan, run_helper, restart_verified

class TestHelper(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.live = self.root / "CI-AutoPilot"
        self.live.mkdir()
        (self.live / "CI-AutoPilot.exe").write_bytes(b"fixture")
        self.artifact = self.root / "artifact.zip"
        self.artifact.write_bytes(b"fixture")
        self.info = dict(target="windows-x64", commit="a"*40)

    def prepare(self):
        with patch("update_helper.current_target", return_value="windows-x64"):
            exe, plan = prepare_helper(self.live, self.artifact, self.root, self.info, "b"*40)
        return exe.parent, plan

    def invoke(self, helper, plan, install):
        with patch("update_helper.sys.frozen", True, create=True), patch(
                "update_helper.installed_app", return_value=helper), patch(
                "update_helper.read_build_info", return_value=self.info), patch(
                "update_helper.current_target", return_value="windows-x64"), patch(
                "update_helper.get_token", return_value="secret"), patch(
                "update_helper.GitHub"), patch("update_helper.install_candidate", install):
            return run_helper(plan)

    def test_separate_copy_and_one_shot_result(self):
        helper, plan = self.prepare()
        self.assertNotEqual(helper, self.live)
        self.assertNotIn("secret", plan.read_text())
        install = Mock(return_value=self.root / "recovery")
        self.assertEqual(self.invoke(helper, plan, install), 0)
        result = json.loads((plan.parent / "result.json").read_text())
        self.assertEqual(result["status"], "verified")
        self.assertEqual(self.invoke(helper, plan, install), 2)
        install.assert_called_once()
        self.assertTrue((self.live / "CI-AutoPilot.exe").exists())

    def test_busy_and_failure_do_not_retry_or_log_secret(self):
        for error, status in ((DesktopBusy(), "busy"), (RuntimeError("secret"), "failed")):
            helper, plan = self.prepare()
            install = Mock(side_effect=error)
            self.assertEqual(self.invoke(helper, plan, install), 1)
            result = (plan.parent / "result.json").read_text()
            self.assertEqual(json.loads(result)["status"], status)
            self.assertNotIn("secret", result)
            self.assertEqual(self.invoke(helper, plan, install), 2)
            install.assert_called_once()

    def test_refuse_live_or_wrong_identity(self):
        helper, plan = self.prepare()
        install = Mock()
        self.assertEqual(self.invoke(self.live, plan, install), 2)
        data = json.loads(plan.read_text())
        data["old_commit"] = "c"*40
        plan.write_text(json.dumps(data))
        self.assertEqual(self.invoke(helper, plan, install), 2)
        install.assert_not_called()

    def test_interrupted_plan_is_not_replayed(self):
        helper, plan = self.prepare()
        (plan.parent / "started").touch()
        install = Mock()
        self.assertEqual(self.invoke(helper, plan, install), 2)
        install.assert_not_called()

    def test_plan_never_contains_token_or_user_settings(self):
        helper, plan = self.prepare()
        self.assertEqual(set(json.loads(plan.read_text())), {
            "schema", "live", "artifact", "target", "old_commit", "new_commit"})

    def test_wait_failure_prevents_install(self):
        helper, plan = self.prepare()
        with patch("update_helper.sys.frozen", True, create=True), patch(
                "update_helper.installed_app", return_value=helper), patch(
                "update_helper.read_build_info", return_value=self.info), patch(
                "update_helper.current_target", return_value="windows-x64"), patch(
                "update_helper.wait_for_parent", side_effect=TimeoutError()), patch(
                "update_helper.install_candidate") as install:
            self.assertEqual(run_helper(plan, 123), 1)
        install.assert_not_called()
        self.assertEqual(json.loads((plan.parent / "result.json").read_text())["status"], "timeout")

    def test_restart_verified_result_requires_matching_identity(self):
        helper, plan = self.prepare()
        with patch("update_helper.installed_app", return_value=helper), patch(
                "update_helper.current_target", return_value="windows-x64"), patch(
                "update_helper.read_build_info", return_value=self.info), patch(
                "update_helper.health_check") as health, patch("update_helper.spawn_app") as spawn:
            result = plan.parent / "result.json"
            for status, commit in (("failed", "b"*40), ("verified", "c"*40)):
                result.write_text(json.dumps(dict(status=status, old_commit="a"*40, new_commit=commit)))
                with self.assertRaises(ValueError):
                    restart_verified(plan)
            health.assert_not_called()
            spawn.assert_not_called()
            result.write_text(json.dumps(dict(status="verified", old_commit="a"*40, new_commit="b"*40)))
            restart_verified(plan)
            health.assert_called_once_with(self.live, "windows-x64", "b"*40)
            spawn.assert_called_once_with(self.live / "CI-AutoPilot.exe", [], self.live.parent)

    def test_restart_failed_health_never_launches(self):
        helper, plan = self.prepare()
        (plan.parent / "result.json").write_text(json.dumps(dict(
            status="verified", old_commit="a"*40, new_commit="b"*40)))
        with patch("update_helper.installed_app", return_value=helper), patch(
                "update_helper.current_target", return_value="windows-x64"), patch(
                "update_helper.read_build_info", return_value=self.info), patch(
                "update_helper.health_check", side_effect=RuntimeError("failed")), patch(
                "update_helper.spawn_app") as spawn:
            with self.assertRaises(RuntimeError):
                restart_verified(plan)
            spawn.assert_not_called()
