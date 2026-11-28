import unittest
from timing import wait_before_check, response_delay, POST_RESPONSE_DELAY

class FakeCancel:
    def __init__(self, cancel_after=None):
        self.elapsed = 0
        self.cancel_after = cancel_after
        self.waits = []
    def is_set(self):
        return self.cancel_after is not None and self.elapsed >= self.cancel_after
    def wait(self, seconds):
        self.waits.append(seconds)
        self.elapsed += seconds
        return self.is_set()

class TestTiming(unittest.TestCase):
    def test_full_delay(self):
        cancel = FakeCancel()
        reports = []
        self.assertTrue(wait_before_check(cancel, 300, reports.append,
                                          clock=lambda: cancel.elapsed))
        self.assertEqual(cancel.elapsed, 300)
        self.assertEqual(reports, list(range(300, 0, -30)))
        self.assertEqual(len(cancel.waits), 10)

    def test_cancel(self):
        cancel = FakeCancel(cancel_after=60)
        self.assertFalse(wait_before_check(cancel, 300, lambda _: None,
                                           clock=lambda: cancel.elapsed))
        self.assertEqual(cancel.elapsed, 60)

    def test_already_cancelled(self):
        cancel = FakeCancel(cancel_after=0)
        self.assertFalse(wait_before_check(cancel, 300, lambda _: None,
                                           clock=lambda: cancel.elapsed))
        self.assertEqual(cancel.waits, [])

    def test_markers(self):
        self.assertEqual(POST_RESPONSE_DELAY, 300)
        for tag in ("CONTINUE", "WAIT_CI"):
            self.assertEqual(response_delay(tag), 300)
        for tag in ("HUMAN_REQUIRED", "COMPLETED", "CONTEXT_LIMIT", "BLOCKED", None, "UNKNOWN"):
            self.assertIsNone(response_delay(tag))
