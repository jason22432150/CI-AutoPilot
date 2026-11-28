import base64
import json
import unittest
from unittest.mock import patch
from notifications import notification_command, notify
from projects import monitor_options, new_project

class TestNotifications(unittest.TestCase):
    def test_mac_linux_arguments(self):
        title = 'test " ; $()'
        for platform in ("darwin", "linux"):
            command, data = notification_command(title, "body", platform, which=lambda x: x)
            self.assertEqual(command[-2:], [title, "body"])
            self.assertIsNone(data)

    def test_windows_uses_data_not_code(self):
        command, data = notification_command("中文", "quote ' ;", "win32", which=lambda x: x)
        script = base64.b64decode(command[-1]).decode("utf-16-le")
        self.assertNotIn("quote", script)
        self.assertEqual(json.loads(data), {"title": "中文", "body": "quote ' ;"})

    def test_missing_helper_and_failure(self):
        self.assertEqual(notification_command("a", "b", "linux", which=lambda _: None), (None, None))
        with patch("notifications.notification_command", return_value=(["tool"], None)), patch("notifications.subprocess.run", side_effect=OSError):
            self.assertFalse(notify("a", "b"))

    def test_notification_setting(self):
        self.assertEqual(new_project()["notifications"], "1")
        with self.assertRaises(ValueError):
            monitor_options({"notifications": "invalid"})
