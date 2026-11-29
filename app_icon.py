"""Deterministic CI-AutoPilot icon assets, using only the standard library."""
import base64
import math
import struct
import subprocess
import tempfile
import zlib
from functools import lru_cache
from pathlib import Path

def distance(x, y, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(x - ax - t * dx, y - ay - t * dy)

def pixel(x, y):
    # Large high-contrast CI pipeline/check symbol, legible in small sizes.
    # Transparent rounded corners; no text, tiny gears or inset thumbnail.
    if math.hypot(max(abs(x - .5) - .325, 0), max(abs(y - .5) - .325, 0)) > .15:
        return (0, 0, 0, 0)
    bg = (15, int(31 + y * 15), int(45 + y * 16), 255)
    mint = (86, 234, 204, 255)
    # Three pipeline nodes, with a large completion mark on the right.
    if (distance(x, y, .22, .31, .22, .69) < .039
            or distance(x, y, .22, .31, .47, .31) < .039
            or distance(x, y, .22, .50, .43, .50) < .039
            or distance(x, y, .22, .69, .43, .69) < .039):
        bg = mint
    for cx, cy in ((.22, .31), (.22, .50), (.22, .69), (.47, .31)):
        if math.hypot(x - cx, y - cy) < .074:
            bg = (184, 255, 232, 255)
    if math.hypot(x - .66, y - .58) < .245:
        if (distance(x, y, .53, .57, .63, .68) < .042
                or distance(x, y, .63, .68, .80, .48) < .042):
            return (12, 42, 43, 255)
        return mint
    return bg

@lru_cache(maxsize=8)
def png(size):
    if size not in (16, 32, 48, 64, 128, 256, 512, 1024):
        raise ValueError("Unsupported icon size")
    rows = bytearray()
    samples = 2 if size <= 256 else 1
    for y in range(size):
        rows.append(0)
        for x in range(size):
            colors = [pixel((x + (i + .5) / samples) / size,
                            (y + (j + .5) / samples) / size)
                      for i in range(samples) for j in range(samples)]
            alpha = sum(p[3] for p in colors)
            rows.extend([sum(p[k] * p[3] for p in colors) // alpha if alpha else 0
                         for k in range(3)] + [alpha // len(colors)])
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))

def ico():
    sizes = (16, 32, 48, 64, 128, 256)
    images = [png(size) for size in sizes]
    entries = bytearray()
    offset = 6 + 16 * len(sizes)
    for size, image in zip(sizes, images):
        entries.extend(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(image), offset))
        offset += len(image)
    return struct.pack("<HHH", 0, 1, len(sizes)) + entries + b"".join(images)

# Apple's iconset filenames include logical and Retina representations.
MAC_ICONSET = tuple((f"icon_{size}x{size}{suffix}.png", size * scale)
                    for size in (16, 32, 128, 256, 512)
                    for suffix, scale in (("", 1), ("@2x", 2)))

def write_macos_icon(path):
    path = Path(path).resolve()
    # Avoid hand-constructed ICNS resource tags and platform decoder ambiguity.
    with tempfile.TemporaryDirectory(prefix="ci-autopilot-icon-") as temp:
        iconset = Path(temp) / "CI-AutoPilot.iconset"
        iconset.mkdir()
        for name, size in MAC_ICONSET:
            (iconset / name).write_bytes(png(size))
        subprocess.run(["/usr/bin/iconutil", "-c", "icns", "-o", str(path),
                        str(iconset)], check=True, timeout=60)
    verify_macos_icon(path)

def verify_macos_icon(path):
    """Decode the actual icon with macOS ImageIO via sips."""
    path = Path(path).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="ci-autopilot-icon-check-") as temp:
        decoded = Path(temp) / "decoded.png"
        subprocess.run(["/usr/bin/sips", "-s", "format", "png", str(path),
                        "--out", str(decoded)], check=True, timeout=30,
                       capture_output=True)
        data = decoded.read_bytes()
        if data[:8] != b"\x89PNG\r\n\x1a\n" or len(data) < 24:
            raise RuntimeError("macOS could not decode the icon")
        width, height = struct.unpack(">II", data[16:24])
        if width != height or width < 128:
            raise RuntimeError("Invalid decoded macOS icon dimensions")

def write_assets(directory, platform):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "ci-autopilot.png"
    path.write_bytes(png(256))
    if platform == "darwin":
        path = directory / "ci-autopilot.icns"
        write_macos_icon(path)
    elif platform == "win32":
        path = directory / "ci-autopilot.ico"
        path.write_bytes(ico())
    return path

def tk_icon():
    return base64.b64encode(png(64)).decode("ascii")
