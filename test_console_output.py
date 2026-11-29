import io
import unittest
from unittest.mock import patch
from console_output import safe_print
from autopilot import parse_status

class TestConsoleOutput(unittest.TestCase):
    def test_cp1252_escapes_only_unrepresentable_text(self):
        for newline in ("\n", "\r\n", None):
            with self.subTest(newline=newline):
                raw = io.BytesIO()
                stream = io.TextIOWrapper(raw, encoding="cp1252", errors="strict", newline=newline)
                safe_print("停止 CI", stream=stream)
                safe_print("[AUTO:HUMAN_REQUIRED]", stream=stream)
                stream.flush()
                result = raw.getvalue().decode("cp1252")
                self.assertEqual(result.splitlines(),
                                 ["\\u505c\\u6b62 CI", "[AUTO:HUMAN_REQUIRED]"])
                self.assertEqual(parse_status(result), "HUMAN_REQUIRED")
                if newline is not None:
                    self.assertEqual(result, newline.join(["\\u505c\\u6b62 CI",
                                                           "[AUTO:HUMAN_REQUIRED]", ""]))

    def test_utf8_preserves_traditional_chinese(self):
        for newline in ("\n", "\r\n", None):
            with self.subTest(newline=newline):
                raw = io.BytesIO()
                stream = io.TextIOWrapper(raw, encoding="utf-8", newline=newline)
                safe_print("停止 CI", stream=stream)
                stream.flush()
                result = raw.getvalue().decode("utf-8")
                self.assertEqual(result.splitlines(), ["停止 CI"])
                if newline is not None:
                    self.assertEqual(result, "停止 CI" + newline)

    def test_windowed_no_stdout(self):
        with patch("sys.stdout", None):
            safe_print("停止")
