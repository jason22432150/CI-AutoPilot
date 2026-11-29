import unittest
from unittest.mock import patch
from build_package import target
from desktop import self_test

class TestPackaging(unittest.TestCase):
    def test_target_names(self):
        for system, machine, expected in (
            ("darwin", "arm64", "macos-arm64"),
            ("darwin", "x86_64", "macos-x64"),
            ("win32", "AMD64", "windows-x64"),
            ("linux", "aarch64", "linux-arm64"),
            ("linux", "x86_64", "linux-x64"),
        ):
            with patch("build_package.sys.platform", system), patch("build_package.platform.machine", return_value=machine):
                self.assertEqual(target(), expected)

    def test_smoke(self):
        self.assertEqual(self_test(), 0)
