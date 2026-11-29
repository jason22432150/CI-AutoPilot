import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from macos_package import (bundle_manifest, verify_native_bundle, native_extract_generated,
                           stage_verified_macos)

class TestBundleManifest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.source = self.root / "original"
        self.dest = self.root / "restored"
        for directory in (self.source, self.dest):
            directory.mkdir()
            (directory / "file").write_bytes(b"data")

    def test_content_change_rejected_before_signature_check(self):
        (self.dest / "file").write_bytes(b"modified")
        with patch("macos_package.subprocess.run") as run:
            with self.assertRaisesRegex(RuntimeError, "differs"):
                verify_native_bundle(self.source, self.dest)
            run.assert_not_called()

    def test_manifest_equivalence_then_signature_checks(self):
        self.assertEqual(bundle_manifest(self.source), bundle_manifest(self.dest))
        with patch("macos_package.subprocess.run") as run:
            verify_native_bundle(self.source, self.dest)
            self.assertEqual(run.call_count, 2)
            self.assertIn("--strict", run.call_args.args[0])

    def test_signature_failure_not_ignored(self):
        with patch("macos_package.subprocess.run", side_effect=subprocess.CalledProcessError(1, "codesign")):
            with self.assertRaises(subprocess.CalledProcessError):
                verify_native_bundle(self.source, self.dest)

@unittest.skipUnless(sys.platform == "darwin", "native macOS tools required")
class TestNativeMetadata(unittest.TestCase):
    def test_native_roundtrip_resource_fork_and_xattr(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            app = root / "CI-AutoPilot.app"
            app.mkdir()
            file = app / "resource"
            file.write_bytes(b"data fork")
            file.chmod(0o755)
            (app / "link").symlink_to("resource")
            attributes = {"com.example.ciautopilot.test": "01020304",
                          "com.apple.ResourceFork": "11223344"}
            for name, value in attributes.items():
                subprocess.run(["/usr/bin/xattr", "-wx", name, value, str(file)],
                               check=True, timeout=15)
            archive = root / "package.zip"
            subprocess.run(["/usr/bin/ditto", "-c", "-k", "--sequesterRsrc", "--keepParent",
                            str(app), str(archive)], check=True, timeout=30)
            dest = root / "unpacked"
            dest.mkdir()
            restored = native_extract_generated(archive, dest)
            self.assertEqual(bundle_manifest(app), bundle_manifest(restored))
            for name in attributes:
                def read(path):
                    return subprocess.check_output(["/usr/bin/xattr", "-px", name, str(path)],
                                                   timeout=15)
                self.assertEqual(read(file), read(restored / "resource"))

    def test_native_extraction_requires_empty_destination(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            archive = root / "archive.zip"
            archive.touch()
            with self.assertRaises(ValueError):
                native_extract_generated(archive, root)

    def test_authenticated_staging_with_metadata_and_signature_gate(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            app = root / "CI-AutoPilot.app"
            exe = app / "Contents" / "MacOS" / "CI-AutoPilot"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"fixture executable")
            exe.chmod(0o755)
            subprocess.run(["/usr/bin/xattr", "-wx", "com.example.ciautopilot.test",
                            "01020304", str(exe)], check=True, timeout=15)
            archive = root / "package.zip"
            subprocess.run(["/usr/bin/ditto", "-c", "-k", "--sequesterRsrc", "--keepParent",
                            str(app), str(archive)], check=True, timeout=30)
            with patch("macos_package.verify_signature", side_effect=RuntimeError("bad signature")):
                with self.assertRaisesRegex(RuntimeError, "bad signature"):
                    stage_verified_macos(archive, root, "macos-arm64")
            self.assertEqual(list(root.glob(".ci-autopilot-native-*")), [])
            self.assertEqual(list(root.glob(".ci-autopilot-reference-*")), [])
            with patch("macos_package.verify_signature") as signature:
                staged = stage_verified_macos(archive, root, "macos-arm64")
            signature.assert_called_once_with(staged)
            self.assertEqual(bundle_manifest(app), bundle_manifest(staged))
            attr = subprocess.check_output(["/usr/bin/xattr", "-px", "com.example.ciautopilot.test",
                                            str(staged / "Contents/MacOS/CI-AutoPilot")], timeout=15)
            self.assertEqual(bytes.fromhex(attr.decode().strip()), b"\x01\x02\x03\x04")
