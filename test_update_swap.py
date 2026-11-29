import json
import os
import tempfile
import unittest
from pathlib import Path
from update_swap import replace_offline, RecoveryRequired

class TestOfflineSwap(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        # The production helper resolves the common parent before invoking
        # callbacks; compare canonical paths so fault injection actually fires.
        self.root = Path(self.tmp.name).resolve(strict=True)
        self.live = self.root / "CI-AutoPilot"
        self.stage = self.root / ".ci-autopilot-stage-test"
        self.live.mkdir()
        self.stage.mkdir()
        (self.live / "identity").write_text("old")
        (self.stage / "identity").write_text("new")

    def check(self, path):
        if (path / "identity").read_text() != "new":
            raise ValueError("Invalid build")

    def swap(self, check=None, rename=os.rename, exclusive=lambda: None):
        return replace_offline(self.live, self.stage, check or self.check,
                               assert_exclusive=exclusive, rename=rename)

    def test_success_keeps_previous(self):
        work = self.swap()
        self.assertEqual((self.live / "identity").read_text(), "new")
        self.assertEqual((work / "previous" / "identity").read_text(), "old")
        self.assertEqual(json.loads((work / "state.json").read_text())["phase"], "verified")

    def test_precheck_and_exclusion_fail_before_mutation(self):
        for check, exclusive in ((lambda p: self.check(self.live), lambda: None),
                                 (self.check, lambda: self.check(self.live))):
            with self.assertRaises(ValueError):
                self.swap(check, exclusive=exclusive)
            self.assertEqual((self.live / "identity").read_text(), "old")
            self.assertEqual((self.stage / "identity").read_text(), "new")

    def test_failed_second_rename_restores_previous(self):
        def rename(src, dst):
            if src == self.stage:
                raise OSError("simulated failed placement")
            os.rename(src, dst)
        with self.assertRaises(OSError):
            self.swap(rename=rename)
        self.assertEqual((self.live / "identity").read_text(), "old")
        self.assertEqual((self.stage / "identity").read_text(), "new")

    def test_failed_postcheck_restores_and_preserves_new(self):
        def check(path):
            if path == self.live:
                raise RuntimeError("smoke test failed")
            self.check(path)
        with self.assertRaises(RuntimeError):
            self.swap(check)
        work, = self.root.glob(".ci-autopilot-swap-*")
        self.assertEqual((self.live / "identity").read_text(), "old")
        self.assertEqual((work / "failed" / "identity").read_text(), "new")
        self.assertEqual(json.loads((work / "state.json").read_text())["phase"], "rolled_back")

    def test_rollback_failure_preserves_old_and_reports_path(self):
        def rename(src, dst):
            if dst == self.live:
                raise OSError("simulated placement and rollback failure")
            os.rename(src, dst)
        with self.assertRaises(RecoveryRequired) as exc:
            self.swap(rename=rename)
        self.assertEqual((exc.exception.work / "previous" / "identity").read_text(), "old")
        self.assertEqual((self.stage / "identity").read_text(), "new")
        self.assertFalse(self.live.exists())

    def test_refuse_non_sibling(self):
        other = self.root / "other"
        other.mkdir()
        with self.assertRaises(ValueError):
            replace_offline(self.live, other, self.check, assert_exclusive=lambda: None)
        self.assertEqual((self.live / "identity").read_text(), "old")

    def test_parent_alias_still_triggers_postcheck_failure(self):
        alias = self.root / "alias"
        try:
            alias.symlink_to(self.root, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Directory symlink creation unavailable")
        checked = []
        def check(path):
            checked.append(path)
            if path == self.live:
                raise RuntimeError("simulated postcheck failure")
            self.check(path)
        with self.assertRaisesRegex(RuntimeError, "simulated postcheck failure"):
            replace_offline(alias / self.live.name, alias / self.stage.name, check,
                            assert_exclusive=lambda: None)
        self.assertEqual(checked, [self.stage, self.live])
        self.assertEqual((self.live / "identity").read_text(), "old")
        work, = self.root.glob(".ci-autopilot-swap-*")
        self.assertEqual((work / "failed" / "identity").read_text(), "new")
