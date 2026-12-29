"""Recheck the timing simulation against frame numbers read by Chrome.

Optional research replay. The only generated videos contain a binary frame
counter. Each source duration is used once, without decoding shopper footage.
"""

import argparse
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

from tools.merl.hand_timing import records
from tools.merl.prepare import BASE, require, save


def generate(path, n):
    with path.open("xb") as dest, av.open(dest, "w", format="mp4") as movie:
        stream = movie.add_stream("libx264", rate=30)
        stream.cctx.width = 160
        stream.cctx.height = 96
        stream.cctx.pix_fmt = "yuv420p"
        stream.cctx.options = {"preset": "ultrafast", "crf": "12", "g": "24", "bf": "0", "threads": "1"}
        x = np.arange(160) // 16
        frame = np.empty((96, 160, 3), dtype=np.uint8)
        for i in range(n):
            frame[:48] = (((i >> x) & 1) * 210 + 20)[None, :, None]
            frame[48:] = 255 - frame[:48]
            v = av.VideoFrame.from_ndarray(frame, format="rgb24")
            v.time_base = Fraction(1, 30)
            v.pts = i
            for packet in stream.encode(v):
                movie.mux(packet)
        for packet in stream.encode(None):
            movie.mux(packet)


def prepare(folder, sample):
    if sample:
        lengths = [75, 137, 511]
    else:
        rows, _ = records()
        lengths = sorted({r["frames"][-1] - r["frames"][0] + 1 for r in rows})
        require((len(lengths), sum(lengths)) == (202, 41164), "Different study clock")
    folder.mkdir(parents=True, exist_ok=False)
    for n in lengths:
        generate(folder / (str(n) + ".mp4"), n)
    save(folder / "lengths.json", lengths)
    print(f"Wrote {len(lengths)} synthetic clocks")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=BASE / "hand-clock")
    parser.add_argument("--sample", action="store_true")
    args = parser.parse_args()
    prepare(args.folder, args.sample)


if __name__ == "__main__":
    main()
