"""Replace the chafa renderings in the demo video with the real images.

A terminal can only show a 1024 px image as ~30 rows of block characters, so
the recording looks like a mosaic. This finds each stretch of the video where
chafa has drawn an image, measures the box it occupies, and overlays the actual
image file there at full resolution.

    uv run --no-project --with numpy python overlay_images.py eoepca-cli-demo.mp4

Images are matched in order of appearance to IMAGES below (same order as the
chafa commands in demo-steps.tape). Writes the result back to the input file.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
IMAGES = [
    HERE / "mock/fixtures/thumbnail.jpg",
    HERE / "mock/fixtures/iceland.png",
    HERE / "mock/fixtures/ndvi.png",
]
SCAN_FPS = 25  # VHS renders at 25 fps; scan every frame for exact timing
SCAN_W, SCAN_H = 160, 90


def probe(video: Path) -> tuple[int, int]:
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=width,height",
            "-of",
            "json",
            str(video),
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    stream = json.loads(out)["streams"][0]
    return stream["width"], stream["height"]


def frames(
    video: Path,
    fps: float,
    size: tuple[int, int],
    start: float = 0.0,
    count: int | None = None,
) -> np.ndarray:
    w, h = size
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-ss",
        f"{start:.3f}",
        "-i",
        str(video),
        "-vf",
        f"fps={fps},scale={w}:{h}:flags=area",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
    ]
    if count:
        cmd += ["-frames:v", str(count)]
    raw = subprocess.run([*cmd, "-"], check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3)


def image_mask(frame: np.ndarray, background: np.ndarray) -> np.ndarray:
    return np.abs(frame.astype(int) - background).sum(axis=2) > 12


def find_intervals(video: Path) -> list[tuple[float, float]]:
    scan = frames(video, SCAN_FPS, (SCAN_W, SCAN_H))
    background = np.median(scan[:, -3:, -3:].reshape(-1, 3), axis=0)
    # Fraction of the left-hand image area covered by non-background pixels;
    # text and tables stay well below this, a chafa image fills it.
    region = (slice(15, 70), slice(5, 40))
    fill = np.array([image_mask(f[region], background).mean() for f in scan])
    on = fill > 0.6
    intervals, start = [], None
    for i, flag in enumerate([*on, False]):
        if flag and start is None:
            start = i
        elif not flag and start is not None:
            if i - start >= SCAN_FPS:  # at least 1 s on screen
                intervals.append((start / SCAN_FPS, i / SCAN_FPS))
            start = None
    return intervals


def bounding_box(
    video: Path, size: tuple[int, int], t: float
) -> tuple[int, int, int, int]:
    frame = frames(video, 1, size, start=t, count=1)[0]
    background = np.median(frame[-20:, -20:].reshape(-1, 3), axis=0)
    mask = image_mask(frame, background)
    # Image rows are densely filled across ~half the width; find the image's
    # columns from them, then keep the longest run of rows that are almost
    # fully covered within those columns. Text lines above (prompt, command)
    # are never that dense, even where they span the same width.
    cols = np.where(mask[mask.mean(axis=1) > 0.4].mean(axis=0) > 0.5)[0]
    x0, x1 = cols.min(), cols.max() + 1
    dense = mask[:, x0:x1].mean(axis=1) > 0.9
    best, run_start = (0, 0), None
    for i, flag in enumerate([*dense, False]):
        if flag and run_start is None:
            run_start = i
        elif not flag and run_start is not None:
            best = max(best, (run_start, i), key=lambda r: r[1] - r[0])
            run_start = None
    y0, y1 = best
    return int(x0), int(y0), int(x1 - x0), int(y1 - y0)


def main(video: Path) -> None:
    size = probe(video)
    intervals = find_intervals(video)
    if len(intervals) != len(IMAGES):
        sys.exit(
            f"Expected {len(IMAGES)} image segments, "
            f"found {len(intervals)}: {intervals}"
        )

    inputs, filters, last = ["-i", str(video)], [], "0:v"
    for n, (image, (start, end)) in enumerate(zip(IMAGES, intervals, strict=True), 1):
        x, y, w, h = bounding_box(video, size, (start + end) / 2)
        # `end` is the first frame without the image; stop half a frame before it.
        end -= 0.5 / SCAN_FPS
        print(f"{image.name}: {start:.1f}-{end:.1f}s at {w}x{h}+{x}+{y}")
        inputs += ["-i", str(image)]
        filters.append(f"[{n}:v]scale={w}:{h}:flags=lanczos[img{n}]")
        filters.append(
            f"[{last}][img{n}]overlay={x}:{y}:enable='between(t,{start:.2f},{end:.2f})'[v{n}]"
        )
        last = f"v{n}"

    tmp = video.with_suffix(".tmp.mp4")
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            *inputs,
            "-filter_complex",
            ";".join(filters),
            "-map",
            f"[{last}]",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-crf",
            "18",
            "-movflags",
            "+faststart",
            str(tmp),
        ],
        check=True,
    )
    tmp.replace(video)
    print(f"Wrote {video}")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else HERE / "eoepca-cli-demo.mp4"))
