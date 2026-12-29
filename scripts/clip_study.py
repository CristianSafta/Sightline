"""Stage and verify browser ZIPs from two short and three long rendered clips."""

from __future__ import annotations

import argparse
import io
import json
import random
import re
from fractions import Fraction
from pathlib import Path
from zipfile import ZipFile

import av
from PIL import Image

from scripts.can_study import freeze, require, sha, unique
from scripts.path_study import ROOT, dump, sequence

FOLDER = ROOT / ".local/clip-review"
MODEL = "gpt-6.3-astra"
PROTOCOL = "45fb965fa8a83608d8bbb5f905367986ba724376ffb728755f96dc55eaa8f0df"
TRACKER = "d8750bad70baf7519baf7f2e7e3ba00ec73fb071a3dc5dfa9476ef3c951fbffb"
CYCLE = "da3dae2c773dca0bae1fef48eeea4d9f2bd8e1aef047d6487e70e1c8615b3eeb"
ARCHIVE = "9f89539e1c376e04d07bac1d073f166623512216f48f9b7f84549719c6ca9417"
CUTS = {
    "AA": ([568, 96, 356, 284], [0, 26, 54, 84, 132]),
    "AB": ([564, 96, 360, 456], [0, 34, 68, 76, 132]),
    "third": ([426, 72, 267, 213], [0, 158, 318, 344, 396]),
    "seated": ([483, 75, 210, 207], [0, 98, 198, 296, 396]),
    "gap3": ([483, 75, 210, 207], [0, 82, 164, 330, 396]),
}
MODES = ("motion", "even")
FILES = ["read.txt", *(str(i) + ".png" for i in range(1, 6))]
ANSWERS = ("back2", "back3", "back4", "elsewhere5", "unknown")


