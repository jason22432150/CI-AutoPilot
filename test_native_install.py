import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import native_install
from native_host import HOST_NAME, read_frame, write_frame, expected_origin
from native_install import install, uninstall, paths

EXT = "a" * 32
REQ = {"version": 2, "type": "hello", "id": "0123456789abcdef" * 2}


class TestNativeInstall(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="host test ' ")
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name).resolve()
        self.manifest, self.private = paths(self.home)

    def test_registration_and_removal(self):
        self.assertEqual(install(self.home, EXT), self.manifest)
        obj = json.loads(self.manifest.read_text())
        self.assertEqual(obj["name"], HOST_NAME)
        self.assertEqual(obj["allowed_origins"], [expected_origin(EXT)])
        self.assertEqual(obj["path"], str(self.private / "launch"))
        self.assertEqual(obj["type"], "stdio")
        self.assertTrue((self.private / "native_host.py").is_file())
        with self.assertRaises(FileExistsError):
            install(self.home, EXT)
        with self.assertRaises(ValueError):
            uninstall(self.home, "b" * 32)
        uninstall(self.home, EXT)
        self.assertFalse(self.manifest.exists())
        self.assertFalse(self.private.exists())
        self.assertTrue(self.manifest.parent.is_dir())

    def _legacy_registration(self):
        install(self.home, EXT)
        # Reconstruct the historical manifest exactly, independently of
        # the new installer helper so a changed helper cannot mask a regression.
        old = {"name": HOST_NAME,
               "description": "CI-AutoPilot Web Companion (hello handshake only)",
               "path": str(self.private / "launch"), "type": "stdio",
               "allowed_origins": [expected_origin(EXT)]}
        self.manifest.write_bytes((json.dumps(old, indent=2) + "\n").encode("utf-8"))
        return old

    def test_known_legacy_registration_can_be_removed_and_reinstalled(self):
        self._legacy_registration()
        uninstall(self.home, EXT)
        self.assertFalse(self.manifest.exists())
        self.assertFalse(self.private.exists())
        install(self.home, EXT)
        self.assertEqual(json.loads(self.manifest.read_text())["description"],
                         "CI-AutoPilot Web Companion (hello, handoff, status report)")
        uninstall(self.home, EXT)
        self.assertFalse(self.private.exists())

    def test_legacy_registration_rejects_other_origin_path_and_description(self):
        old = self._legacy_registration()
        for changes in (
                {"allowed_origins": [expected_origin("b" * 32)]},
                {"path": str(self.home / "other-launcher")},
                {"description": "unknown version"},
                {"type": "other"},
                {"extra": True}):
            with self.subTest(changes=changes):
                altered = (json.dumps({**old, **changes}, indent=2) + "\n").encode("utf-8")
                self.manifest.write_bytes(altered)
                with self.assertRaises(ValueError):
                    uninstall(self.home, EXT)
                self.assertEqual(self.manifest.read_bytes(), altered)
                self.assertTrue((self.private / "launch").is_file())
                self.assertTrue((self.private / "native_host.py").is_file())

    def test_legacy_registration_with_extra_file_is_preserved(self):
        self._legacy_registration()
        extra = self.private / "unrelated"
        extra.write_text("keep")
        with self.assertRaises(ValueError):
            uninstall(self.home, EXT)
        self.assertTrue(self.manifest.is_file())
        self.assertEqual(extra.read_text(), "keep")

    def test_existing_manifest_is_preserved(self):
        self.manifest.parent.mkdir(parents=True)
        self.manifest.write_text("other registration")
        with self.assertRaises(FileExistsError):
            install(self.home, EXT)
        self.assertEqual(self.manifest.read_text(), "other registration")
        self.assertFalse(self.private.exists())

    def test_modified_registration_and_extra_files_are_preserved(self):
        install(self.home, EXT)
        original = self.manifest.read_bytes()
        self.manifest.write_text("{}")
        with self.assertRaises(ValueError):
            uninstall(self.home, EXT)
        self.assertTrue(self.private.exists())
        self.manifest.write_bytes(original)
        extra = self.private / "unrelated"
        extra.write_text("keep")
        with self.assertRaises(ValueError):
            uninstall(self.home, EXT)
        self.assertTrue(extra.is_file())
        self.assertTrue(self.manifest.exists())

    @unittest.skipIf(sys.platform == "win32", "POSIX symlinks")
    def test_symlink_directory_is_rejected(self):
        other = self.home / "other"
        other.mkdir()
        (self.home / "Library").symlink_to(other, target_is_directory=True)
        with self.assertRaises(ValueError):
            install(self.home, EXT)
        self.assertEqual(list(other.iterdir()), [])

    @unittest.skipIf(sys.platform == "win32", "POSIX launcher")
    def test_installed_launcher_with_spaces_and_quotes(self):
        install(self.home, EXT)
        data = io.BytesIO()
        write_frame(data, REQ)
        proc = subprocess.run([str(self.private / "launch"), expected_origin(EXT)],
                              input=data.getvalue(), capture_output=True, timeout=10)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stderr, b"")
        self.assertEqual(read_frame(io.BytesIO(proc.stdout))["id"], REQ["id"])
        bad = subprocess.run([str(self.private / "launch"), expected_origin("b"*32)],
                             input=data.getvalue(), capture_output=True, timeout=10)
        self.assertNotEqual(bad.returncode, 0)
        self.assertEqual(bad.stdout, b"")


    def test_install_rolls_back_private_files_if_manifest_write_fails(self):
        original_write = native_install.write_new

        def fail_manifest(path, content, mode=0o600):
            if Path(path) == self.manifest:
                raise OSError("simulated manifest write failure")
            return original_write(path, content, mode)

        with patch("native_install.write_new", side_effect=fail_manifest):
            with self.assertRaises(OSError):
                install(self.home, EXT)

        self.assertFalse(self.manifest.exists())
        self.assertFalse(self.private.exists())
        self.assertFalse((self.private / "launch").exists())
        self.assertFalse((self.private / "native_host.py").exists())

    def test_install_refuses_symlink_application_support_directory(self):
        library = self.home / "Library"
        library.mkdir()
        elsewhere = self.home / "elsewhere"
        elsewhere.mkdir()
        (library / "Application Support").symlink_to(
            elsewhere, target_is_directory=True)

        with self.assertRaises(ValueError):
            install(self.home, EXT)

        self.assertEqual(list(elsewhere.iterdir()), [])
        self.assertFalse(self.private.exists())

    def test_uninstall_refuses_symlink_manifest(self):
        install(self.home, EXT)
        target = self.home / "unrelated-registration"
        target.write_text("keep")
        self.manifest.unlink()
        self.manifest.symlink_to(target)

        with self.assertRaises(ValueError):
            uninstall(self.home, EXT)

        self.assertEqual(target.read_text(), "keep")
        self.assertTrue(self.private.is_dir())
        self.assertTrue((self.private / "launch").is_file())

    def test_uninstall_refuses_symlink_host_files(self):
        for name in ("launch", "native_host.py"):
            with self.subTest(name=name):
                install(self.home, EXT)
                host_file = self.private / name
                original = host_file.read_bytes()
                target = self.home / ("outside-" + name)
                target.write_text("keep")
                host_file.unlink()
                host_file.symlink_to(target)

                with self.assertRaises(ValueError):
                    uninstall(self.home, EXT)

                self.assertEqual(target.read_text(), "keep")
                self.assertTrue(self.manifest.is_file())
                self.assertTrue(self.private.is_dir())

                host_file.unlink()
                host_file.write_bytes(original)
                target.unlink()
                uninstall(self.home, EXT)

    def test_uninstall_refuses_symlink_private_directory(self):
        install(self.home, EXT)
        elsewhere = self.home / "outside-host"
        elsewhere.mkdir()
        for name in ("launch", "native_host.py"):
            (elsewhere / name).write_text("keep")
        original = self.home / "original-host"
        self.private.rename(original)
        self.private.symlink_to(elsewhere, target_is_directory=True)

        with self.assertRaises(ValueError):
            uninstall(self.home, EXT)

        self.assertTrue(self.manifest.is_file())
        self.assertEqual(sorted(p.name for p in elsewhere.iterdir()),
                         ["launch", "native_host.py"])
        self.assertEqual((elsewhere / "launch").read_text(), "keep")
        self.assertTrue((original / "launch").is_file())
        self.assertTrue((original / "native_host.py").is_file())
