import unittest
from unittest.mock import patch
from tray_bridge import TrayBridge, supported

class TestTrayBridge(unittest.TestCase):
    def test_platform_guard(self):
        self.assertTrue(supported("win32"))
        self.assertTrue(supported("linux"))
        self.assertFalse(supported("darwin"))
        with patch("tray_bridge.supported", return_value=False):
            self.assertFalse(TrayBridge().start())

    def test_queue_and_close(self):
        tray = TrayBridge()
        tray.events.put("show")
        tray.events.put("stop")
        self.assertEqual(tray.drain(), ["show", "stop"])
        self.assertEqual(tray.drain(), [])
        tray.close()
        self.assertTrue(tray.closing.is_set())

    def test_no_duplicate_worker(self):
        tray = TrayBridge()
        with patch("tray_bridge.supported", return_value=True), patch("tray_bridge.threading.Thread") as thread:
            self.assertTrue(tray.start())
            thread.return_value.is_alive.return_value = True
            self.assertTrue(tray.start())
            thread.assert_called_once()