def normalized(path: Path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def validate(root=ROOT):
    require(sha(normalized(root / "docs/clip-protocol.md")) == PROTOCOL, "Protocol changed")
    require(sha(normalized(root / "ui/productTrack.ts")) == TRACKER, "Tracker changed")


def design(scene, method):
    require(scene in CUTS and method in MODES, "Unknown condition")
    area, frames = CUTS[scene]
    short = scene in ("AA", "AB")
    if method == "even":
        frames = [0, 34, 66, 100, 132] if short else [0, 100, 198, 298, 396]
    scale = 4 if short else 3
    return area, frames, [p * scale for p in (190, 54, 12, 11)]


def binding(scene, method, prompt, pngs):
    area, frames, detail = design(scene, method)
    text, answer = prompt.split("\n\nReturn only one JSON")
    check = re.findall('Set "check" to "([a-f0-9]{16})"', answer)
    require(len(check) == 1 and len(pngs) == 5, "Image set or check changed")
    require(all(re.fullmatch("[a-f0-9]{64}", s) for s in pngs), "Invalid PNG digest")
    tag = [
        "sightline-print-shift/1",
        text,
        method,
        area,
        detail,
        [[frame // 2, value] for frame, value in zip(frames, pngs, strict=True)],
    ]
    encoded = json.dumps(tag, ensure_ascii=False, separators=(",", ":")).encode()
    require(check[0] == sha(encoded)[:16], "Wrong source samples in " + scene + " " + method)
    return check[0]


def shuffle(rows):
    keys = sorted(rows)
    require(len(keys) == 10, "Expected ten packets")
    random.Random(245195).shuffle(keys)
    return [rows[k] for k in keys]


def stage(short, cycle):
    validate()
    rows = {}
    for scene in CUTS:
        for method in MODES:
            area, frames, _ = design(scene, method)
            base = short / scene if scene in ("AA", "AB") else cycle / ("A-" + scene)
            name = base.with_name(base.name + "-" + method + ".zip")
            with ZipFile(name) as archive:
                require(sorted(archive.namelist()) == sorted(FILES), "Unexpected ZIP entries")
                files = [archive.read(n) for n in FILES]
            prompt = files[0].decode()
            pngs = list(map(sha, files[1:]))
            for payload in files[1:]:
                with Image.open(io.BytesIO(payload)) as im:
                    require(im.format == "PNG" and list(im.size) == area[2:], "Image dimensions")
                    im.verify()
            check = binding(scene, method, prompt, pngs)
            key = check[:12]
            for n, data in zip(FILES, files, strict=True):
                freeze(FOLDER / "images" / key / n, data)
            rows[key] = dict(
                key=key,
                check=check,
                scene=scene,
                method=method,
                frames=frames,
                area=area,
                prompt=prompt,
                pngs=pngs,
            )
    deck = shuffle(rows)
    freeze(FOLDER / "order.json", dump(deck))
    print(sha(dump(deck)))
    print(json.dumps([f"{n:03d} {r['key']} 5" for n, r in enumerate(deck, 1)]))


ORDER = "baf520e0c6bdc02aee67a2072c20a699fbdfd077dac4107f28b2e279b3c27e3b"


def parse(check, text):
    try:
        answer = json.loads(text, object_pairs_hook=unique)
        require(isinstance(answer, dict) and set(answer) == {"choice", "check"}, "Reader fields")
        require(answer["check"] == check and answer["choice"] in ANSWERS, "Wrong check or value")
        return answer["choice"]
    except (TypeError, ValueError):
        return "invalid"


def evidence(truth, scene, frames):
    plan = truth["routes"][scene] if scene in ("AA", "AB") else sequence("A", scene)
    mapped = [plan[i] for i in frames]
    states = [None if i < 0 else truth["frames"][i] for i in mapped]
    if states[0]["seat"] != states[-1]["seat"]:
        return mapped, ["elsewhere5"]
    back = ["back" + str(n) for n, v in enumerate(states[1:4], 2) if v and v["clear"]]
    return mapped, back or ["unknown"]


def grade(deck, raw, root=ROOT):
    validate(root)
    require(sha(dump(deck)) == ORDER, "ZIP inputs differ")
    truth = json.loads((root / "docs/can-path.json").read_bytes())
    require(deck == shuffle({r["key"]: r for r in deck}), "Reader order")
    require(set(raw) == {r["key"] for r in deck}, "Reply set")
    rows = []
    for r in deck:
        scene, method = r["scene"], r["method"]
        area, frames, _ = design(scene, method)
        require(r["frames"] == frames and r["area"] == area, "Picture selection")
        check = binding(scene, method, r["prompt"], r["pngs"])
        key = check[:12]
        require(check == r["check"] and r["key"] == key, "Export identity")
        original, valid = evidence(truth, scene, frames)
        choice = parse(check, raw[key])
        rows.append(
            dict(
                **r,
                original=original,
                valid=valid,
                choice=choice,
                reply=raw[key],
                supported=choice in valid,
            )
        )
    return dict(
        schema="sightline-product-reader/1",
        model=MODEL,
        reader="Codex",
        protocol=PROTOCOL,
        tracker=TRACKER,
        cycle=CYCLE,
        rows=rows,
        supported=sum(r["supported"] for r in rows),
    )


def verify(root=ROOT):
    raw = normalized(root / "docs/clip-results.json")
    require(sha(raw) == ARCHIVE, "Clip study changed")
    record = json.loads(raw, object_pairs_hook=unique)
    trial = []
    replies = {}
    for r in record["rows"]:
        trial.append(
            {
                k: v
                for k, v in r.items()
                if k not in ("choice", "original", "reply", "valid", "supported")
            }
        )
        replies[r["key"]] = r["reply"]
    require(dump(grade(trial, replies, root)) == raw, "Clip reader replay differs")
    film = root / "demo/transfer/route-cycle.mp4"
    require(sha(film.read_bytes()) == CYCLE, "Three reaches changed")
    with av.open(str(film)) as movie:
        require(len(movie.streams) == len(movie.streams.video) == 1, "Silent sample expected")
        count = 0
        for i, frame in enumerate(movie.decode(video=0)):
            require(
                (frame.width, frame.height) == (1280, 720)
                and frame.pts * frame.time_base == Fraction(i, 24),
                "Cycle frame",
            )
            count += 1
        require(count == 397, "Missing frames")
    return dict(examples=len(record["rows"]), supported=record["supported"], frames=count)


def collect():
    trial = json.loads((FOLDER / "order.json").read_bytes())
    receipts = json.loads((FOLDER / "receipts-10.json").read_bytes())
    checks = json.loads((FOLDER / "full-log-checks.json").read_bytes())
    require(len(receipts) == len({r["threadId"] for r in receipts.values()}) == 10, "Reader reuse")
    raw = {}
    for i, item in enumerate(trial, 1):
        r = receipts[str(i)]
        k = item["key"]
        path = FOLDER / "images" / k
        require(r["key"] == k and r["model"] == MODEL, "Reader mismatch")
        require((path / "read.txt").read_bytes() == item["prompt"].encode(), "Question changed")
        require([sha((path / n).read_bytes()) for n in FILES[1:]] == item["pngs"], "Image changed")
        ok = r["ok"] and len(r["final"]) == 1 and all(checks[k].values())
        raw[k] = r["final"][0] if ok else None
    return grade(trial, raw)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--stage", nargs=2, type=Path, metavar=("SHORT", "CYCLE"))
    mode.add_argument("--collect", action="store_true")
    args = parser.parse_args()
    if args.stage:
        stage(*args.stage)
    elif args.collect:
        record = collect()
        freeze(FOLDER / "results.json", dump(record))
        print(sha(dump(record)))
        for r in record["rows"]:
            print(r["scene"], r["method"], r["choice"], r["valid"], r["supported"])
    else:
        print(verify())
