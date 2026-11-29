import io
import unittest
from unittest.mock import patch
from console_output import safe_print

class TestConsoleOutput(unittest.TestCase):
    def test_cp1252_escapes_only_unrepresentable_text(self):
        raw = io.BytesIO()
        stream = io.TextIOWrapper(raw, encoding="cp1252", errors="strict")
        safe_print("停止 CI", stream=stream)
        safe_print("[AUTO:HUMAN_REQUIRED]", stream=stream)
        stream.flush()
        self.assertEqual(raw.getvalue().decode("cp1252"),
                         "\\u505c\\u6b62 CI\n[AUTO:HUMAN_REQUIRED]\n")

    def test_utf8_preserves_traditional_chinese(self):
        raw = io.BytesIO()
        stream = io.TextIOWrapper(raw, encoding="utf-8")
        safe_print("停止 CI", stream=stream)
        stream.flush()
        self.assertEqual(raw.getvalue().decode("utf-8"), "停止 CI\n")

    def test_windowed_no_stdout(self):
        with patch("sys.stdout", None):
            safe_print("停止")
