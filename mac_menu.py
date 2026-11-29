"""Optional native macOS status item; Tk owns the main event loop."""
import queue
import sys
import threading

_target_class = None
ACTIONS = {1: "show", 2: "stop", 3: "quit"}

def status_title(active, ready):
    return f"CI {active}/{ready}" if active else "CI"

def load_cocoa():
    import AppKit
    import Foundation
    import objc
    return AppKit, Foundation, objc

def target_class():
    global _target_class
    if _target_class is None:
        _, Foundation, objc = load_cocoa()
        class CIAutoPilotStatusTarget(Foundation.NSObject):
            @objc.IBAction
            def dispatchAction_(self, sender):
                bridge = getattr(self, "bridge", None)
                if bridge is not None:
                    bridge.dispatch(sender.tag())
        _target_class = CIAutoPilotStatusTarget
    return _target_class

class MacMenuBridge:
    def __init__(self):
        self.events = queue.Queue()
        self.bar = self.item = self.menu = self.summary = self.target = None
        self.counts = (0, 0, 0)

    def start(self):
        if sys.platform != "darwin" or threading.current_thread() is not threading.main_thread():
            return False
        if self.item is not None:
            return True
        try:
            AppKit, _, _ = load_cocoa()
            self.bar = AppKit.NSStatusBar.systemStatusBar()
            self.item = self.bar.statusItemWithLength_(AppKit.NSVariableStatusItemLength)
            self.target = target_class().alloc().init()
            self.target.bridge = self
            self.menu = AppKit.NSMenu.alloc().init()
            self.menu.setAutoenablesItems_(False)
            self.summary = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                "", None, "")
            self.summary.setEnabled_(False)
            self.menu.addItem_(self.summary)
            self.menu.addItem_(AppKit.NSMenuItem.separatorItem())
            for tag, label in ((1, "開啟 CI-AutoPilot"), (2, "全部停止"), (3, "結束程式")):
                entry = AppKit.NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                    label, "dispatchAction:", "")
                entry.setTarget_(self.target)
                entry.setTag_(tag)
                self.menu.addItem_(entry)
            self.item.setMenu_(self.menu)
            self.refresh()
            self.events.put("ready")
            return True
        except Exception:
            self.close()
            self.events.put("unavailable")
            return False

    def dispatch(self, tag):
        # Cocoa actions enqueue only; Tk widgets are handled by App.drain.
        if self.item is not None and tag in ACTIONS:
            self.events.put(ACTIONS[tag])

    def refresh(self):
        total, active, ready = self.counts
        button = self.item.button()
        button.setTitle_(status_title(active, ready))
        button.setToolTip_(f"CI-AutoPilot：活躍 {active}，CI 就緒 {ready}")
        self.summary.setTitle_(f"專案 {total}｜活躍 {active}｜CI 就緒 {ready}")

    def set_counts(self, total, active, ready):
        if threading.current_thread() is not threading.main_thread():
            return
        counts = (total, active, ready)
        if counts == self.counts:
            return
        self.counts = counts
        if self.item is not None:
            try:
                self.refresh()
            except Exception:
                self.close()
                self.events.put("unavailable")

    def drain(self):
        result = []
        while True:
            try:
                result.append(self.events.get_nowait())
            except queue.Empty:
                return result

    def close(self):
        if threading.current_thread() is not threading.main_thread():
            return
        if self.target is not None:
            self.target.bridge = None
        if self.bar is not None and self.item is not None:
            try:
                self.bar.removeStatusItem_(self.item)
            except Exception:
                pass
        self.bar = self.item = self.menu = self.summary = self.target = None
