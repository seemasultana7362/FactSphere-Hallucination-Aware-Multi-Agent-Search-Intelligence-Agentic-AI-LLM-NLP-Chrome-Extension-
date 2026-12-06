"""Pure-Python PNG icon generator for FactSphere Chrome Extension.

Generates crisp 16x16, 48x48, and 128x128 RGBA PNG icons featuring the FactSphere
dark-navy rounded shield/orb emblem with a cyan-to-violet gradient and checkmark.
Requires only the Python standard library (zlib + struct + math).
"""

from __future__ import annotations

import math
import os
import struct
import zlib

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ICONS_DIR = os.path.join(REPO_ROOT, "chrome-extension", "icons")


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _write_rgba_png(path: str, width: int, height: int, pixels: list[tuple[int, int, int, int]]) -> None:
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # filter type 0 (None)
        row_start = y * width
        for x in range(width):
            r, g, b, a = pixels[row_start + x]
            raw.extend((r, g, b, a))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), level=9))
        + _png_chunk(b"IEND", b"")
    )
    with open(path, "wb") as f:
        f.write(png)


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * max(0.0, min(1.0, t))


def _dist_segment(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    length_sq = dx * dx + dy * dy
    if length_sq == 0:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / length_sq))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _rounded_rect_sdf(nx: float, ny: float, half_w: float, half_h: float, radius: float) -> float:
    qx = abs(nx) - half_w + radius
    qy = abs(ny) - half_h + radius
    outside = math.hypot(max(qx, 0.0), max(qy, 0.0))
    inside = min(max(qx, qy), 0.0)
    return outside + inside - radius


def render_icon(size: int) -> list[tuple[int, int, int, int]]:
    pixels: list[tuple[int, int, int, int]] = []
    aa = 1.6 / size  # anti-aliasing feather in normalized [-1, 1] space

    for y in range(size):
        ny = ((y + 0.5) / size) * 2.0 - 1.0
        for x in range(size):
            nx = ((x + 0.5) / size) * 2.0 - 1.0

            # Outer rounded square container
            d_box = _rounded_rect_sdf(nx, ny, 0.90, 0.90, 0.34)
            if d_box > aa:
                pixels.append((0, 0, 0, 0))
                continue

            alpha_box = max(0.0, min(1.0, 0.5 - d_box / (2.0 * aa)))

            # Diagonal deep navy -> indigo/violet background gradient
            grad_t = (nx + ny + 2.0) / 4.0
            bg_r = _lerp(13, 30, grad_t)
            bg_g = _lerp(22, 27, grad_t)
            bg_b = _lerp(56, 75, grad_t)

            # Subtle cyan/violet glowing ring (sphere motif)
            r_dist = math.hypot(nx, ny)
            ring_d = abs(r_dist - 0.58) - 0.065
            if ring_d < aa:
                ring_cov = max(0.0, min(1.0, 0.5 - ring_d / (2.0 * aa)))
                ring_t = (nx + 1.0) * 0.5
                rr = _lerp(56, 139, ring_t)
                rg = _lerp(189, 92, ring_t)
                rb = _lerp(248, 246, ring_t)
                bg_r = _lerp(bg_r, rr, ring_cov)
                bg_g = _lerp(bg_g, rg, ring_cov)
                bg_b = _lerp(bg_b, rb, ring_cov)

            # Crisp verification checkmark inside the sphere
            stroke = 0.095 if size >= 48 else 0.13
            d_c1 = _dist_segment(nx, ny, -0.27, 0.02, -0.06, 0.24) - stroke
            d_c2 = _dist_segment(nx, ny, -0.06, 0.24, 0.30, -0.20) - stroke
            d_check = min(d_c1, d_c2)
            if d_check < aa:
                chk_cov = max(0.0, min(1.0, 0.5 - d_check / (2.0 * aa)))
                bg_r = _lerp(bg_r, 240, chk_cov)
                bg_g = _lerp(bg_g, 253, chk_cov)
                bg_b = _lerp(bg_b, 255, chk_cov)

            # Subtle inner border highlight on outer rounded rect
            border_d = abs(d_box + 0.04) - 0.025
            if border_d < aa:
                b_cov = max(0.0, min(1.0, 0.5 - border_d / (2.0 * aa))) * 0.45
                bg_r = _lerp(bg_r, 56, b_cov)
                bg_g = _lerp(bg_g, 189, b_cov)
                bg_b = _lerp(bg_b, 248, b_cov)

            pixels.append(
                (
                    int(round(bg_r)),
                    int(round(bg_g)),
                    int(round(bg_b)),
                    int(round(alpha_box * 255)),
                )
            )
    return pixels


def main() -> None:
    os.makedirs(ICONS_DIR, exist_ok=True)
    for size in (16, 48, 128):
        out_path = os.path.join(ICONS_DIR, f"icon-{size}.png")
        _write_rgba_png(out_path, size, size, render_icon(size))
        print(f"Generated {out_path} ({size}x{size})")


if __name__ == "__main__":
    main()
