"""Extract two original 24 fps sequences for the tour from the verified demo clips."""

from __future__ import annotations

import argparse
import json
from contextlib import ExitStack
from pathlib import Path

import av
import numpy as np
from PIL import Image

from scripts.customer_check import MOVIES
from tools.customer.trial import ROOT, check, sha

ORDER = ("A-reachA", "A-reachB", "B-reachB", "B-reachA")
FRAMES = 168


def images(clip):
    for i, frame in enumerate(clip.decode(video=0)):
        check(frame.pts * frame.time_base * 24 == i, "Incorrect tour clock")
        check((frame.width, frame.height) == (1280, 720), "Unexpected film dimensions")
        yield frame.to_ndarray(format="rgb24")


def extract(out: Path, stills: bool):
    index = ROOT / "demo/customer/films.json"
    check(sha(index.read_bytes().replace(b"\r\n", b"\n")) == MOVIES, "Check the movie index")
    manifest = json.loads(index.read_bytes())
    out.mkdir(exist_ok=True, parents=True)
    total = 0
    with ExitStack() as stack:
        readers = []
        for key in ORDER:
            source = index.parent / f"visit-{key}.mp4"
            check(sha(source.read_bytes()) == manifest[key]["sha256"], "Check the input video")
            movie = stack.enter_context(av.open(str(source)))
            movie.streams.video[0].codec_context.thread_count = 1
            readers.append(images(movie))
        for i, frames in enumerate(zip(*readers, strict=True)):
            aa, ab, bb, ba = frames
            # Left column AA/BB. Right column AB/BA. Both columns must contain the
            # same two images at each instant, even during the transition.
            same = np.array_equal(aa, ab) and np.array_equal(bb, ba)
            crossed = np.array_equal(aa, ba) and np.array_equal(bb, ab)
            check(same or crossed, f"Unpaired image at frame {i}")
            total += 1
            if stills and i != 100:
                continue
            grid = Image.new("RGB", (1280, 720))
            for j, image in enumerate(frames):
                corner = ((j % 2) * 640, (j // 2) * 360)
                grid.paste(Image.fromarray(image).resize((640, 360), Image.Resampling.LANCZOS), corner)
            for name, source_image in (("motion", Image.fromarray(ab)), ("four", grid)):
                source_image.save(out / f"{name}-{i:03}.jpg", quality=98, subsampling=0)
    check(total == FRAMES, "Animation incomplete")
    print("Both pairs matched at all", FRAMES, "instants.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stills", action="store_true")
    extract(ROOT / ".local/tour", parser.parse_args().stills)
