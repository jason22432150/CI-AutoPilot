import struct
import sys
import zlib
import tempfile
import unittest
from pathlib import Path
from app_icon import png, ico, write_assets, MAC_ICONSET, verify_macos_icon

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

    def test_iconset_contains_all_apple_sizes(self):
        self.assertEqual(len(MAC_ICONSET), 10)
        for name, size in MAC_ICONSET:
            self.assertEqual(struct.unpack(">II", png(size)[16:24]), (size, size))
        self.assertIn(("icon_512x512@2x.png", 1024), MAC_ICONSET)

    def test_small_icon_has_transparent_corners_and_visible_mint_symbol(self):
        for size in (16, 32, 64):
            data = png(size)
            offset = 8
            chunks = []
            while offset < len(data):
                length = struct.unpack_from(">I", data, offset)[0]
                if data[offset+4:offset+8] == b"IDAT":
                    chunks.append(data[offset+8:offset+8+length])
                offset += length + 12
            raw = zlib.decompress(b"".join(chunks))
            stride = 1 + size * 4
            self.assertEqual(len(raw), size * stride)
            pixels = [tuple(raw[y*stride+1+x*4:y*stride+5+x*4])
                      for y in range(size) for x in range(size)]
            self.assertEqual(pixels[0][3], 0)
            self.assertEqual(pixels[-1][3], 0)
            self.assertGreater(sum(p[3] == 255 for p in pixels), size*size*.60)
            self.assertGreater(sum(p[1] > 180 and p[2] > 140 and p[3] == 255
                                   for p in pixels), size*size*.12)

    @unittest.skipUnless(sys.platform == "darwin", "Apple native icon tools")
    def test_native_macos_icon_roundtrip(self):
        with tempfile.TemporaryDirectory() as path:
            result = write_assets(path, "darwin")
            self.assertEqual(result.suffix, ".icns")
            self.assertEqual(result.read_bytes()[:4], b"icns")
            verify_macos_icon(result)

    def test_linux_asset(self):
        with tempfile.TemporaryDirectory() as path:
            result = write_assets(path, "linux")
            self.assertEqual(result, Path(path) / "ci-autopilot.png")
            self.assertTrue(result.is_file())
