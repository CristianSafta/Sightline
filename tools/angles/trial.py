"""Make and bind the masked picture packets. The second camera requires locked choices."""

from __future__ import annotations

import argparse
import json

import cv2
import numpy as np

from tools.angles import measure, source
from tools.angles.calibration import ROWS
from tools.packs.cases import dump, keep, need, normalized, sha
from tools.packs.embed import ROOT
from tools.packs.score import unique

OUT = source.OUT
DOC = "1651c269c9358a9a275e6aa5c9e85800447ca64baebac6e9ca717b0bc9ed9032"
MASK = "9ce69a8bf04d251c96c46d48da7f9eae5acc350da8d1afa6e674c2e066cd5e0c"
TASKS = ("request", "single", "together")
SOURCES = {(s.pair, s.camera): s for s in source.MEMBERS}


def prompts(root=ROOT):
    raw = normalized(root / "docs/angles-protocol.md")
    need(sha(raw) == DOC, "Review question changed")
    need(sha(normalized(root / "tools/angles/calibration.py")) == MASK, "Regions changed")
    quotes = [
        (line[2:] + "\n").encode("ascii") for line in raw.decode().splitlines() if line.startswith("> ")
    ]
    return dict(zip(TASKS, quotes, strict=True))


def guide(pair, camera):
    (x, y, w, h), _ = measure.clip_geometry(camera)
    result = np.zeros((h, w, 3), np.uint8)
    for index, row in enumerate(ROWS[pair][camera], 1):
        corners = np.asarray(row, np.int32) - [x, y]
        corners = corners.astype(np.int32)
        cv2.fillPoly(result, [corners], (65, 53, 28))
        cv2.polylines(result, [corners], True, (238, 205, 99), 2, cv2.LINE_AA)
        label = str(index)
        scale = h / 510
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, scale, 2)
        xy = tuple((corners.mean(axis=0) + [-tw / 2, th / 2]).astype(np.int32))
        cv2.putText(result, label, xy, cv2.FONT_HERSHEY_SIMPLEX, scale, (255, 255, 255), 2, cv2.LINE_AA)
    return result


def beside(*parts):
    h = max(p.shape[0] for p in parts)
    image = np.zeros((h, sum(p.shape[1] for p in parts) + 8 * (len(parts) - 1), 3), np.uint8)
    x = 0
    for p in parts:
        top = (h - p.shape[0]) // 2
        image[top : top + p.shape[0], x : x + p.shape[1]] = p
        x += p.shape[1] + 8
    return image


def png(image):
    ok, data = cv2.imencode(".png", image)
    need(ok, "Packet encoding")
    return data.tobytes()


def packet(task, directory, question, panels, *, write):
    blobs = [png(p) for p in panels]
    digests = [sha(b) for b in blobs]
    key = sha(question + b"".join(bytes.fromhex(d) for d in digests))[:12]
    if write:
        folder = directory / task / "images" / key
        keep(folder / "read.txt", question)
        for i, data in enumerate(blobs, 1):
            keep(folder / f"{i}.png", data)
    return dict(key=key, png=digests)


def queue(entries, task):
    result = []
    for r in entries:
        if task == "single":
            result.extend(r[task])
        else:
            result.append(r[task])
    keys = sorted(p["key"] for p in result)
    need(len(set(keys)) == len(keys) == (112 if task == "single" else 56), "Duplicate or missing packet")
    return {p["key"]: p["png"] for p in sorted(result, key=lambda p: p["key"])}


def proposals(root=ROOT, directory=OUT, *, write=False):
    question = prompts(root)["request"]
    records = []
    for pair in measure.FRAMES:
        run = measure.decode(SOURCES[pair, 1])
        wire = guide(pair, 1)
        for start, decisions in run.decisions.items():
            panels = [beside(run.pictures[start + n], wire) for n in measure.PROPOSE]
            entry = packet("request", directory, question, panels, write=write)
            records.append(dict(pair=pair, t=start // 30 + 5, request=entry, **decisions))
    queue(records, "request")
    if write:
        keep(directory / "proposals.json", dump(records))
    return records


def complete(root=ROOT, directory=OUT, *, write=False):
    from tools.angles.readings import locked_choices

    frozen = locked_choices(root)
    entries = {(e["pair"], e["t"]): e for e in frozen["windows"]}
    questions = prompts(root)
    records, clocks = [], {}
    for pair in measure.FRAMES:
        first, second = (measure.decode(SOURCES[pair, c], reveal=True) for c in (1, 2))
        guides = [guide(pair, c) for c in (1, 2)]
        clocks[pair] = dict(
            cameras=[first.quality, second.quality], **measure.lag(first.trace, second.trace)
        )
        for start in measure.starts(pair):
            t = start // 30 + 5
            initial = entries[pair, t]
            need(all(v == initial[k] for k, v in first.decisions[start].items()), "K1 baseline changed")
            strips = []
            for run, wire in zip((first, second), guides, strict=True):
                panels = [
                    beside(*(run.pictures[start + n + s] for s in measure.SHIFT), wire)
                    for n in measure.ENDPOINTS
                ]
                strips.append(packet("single", directory, questions["single"], panels, write=write))
            panels = [
                beside(first.pictures[start + n], guides[0], second.pictures[start + n], guides[1])
                for n in measure.PAIR
            ]
            both = packet("together", directory, questions["together"], panels, write=write)
            records.append(
                dict(pair=pair, t=t, single=strips, together=both, pixels=second.decisions[start])
            )
    for task in TASKS[1:]:
        queue(records, task)
    result = dict(clocks=clocks, windows=records)
    if write:
        keep(directory / "outcomes.json", dump(result))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=TASKS)
    parser.add_argument("--list", action="store_true", help="Use existing private packets")
    args = parser.parse_args()
    if args.list:
        path = OUT / ("proposals.json" if args.task == "request" else "outcomes.json")
        data = json.loads(path.read_bytes(), object_pairs_hook=unique)
        records = data if args.task == "request" else data["windows"]
    else:
        cv2.setNumThreads(1)
        records = proposals(write=True) if args.task == "request" else complete(write=True)["windows"]
    for i, (key, pngs) in enumerate(queue(records, args.task).items(), 1):
        print(f"{i:03} {key} {len(pngs)}")


if __name__ == "__main__":
    main()
