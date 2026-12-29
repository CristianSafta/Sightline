"""Inspect the six one-sided leads with more context. Private outputs, no re-grading."""

from __future__ import annotations

import argparse
from pathlib import Path

import av
import cv2
import numpy as np

from tools.angles import measure, score, source, trial
from tools.packs.cases import keep, need, sha

REGIONS = {
    (1, 1): (32, 0, 164, 163),
    (1, 3): (0, 198, 132, 242),
    (2, 1): (0, 0, 363, 350),
    (2, 3): (139, 267, 224, 380),
}
PAGES = (
    (0, 10, 15, 18, 19),
    (20, 21, 22, 24, 26),
    (30, 35, 40, 45, 50),
    (55, 60, 65, 68, 70),
    (72, 75, 78, 80, 90),
)
FROZEN = "65010a5979d8171605436d40f17b67b314495f06e786f7ccddbaca959df7b945"


def contested(rows):
    results = []
    for watch in ("k2", "k1"):
        other = "k1" if watch == "k2" else "k2"
        for r in rows:
            for i in range(3):
                if r[watch][i] == r["both"][i] == "N" and r[other][i] in ("S", "U"):
                    results.append((r["pair"], r["t"], i + 1))
    return results


def sequence(member, t, row):
    x, y, w, h = REGIONS[member.camera, row]
    # First sample two seconds before start, last two seconds after decision.
    span = range((t - 7) * 30, (t + 2) * 30 + 1, 3)
    with av.open(str(member.path)) as v:
        stream = v.streams.video[0]
        v.seek(int((t - 7) / stream.time_base), stream=stream)
        geo = measure.clip_geometry(member.camera)
        images = []
        for f in v.decode(stream):
            j = f.pts * f.time_base * 30
            if j > span[-1]:
                break
            if j not in span:
                continue
            need(j == span[len(images)], "Non-consecutive context")
            p = measure.crop(f.to_ndarray(format="bgr24"), geo)
            images.append(p[y : y + h, x : x + w])
        need(len(images) == 91, "Context missing")
        return images


def sheet(images):
    def labeled(i):
        m = images[i]
        b = np.zeros((m.shape[0] + 24, m.shape[1], 3), np.uint8)
        b[24:] = m
        cv2.putText(
            b,
            f"{i / 10 - 2:.1f}",
            (3, 17),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.48,
            (184, 200, 255),
            1,
            cv2.LINE_AA,
        )
        return b

    return np.vstack([trial.beside(*(labeled(i) for i in indices)) for indices in PAGES])


def render(*, write=False):
    cases = contested(score.verify()["rows"])
    digest = {}

    def handle(path: Path, image):
        data = trial.png(image)
        digest[path] = bytes.fromhex(sha(data))
        if write:
            keep(source.OUT / "context" / path, data)

    for member in source.MEMBERS:
        source.verify(member, member.path)
    for n, (pair, t, row) in enumerate(cases, 1):
        print(n, pair, t, row)
        for cam in (1, 2):
            images = sequence(trial.SOURCES[pair, cam], t, row)
            base = Path(str(n))
            handle(base / f"k{cam}.png", sheet(images))
            for i, image in enumerate(images):
                handle(base / f"k{cam}" / f"{i:02d}.png", image)
    need(
        len(digest) == 1104 and sha(b"".join(digest[p] for p in sorted(digest))) == FROZEN,
        "Different contextual views",
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Keep masked comparisons locally")
    render(write=parser.parse_args().write)
