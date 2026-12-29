"""Release a cropped, silent clock and compact overlay instructions. All inputs stay local."""

from __future__ import annotations

import argparse
import json
import shutil
from fractions import Fraction

from tools.workcell.source import COUNT, DATA, FPS, ROOT, checksum, frames, require, verify
from tools.workcell.timing import accepted, measure, movement, summary

CLIP = ROOT / "demo/workcell/table.mp4"
REPORT = ROOT / "docs/workcell.json"
LEFT, TOP, WIDTH, HEIGHT = 186, 140, 256, 168


def cursor(rgb):
    """Find a patch of saturated green without using the supplied point to place a search window."""
    import numpy as np

    r, g, b = rgb.astype(np.int16).transpose(2, 0, 1)
    y, x = np.where((g > 130) & (g - np.maximum(r, b) > 80))
    if len(x) < 20:
        return None
    return np.array([LEFT + np.median(x), TOP + np.median(y)])


def encode(transfer, out):
    import av
    import numpy as np

    errors = []
    scaled = []
    big = []
    absent = []
    _, surface, points, *_ = transfer
    with av.open(str(out), "w", options={"movflags": "+faststart"}) as container:
        video = container.add_stream("libx264", rate=FPS)
        video.cctx.width = WIDTH
        video.cctx.height = HEIGHT
        video.cctx.pix_fmt = "yuv420p"
        video.cctx.options = {"crf": "13", "preset": "slow", "bf": "0", "g": "15", "threads": "1"}
        for index, rgb in frames():
            crop = np.ascontiguousarray(rgb[TOP : TOP + HEIGHT, LEFT : LEFT + WIDTH])
            if surface[index] != -1:
                center = cursor(crop)
                if center is not None:
                    error = float(np.linalg.norm(center - points[index]))
                    errors.append(error)
                    scaled.append(float(np.linalg.norm(center - 2 * points[index])))
                    if error > 12:
                        big.append(index)
                else:
                    absent.append(index)
            frame = av.VideoFrame.from_ndarray(crop, format="rgb24")
            frame.pts = index
            frame.time_base = Fraction(1, FPS)
            for packet in video.encode(frame):
                container.mux(packet)
        for packet in video.encode(None):
            container.mux(packet)
    with av.open(str(out)) as container:
        require(len(container.streams) == 1, "Extra streams")
        seen = 0
        for frame in container.decode(video=0):
            require(
                frame.pts * frame.time_base * FPS == seen
                and frame.width == WIDTH
                and frame.height == HEIGHT,
                "Repack clock changed",
            )
            seen += 1
        require(seen == COUNT, "Truncated repack")
    return {
        "found": len(errors),
        "errorPx": summary(errors),
        "unscaled": summary(scaled),
        "over12": big,
        "absent": absent,
    }


def compact(p):
    if p is None:
        return None
    if not accepted(p):
        return []
    return [round(value, 1) for value in p]


def make():
    verify()
    report, transfer, points = measure()
    rounded = [[compact(p) for p in pair] for pair in points]
    replay = [[None if p == [] else p for p in pair] for pair in rounded]
    require(
        movement(transfer, replay)["moves"] == report["transfer"]["moves"], "Rounding changes timing"
    )
    out = DATA / "table.mp4"
    report["marker"] = encode(transfer, out)
    report["clip"] = {"sha256": checksum(out), "fps": FPS, "crop": [LEFT, TOP, WIDTH, HEIGHT]}
    report["overlay"] = rounded
    return report, out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--publish", action="store_true", help="Copy the checked crop and counts to the app"
    )
    args = parser.parse_args()
    report, out = make()
    payload = (json.dumps(report, separators=(",", ":"), allow_nan=False) + "\n").encode()
    print("Marker", report["marker"])
    print("Pose", report["head"])
    print("Clip", out.stat().st_size, report["clip"])
    if args.publish:
        CLIP.parent.mkdir(exist_ok=True)
        shutil.copyfile(out, CLIP)
        REPORT.write_bytes(payload)
    else:
        require(
            REPORT.read_bytes() == payload and checksum(CLIP) == report["clip"]["sha256"],
            "Replay mismatch",
        )
        print("Confirmed video and hand overlays")


if __name__ == "__main__":
    main()
