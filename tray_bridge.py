"""Optional tray bridge. Tk operations are dispatched only by the GUI thread."""
import io
import queue
import sys
import threading
from app_icon import png

def supported(platform=None):
    platform = platform or sys.platform
    return platform == "win32" or platform.startswith("linux")

class TrayBridge:
    def __init__(self):
        self.events = queue.Queue()
        self.icon = None
        self.worker = None
        self.closing = threading.Event()

    def start(self):
        if not supported():
            return False
        if self.worker is not None and self.worker.is_alive():
            return True
        self.closing.clear()
        self.worker = threading.Thread(target=self._run, daemon=True)
        self.worker.start()
        return True

    def _run(self):
        try:
            import pystray
            from PIL import Image
            image = Image.open(io.BytesIO(png(64))).convert("RGBA")
            def action(name):
                def callback(icon, item):
                    if not self.closing.is_set():
                        self.events.put(name)
                return callback
            if pystray.Icon.HAS_MENU:
                menu = pystray.Menu(
                    pystray.MenuItem("開啟 CI-AutoPilot", action("show"), default=True),
                    pystray.MenuItem("全部停止", action("stop")),
                    pystray.MenuItem("結束程式", action("quit")))
            else:
                # Xorg supports only the default action.
                menu = pystray.Menu(pystray.MenuItem("開啟 CI-AutoPilot", action("show"), default=True))
            icon = pystray.Icon("CI-AutoPilot", image, "CI-AutoPilot", menu)
            self.icon = icon
            if self.closing.is_set():
                return
            def setup(ready_icon):
                if self.closing.is_set():
                    ready_icon.stop()
                    return
                try:
                    ready_icon.visible = True
                    self.events.put("ready")
                except Exception:
                    self.events.put("unavailable")
                    ready_icon.stop()
            icon.run(setup=setup)
        except Exception:
            self.events.put("unavailable")
        finally:
            self.icon = None
            if not self.closing.is_set():
                self.events.put("closed")

    def close(self):
        self.closing.set()
        icon = self.icon
        if icon is not None:
            # Native tray shutdown may block; never block Tk's event loop.
            def stop():
                try:
                    icon.stop()
                except Exception:
                    pass
            threading.Thread(target=stop, daemon=True).start()

    def drain(self):
        result = []
        while True:
            try:
                result.append(self.events.get_nowait())
            except queue.Empty:
                return result
