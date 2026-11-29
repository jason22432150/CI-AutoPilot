import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from desktop_lock import desktop_lock, desktop_lock_path, DesktopBusy
from desktop import run_desktop

PROBE = """
import sys
from desktop_lock import desktop_lock, DesktopBusy
try:
    with desktop_lock(sys.argv[1]):
        pass
except DesktopBusy:
    sys.exit(9)
"""

class TestDesktopLock(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)

    def probe(self):
        return subprocess.run([sys.executable, "-c", PROBE, str(self.home)], timeout=20).returncode

    def test_lifetime_contention_and_release(self):
        with desktop_lock(self.home):
            self.assertEqual(self.probe(), 9)
        self.assertEqual(self.probe(), 0)
        self.assertTrue(desktop_lock_path(self.home).is_file())

    def test_abrupt_process_exit_releases_lock(self):
        script = """
import os, sys
from desktop_lock import desktop_lock
with desktop_lock(sys.argv[1]):
    os._exit(0)
"""
        result = subprocess.run([sys.executable, "-c", script, str(self.home)], timeout=20)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(self.probe(), 0)

    def test_unavailable_lock_fails_closed(self):
        desktop_lock_path(self.home).mkdir()
        with self.assertRaises(DesktopBusy):
            with desktop_lock(self.home):
                self.fail("Must not run without lock")

    def test_duplicate_launch_does_not_initialize_app(self):
        with desktop_lock(self.home), patch("desktop.tk.Tk") as root, patch(
                "desktop.App") as app, patch("desktop.messagebox.showwarning") as warning:
            # A separate process is used above for OS lock semantics; here
            # mock explicit contention to exercise the GUI rejection branch.
            with patch("desktop.desktop_lock", side_effect=DesktopBusy()):
                self.assertEqual(run_desktop(self.home), 1)
            app.assert_not_called()
            warning.assert_called_once()
            root.return_value.destroy.assert_called_once()

    def test_gui_lifetime_owns_lock(self):
        with patch("desktop.tk.Tk") as root, patch("desktop.App") as app:
            app.side_effect = lambda *args: self.assertEqual(self.probe(), 9)
            root.return_value.mainloop.side_effect = lambda: self.assertEqual(self.probe(), 9)
            self.assertEqual(run_desktop(self.home), 0)
        self.assertEqual(self.probe(), 0)
