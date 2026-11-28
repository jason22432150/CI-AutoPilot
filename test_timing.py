import unittest
from timing import POLL_INTERVAL, response_action

class TestTiming(unittest.TestCase):
    def test_poll_interval(self):
        self.assertEqual(POLL_INTERVAL, 30)

    def test_wait_ci_immediate_monitor(self):
        self.assertEqual(response_action("WAIT_CI"), "monitor")

    def test_continue_without_ci(self):
        self.assertEqual(response_action("CONTINUE"), "manual")

    def test_stop_markers(self):
        for tag in ("HUMAN_REQUIRED", "COMPLETED", "CONTEXT_LIMIT", "BLOCKED", None, "UNKNOWN"):
            with self.subTest(tag=tag):
                self.assertEqual(response_action(tag), "stop")
