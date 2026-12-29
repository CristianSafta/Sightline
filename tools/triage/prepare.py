"""Authenticate browser proposals, then prepare isolated tasks without opening any labels."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
from collections import Counter

from tools.merl.after import decode
from tools.merl.prepare import BASE, cues, digest, require, save, sha
from tools.merl.stream_prepare import keep
from tools.shelf_events.browser_score import native
from tools.shelf_events.predict import SOURCE, stamp
from tools.shelf_events.video import source
from tools.triage.cut import HOME, LOCK, MANIFEST, PLAN, inputs

PROGRAMS = (
    "tools/triage/browser.mjs",
    "tools/triage/entry.mjs",
    "tools/shelf_events/entry.mjs",
    "ui/edgeMotion.ts",
    "ui/trackVideo.ts",
    "ui/shelfScan.ts",
)
SEED = 27122691
ARMS = ("gate", "still", "context")
SEALED = HOME / "sealed.json"
WORK = HOME / "panel"


def questions():
    require(stamp(PLAN) == LOCK, "Changed questions")
    lead, gate = [
        line[2:] for line in PLAN.read_text(encoding="utf8").splitlines() if line.startswith("> ")
    ]
    still = cues()[1]
    return {
        "gate": (gate + "\n").encode(),
        "still": still,
        "context": lead.encode() + b"\n\n" + still.split(b"\n\n", 1)[1],
    }


def filehash(path):
    with path.open("rb") as src:
        return hashlib.file_digest(src, "sha256").hexdigest()


def validate(view):
    require(
        type(view["strength"]) in (float, int)
        and len(view["values"]) == 2
        and all(type(v) in (float, int) and math.isfinite(v) and v >= 0.005 for v in view["values"])
        and min(view["values"]) == view["strength"],
        "Incorrect motion scores",
    )
    return view["strength"]


def collect():
    sources = json.loads(MANIFEST.read_bytes())
    require(sources["protocol"] == LOCK, "Changed manifest protocol")
    code = {p: stamp(SOURCE / p) for p in PROGRAMS}
    version = None
    trials = []
    receipts = []
    total = 0
    for rec, pin in zip(sources["recordings"], inputs(), strict=True):
        person = pin["person"]
        require(
            rec["key"] == [person, 2]
            and rec["video"] == pin["sha"] == filehash(BASE / f"{person}_2_crop.mp4"),
            "Changed recording",
        )
        frames = 0
        cases = []
        for clip in rec["clips"]:
            name = f"part-{total:04}.mp4"
            require(
                clip["file"] == name
                and clip["start"] == frames
                and 18 <= clip["count"] <= 600
                and filehash(HOME / name) == clip["sha"],
                "Wrong clip",
            )
            proof = json.loads((HOME / "browser" / (name + ".json")).read_bytes())
            config = proof["config"]
            version = version or config["browser"]
            require(
                config == dict(protocol=LOCK, inputs=code, browser=version)
                and proof["digest"] == clip["sha"],
                "Changed browser code, build or input",
            )
            result = proof["result"]
            receipts.append(digest(proof))
            failed = "unreadable" in result
            require(failed or "times" in result, "Missing preview timestamps")
            records = native(clip, result)
            for data, record in zip(result.get("suggestions", []), records, strict=True):
                record["strength"] = validate(data)
            cases.append(dict(part=total, failed=failed, rows=records, start=frames, size=clip["count"]))
            frames += clip["count"]
            total += 1
        trials.append(dict(person=person, cases=cases, frames=frames))
    return dict(
        protocol=LOCK,
        inputs=code,
        version=version,
        manifest=digest(sources),
        receipts=receipts,
        trials=trials,
    )


def best(rows):
    # max() returns the earliest maximum. native() requires input time order.
    return max(rows, key=lambda row: row["strength"])


def sequence(document):
    rng = random.Random(SEED)
    order = []
    for rec in document["trials"]:
        for c in rec["cases"]:
            if c["rows"]:
                for arm in ARMS:
                    code = bytes(rng.getrandbits(8) for _ in range(6)).hex()
                    order.append((code, c["part"], arm))
    require(len({item[0] for item in order}) == len(order) > 0, "Repeated or empty assignments")
    rng.shuffle(order)
    return order


def write_or_check(path, data, write):
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
        keep(path, data)
    require(path.read_bytes() == data, "Changed reading material")


def packets(document, write=False):
    import cv2

    cv2.setNumThreads(1)
    assignment = sequence(document)
    ids = {(part, arm): code for code, part, arm in assignment}
    order = [code for code, _, _ in assignment]
    text = questions()
    plan = {}
    for ix, rec in enumerate(document["trials"]):
        needed = {c["part"]: best(c["rows"])["picked"] for c in rec["cases"] if c["rows"]}
        path = BASE / f"{rec['person']}_2_crop.mp4"
        with source(path) as (cap, n):
            require(n == rec["frames"], "Changed camera length")
            pictures = decode(cap, n, {v for frames in needed.values() for v in frames})
        for part, picked in needed.items():
            for arm in ARMS:
                frames = picked[-1:] if arm == "still" else picked
                code = ids.pop((part, arm))
                base = WORK / "images" / code
                write_or_check(base / "read.txt", text[arm], write)
                for k, f in enumerate(frames, 1):
                    write_or_check(base / f"{k}.png", pictures[f], write)
                require(len(list(base.iterdir())) == len(frames) + 1, "Unexpected extra files")
                plan[code] = dict(
                    arm=arm, part=part, png=[sha(pictures[i]) for i in frames], text=sha(text[arm])
                )
        print("Checked", ix + 1, "recordings", len(plan), "assignments", flush=True)
    require(not ids and len(list((WORK / "images").iterdir())) == len(order), "Incomplete assignments")
    prompts = [[k, len(plan[k]["png"])] for k in order]
    if write:
        save(WORK / "records.json", plan)
        save(WORK / "order.json", prompts)
    require(
        plan == json.loads((WORK / "records.json").read_bytes())
        and prompts == json.loads((WORK / "order.json").read_bytes()),
        "Changed order",
    )
    return plan, prompts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    flags = parser.add_mutually_exclusive_group(required=True)
    flags.add_argument("--seal", action="store_true")
    flags.add_argument("--prepare", action="store_true")
    flags.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    data = collect()
    if args.seal:
        save(SEALED, data)
    require(json.loads(SEALED.read_bytes()) == data, "Different proposals")
    print("Receipt digest", digest(data))
    both = Counter(len(c["rows"]) for rec in data["trials"] for c in rec["cases"])
    print("Suggestions per clip", sorted(both.items()))
    if not args.seal:
        plan, prompts = packets(data, write=args.prepare)
        print("Panel digest", digest(plan), digest(prompts))


if __name__ == "__main__":
    main()
