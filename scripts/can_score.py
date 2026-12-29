"""Aggregate verified synthetic transfer readings and reproduce all pixel controls."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2

from scripts.can_study import (
    CROP,
    FLAVOURS,
    PROTOCOL,
    REGISTER,
    ROOT,
    baseline,
    encode_png,
    filename,
    freeze,
    from_webp,
    parse,
    plan,
    prompts,
    replay_matches,
    require,
    route,
    sha,
)

REPORT = "bd97f392dd1c5c376f6fdbaa44d7be7276ebc2243349903c7d50afb5cfb13d6c"


def public_trials(root, flavour, answers):
    pixels = {i: from_webp(root / "demo/transfer" / filename(flavour, i)) for i in REGISTER}
    frames = {
        str(i): dict(
            file=filename(flavour, i),
            rgb=sha(rgb.tobytes()),
            png=sha(encode_png(rgb)),
            webp=sha((root / "demo/transfer" / filename(flavour, i)).read_bytes()),
        )
        for i, rgb in pixels.items()
    }
    prompts_by_task = prompts(root)
    trials = {}
    for task in plan(flavour):
        key = task["name"]
        name = task["task"]
        raw = answers[key]
        prediction, valid = parse(name, raw)
        require(len(raw) <= 512, "Inspect unusually long answer before publication")
        data = [pixels[i] for i in task["source"]]
        control = baseline(name, data)
        # Full precision remains available by evaluating the supplied rule.
        # Keep the review table small enough to ship in the standalone UI.
        if name == "position":
            control = dict(
                answer=control["answer"],
                modal=control["modal"],
                change=control["difference"]["changed"],
                difference={s: round(v, 3) for s, v in control["difference"]["mean_absolute"].items()},
            )
        trials[key] = dict(
            task=name,
            source=task["source"],
            indices=task["indices"],
            expected=task["expected"],
            prompt=sha(prompts_by_task[name]),
            answer=prediction,
            valid=valid,
            control=control,
        )
    for name in ("AA", "BB"):
        outbound = trials[name + "_out"]["source"]
        back = trials[name + "_in"]["source"]
        require(back == [outbound[j] for j in (0, 3, 2, 1, 4)], "Order pair changed")
        require(len({frames[str(i)]["png"] for i in outbound}) == 4, "Invalid swap")
        grip = trials[name + "_grip"]["source"]
        require(
            trials[name + "_gap"]["source"] == grip == [route(name, i) for i in (0, 19, 32, 113, 132)],
            "Alias changed",
        )
        require(
            trials[name + "_pull"]["source"] == trials[name + "_witness"]["source"], "Positive mismatch"
        )
    require(set(answers) == set(trials), "Unexpected response")
    return dict(
        frames=frames,
        answers=answers,
        trials=trials,
        summary={m: summary(trials, m) for m in ("astra", "tracker")},
    )


def summary(rows, method):
    def response(row):
        return row["answer"] if method == "astra" else row["control"]["answer"]

    def hit(row):
        return (row["valid"] or method != "astra") and response(row) == row["expected"]

    def subset(task):
        return [row for row in rows.values() if row["task"] == task]

    def tally(group):
        return dict(
            n=len(group),
            hit=sum(map(hit, group)),
            unknown=sum(response(row) == "unknown" for row in group),
        )

    def positions(n):
        group = [r for r in subset("position") if len(r["source"]) == n]

        def pos(a):
            return (a["start"], a["end"])

        totals = dict(
            n=len(group),
            all=sum(map(hit, group)),
            slots=sum(pos(response(r)) == pos(r["expected"]) for r in group),
            flavour=sum(response(r)["flavour"] == r["expected"]["flavour"] for r in group),
            unknown=sum("unknown" in response(r).values() for r in group),
        )
        if method == "tracker":
            totals["modal"] = sum(r["control"]["modal"] == r["expected"]["flavour"] for r in group)
            totals["difference"] = sum(
                r["control"]["change"] == (r["expected"]["start"] != r["expected"]["end"]) for r in group
            )
        return totals

    def directions(prefix):
        both = sum(all(hit(rows[r + "_" + prefix + d]) for d in ("out", "in")) for r in ("AA", "BB"))
        return dict(**tally(subset("pair" if prefix else "direction")), pairs=both)

    positive = [r for r in subset("return") if r["expected"] == "seen"]
    negative = [r for r in subset("return") if r["expected"] == "absent"]
    no_info = [r for r in subset("history") if r["expected"] == "unknown"]
    visible = [r for r in subset("history") if r["expected"] == "yes"]
    report = dict(
        position_two=positions(2),
        position_five=positions(5),
        order=directions(""),
        returns=tally(positive),
        negatives=tally(negative),
        witness=tally(visible),
        gap=tally(no_info),
        false_alarms=sum(response(r) == "seen" for r in negative),
        gate=all(hit(r) for r in rows.values() if r["task"] in ("direction", "return", "history")),
    )
    if method == "astra":
        report["pair"] = directions("pair_")
        report["invalid"] = sum(not row["valid"] for row in rows.values())
    else:
        report["middle_hits"] = sum(r["control"]["middle"] == r["expected"] for r in subset("return"))
    return report


def collect(folder, count):
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    raw = json.loads((folder / f"receipts-{26 * count}.json").read_bytes())
    require(len(raw) == len({v["threadId"] for v in raw.values()}) == 26 * count, "Reader reuse")
    blocks = {}
    for block, flavour in enumerate(FLAVOURS[:count]):
        key = json.loads((folder / flavour / "key.json").read_bytes())
        require(key["requests"] == plan(flavour) and key["protocol"] == PROTOCOL, "Changed trial order")
        answers = {}
        text = prompts()
        for j, item in enumerate(key["requests"], start=block * 26 + 1):
            receipt = raw[str(j)]
            code = item["code"]
            require(
                receipt["key"] == code
                and receipt["ok"]
                and len(receipt["final"]) == 1
                and receipt["model"] == "gpt-6.3-astra",
                "Invalid reader",
            )
            dest = folder / "images" / code
            paths = []
            require((dest / "read.txt").read_bytes() == text[item["task"]], "Changed reader instruction")
            for idx, i in enumerate(item["source"], 1):
                paths.append(f"{code}/{idx}.png")
                require(
                    sha((dest / f"{idx}.png").read_bytes()) == key["frames"][str(i)]["png"],
                    "Wrong picture",
                )
            require(receipt["paths"] == paths, "Unexpected image presentations")
            answers[item["name"]] = receipt["final"][0]
        data = public_trials(ROOT, flavour, answers)
        for i, r in data["frames"].items():
            require(all(key["frames"][i][k] == v for k, v in r.items()), "Source crop differs")
        blocks[flavour] = data
    return dict(
        schema="sightline-transfer/1",
        model="gpt-6.3-astra",
        origin="Codex",
        presentations=26 * count,
        protocol=PROTOCOL,
        crop=list(CROP),
        blocks=blocks,
    )


def verify(root=ROOT):
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    raw = (root / "docs/can-results.json").read_bytes().replace(b"\r\n", b"\n")
    require(sha(raw) == REPORT, "Saved shelf transfer readings changed")
    content = json.loads(raw)
    require(
        list(content["blocks"]) == list(FLAVOURS)
        and content["presentations"] == 78
        and content["protocol"] == PROTOCOL
        and content["crop"] == list(CROP),
        "Unexpected transfer design",
    )
    result = {}
    for flavour, block in content["blocks"].items():
        require(
            replay_matches(public_trials(root, flavour, block["answers"]), block),
            "Transfer results changed",
        )
        result[flavour] = block["summary"]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", type=int, choices=(1, 2, 3))
    parser.add_argument("--folder", type=Path, default=ROOT / ".local/can")
    args = parser.parse_args()
    if args.collect:
        data = collect(args.folder, args.collect)
        freeze(
            args.folder / f"result-{args.collect}.json",
            json.dumps(data, indent=2, ensure_ascii=False).encode() + b"\n",
        )
        print(json.dumps({f: b["summary"] for f, b in data["blocks"].items()}))
    else:
        print(json.dumps(verify(), indent=2))
