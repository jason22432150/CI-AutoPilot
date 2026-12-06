"""Real Tk widgets with temporary local data; no network or browser side effects."""
import os
import sqlite3
import sys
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
        self.app = App(self.root, self.config_path, self.ledger_path,
                       Path(self.tmp.name) / "agent.sqlite")
        self.addCleanup(self.app.tray.close)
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

    def test_agent_start_stop_and_lock(self):
        panel = self.app.panels[0]
        panel.fields["agent_session"].set("0199a213-81c0-7800-8aa1-bbab2a035a53")
        panel.fields["agent_workspace"].set(str(Path(self.tmp.name)))
        with patch("desktop.messagebox.askyesno", return_value=True), patch("desktop.threading.Thread") as thread:
            self.assertTrue(panel.start_agent())
            thread.return_value.start.assert_called_once()
        self.assertEqual(panel.active["_mode"], "agent")
        panel.stop()
        self.assertTrue(panel.cancel.is_set())
        self.assertIsNotNone(panel.active)
        panel.events.put((panel.generation, "agent_done", "HUMAN_REQUIRED"))
        panel.drain()
        self.assertIsNone(panel.active)
        self.assertEqual(str(panel.marker_button.cget("state")), "disabled")
        panel.marker.insert(0, "[AUTO:WAIT_CI]")
        self.assertEqual(str(panel.marker_button.cget("state")), "normal")
        self.assertFalse(self.errors)

    def test_agent_conflict_blocks_web_and_agent(self):
        panel = self.app.panels[0]
        panel.active = {**panel.config(), "_mode": "agent",
                        "agent_session": "session", "agent_workspace": str(Path(self.tmp.name))}
        self.app.add(new_project(dict(repo="owner/repo", ids="1", url="https://chatgpt.com/c/other")))
        other = self.app.panels[1]
        with patch("desktop.messagebox.showerror") as error, patch("desktop.threading.Thread") as thread:
            other.start()
            error.assert_called_once()
            thread.assert_not_called()
        self.assertIsNone(other.active)

    def test_tray_actions_dispatch_on_gui_thread(self):
        with patch.object(self.app.tray, "start", return_value=True):
            self.app.enable_tray()
        self.app.tray.events.put("ready")
        self.app.tray.events.put("show")
        self.app.tray.events.put("stop")
        with patch.object(self.app, "stop_all") as stop:
            self.assertTrue(self.app.handle_tray())
            stop.assert_called_once()
        self.assertEqual(self.app.tray_status.get(), self.app.tray_name + "已啟動")
        self.app.tray.events.put("unavailable")
        self.app.handle_tray()
        self.assertIn("Dock" if sys.platform == "darwin" else "工作列", self.app.tray_status.get())
        self.assertFalse(self.errors)

    def test_full_repo_url_and_blank_workflow(self):
        panel = self.app.panels[0]
        panel.fields["repo"].set("https://github.com/owner/repo")
        panel.fields["ids"].set("")
        with patch("desktop.messagebox.showerror") as error, patch("desktop.threading.Thread") as thread:
            panel.start()
            self.assertIn("選擇分支與 CI", error.call_args.args[1])
            thread.assert_not_called()
            panel.discover()
            thread.return_value.start.assert_called_once()
        self.assertEqual(panel.fields["repo"].get(), "owner/repo")
        self.assertIsNone(panel.active)
        self.assertFalse(self.errors)

    def test_start_accepts_full_repo_url(self):
        panel = self.app.panels[0]
        panel.fields["repo"].set("https://github.com/owner/repo/actions")
        panel.fields["ids"].set("1，2")
        with patch("desktop.threading.Thread") as thread:
            panel.start()
            thread.return_value.start.assert_called_once()
        self.assertEqual(panel.active["repo"], "owner/repo")
        self.assertEqual(self.app.ledger.load_checkpoint(panel.active), "monitoring")
        panel.stop()
        self.assertFalse(self.errors)

    def test_disabled_buttons_are_distinct_and_inert(self):
        panel = self.app.panels[0]
        self.assertTrue(panel.next_button.instate(["disabled"]))
        self.assertTrue(panel.next_button.cget("text").startswith("⊘ "))
        self.assertTrue(panel.marker_button.instate(["disabled"]))
        before = panel.status.get()
        panel.marker_button.invoke()
        panel.apply_marker()
        self.assertEqual(panel.status.get(), before)
        with patch("desktop.threading.Thread"):
            panel.start()
        for button in (panel.start_button, panel.discover_button,
                       panel.reset_button, panel.agent_button, panel.next_button):
            self.assertTrue(button.instate(["disabled"]))
            self.assertTrue(button.cget("text").startswith("⊘ "))
            self.assertEqual(str(button.cget("takefocus")), "0")
        panel.events.put((panel.generation, "ready", ("ready", ("sha", ((1, 1, "success"),)))))
        panel.drain()
        self.assertFalse(panel.next_button.instate(["disabled"]))
        self.assertEqual(panel.next_button.cget("text"), "複製繼續並開啟對話")
        panel.stop()
        self.assertEqual(panel.start_button.cget("text"), "開始監控")
        self.assertTrue(panel.next_button.instate(["disabled"]))
        self.assertFalse(self.errors)

    def test_empty_marker_button_restores_with_text(self):
        panel = self.app.panels[0]
        panel.marker.insert(0, "   ")
        self.assertTrue(panel.marker_button.instate(["disabled"]))
        panel.marker.delete(0, "end")
        panel.marker.insert(0, "[AUTO:WAIT_CI]")
        self.assertFalse(panel.marker_button.instate(["disabled"]))
        self.assertEqual(panel.marker_button.cget("text"), "確認 AI 狀態")
        panel.marker.delete(0, "end")
        self.assertTrue(panel.marker_button.instate(["disabled"]))
        self.assertFalse(self.errors)

    def test_repeated_poll_only_logs_once(self):
        panel = self.app.panels[0]
        for _ in range(3):
            panel.events.put((panel.generation, "poll", "same CI status"))
        panel.drain()
        self.assertEqual(panel.log.get("1.0", "end").count("same CI status"), 1)
        panel.events.put((panel.generation, "poll", "new CI status"))
        panel.drain()
        self.assertIn("new CI status", panel.log.get("1.0", "end"))
        self.assertFalse(self.errors)

    def test_workflow_names_are_scoped_to_repo_and_generation(self):
        panel = self.app.panels[0]
        panel.events.put((panel.generation, "workflow_names", ("owner/repo", {1: "Rust backend CI"})))
        panel.drain()
        self.assertEqual(panel.workflow_label.get(), "Rust backend CI")
        panel.fields["repo"].set("owner/other")
        self.assertIn("名稱待查詢", panel.workflow_label.get())
        panel.fields["repo"].set("owner/repo")
        self.assertEqual(panel.workflow_label.get(), "Rust backend CI")
        panel.events.put((panel.generation - 1, "workflow_names", ("owner/repo", {1: "stale"})))
        panel.drain()
        self.assertEqual(panel.workflow_label.get(), "Rust backend CI")
        self.assertFalse(self.errors)

    def test_update_button_state_and_explicit_open(self):
        with patch("desktop.threading.Thread") as thread:
            self.app.start_update_check()
            self.app.start_update_check()
            thread.assert_called_once()
        self.assertTrue(self.app.update_button.instate(["disabled"]))
        self.assertTrue(self.app.download_button.instate(["disabled"]))
        url = "https://github.com/jason22432150/CI-AutoPilot/actions/runs/20/artifacts/45"
        candidate = dict(url=url, commit="b"*40, target="macos-arm64",
                         digest="sha256:"+"c"*64, size=100)
        self.app.update_events.put(("可用 Alpha 建置", candidate))
        self.app.drain_update()
        self.assertFalse(self.app.update_button.instate(["disabled"]))
        self.assertFalse(self.app.download_button.instate(["disabled"]))
        with patch("desktop.webbrowser.open") as browser:
            self.app.open_update()
            browser.assert_called_once_with(url)
        self.assertFalse(self.errors)

    def test_verify_download_button_and_cancel(self):
        candidate = dict(url="https://github.com/jason22432150/CI-AutoPilot/actions/runs/20/artifacts/45",
                         commit="b"*40, target="macos-arm64", digest="sha256:"+"c"*64, size=100)
        self.assertTrue(self.app.verify_button.instate(["disabled"]))
        self.app.update_events.put(("可用建置", candidate))
        self.app.drain_update()
        self.assertFalse(self.app.verify_button.instate(["disabled"]))
        with patch("desktop.filedialog.askopenfilename", return_value=""), patch("desktop.threading.Thread") as thread:
            self.app.start_verify_download()
            thread.assert_not_called()
        self.assertFalse(self.app.update_pending)
        with patch("desktop.filedialog.askopenfilename", return_value="artifact.zip"), patch("desktop.threading.Thread") as thread:
            self.app.start_verify_download()
            thread.assert_called_once()
        self.assertTrue(self.app.verify_button.instate(["disabled"]))
        self.assertTrue(self.app.update_button.instate(["disabled"]))
        self.app.update_events.put(("驗證通過", candidate))
        self.app.drain_update()
        self.assertFalse(self.app.verify_button.instate(["disabled"]))
        self.assertFalse(self.errors)

    def test_download_cancel_and_control_states(self):
        candidate = dict(url="https://github.com/jason22432150/CI-AutoPilot/actions/runs/20/artifacts/45",
                         artifact_id=45, commit="b"*40, target="macos-arm64",
                         digest="sha256:"+"c"*64, size=100)
        self.app.update_events.put(("可用建置", candidate))
        self.app.drain_update()
        self.assertFalse(self.app.transfer_button.instate(["disabled"]))
        with patch("desktop.filedialog.askdirectory", return_value=str(Path(self.tmp.name))), patch("desktop.threading.Thread") as thread:
            self.app.start_download()
            thread.assert_called_once()
        self.assertTrue(self.app.update_pending)
        self.assertFalse(self.app.cancel_download_button.instate(["disabled"]))
        self.assertTrue(self.app.transfer_button.instate(["disabled"]))
        self.app.cancel_download()
        self.assertTrue(self.app.download_cancel.is_set())
        self.app.update_events.put(("已取消下載", candidate))
        self.app.drain_update()
        self.assertIsNone(self.app.download_cancel)
        self.assertFalse(self.app.transfer_button.instate(["disabled"]))
        self.assertTrue(self.app.cancel_download_button.instate(["disabled"]))
        self.assertFalse(self.errors)

    def test_prepare_requires_idle_packaged_app(self):
        panel = self.app.panels[0]
        candidate = dict(url="https://github.com/jason22432150/CI-AutoPilot/actions/runs/20/artifacts/45",
                         artifact_id=45, commit="b"*40, target="macos-arm64",
                         digest="sha256:"+"c"*64, size=100)
        self.app.update_events.put(("可用建置", candidate))
        self.app.drain_update()
        self.assertTrue(self.app.prepare_button.instate(["disabled"]))
        self.app.install_path = Path(self.tmp.name) / "CI-AutoPilot.app"
        self.app.sync_prepare_button()
        self.assertFalse(self.app.prepare_button.instate(["disabled"]))
        panel.active = panel.config()
        self.app.sync_prepare_button()
        self.assertTrue(self.app.prepare_button.instate(["disabled"]))
        with patch("desktop.filedialog.askopenfilename") as picker:
            self.app.start_prepare()
            picker.assert_not_called()
        panel.active = None
        self.app.sync_prepare_button()
        with patch("desktop.filedialog.askopenfilename", return_value="artifact.zip"), patch(
                "desktop.filedialog.askdirectory", return_value=self.tmp.name), patch(
                "desktop.messagebox.askyesno", return_value=True), patch("desktop.threading.Thread") as thread:
            self.app.start_prepare()
            thread.assert_called_once()
        self.assertTrue(self.app.preparing)
        self.assertTrue(self.app.prepare_button.instate(["disabled"]))
        self.app.update_events.put(("安裝準備完成", candidate))
        self.app.drain_update()
        self.assertFalse(self.app.preparing)
        self.assertFalse(self.errors)

    def test_install_requires_known_commit_and_idle(self):
        panel = self.app.panels[0]
        self.app.install_path = Path(self.tmp.name) / "CI-AutoPilot.app"
        candidate = dict(url="https://github.com/jason22432150/CI-AutoPilot/actions/runs/20/artifacts/45",
                         artifact_id=45, commit="b"*40, target="macos-arm64",
                         digest="sha256:"+"c"*64, size=100)
        self.app.update_events.put(("可用建置", candidate))
        self.app.drain_update()
        self.assertTrue(self.app.install_button.instate(["disabled"]))
        self.app.build_info = dict(target="macos-arm64", commit="a"*40)
        self.app.sync_prepare_button()
        self.assertFalse(self.app.install_button.instate(["disabled"]))
        panel.active = panel.config()
        self.app.sync_prepare_button()
        self.assertTrue(self.app.install_button.instate(["disabled"]))
        panel.active = None
        with patch("desktop.filedialog.askopenfilename", return_value="artifact.zip"), patch(
                "desktop.filedialog.askdirectory", return_value=self.tmp.name), patch(
                "desktop.messagebox.askyesno", return_value=True), patch("desktop.threading.Thread"):
            self.app.start_install()
        self.assertTrue(self.app.handoff_pending)
        self.assertTrue(self.app.install_button.instate(["disabled"]))
        pair = (Path(self.tmp.name) / "exe", Path(self.tmp.name) / "plan.json")
        self.app.handoff_events.put((pair, candidate))
        with patch("desktop.messagebox.askyesno", return_value=False), patch("desktop.launch_helper") as launch:
            self.assertTrue(self.app.finish_install())
            launch.assert_not_called()
        self.assertFalse(self.app.handoff_pending)
        self.assertFalse(self.errors)

    @unittest.skipUnless(sys.platform == "darwin", "macOS native status item")
    def test_native_menu_status_item_lifecycle(self):
        from mac_menu import MacMenuBridge
        bridge = self.app.tray
        self.assertIsInstance(bridge, MacMenuBridge)
        self.assertTrue(bridge.start())
        self.assertTrue(self.app.handle_tray())
        bridge.set_counts(3, 2, 1)
        self.assertEqual(bridge.item.button().title(), "CI 2/1")
        self.assertIn("專案 3", bridge.summary.title())
        original = bridge.item
        self.assertTrue(bridge.start())
        self.assertEqual(bridge.item, original)
        show = bridge.menu.itemAtIndex_(2)
        self.assertEqual(show.tag(), 1)
        bridge.target.dispatchAction_(show)
        self.assertEqual(bridge.drain(), ["show"])
        bridge.close()
        self.assertIsNone(bridge.item)
        self.assertFalse(self.errors)

    def test_direct_continue_from_pending_response(self):
        panel = self.app.panels[0]
        self.app.ledger.claim_guarded(self.cfg, ("sha", ((1, 1, "success"),)))
        panel.marker.insert(0, "[AUTO:CONTINUE]")
        with patch("desktop.messagebox.askyesno", return_value=True), patch(
                "desktop.webbrowser.open", return_value=True) as browser, patch(
                "desktop.threading.Thread") as thread:
            panel.apply_marker()
            browser.assert_called_once_with(self.cfg["url"])
            thread.assert_not_called()
        self.assertEqual(self.root.clipboard_get(), self.cfg["message"])
        self.assertIsNotNone(panel.active)
        self.assertEqual(self.app.ledger.load_checkpoint(self.cfg), "awaiting_response")
        self.assertEqual(self.app.ledger.budget(self.cfg)[:2], (2, 0))
        self.assertEqual(len(self.app.ledger.history(self.cfg)), 1)
        panel.marker.insert(0, "[AUTO:COMPLETED]")
        panel.apply_marker()
        self.assertIsNone(panel.active)
        self.assertFalse(self.errors)

    def test_direct_continue_cancel_and_missing_pending(self):
        panel = self.app.panels[0]
        with patch("desktop.messagebox.askyesno", return_value=False) as ask, patch(
                "desktop.webbrowser.open") as browser:
            panel.marker.insert(0, "[AUTO:CONTINUE]")
            panel.apply_marker()
            ask.assert_not_called()
            self.assertEqual(panel.marker_text.get(), "")
            self.app.ledger.checkpoint(self.cfg, "awaiting_response")
            panel.marker.insert(0, "[AUTO:CONTINUE]")
            panel.apply_marker()
            ask.assert_called_once()
            browser.assert_not_called()
            self.assertEqual(panel.marker_text.get(), "[AUTO:CONTINUE]")
        self.assertEqual(self.app.ledger.budget(self.cfg)[:2], (0, 0))
        self.assertEqual(self.app.ledger.load_checkpoint(self.cfg), "awaiting_response")
        self.assertFalse(self.errors)

    def test_stale_wait_ci_cannot_restart_or_replace_monitor(self):
        panel = self.app.panels[0]
        ledger = self.app.ledger
        with patch("desktop.threading.Thread") as thread:
            for phase in ("stopped", "paused", "ready", "verifying"):
                ledger.checkpoint(self.cfg, phase)
                panel.marker.insert(0, "[AUTO:WAIT_CI]")
                panel.apply_marker()
                self.assertEqual(ledger.load_checkpoint(self.cfg), phase)
                self.assertIsNone(panel.active)
                self.assertEqual(panel.marker_text.get(), "")
            thread.assert_not_called()
            ledger.checkpoint(self.cfg, "awaiting_response")
            panel.marker.insert(0, "[AUTO:WAIT_CI]")
            panel.apply_marker()
            thread.return_value.start.assert_called_once()
            generation = panel.generation
            cancel = panel.cancel
            panel.marker.insert(0, "[AUTO:WAIT_CI]")
            panel.apply_marker()
            self.assertEqual(panel.generation, generation)
            self.assertIs(panel.cancel, cancel)
            self.assertFalse(cancel.is_set())
            thread.return_value.start.assert_called_once()
            self.assertEqual(panel.marker_text.get(), "")
        self.assertFalse(self.errors)

    def test_wait_ci_atomic_transition_failure_keeps_state(self):
        panel = self.app.panels[0]
        self.app.ledger.checkpoint(self.cfg, "awaiting_response")
        with patch.object(self.app.ledger, "resume_wait_ci", return_value=False), patch(
                "desktop.threading.Thread") as thread:
            panel.marker.insert(0, "[AUTO:WAIT_CI]")
            panel.apply_marker()
            thread.assert_not_called()
        self.assertIsNone(panel.active)
        self.assertEqual(self.app.ledger.load_checkpoint(self.cfg), "awaiting_response")
        self.assertFalse(self.errors)

    def test_chrome_handoff_uses_existing_ci_receipt_without_opening_browser(self):
        from native_host import take_handoff
        panel = self.app.panels[0]
        key = ("abc", ((101, 1, "success"),))
        panel.active = panel.config()
        panel.set_locked(True)
        panel.events.put((panel.generation, "ready", ("ready", key)))
        panel.drain()
        with patch("desktop.threading.Thread"):
            panel.continue_chat(browser_handoff=True)
        with patch("desktop.webbrowser.open") as browser:
            panel.events.put((panel.generation, "verified", key))
            panel.drain()
            browser.assert_not_called()
        self.assertTrue(self.app.ledger.contains(self.cfg, key))
        request = {"version": 2, "type": "take_handoff", "id": "a"*32, "url": self.cfg["url"]}
        handoff = take_handoff(self.ledger_path, request)["handoff"]
        self.assertEqual(handoff["url"], self.cfg["url"])
        self.assertEqual(handoff["message"], self.cfg["message"])
        self.assertRegex(handoff["turn_id"], r"^[0-9a-f]{32}$")
        self.assertIsNone(take_handoff(self.ledger_path, request)["handoff"])
        panel.stop()
        self.assertFalse(self.errors)

    def _pending_chrome_status(self, marker="[AUTO:WAIT_CI]", run_id=101):
        from native_host import report_status, take_handoff
        panel = self.app.panels[0]
        self.assertTrue(self.app.ledger.claim_guarded(
            self.cfg, ("sha", ((run_id, 1, "success"),)), browser_handoff=True)[0])
        panel.active = panel.config()
        panel.browser_handoff = True
        panel.remote_status_pending = True
        panel.set_locked(True)
        handoff = take_handoff(self.ledger_path, {
            "version": 2, "type": "take_handoff", "id": "a" * 32,
            "url": self.cfg["url"]})["handoff"]
        self.assertTrue(report_status(self.ledger_path, {
            "version": 2, "type": "report_status", "id": "b" * 32,
            "url": self.cfg["url"], "turn_id": handoff["turn_id"],
            "marker": marker})["accepted"])
        return panel

    def test_remote_status_idle_does_not_poll(self):
        panel = self.app.panels[0]
        panel.active = panel.config()
        with patch.object(self.app.ledger, "peek_status") as consume:
            panel.poll_remote_status()
            consume.assert_not_called()

    def test_remote_status_busy_then_recovers(self):
        panel = self._pending_chrome_status()
        writer = sqlite3.connect(self.ledger_path)
        try:
            writer.execute("BEGIN EXCLUSIVE")
            panel.poll_remote_status()
            self.assertEqual(panel.remote_status_failures, 1)
            self.assertIn("暫時鎖定", panel.status.get())
            self.assertTrue(panel.remote_status_pending)
        finally:
            writer.rollback()
            writer.close()
        panel.remote_status_due = 0
        with patch.object(panel, "apply_status_tag") as apply:
            panel.poll_remote_status()
            apply.assert_called_once()
            args, kwargs = apply.call_args
            self.assertEqual(args, ("WAIT_CI",))
            self.assertEqual(kwargs["source"], "chrome")
            self.assertTrue(kwargs["require_turn"])
            self.assertRegex(kwargs["expected_turn"], r"^[0-9a-f]{32}$")
            self.assertEqual(panel.remote_status_failures, 0)
            self.assertFalse(panel.remote_status_pending)
            panel.poll_remote_status()
            apply.assert_called_once()
        self.assertFalse(self.errors)

    def test_remote_status_persistent_busy_pauses_without_database_writes(self):
        panel = self._pending_chrome_status()
        generation = panel.generation
        writer = sqlite3.connect(self.ledger_path)
        try:
            writer.execute("BEGIN EXCLUSIVE")
            with patch.object(self.app.ledger, "checkpoint") as checkpoint, patch.object(
                    self.app.ledger, "revoke_browser") as revoke, patch.object(
                    panel, "apply_status_tag") as apply:
                for _ in range(3):
                    panel.remote_status_due = 0
                    panel.poll_remote_status()
                checkpoint.assert_not_called()
                revoke.assert_not_called()
                apply.assert_not_called()
            self.assertIsNone(panel.active)
            self.assertFalse(panel.remote_status_pending)
            self.assertGreater(panel.generation, generation)
            self.assertIn("已安全暫停", panel.status.get())
            self.assertIn("勿重複", panel.log.get("1.0", "end"))
        finally:
            writer.rollback()
            writer.close()
        self.assertEqual(self.app.ledger.load_checkpoint(self.cfg), "awaiting_response")
        self.assertEqual(self.app.ledger.consume_status(self.cfg), (True, "WAIT_CI"))
        self.assertFalse(self.errors)

    def test_remote_status_nonbusy_error_pauses_without_leaking_exception(self):
        panel = self._pending_chrome_status()
        with patch.object(self.app.ledger, "peek_status_record",
                          side_effect=sqlite3.DatabaseError("private path")):
            panel.poll_remote_status()
        self.assertIsNone(panel.active)
        self.assertIn("資料庫讀取或交易失敗", panel.status.get())
        self.assertNotIn("private path", panel.log.get("1.0", "end"))
        self.assertEqual(self.app.ledger.consume_status(self.cfg), (True, "WAIT_CI"))

    def test_manual_marker_and_report_retained_if_transition_fails(self):
        panel = self._pending_chrome_status()
        panel.marker.insert(0, "[AUTO:WAIT_CI]")
        with patch.object(self.app.ledger, "resume_wait_ci",
                          side_effect=sqlite3.OperationalError("busy")), patch(
                              "desktop.messagebox.showerror"), patch("desktop.threading.Thread") as thread:
            panel.apply_marker()
            thread.assert_not_called()
        self.assertEqual(panel.marker_text.get(), "[AUTO:WAIT_CI]")
        self.assertFalse(panel.remote_status_pending)
        self.assertEqual(self.app.ledger.peek_status(self.cfg), (True, "WAIT_CI"))

    def test_manual_stop_failure_retains_marker_and_pending_report(self):
        panel = self._pending_chrome_status("[AUTO:COMPLETED]")
        panel.marker.insert(0, "[AUTO:COMPLETED]")
        with patch.object(self.app.ledger, "checkpoint",
                          side_effect=sqlite3.OperationalError("busy")), patch.object(
                              panel, "alert") as alert:
            panel.apply_marker()
            alert.assert_not_called()
        self.assertEqual(panel.marker_text.get(), "[AUTO:COMPLETED]")
        self.assertEqual(self.app.ledger.peek_status(self.cfg), (True, "COMPLETED"))
        self.assertIsNone(panel.active)

    def test_manual_marker_checkpoint_read_failure_preserves_input(self):
        panel = self._pending_chrome_status()
        panel.marker.insert(0, "[AUTO:CONTINUE]")
        with patch.object(self.app.ledger, "load_checkpoint",
                          side_effect=sqlite3.OperationalError("busy")), patch(
                              "desktop.messagebox.askyesno") as ask, patch(
                              "desktop.webbrowser.open") as browser:
            panel.apply_marker()
            ask.assert_not_called()
            browser.assert_not_called()
        self.assertEqual(panel.marker_text.get(), "[AUTO:CONTINUE]")
        self.assertEqual(self.app.ledger.peek_status(self.cfg), (True, "WAIT_CI"))

    def test_remote_wait_ci_transition_clears_report_once(self):
        panel = self._pending_chrome_status()
        with patch("desktop.threading.Thread") as thread:
            panel.poll_remote_status()
            panel.poll_remote_status()
            thread.return_value.start.assert_called_once()
        self.assertEqual(self.app.ledger.load_checkpoint(self.cfg), "monitoring")
        self.assertEqual(self.app.ledger.peek_status(self.cfg), (False, None))

    def test_remote_wait_ci_failure_leaves_pending_for_recovery(self):
        panel = self._pending_chrome_status()
        with patch.object(self.app.ledger, "resume_wait_ci", return_value=False), patch(
                "desktop.threading.Thread") as thread:
            panel.poll_remote_status()
            panel.poll_remote_status()
            thread.assert_not_called()
        self.assertEqual(self.app.ledger.peek_status(self.cfg), (True, "WAIT_CI"))
        self.assertFalse(panel.remote_status_pending)
        panel.stop(record=False, preserve_response=True)
        panel.restore_hint(panel.config())
        self.assertIn("尚未套用", panel.status.get())
        with patch.object(panel, "apply_status_tag") as apply:
            panel.show_pending_status()
            apply.assert_not_called()
        self.assertIn("[AUTO:WAIT_CI]", panel.status.get())
        self.assertEqual(panel.marker_text.get(), "")
        self.assertEqual(self.app.ledger.peek_status(self.cfg), (True, "WAIT_CI"))

    def test_remote_continue_cancel_keeps_report_without_reprompt(self):
        panel = self._pending_chrome_status("[AUTO:CONTINUE]")
        with patch("desktop.messagebox.askyesno", return_value=False) as ask, patch(
                "desktop.webbrowser.open") as browser:
            panel.poll_remote_status()
            panel.poll_remote_status()
            ask.assert_called_once()
            browser.assert_not_called()
        self.assertEqual(self.app.ledger.budget(self.cfg)[:2], (1, 0))
        self.assertEqual(self.app.ledger.peek_status(self.cfg), (True, "CONTINUE"))

    def test_remote_continue_confirm_commits_before_open(self):
        panel = self._pending_chrome_status("[AUTO:CONTINUE]")
        def opened(url):
            self.assertEqual(self.app.ledger.peek_status(self.cfg), (False, None))
            self.assertEqual(self.app.ledger.budget(self.cfg)[:2], (2, 0))
            return True
        with patch("desktop.messagebox.askyesno", return_value=True), patch(
                "desktop.webbrowser.open", side_effect=opened) as browser:
            panel.poll_remote_status()
            panel.poll_remote_status()
            browser.assert_called_once_with(self.cfg["url"])
        self.assertEqual(self.app.ledger.load_checkpoint(self.cfg), "awaiting_response")

    def test_remote_continue_rejects_changed_turn_during_dialog(self):
        panel = self._pending_chrome_status("[AUTO:CONTINUE]")
        ledger = self.app.ledger
        _, old = ledger.response_turn(self.cfg)
        def competing_claim(*args, **kwargs):
            self.assertTrue(ledger.claim_direct(self.cfg, expected_turn=old)[0])
            return True
        with patch("desktop.messagebox.askyesno", side_effect=competing_claim), patch(
                "desktop.webbrowser.open") as browser:
            panel.poll_remote_status()
            browser.assert_not_called()
        self.assertEqual(ledger.budget(self.cfg)[:2], (2, 0))
        self.assertNotEqual(ledger.response_turn(self.cfg)[1], old)
        self.assertIn("輪次已變更", panel.status.get())

    def test_remote_continue_blocks_reentrant_manual_and_clears_old_draft(self):
        panel = self._pending_chrome_status("[AUTO:CONTINUE]")
        panel.marker.insert(0, "[AUTO:CONTINUE]")
        calls = []
        def confirm(*args, **kwargs):
            calls.append(True)
            if len(calls) == 1:
                self.assertTrue(panel.marker_button.instate(["disabled"]))
                panel.apply_marker()
                panel.poll_remote_status()
            return True
        with patch("desktop.messagebox.askyesno", side_effect=confirm), patch(
                "desktop.webbrowser.open", return_value=True) as browser:
            panel.poll_remote_status()
            browser.assert_called_once_with(self.cfg["url"])
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.app.ledger.budget(self.cfg)[:2], (2, 0))
        self.assertEqual(panel.marker_text.get(), "")
        self.assertFalse(panel.response_applying)

    def test_remote_stop_tags_and_unknown_stop_once(self):
        for run_id, (marker, tag) in enumerate((
                ("[AUTO:COMPLETED]", "COMPLETED"),
                ("[AUTO:HUMAN_REQUIRED]", "HUMAN_REQUIRED"),
                ("[AUTO:CONTEXT_LIMIT]", "CONTEXT_LIMIT"),
                ("[AUTO:BLOCKED]", "BLOCKED"),
                ("unknown", "無法辨識 AI 狀態")), 101):
            with self.subTest(marker=marker):
                panel = self._pending_chrome_status(marker, run_id=run_id)
                with patch.object(panel, "alert") as alert, patch(
                        "desktop.webbrowser.open") as browser, patch(
                            "desktop.threading.Thread") as thread:
                    panel.poll_remote_status()
                    panel.poll_remote_status()
                    alert.assert_called_once()
                    browser.assert_not_called()
                    thread.assert_not_called()
                self.assertIsNone(panel.active)
                self.assertEqual(self.app.ledger.load_checkpoint(self.cfg), "stopped")
                self.assertEqual(self.app.ledger.peek_status(self.cfg), (False, None))
                self.assertIn(tag, panel.status.get())

    def test_remote_wait_ci_rejects_replaced_turn_after_peek(self):
        panel = self._pending_chrome_status("[AUTO:WAIT_CI]")
        ledger = self.app.ledger
        original = ledger.peek_status_record
        def competing_read(*args, **kwargs):
            record = original(*args, **kwargs)
            if record[0]:
                self.assertTrue(ledger.claim_direct(self.cfg, expected_turn=record[2])[0])
            return record
        with patch.object(ledger, "peek_status_record", side_effect=competing_read), patch(
                "desktop.threading.Thread") as thread:
            panel.poll_remote_status()
            thread.assert_not_called()
        self.assertEqual(ledger.load_checkpoint(self.cfg), "awaiting_response")
        self.assertNotEqual(ledger.response_turn(self.cfg)[1], None)
        self.assertIn("輪次已變更", panel.status.get())

    def test_remote_continue_rejects_replaced_turn_after_peek(self):
        panel = self._pending_chrome_status("[AUTO:CONTINUE]")
        ledger = self.app.ledger
        original = ledger.peek_status_record
        def competing_read(*args, **kwargs):
            record = original(*args, **kwargs)
            if record[0]:
                self.assertTrue(ledger.claim_direct(self.cfg, expected_turn=record[2])[0])
            return record
        with patch.object(ledger, "peek_status_record", side_effect=competing_read), patch(
                "desktop.messagebox.askyesno") as ask, patch(
                "desktop.webbrowser.open") as browser:
            panel.poll_remote_status()
            ask.assert_not_called()
            browser.assert_not_called()
        self.assertEqual(ledger.load_checkpoint(self.cfg), "awaiting_response")
        self.assertIn("輪次已變更", panel.status.get())

    def test_remote_stop_rejects_replaced_turn_after_peek(self):
        panel = self._pending_chrome_status("[AUTO:COMPLETED]")
        ledger = self.app.ledger
        original = ledger.peek_status_record
        def competing_read(*args, **kwargs):
            record = original(*args, **kwargs)
            if record[0]:
                self.assertTrue(ledger.claim_direct(self.cfg, expected_turn=record[2])[0])
            return record
        with patch.object(ledger, "peek_status_record", side_effect=competing_read), patch.object(
                panel, "alert") as alert:
            panel.poll_remote_status()
            alert.assert_not_called()
        self.assertEqual(ledger.load_checkpoint(self.cfg), "awaiting_response")
        self.assertIn("輪次已變更", panel.status.get())

    def test_remote_stop_failure_does_not_announce_completion(self):
        panel = self._pending_chrome_status("[AUTO:COMPLETED]")
        with patch.object(self.app.ledger, "stop_response",
                          side_effect=sqlite3.OperationalError("busy")), patch.object(
                              panel, "alert") as alert:
            panel.poll_remote_status()
            alert.assert_not_called()
        self.assertIn("停止狀態保存失敗", panel.status.get())
        self.assertEqual(self.app.ledger.peek_status(self.cfg), (True, "COMPLETED"))
        self.assertIsNone(panel.active)

    def test_ready_auto_open_is_opt_in_navigation_only(self):
        panel = self.app.panels[0]
        key = ("abc", ((101, 1, "success"),))
        panel.active = panel.config()
        panel.set_locked(True)
        self.assertFalse(panel.auto_open.get())
        with patch("desktop.webbrowser.open", return_value=True) as browser:
            panel.events.put((panel.generation, "ready", ("ready", key)))
            panel.drain()
            browser.assert_not_called()
            panel.auto_open.set(True)
            panel.events.put((panel.generation, "ready", ("ready", key)))
            panel.drain()
            panel.events.put((panel.generation, "ready", ("ready", key)))
            panel.drain()
            browser.assert_called_once_with(self.cfg["url"])
        self.assertTrue(panel.ready)
        self.assertTrue(panel.next_button.instate(["!disabled"]))
        self.assertFalse(self.app.ledger.contains(self.cfg, key))
        self.assertEqual(self.app.ledger.budget(self.cfg)[:2], (0, 0))
        self.assertEqual(self.app.ledger.load_checkpoint(self.cfg), "ready")
        panel.stop()
        self.assertFalse(panel.auto_open.get())
        self.assertFalse(self.errors)

    def test_auto_open_failure_does_not_claim_or_disable_manual_handoff(self):
        panel = self.app.panels[0]
        panel.active = panel.config()
        panel.auto_open.set(True)
        key = ("abc", ((101, 1, "success"),))
        with patch("desktop.webbrowser.open", side_effect=OSError("browser")) as browser:
            panel.events.put((panel.generation, "ready", ("ready", key)))
            panel.drain()
            browser.assert_called_once()
        self.assertTrue(panel.ready)
        self.assertTrue(panel.next_button.instate(["!disabled"]))
        self.assertFalse(self.app.ledger.contains(self.cfg, key))
        self.assertIn("瀏覽器開啟失敗", panel.status.get())
        self.assertFalse(self.errors)
