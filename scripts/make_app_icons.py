"""Draw the app icons for installing CodeCompass (R-63) from the compass mark in
codecompass/static/favicon.svg, as PNG files in codecompass/static/icons/.

Run by hand after changing the mark: python scripts/make_app_icons.py
It uses only the standard library, and draws the mark's few shapes itself, so no image
library is needed. Keep the shapes here in step with favicon.svg.
"""
import math
import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "codecompass" / "static" / "icons"
NAVY, RING, RED, WHITE = (0x16, 0x3D, 0x7A), (0xC9, 0xD6, 0xEE), (0xFF, 0x5A, 0x4F), (0xFF, 0xFF, 0xFF)
SAMPLES = 4  # Samples per pixel along each side, for smooth edges.


def _rotate(x, y, degrees):
    """(x, y) turned by `degrees` around the mark's centre (16, 16), as in favicon.svg."""
    a = math.radians(degrees)
    dx, dy = x - 16, y - 16
    return 16 + dx * math.cos(a) - dy * math.sin(a), 16 + dx * math.sin(a) + dy * math.cos(a)


NORTH = [_rotate(*p, 35) for p in ((16, 5.5), (19.6, 16), (12.4, 16))]
SOUTH = [_rotate(*p, 35) for p in ((16, 26.5), (19.6, 16), (12.4, 16))]


def _in_triangle(x, y, tri):
    (x1, y1), (x2, y2), (x3, y3) = tri
    d1 = (x - x2) * (y1 - y2) - (x1 - x2) * (y - y2)
    d2 = (x - x3) * (y2 - y3) - (x2 - x3) * (y - y3)
    d3 = (x - x1) * (y3 - y1) - (x3 - x1) * (y - y1)
    return not ((d1 < 0 or d2 < 0 or d3 < 0) and (d1 > 0 or d2 > 0 or d3 > 0))


def _in_rounded_square(x, y, radius=7):
    cx, cy = min(max(x, radius), 32 - radius), min(max(y, radius), 32 - radius)
    return 0 <= x <= 32 and 0 <= y <= 32 and (x - cx) ** 2 + (y - cy) ** 2 <= radius ** 2


def _blend(under, over, alpha):
    return tuple(u + (o - u) * alpha for u, o in zip(under, over))


def _sample(x, y, full_bleed):
    """(r, g, b, a) of the mark at a point in its 32-unit square."""
    if not full_bleed and not _in_rounded_square(x, y):
        return (0, 0, 0, 0)
    color = NAVY
    if abs(math.hypot(x - 16, y - 16) - 11.5) <= 0.75:
        color = _blend(color, RING, 0.6)
    if _in_triangle(x, y, NORTH):
        color = RED
    elif _in_triangle(x, y, SOUTH):
        color = WHITE
    if math.hypot(x - 16, y - 16) <= 1.6:
        color = NAVY
    return (*color, 255)


def draw(size, scale=1.0, full_bleed=False):
    """RGBA rows of the mark at `size` pixels. `scale` below 1 shrinks the mark inside a
    full navy square, leaving the margin that maskable and Apple icons need."""
    rows = []
    step = 32 / (size * scale)
    offset = 16 - 16 / scale
    for py in range(size):
        row = bytearray()
        for px in range(size):
            total = [0, 0, 0, 0]
            for sy in range(SAMPLES):
                for sx in range(SAMPLES):
                    x = offset + (px + (sx + 0.5) / SAMPLES) * step
                    y = offset + (py + (sy + 0.5) / SAMPLES) * step
                    inside = 0 <= x <= 32 and 0 <= y <= 32
                    r, g, b, a = _sample(x, y, full_bleed) if inside else ((*NAVY, 255) if full_bleed else (0, 0, 0, 0))
                    total[0] += r * a
                    total[1] += g * a
                    total[2] += b * a
                    total[3] += a
            n = SAMPLES * SAMPLES
            alpha = total[3] / n
            row += bytes([round(total[i] / total[3]) if total[3] else 0 for i in range(3)] + [round(alpha)])
        rows.append(bytes(row))
    return rows


def write_png(path, rows):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    size = len(rows)
    raw = b"".join(b"\x00" + row for row in rows)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    path.write_bytes(png)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    # Plain icons keep the mark's rounded corners. Maskable icons fill the square, with the
    # mark inside the central safe circle, since phones crop them to their own shape. Apple
    # rounds the corners itself and shows a transparent corner as black, so its icon fills too.
    for name, size, scale, full in (("icon-192.png", 192, 1.0, False), ("icon-512.png", 512, 1.0, False),
                                    ("maskable-512.png", 512, 0.72, True), ("apple-touch-icon.png", 180, 0.86, True)):
        write_png(OUT / name, draw(size, scale, full))
        print("wrote", OUT / name)
