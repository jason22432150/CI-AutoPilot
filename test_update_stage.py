import io
import os
import stat
import tarfile
import tempfile
import unittest
import zipfile
from pathlib import Path
from update_stage import stage_package

class TestStage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.package = self.root / "package.zip"

    def zip(self, entries):
        with zipfile.ZipFile(self.package, "w") as archive:
            for name, data, mode in entries:
                item = zipfile.ZipInfo(name)
                # Preserve deliberately malformed names on every host: the
                # constructor normalizes Windows separators and truncates NUL.
                item.filename = name
                item.create_system = 3
                item.external_attr = mode << 16
                archive.writestr(item, data)

    def windows(self, extra=()):
        self.zip([("CI-AutoPilot/CI-AutoPilot.exe", b"binary", stat.S_IFREG | 0o755), *extra])

    def assert_rejected(self, target="windows-x64"):
        before = set(self.root.glob(".ci-autopilot-extract-*"))
        with self.assertRaises((ValueError, OSError, RuntimeError)):
            stage_package(self.package, self.root, target)
        self.assertEqual(set(self.root.glob(".ci-autopilot-extract-*")), before)

    def test_windows_stage(self):
        self.windows()
        app = stage_package(self.package, self.root, "windows-x64")
        self.assertEqual((app / "CI-AutoPilot.exe").read_bytes(), b"binary")

    def test_reject_paths_and_collisions(self):
        for name in ("../escape", "/CI-AutoPilot/escape", "CI-AutoPilot/../escape",
                     "CI-AutoPilot/a\\b", "CI-AutoPilot/CON", "CI-AutoPilot/ci-autopilot.EXE",
                     "CI-AutoPilot/CI-AutoPilot.exe/child"):
            with self.subTest(name=name):
                self.windows([(name, b"bad", stat.S_IFREG | 0o644)])
                self.assert_rejected()
        self.assertFalse((self.root / "escape").exists())

    def test_reject_windows_link(self):
        self.windows([("CI-AutoPilot/link", b"CI-AutoPilot.exe", stat.S_IFLNK | 0o777)])
        self.assert_rejected()

    def test_macos_metadata_and_executable(self):
        self.zip([("CI-AutoPilot.app/Contents/MacOS/CI-AutoPilot", b"binary", stat.S_IFREG | 0o755),
                  ("__MACOSX/CI-AutoPilot.app/._Contents", b"metadata", stat.S_IFREG | 0o644)])
        app = stage_package(self.package, self.root, "macos-arm64")
        self.assertEqual((app / "Contents/MacOS/CI-AutoPilot").read_bytes(), b"binary")
        self.assertFalse((app.parent / "__MACOSX").exists())

    def test_macos_reject_link_ancestor_or_escape(self):
        for link, child in (("../../outside", False), ("Contents", True)):
            items = [("CI-AutoPilot.app/Contents/MacOS/CI-AutoPilot", b"binary", stat.S_IFREG | 0o755),
                     ("CI-AutoPilot.app/alias", link.encode(), stat.S_IFLNK | 0o777)]
            if child:
                items.append(("CI-AutoPilot.app/alias/evil", b"bad", stat.S_IFREG | 0o644))
            self.zip(items)
            self.assert_rejected("macos-arm64")

    def test_linux_tar_stage(self):
        self.package = self.root / "package.tar.gz"
        with tarfile.open(self.package, "w:gz") as archive:
            info = tarfile.TarInfo("CI-AutoPilot/CI-AutoPilot")
            info.size = 6
            info.mode = 0o755
            archive.addfile(info, io.BytesIO(b"binary"))
        app = stage_package(self.package, self.root, "linux-x64")
        self.assertEqual((app / "CI-AutoPilot").read_bytes(), b"binary")

    def test_linux_reject_special_member(self):
        self.package = self.root / "package.tar.gz"
        with tarfile.open(self.package, "w:gz") as archive:
            info = tarfile.TarInfo("CI-AutoPilot/fifo")
            info.type = tarfile.FIFOTYPE
            archive.addfile(info)
        self.assert_rejected("linux-x64")

    def test_reject_original_zip_name_even_if_python_normalizes_it(self):
        for name in ("CI-AutoPilot/a\\b", "CI-AutoPilot/a\x00b"):
            with self.subTest(name=name):
                self.windows([(name, b"bad", stat.S_IFREG | 0o644)])
                with zipfile.ZipFile(self.package) as archive:
                    self.assertEqual(archive.infolist()[-1].orig_filename, name)
                with self.assertRaisesRegex(ValueError, "Invalid archive path"):
                    stage_package(self.package, self.root, "windows-x64")
                self.assertEqual(list(self.root.glob(".ci-autopilot-extract-*")), [])
