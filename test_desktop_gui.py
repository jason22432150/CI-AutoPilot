"""Real Tk widgets with temporary local data; no network or browser side effects."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import tkinter as tk
from desktop import App
from projects import new_project, save_projects
from ledger import Ledger

@unittest.skipUnless(os.getenv("CI_AUTOPILOT_GUI_TEST") == "1",
                     "Run with CI_AUTOPILOT_GUI_TEST=1 and a graphical session")
class TestDesktopGUI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.config_path = Path(self.tmp.name) / "config.json"
        self.ledger_path = Path(self.tmp.name) / "ledger.sqlite"
        self.cfg = new_project(dict(repo="owner/repo", ids="1",
                                    url="https://chatgpt.com/c/abc", notifications="0"))
        save_projects(self.config_path, [self.cfg])
        self.root = tk.Tk()
        self.addCleanup(self.destroy_root)
        self.errors = []
        self.root.report_callback_exception = lambda *args: self.errors.append(args)
        self.app = App(self.root, self.config_path, self.ledger_path)
        self.root.update()

    def destroy_root(self):
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def test_widgets_and_multi_project(self):
        self.assertEqual(len(self.app.panels), 1)
        self.app.add(new_project(dict(repo="owner/other")))
        self.root.update()
        self.assertEqual(len(self.app.tabs.tabs()), 2)
        self.app.show_overview()
        self.root.update()
        self.app.save()
        self.assertFalse(self.errors)

    def test_handoff_and_stop(self):
        panel = self.app.panels[0]
        key = ("abc", ((101, 1, "success"),))
        panel.active = panel.config()
        panel.set_locked(True)
        panel.events.put((panel.generation, "ready", ("ready", key)))
        panel.drain()
        self.assertTrue(panel.ready)
        with patch("desktop.threading.Thread") as thread:
            panel.continue_chat()
            thread.return_value.start.assert_called_once()
        with patch("desktop.webbrowser.open", return_value=True) as browser:
            panel.events.put((panel.generation, "verified", key))
            panel.drain()
            browser.assert_called_once_with(self.cfg["url"])
        self.assertEqual(self.app.ledger.load_checkpoint(self.cfg), "awaiting_response")
        self.assertTrue(self.app.ledger.contains(self.cfg, key))
        panel.marker.insert(0, "[AUTO:HUMAN_REQUIRED]")
        panel.apply_marker()
        self.assertIsNone(panel.active)
        self.assertFalse(panel.ready)
        self.assertEqual(self.app.ledger.load_checkpoint(self.cfg), "stopped")
        self.assertFalse(self.errors)

    def test_pending_response_blocks_restart(self):
        panel = self.app.panels[0]
        self.app.ledger.checkpoint(self.cfg, "awaiting_response")
        with patch("desktop.threading.Thread") as thread:
            panel.start()
            thread.assert_not_called()
            self.assertIsNone(panel.active)
            panel.marker.insert(0, "[AUTO:WAIT_CI]")
            panel.apply_marker()
            thread.return_value.start.assert_called_once()
            self.assertEqual(self.app.ledger.load_checkpoint(self.cfg), "monitoring")
        self.assertFalse(self.errors)

    def test_stale_event_ignored(self):
        panel = self.app.panels[0]
        old = panel.generation
        panel.stop()
        panel.events.put((old, "ready", ("stale", ("sha", ((1, 1, "success"),)))))
        panel.drain()
        self.assertFalse(panel.ready)
        self.assertFalse(self.errors)
