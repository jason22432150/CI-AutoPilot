import unittest
from unittest.mock import patch
from mac_menu import MacMenuBridge, status_title

class TestMacMenu(unittest.TestCase):
    def test_status_title(self):
        self.assertEqual(status_title(0, 0), "CI")
        self.assertEqual(status_title(3, 2), "CI 3/2")

    def test_missing_backend_falls_back(self):
        with patch("mac_menu.sys.platform", "darwin"), patch(
                "mac_menu.load_cocoa", side_effect=ImportError):
            bridge = MacMenuBridge()
            self.assertFalse(bridge.start())
            self.assertEqual(bridge.drain(), ["unavailable"])
            self.assertIsNone(bridge.item)

    def test_counts_cached_without_backend(self):
        bridge = MacMenuBridge()
        bridge.set_counts(3, 2, 1)
        self.assertEqual(bridge.counts, (3, 2, 1))
        bridge.dispatch(1)
        self.assertEqual(bridge.drain(), [])
        bridge.close()

    def test_events_only_from_active_status_item(self):
        bridge = MacMenuBridge()
        bridge.item = object()
        for tag in (1, 2, 3, 99):
            bridge.dispatch(tag)
        self.assertEqual(bridge.drain(), ["show", "stop", "quit"])
        bridge.close()
        self.assertIsNone(bridge.item)
        bridge.dispatch(1)
        self.assertEqual(bridge.drain(), [])
