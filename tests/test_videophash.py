"""videophash.py must equal the Pillow-based reference, which reproduces Stash's
scene phashes bit for bit (checked against a real Stash library)."""

import io
import math
import os
import shutil
import statistics
import subprocess
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import videophash

Image = pytest.importorskip("PIL.Image")
pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")


def reference_phash(path, duration):
    tiles = []
    for t in videophash.frame_times(duration):
        bmp = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-ss",
                f"{t:.3f}",
                "-i",
                path,
                "-frames:v",
                "1",
                "-vf",
                "scale=160:-2",
                "-f",
                "image2pipe",
                "-vcodec",
                "bmp",
                "-",
            ],
            capture_output=True,
            check=True,
        ).stdout
        tiles.append(Image.open(io.BytesIO(bmp)).convert("RGB"))
    w, h = tiles[0].size
    sheet = Image.new("RGB", (w * 5, h * 5))
    for i, tile in enumerate(tiles):
        sheet.paste(tile, ((i % 5) * w, (i // 5) * h))
    gray = sheet.convert("L").resize((64, 64), Image.Resampling.BILINEAR)
    px = list(gray.tobytes())
    dct = [[math.cos(math.pi * (2 * x + 1) * u / 128) for x in range(64)] for u in range(8)]
    rows = [px[y * 64 : (y + 1) * 64] for y in range(64)]
    row_dct = [[sum(c * p for c, p in zip(dct[u], row, strict=True)) for u in range(8)] for row in rows]
    block = [sum(dct[v][y] * row_dct[y][u] for y in range(64)) for v in range(8) for u in range(8)]
    median = statistics.median(block)
    return int("".join("1" if b > median else "0" for b in block), 2)


@pytest.mark.parametrize("source", ["mandelbrot=size=1280x720:rate=25", "testsrc2=size=540x960:rate=30"])
def test_matches_reference(tmp_path, source):
    path = str(tmp_path / "clip.mp4")
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-t",
            "12",
            "-i",
            source,
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            path,
        ],
        check=True,
    )
    assert videophash.video_phash(path, 12.0) == reference_phash(path, 12.0)


def test_frame_times_match_stash():
    times = videophash.frame_times(100.0)
    assert len(times) == 25
    assert times[0] == pytest.approx(5.0)
    assert times[-1] == pytest.approx(5.0 + 24 * 3.6)
