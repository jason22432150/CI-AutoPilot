"""Deterministic CI-AutoPilot icon assets, using only the standard library."""
import base64
import math
import struct
import zlib
from pathlib import Path

def distance(x, y, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(x - ax - t * dx, y - ay - t * dy)

def pixel(x, y):
    # Rounded midnight-blue tile with mint CI flow and a check mark.
    if math.hypot(max(abs(x - .5) - .34, 0), max(abs(y - .5) - .34, 0)) > .115:
        return (0, 0, 0, 0)
    bg = (20, int(38 + y * 17), int(66 + y * 18), 255)
    for ax, ay, bx, by in ((.28, .28, .28, .72), (.28, .28, .58, .28),
                            (.28, .50, .43, .50), (.28, .72, .51, .72)):
        if distance(x, y, ax, ay, bx, by) < .024:
            return (91, 218, 203, 255)
    for cx, cy in ((.28, .28), (.28, .50), (.28, .72), (.58, .28)):
        if math.hypot(x - cx, y - cy) < .055:
            return (179, 251, 229, 255)
    if math.hypot(x - .67, y - .60) < .205:
        if (distance(x, y, .55, .60, .64, .69) < .028
                or distance(x, y, .64, .69, .79, .51) < .028):
            return (17, 48, 57, 255)
        return (91, 218, 203, 255)
    return bg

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

def icns():
    blocks = []
    for kind, size in ((b"icp4", 16), (b"icp5", 32), (b"icp6", 64),
                       (b"ic07", 128), (b"ic08", 256), (b"ic09", 512), (b"ic10", 1024)):
        image = png(size)
        blocks.append(kind + struct.pack(">I", len(image) + 8) + image)
    body = b"".join(blocks)
    return b"icns" + struct.pack(">I", len(body) + 8) + body

def write_assets(directory, platform):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "ci-autopilot.png"
    path.write_bytes(png(256))
    if platform == "darwin":
        path = directory / "ci-autopilot.icns"
        path.write_bytes(icns())
    elif platform == "win32":
        path = directory / "ci-autopilot.ico"
        path.write_bytes(ico())
    return path

def tk_icon():
    return base64.b64encode(png(64)).decode("ascii")
