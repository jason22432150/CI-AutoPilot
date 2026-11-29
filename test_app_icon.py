import struct
import tempfile
import unittest
from pathlib import Path
from app_icon import png, ico, icns, write_assets

class TestAppIcon(unittest.TestCase):
    def test_png_dimensions_and_determinism(self):
        data = png(64)
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(struct.unpack(">II", data[16:24]), (64, 64))
        self.assertEqual(data, png(64))
        with self.assertRaises(ValueError):
            png(12)

    def test_ico_directory_and_png_payloads(self):
        data = ico()
        reserved, kind, count = struct.unpack_from("<HHH", data)
        self.assertEqual((reserved, kind, count), (0, 1, 6))
        for index in range(count):
            size, offset = struct.unpack_from("<II", data, 6 + index * 16 + 8)
            self.assertEqual(data[offset:offset+8], b"\x89PNG\r\n\x1a\n")
            self.assertLessEqual(offset + size, len(data))

    def test_icns_container(self):
        data = icns()
        self.assertEqual(data[:4], b"icns")
        self.assertEqual(struct.unpack_from(">I", data, 4)[0], len(data))
        offset = 8
        count = 0
        while offset < len(data):
            size = struct.unpack_from(">I", data, offset+4)[0]
            self.assertGreater(size, 8)
            self.assertEqual(data[offset+8:offset+16], b"\x89PNG\r\n\x1a\n")
            offset += size
            count += 1
        self.assertEqual((offset, count), (len(data), 7))

    def test_linux_asset(self):
        with tempfile.TemporaryDirectory() as path:
            result = write_assets(path, "linux")
            self.assertEqual(result, Path(path) / "ci-autopilot.png")
            self.assertTrue(result.is_file())
