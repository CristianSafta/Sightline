"""Remove time cues, then vary one witness without changing the other four observations."""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from scripts.can_study import encode_png, freeze, from_webp, require, sha
from scripts.path_study import ROOT, check_answer, dump, frame_file, prompts, sequence, task

PROTOCOL = "9852e6c6c36a8a7d86ca88f7ce4bf918a67f9628d7f85a72e3381435648f01f3"
REPORT = "d46179ff51406492c8a27714d83d0e07a787bf9b592a2a885f3f60a70fcf79d1"


def prepare(root):
    doc = (root / "docs/path-control.md").read_bytes().replace(b"\r\n", b"\n")
    require(sha(doc) == PROTOCOL, "Control plan changed")
    leads = [s[2:] for s in doc.decode().splitlines() if s.startswith("> ")]
    require(len(leads) == 2, "Expected two paragraphs")
    hidden = ("\n\n".join(leads) + "\n").encode("ascii")
    original = json.loads((root / "docs/path-results.json").read_bytes())
    plan = {}
    assignment = {}
    memo = {}

    def make(ids, prompt):
        for i in ids:
            if i not in memo:
                memo[i] = encode_png(from_webp(frame_file(root, i)))
        key = sha(prompt + dump([sha(memo[i]) for i in ids]))[:12]
        packet = (ids, prompt)
        if key in plan:
            require(plan[key] == packet, "Overlapping tokens")
        else:
            plan[key] = packet
        return key

    for case, row in original["cases"].items():
        slot, story = case.split("-")
        chosen = row["adaptive"]
        samples = sequence(slot, story)
        observed = [samples[i] for i in chosen]
        require(min(observed) >= 0, "Missing selected frame")
        entry = assignment[case] = {"ordinal": make(observed, hidden)}
        rule = next((i for i in chosen if i % 36), None)
        if row["support"]:
            require(rule in row["support"] and len(set(chosen) & set(row["support"])) == 1, "Cue check")
            frame = chosen.index(rule)
            replacement = sequence(slot, "seated")[rule]
            altered = observed.copy()
            altered[frame] = replacement
            entry["masked"] = make(altered, hidden)
            entry["timed"] = make(altered, task(prompts(root), chosen))
            require(
                [i for i, (a, b) in enumerate(zip(observed, altered, strict=True)) if memo[a] != memo[b]]
                == [frame],
                "Control changed more than one image",
            )
        else:
            require(rule is None, "Timestamp-only rule")
    order = list(plan)
    random.Random(263661).shuffle(order)
    return order, plan, memo, assignment, original


def present(folder):
    order, plan, memo, _, _ = prepare(ROOT)
    for key in order:
        ids, message = plan[key]
        d = folder / "images" / key
        freeze(d / "read.txt", message)
        for idx, i in enumerate(ids, 1):
            freeze(d / f"{idx}.png", memo[i])
    freeze(folder / "order.json", dump(order))
    print(len(order), sha(dump(order)))


def read(folder):
    order, plan, memo, _, _ = prepare(ROOT)
    r = json.loads((folder / f"receipts-{len(order)}.json").read_bytes())
    require(len(r) == len(order) == len({v["threadId"] for v in r.values()}), "Repeated context")
    records = {}
    for j, key in enumerate(order, 1):
        ids, message = plan[key]
        d = folder / "images" / key
        require((d / "read.txt").read_bytes() == message, "Changed prompt")
        for idx, i in enumerate(ids, 1):
            require((d / f"{idx}.png").read_bytes() == memo[i], "Changed frame")
        record = r[str(j)]
        require(record["model"] == "gpt-6.3-astra" and record["key"] == key, "Different reader")
        records[key] = record["final"][0] if record["ok"] and len(record["final"]) == 1 else None
    return records


ORDER = "7463d17edacf46d40b928b56ebb3f53d112363d64815b300bf0bbf156b4f507f"


def judge(text, case, mode):
    offered = case["adaptive"]
    timed = mode == "timed"
    try:
        ans = check_answer(text, offered if timed else range(1, 6))
    except (TypeError, ValueError):
        ans = {"result": "invalid", "frame": None}
    frame = ans["frame"]
    if frame is not None and not timed:
        frame = offered[frame - 1]
    want = mode == "ordinal" and bool(case["support"])
    seen = want and frame in case["support"]
    return dict(
        result=ans["result"],
        source=frame,
        supported=seen,
        correct=seen if want else ans["result"] == "unknown",
    )


def score(root, replies):
    from scripts.path_score import RESULT

    require(
        sha((root / "docs/path-results.json").read_bytes().replace(b"\r\n", b"\n")) == RESULT,
        "Main result changed",
    )
    order, plan, memo, assignment, original = prepare(root)
    require(
        sha(dump(order)) == ORDER and len(order) == 16 and set(order) == set(replies),
        "Unexpected presentations",
    )
    results = {}
    records = []
    for key in order:
        ids, cue = plan[key]
        records.append(
            dict(input=key, prompt=sha(cue), images=[sha(memo[i]) for i in ids], text=replies[key])
        )
    positives = []
    negatives = []
    for name, case in original["cases"].items():
        row = results[name] = {}
        for mode, key in assignment[name].items():
            row[mode] = dict(index=order.index(key), **judge(replies[key], case, mode))
        if case["support"]:
            positives.append(name)
        else:
            negatives.append(name)

    def summary(items):
        return dict(
            unique=len({r["index"] for r in items}),
            witnesses=sum(r["supported"] for r in items),
            unknown=sum(r["result"] == "unknown" for r in items),
            unsupported=sum(r["result"] == "return" and not r["supported"] for r in items),
            correct=sum(r["correct"] for r in items),
            invalid=sum(r["result"] == "invalid" for r in items),
        )

    validate = {}
    for mode in ("timed", "masked"):
        groups = [
            (
                original["cases"][name]["answers"]["adaptive"]
                if mode == "timed"
                else results[name]["ordinal"],
                results[name][mode],
            )
            for name in positives
        ]
        validate[mode] = dict(
            positive=summary([a for a, _ in groups]),
            negative=summary([b for _, b in groups]),
            pairs=sum(a["correct"] and b["correct"] for a, b in groups),
        )
    return dict(
        schema="sightline-path-control/1",
        protocol=PROTOCOL,
        source=RESULT,
        model=original["model"],
        origin=original["origin"],
        inputs=records,
        cases=results,
        comparisons=validate,
        other=summary([results[name]["ordinal"] for name in negatives]),
    )


def verify(root=ROOT):
    raw = (root / "docs/path-control.json").read_bytes().replace(b"\r\n", b"\n")
    require(sha(raw) == REPORT, "Control result changed")
    report = json.loads(raw)
    check = score(root, {r["input"]: r["text"] for r in report["inputs"]})
    require(check == report, "Control replay mismatch")
    return dict(
        presentations=len(check["inputs"]), comparisons=check["comparisons"], other=check["other"]
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--present", type=Path)
    parser.add_argument("--receipts", type=Path)
    args = parser.parse_args()
    if args.present:
        present(args.present)
    elif args.receipts:
        result = score(ROOT, read(args.receipts))
        data = dump(result)
        freeze(args.receipts / "aggregates.json", data)
        print(sha(data), result["comparisons"], result["other"])
    else:
        print(json.dumps(verify(), indent=2))
