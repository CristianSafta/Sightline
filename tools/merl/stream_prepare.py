"""Replay continuous shelf cameras and freeze proposals before reading evaluation labels."""

from __future__ import annotations

import argparse
import json
import random
import tempfile
from collections import deque
from pathlib import Path

import cv2

from tools.merl import stream_trigger as st
from tools.merl.prepare import BASE, DOCS, cues, digest, require, save, sha

FOLDER = BASE / "continuous"
MODEL = FOLDER / "dev/model.xml"
TEST = FOLDER / "trial"
PEOPLE = tuple(range(9, 21))
CLOCK = 30
HORIZON = 1800
SEED = 1262606
PROTOCOL = "72ccf4553f81bf8ff39839e0ab88dee417c686d64497e7ce24fba990550080df"
WEIGHTS = "9326b383c8f16c2fea450ea01fce9fee5b0138de694a74dc0de59102105e0979"
CODE = "b2339c803337db2955aab32e46d78623f1a7869bfad7e3e360e2c06972dc681d"


def prompts():
    require(sha(Path(st.__file__).read_bytes().replace(b"\r\n", b"\n")) == CODE, "Detector changed")
    raw = (DOCS / "stream-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    require(sha(raw) == PROTOCOL, "Continuous protocol changed")
    pair, five = [s[2:] for s in raw.decode().splitlines() if s.startswith("> ")]
    common = cues()[2].split(b"\n\n")[1]
    return {n: lead.encode("ascii") + b"\n\n" + common for n, lead in ((2, pair), (5, five))}


def keep(file, data):
    if file.exists():
        require(file.read_bytes() == data, "Would replace a different " + file.name)
    else:
        file.write_bytes(data)


def encoded(bgr):
    ok, buf = cv2.imencode(".png", bgr, [cv2.IMWRITE_PNG_COMPRESSION, 3])
    require(ok, "PNG encode failed")
    return buf.tobytes()


def capture(movie: Path, forest, take):
    # The notification point cannot read past the current frame.
    recent = deque(maxlen=17)
    detector = st.Detector(forest)
    timer = st.Trigger(cap=None)
    issued = []
    rejected = []
    trace = []
    video = cv2.VideoCapture(str(movie), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 1])
    try:
        require(
            video.isOpened()
            and [video.get(k) for k in (3, 4, 5)] == [920, 680, CLOCK]
            and int(video.get(7)) >= HORIZON,
            "Unexpected source",
        )
        for i in range(1, HORIZON + 1):
            ok, frame = video.read()
            require(ok and frame.shape == (680, 920, 3), "Truncated stream")
            recent.append(frame)
            if i % 3:
                continue
            notice = detector.push(i, frame)
            vote = detector.trigger.recent[-1]
            trace.append(vote)
            uncapped = timer.push(vote)
            if not notice:
                if uncapped:
                    rejected.append(i)
                continue
            require(
                uncapped == notice and notice.frame == i and len(recent) == 17, "Clock or budget drift"
            )
            pictures = tuple(encoded(recent[j]) for j in (0, 4, 8, 12, 16))
            issued.append(take(notice, pictures))
    finally:
        video.release()
    require(detector.trigger.dropped == len(rejected) and len(issued) <= 20, "Unaccounted proposal")
    return dict(sha=sha(movie.read_bytes()), ticks=digest(trace), issued=issued, excess=rejected)


def build(source=BASE, output=TEST, model=MODEL):
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    text = prompts()
    require(sha(model.read_bytes()) == WEIGHTS, "Unverified forest")
    forest = cv2.ml.RTrees_load(str(model))
    rng = random.Random(SEED)
    output.mkdir(parents=True, exist_ok=True)
    order = []
    plan = {}

    def recorder(person):
        def take(alert, pictures):
            keys = {}
            for n, seq in ((2, pictures[::4]), (5, pictures)):
                code = bytes(rng.getrandbits(8) for _ in range(6)).hex()
                require(code not in plan, "Assignment collision")
                dest = output / "images" / code
                dest.mkdir(parents=True, exist_ok=True)
                keep(dest / "read.txt", text[n])
                for j, image in enumerate(seq, 1):
                    keep(dest / f"{j}.png", image)
                plan[code] = dict(person=person, frame=alert.frame, hashes=[sha(p) for p in seq])
                order.append([code, n])
                keys[str(n)] = code
            return dict(frame=alert.frame, strict=alert.strict, votes=alert.votes, keys=keys)

        return take

    streams = {}
    for person in PEOPLE:
        streams[str(person)] = capture(source / f"{person}_1_crop.mp4", forest, recorder(person))
        print("Completed stream", len(streams), "/", len(PEOPLE), flush=True)
    rng.shuffle(order)
    key = dict(protocol=PROTOCOL, weights=WEIGHTS, detector=CODE, seed=SEED, plan=plan, streams=streams)
    require(len(order) == 2 * sum(len(s["issued"]) for s in streams.values()) <= 480, "Budget")
    save(output / "key.json", key)
    save(output / "order.json", order)
    print("Readers", len(order), "Key", digest(key), "Order", digest(order), flush=True)
    return key, order


def check(source=BASE, output=TEST, model=MODEL):
    # A clean replay verifies the whole log, proposal instants and every frame byte.
    with tempfile.TemporaryDirectory(dir=output.parent) as root:
        target = Path(root)
        key, order = build(source, target, model)
        for name, value in (("key", key), ("order", order)):
            require(
                digest(json.loads((output / (name + ".json")).read_bytes())) == digest(value),
                "Replay differs",
            )
        for code, n in order:
            folder = output / "images" / code
            require(
                sorted(f.name for f in folder.iterdir())
                == [f"{i + 1}.png" for i in range(n)] + ["read.txt"],
                "Additional material",
            )
            for file in folder.iterdir():
                require(
                    file.read_bytes() == (target / "images" / code / file.name).read_bytes(),
                    "Different presentation",
                )
    print("Complete forward replay matched.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=BASE)
    p.add_argument("--output", type=Path, default=TEST)
    p.add_argument("--model", type=Path, default=MODEL)
    p.add_argument("--verify", action="store_true")
    a = p.parse_args()
    (check if a.verify else build)(a.source, a.output, a.model)
