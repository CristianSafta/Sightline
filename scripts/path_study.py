"""Controlled silent video challenge with independently checkable evidence frames."""

from __future__ import annotations

import argparse
import json
import random
from fractions import Fraction
from pathlib import Path

import av
import cv2
import numpy as np

from scripts.can_study import (
    CROP,
    ROOT,
    encode_png,
    freeze,
    from_webp,
    label_patch,
    locate,
    require,
    seated,
    sha,
    unique,
)
from tools.scene.transfer.path_truth import verify as truth

PROTOCOL = "d07627a540fa937d5197cf04fb20f4499fd6870d20e1663971a866ee5a3400e3"
PRIVATE = ROOT / ".local/path-review"
FIRST, LAST, FPS = 0, 396, 24
ENDS = (FIRST, LAST)
EVEN = [0, 99, 198, 297, 396]
LIMIT = 56
MIN_SEPARATION = 36
SEED = 260361
GAP = -1
CROPS = tuple(i for i in range(133) if i <= LIMIT or i >= 132 - LIMIT)
GREY = np.full((480, 480, 3), 128, dtype=np.uint8)
STORIES = ("first", "second", "third", "seated", "gap2", "gap3")


def dump(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode() + b"\n"


def frame_file(root, i):
    return root / "demo/path" / f"{i:03}.webp"


def crop_video(root):
    x, y, w, h = CROP
    count = 0
    with av.open(str(root / "demo/transfer/route-AB.mp4")) as raw:
        for i, frame in enumerate(raw.decode(video=0)):
            require(frame.pts * frame.time_base == Fraction(i, FPS), "Wrong decode time")
            count += 1
            if i not in CROPS:
                continue
            bgr = frame.to_ndarray(format="bgr24")[y : y + h, x : x + w]
            ok, webp = cv2.imencode(".webp", bgr, [cv2.IMWRITE_WEBP_QUALITY, 94])
            require(ok, "Encoder problem")
            freeze(frame_file(root, i), webp.tobytes())
    require(count == 133, "Truncated film")


def sequence(slot, story):
    require(slot in ("A", "B") and story in STORIES, "Bad scene")
    pull = STORIES.index(story) if story in STORIES[:3] else None
    gap = int(story[-1]) - 1 if story.startswith("gap") else None
    values = []
    for i in range(LAST + 1):
        cycle, j = divmod(i, 132)
        step = min(j, 132 - j, LIMIT if cycle == pull else 35)
        if cycle == gap and 36 <= j <= 96:
            values.append(GAP)
        else:
            values.append(step if slot == "A" else 132 - step)
    require(values[0] == values[-1], "Endpoints changed")
    return values


def choose(scores):
    # No ground truth or cycle locations. Avoid packing all the samples around one high score.
    chosen = list(ENDS)
    candidates = sorted(range(1, LAST), key=lambda i: (scores[i] is None, -(scores[i] or 0), i))
    for i in candidates:
        if min(abs(i - j) for j in chosen) >= MIN_SEPARATION:
            chosen.append(i)
        if len(chosen) == 5:
            break
    require(len(chosen) == 5, "Not enough observations")
    return sorted(chosen)


def decide(first, last, xs):
    if first == "unknown" or first != last or xs[0] is None:
        return dict(result="unknown", frame=None)
    visible = [i for i, x in enumerate(xs) if x is not None]
    peak = min(visible, key=lambda i: xs[i])
    if xs[0] - xs[peak] >= 55:
        return dict(result="return", frame=peak)
    if len(visible) == len(xs) and all(abs(xs[0] - x) <= 15 for x in xs):
        return dict(result="stayed", frame=None)
    return dict(result="unknown", frame=None)


def signals(initial, source):
    slot = seated(initial)["slot"]
    require(slot != "unknown", "Cannot initialize template")
    patch = label_patch(initial, slot)
    signals = {}
    for i, frame in source.items():
        if i == GAP:
            continue
        item = locate(patch, frame)
        item["change"] = round(float(cv2.absdiff(frame, initial).mean()), 6)
        signals[i] = item
    return signals


def track(seq, observed, signals):
    # Indexing cached evidence for repeated pixels avoids rematching held frames.
    xs = [signals[j]["x"] if j != GAP else None for j in seq]
    outward = [None if x is None else xs[0] - x for x in xs]
    change = [signals[j]["change"] if j != GAP else None for j in seq]
    local = decide(*(seated(observed[seq[i]])["slot"] for i in ENDS), xs)
    return dict(adaptive=choose(outward), even=EVEN, difference=choose(change), local=local)


def target(seq, frames):
    support = [i for i, k in enumerate(seq) if k != GAP and frames[k]["clear"]]
    status = "return" if support else "unknown" if GAP in seq else "stayed"
    count = sum(
        any((p + j * (LAST + 1) // 5) % (LAST + 1) in support for j in range(5)) for p in range(LAST + 1)
    )
    return dict(support=support, state=status, phases=count)


def check_answer(reply, offered):
    obj = json.loads(reply, object_pairs_hook=unique)
    require(isinstance(obj, dict) and set(obj) == {"result", "frame"}, "Wrong fields")
    n = obj["frame"]
    if obj["result"] == "return":
        require(type(n) is int and n in offered, "Witness must be a supplied frame")
    else:
        require(obj["result"] in ("stayed", "unknown") and n is None, "Wrong reply")
    return obj


def prompts(root):
    raw = (root / "docs/path-protocol.md").read_bytes().replace(b"\r\n", b"\n")
    require(sha(raw) == PROTOCOL, "Design changed")
    return [s[2:] for s in raw.decode().splitlines() if s.startswith("> ")]


def task(leads, offered):
    intro = leads[1] if offered is None else leads[0].replace("INDEXES", ", ".join(map(str, offered)))
    return (intro + "\n\n" + leads[2] + "\n").encode("ascii")


def write_video(dest, seq, source):
    with av.open(str(dest), mode="w", format="matroska") as out:
        stream = out.add_stream("ffv1", rate=FPS)
        stream.cctx.width = stream.cctx.height = 480
        stream.cctx.pix_fmt = "bgr0"
        stream.cctx.thread_count = 2
        for i, k in enumerate(seq):
            frame = av.VideoFrame.from_ndarray(source[k], format="rgb24")
            frame.pts = i
            frame.time_base = Fraction(1, FPS)
            out.mux(stream.encode(frame))
        out.mux(stream.encode(None))


def verify_video(path, seq, digests):
    with av.open(str(path)) as data:
        require(len(data.streams) == len(data.streams.video) == 1, "Unexpected stream")
        s = data.streams.video[0]
        require(s.average_rate == FPS and s.cctx.name == "ffv1", "Wrong video")
        s.cctx.thread_count = 2
        for i, j in zip(seq, data.decode(video=0), strict=True):
            require(sha(j.to_ndarray(format="rgb24").tobytes()) == digests[i], "Pixels changed")


def design(root):
    cv2.setNumThreads(1)
    reference = truth(root)
    cues = prompts(root)
    source = {i: from_webp(frame_file(root, i)) for i in CROPS}
    source[GAP] = GREY
    digests = {i: sha(v.tobytes()) for i, v in source.items()}
    tasks = {}
    cases = {}
    measurements = {}
    for slot in ("A", "B"):
        first = source[0 if slot == "A" else 132]
        measurements[slot] = signals(first, source)
        for story in STORIES:
            seq = sequence(slot, story)
            picks = track(seq, source, measurements[slot])
            facts = target(seq, reference["frames"])
            name = slot + "-" + story
            if story.startswith("gap"):
                alt = sequence(slot, STORIES[int(story[-1]) - 1])
                quiet = sequence(slot, "seated")
                require(
                    all(k == GAP or k == a == b for k, a, b in zip(seq, alt, quiet, strict=True)),
                    "Leaking gap",
                )
            keys = {}
            for method in ("even", "adaptive", "video"):
                offered = picks.get(method)
                message = task(cues, offered)
                ids = seq if offered is None else [seq[i] for i in offered]
                hashes = [digests[i] for i in ids]
                signature = sha(message + dump(hashes))
                if signature not in tasks:
                    tasks[signature] = dict(ids=ids, offered=offered, prompt=sha(message), hashes=hashes)
                keys[method] = signature
            cases[name] = dict(**picks, **facts, keys=keys)
    order = list(tasks)
    random.Random(SEED).shuffle(order)
    return source, digests, tasks, cases, order, measurements


def prepare(root, dest):
    source, digests, tasks, cases, order, _ = design(root)
    cues = prompts(root)
    png = {}
    entries = {}
    for i, key in enumerate(order):
        item = tasks[key]
        code = key[:12]
        folder = dest / "images" / code
        folder.mkdir(exist_ok=True, parents=True)
        freeze(folder / "read.txt", task(cues, item["offered"]))
        if item["offered"] is None:
            path = folder / "clip.mkv"
            if not path.exists():
                tmp = folder / "pending.mkv"
                write_video(tmp, item["ids"], source)
                verify_video(tmp, item["ids"], digests)
                tmp.rename(path)
            else:
                verify_video(path, item["ids"], digests)
            hashes = [sha(path.read_bytes())]
        else:
            hashes = []
            for j, n in enumerate(item["ids"], 1):
                if n not in png:
                    png[n] = encode_png(source[n])
                freeze(folder / f"{j}.png", png[n])
                hashes.append(sha(png[n]))
        require(code not in entries, "Duplicate token")
        entries[code] = dict(signature=key, hashes=hashes)
        print(i + 1, len(order), code, len(hashes), flush=True)
    freeze(dest / "private.json", dump(dict(tasks=tasks, entries=entries, cases=cases)))
    freeze(dest / "order.json", dump([[k, len(entries[k]["hashes"])] for k in entries]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--crops", action="store_true")
    parser.add_argument("--output", type=Path, default=PRIVATE)
    args = parser.parse_args()
    if args.crops:
        crop_video(ROOT)
    prepare(ROOT, args.output)
