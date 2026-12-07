"""Stash's video perceptual hash (pkg/hash/videophash), in plain Python + ffmpeg.

25 frames at 5% + i * 3.6% of the duration, each scaled to 160 px wide, laid out as a
5x5 contact sheet; then goimagehash's PerceptionHash: grayscale, 64x64 bilinear resize,
2-D DCT, top-left 8x8 block, one bit per coefficient above the median. Gray conversion
and resizing follow Pillow's integer arithmetic, which reproduces Stash's values exactly.
"""

from __future__ import annotations

import math
import subprocess

COLUMNS = ROWS = 5
TILE_WIDTH = 160
HASH_SIZE = 64
_PRECISION_BITS = 32 - 8 - 2  # Pillow's 8-bit resampling precision
_DCT = [[math.cos(math.pi * (2 * x + 1) * u / (2 * HASH_SIZE)) for x in range(HASH_SIZE)] for u in range(8)]


def frame_times(duration: float) -> list[float]:
    offset, step = 0.05 * duration, 0.9 * duration / (COLUMNS * ROWS)
    return [offset + i * step for i in range(COLUMNS * ROWS)]


def _gray_tile(path: str, at: float, ffmpeg: str) -> tuple[int, int, bytes]:
    """One frame at `at` seconds, scaled to 160 px wide, as Pillow-style 8-bit gray."""
    probe = subprocess.run(
        [
            ffmpeg,
            "-v",
            "error",
            "-ss",
            f"{at:.3f}",
            "-i",
            path,
            "-frames:v",
            "1",
            "-vf",
            f"scale={TILE_WIDTH}:-2",
            "-f",
            "image2pipe",
            "-vcodec",
            "bmp",
            "-",
        ],
        capture_output=True,
        check=True,
        timeout=120,
    ).stdout
    # 24-bit BMP: little-endian header; rows bottom-up, BGR, padded to 4 bytes.
    offset = int.from_bytes(probe[10:14], "little")
    width = int.from_bytes(probe[18:22], "little", signed=True)
    height = int.from_bytes(probe[22:26], "little", signed=True)
    rows_bottom_up = height > 0
    height = abs(height)
    stride = (width * 3 + 3) & ~3
    gray = bytearray(width * height)
    for y in range(height):
        src = offset + (height - 1 - y if rows_bottom_up else y) * stride
        row = probe[src : src + width * 3]
        for x in range(width):
            b, g, r = row[3 * x], row[3 * x + 1], row[3 * x + 2]
            gray[y * width + x] = (r * 19595 + g * 38470 + b * 7471 + 0x8000) >> 16  # Pillow RGB -> L
    return width, height, bytes(gray)


def _coefficients(in_size: int, out_size: int) -> list[tuple[int, list[int]]]:
    """Pillow's bilinear resampling weights (fixed point) per output position."""
    scale = in_size / out_size
    filterscale = max(scale, 1.0)
    support = 1.0 * filterscale
    result = []
    for xx in range(out_size):
        center = (xx + 0.5) * scale
        xmin = max(int(center - support + 0.5), 0)
        xmax = min(int(center + support + 0.5), in_size)
        weights = [max(0.0, 1.0 - abs((x - center + 0.5) / filterscale)) for x in range(xmin, xmax)]
        total = sum(weights)
        fixed = [int(w / total * (1 << _PRECISION_BITS) + (0.5 if w >= 0 else -0.5)) for w in weights]
        result.append((xmin, fixed))
    return result


def _clip8(value: int) -> int:
    value >>= _PRECISION_BITS
    return 0 if value < 0 else 255 if value > 255 else value


def _resize(pixels: bytes, width: int, height: int, size: int) -> list[int]:
    """Pillow Image.resize((size, size), BILINEAR) for an 8-bit gray image: horizontal, then vertical."""
    half = 1 << (_PRECISION_BITS - 1)
    horizontal = _coefficients(width, size)
    tmp = []
    for y in range(height):
        row = pixels[y * width : (y + 1) * width]
        tmp.append([_clip8(half + sum(row[xmin + i] * k for i, k in enumerate(ks))) for xmin, ks in horizontal])
    out = []
    for ymin, ks in _coefficients(height, size):
        out.extend(_clip8(half + sum(tmp[ymin + i][x] * k for i, k in enumerate(ks))) for x in range(size))
    return out


def phash_gray(pixels: list[int], size: int = HASH_SIZE) -> int:
    rows = [pixels[y * size : (y + 1) * size] for y in range(size)]
    row_dct = [[sum(c * p for c, p in zip(_DCT[u], row, strict=True)) for u in range(8)] for row in rows]
    block = [sum(_DCT[v][y] * row_dct[y][u] for y in range(size)) for v in range(8) for u in range(8)]
    ordered = sorted(block)
    median = (ordered[31] + ordered[32]) / 2
    bits = 0
    for value in block:
        bits = (bits << 1) | (value > median)
    return bits


def video_phash(path: str, duration: float, ffmpeg: str = "ffmpeg") -> int:
    """Stash's phash for a video of the given duration (seconds), as an unsigned 64-bit int."""
    tiles = [_gray_tile(path, t, ffmpeg) for t in frame_times(duration)]
    width, height = tiles[0][0], tiles[0][1]
    sheet_w = width * COLUMNS
    sheet = bytearray(sheet_w * height * ROWS)
    for i, (w, h, gray) in enumerate(tiles):
        x0, y0 = (i % COLUMNS) * width, (i // COLUMNS) * height
        for y in range(min(h, height)):
            start = (y0 + y) * sheet_w + x0
            sheet[start : start + min(w, width)] = gray[y * w : y * w + min(w, width)]
    return phash_gray(_resize(bytes(sheet), sheet_w, height * ROWS, HASH_SIZE))
