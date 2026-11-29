import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch
from desktop_lock import desktop_lock, DesktopBusy
from update_install import install_candidate

class TestInstall(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.live = self.root / "CI-AutoPilot"
        self.live.mkdir()
        (self.live / "identity").write_text("old")
        self.old, self.new = "a"*40, "b"*40
        self.info = dict(target="windows-x64", commit=self.old)
        name = "CI-AutoPilot-windows-x64.zip"
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("CI-AutoPilot/CI-AutoPilot.exe", b"new")
            archive.writestr("CI-AutoPilot/identity", b"new")
        payload = buffer.getvalue()
        self.artifact = self.root / "artifact.zip"
        with zipfile.ZipFile(self.artifact, "w") as archive:
            archive.writestr(name, payload)
            archive.writestr(name+".sha256", hashlib.sha256(payload).hexdigest()+"  "+name+"\n")
        raw = self.artifact.read_bytes()
        self.candidate = dict(target="windows-x64", commit=self.new, artifact_id=123,
                              digest="sha256:"+hashlib.sha256(raw).hexdigest(), size=len(raw))
        self.github = Mock()

    def check(self, app, target, commit):
        self.assertEqual((app/"identity").read_text(), "old" if commit == self.old else "new")

    def run_install(self, check=None):
        with patch("update_install.current_target", return_value="windows-x64"), patch(
                "update_install.check_update_candidate", return_value=("available", self.candidate)):
            return install_candidate(self.github, self.artifact, self.live, self.info, self.new,
                                     home=self.root, check=check or self.check)

    def test_full_transaction(self):
        work = self.run_install()
        self.assertEqual((self.live/"identity").read_text(), "new")
        self.assertEqual((work/"previous"/"identity").read_text(), "old")
        self.assertEqual(json.loads((work/"state.json").read_text())["phase"], "verified")
        self.assertEqual(list(self.root.glob(".ci-autopilot-input-*")), [])

    def test_busy_desktop_blocks_before_network(self):
        with desktop_lock(self.root), patch("update_install.current_target", return_value="windows-x64"), patch(
                "update_install.check_update_candidate") as query:
            with self.assertRaises(DesktopBusy):
                install_candidate(self.github, self.artifact, self.live, self.info, self.new,
                                  home=self.root, check=self.check)
            query.assert_not_called()
        self.assertEqual((self.live/"identity").read_text(), "old")

    def test_changed_candidate_refused(self):
        self.candidate["commit"] = "c"*40
        with self.assertRaisesRegex(ValueError, "changed"):
            self.run_install()
        self.assertEqual((self.live/"identity").read_text(), "old")

    def test_corrupt_artifact_never_swaps(self):
        self.candidate["digest"] = "sha256:" + "0"*64
        with self.assertRaises(ValueError):
            self.run_install()
        self.assertEqual((self.live/"identity").read_text(), "old")
        self.assertEqual(list(self.root.glob(".ci-autopilot-input-*")), [])
        self.assertEqual(list(self.root.glob(".ci-autopilot-swap-*")), [])

    def test_failed_postcheck_rolls_back(self):
        def check(app, target, commit):
            if app == self.live and commit == self.new:
                raise RuntimeError("simulated failed new build")
            self.check(app, target, commit)
        with self.assertRaisesRegex(RuntimeError, "simulated failed"):
            self.run_install(check)
        self.assertEqual((self.live/"identity").read_text(), "old")
        work, = self.root.glob(".ci-autopilot-swap-*")
        self.assertEqual((work/"failed"/"identity").read_text(), "new")
        self.assertEqual(json.loads((work/"state.json").read_text())["phase"], "rolled_back")

    def test_macos_rejects_non_bundle_directory(self):
        with patch("update_install.current_target", return_value="macos-arm64"):
            with self.assertRaises(ValueError):
                install_candidate(self.github, self.artifact, self.live,
                                  {**self.info, "target":"macos-arm64"}, self.new,
                                  home=self.root, check=self.check)

    def test_macos_uses_native_stage_and_preserves_bundle_on_rollback(self):
        self.live = self.live.rename(self.root / "CI-AutoPilot.app")
        self.info["target"] = "macos-arm64"
        name = "CI-AutoPilot-macos-arm64.zip"
        payload = b"mock native package"
        with zipfile.ZipFile(self.artifact, "w") as archive:
            archive.writestr(name, payload)
            archive.writestr(name + ".sha256", hashlib.sha256(payload).hexdigest() + "  " + name + "\n")
        raw = self.artifact.read_bytes()
        self.candidate.update(target="macos-arm64", size=len(raw),
                              digest="sha256:" + hashlib.sha256(raw).hexdigest())
        def native_stage(package, parent, target):
            self.assertEqual(package.read_bytes(), payload)
            app = Path(parent) / "CI-AutoPilot.app"
            app.mkdir()
            (app / "identity").write_text("new")
            return app
        def check(app, target, commit):
            if app == self.live and commit == self.new:
                raise RuntimeError("postcheck failed")
            self.check(app, target, commit)
        with patch("update_install.current_target", return_value="macos-arm64"), patch(
                "update_install.check_update_candidate", return_value=("available", self.candidate)), patch(
                "update_install.stage_verified_macos", side_effect=native_stage) as native, patch(
                "update_install.stage_package") as generic:
            with self.assertRaisesRegex(RuntimeError, "postcheck failed"):
                install_candidate(self.github, self.artifact, self.live, self.info, self.new,
                                  home=self.root, check=check)
            native.assert_called_once()
            generic.assert_not_called()
        self.assertEqual((self.live / "identity").read_text(), "old")
        work, = self.root.glob(".ci-autopilot-swap-*")
        self.assertEqual((work / "failed" / "identity").read_text(), "new")
