"""Verify both continuous reading arms before using the private action annotations."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from scripts.action_metrics import OUTPUTS
from scripts.stream_metrics import THRESHOLD, Candidate, Stream, compare
from tools.merl.prepare import BASE, digest, open_data, require, save, sha
from tools.merl.stream_prepare import CODE, PEOPLE, PROTOCOL, SEED, TEST, WEIGHTS, prompts

KEY = "ef7be4c33cb7d82af933ceda58c66cb6ec6df1b045e37734dcf8873901b0eaba"
ORDER = "c38c4dcff1ad680c49ee4998d53f0fd87a0fffdb6c156998aed47bb3cd4e3535"
MODEL = "gpt-6.3-astra"


def verify_answers(folder, receipts):
    key, order, proof = [
        json.loads(f.read_bytes()) for f in [folder / "key.json", folder / "order.json", receipts]
    ]
    require(digest(key) == KEY and digest(order) == ORDER, "Assignment changed")
    require(
        key["protocol"] == PROTOCOL
        and key["weights"] == WEIGHTS
        and key["seed"] == SEED
        and key["detector"] == CODE,
        "Different detector or design",
    )
    require(
        len({r["threadId"] for r in proof.values()}) == len(proof) == len(order) == 274,
        "Expected separate readers",
    )
    plan = key["plan"]
    text = prompts()
    result = {}
    failures, invalid = Counter(), Counter()
    for i, (code, n) in enumerate(order, 1):
        p = proof[str(i)]
        require(code == p["key"] and p["model"] == MODEL and code not in result, "Reader mismatch")
        base = folder / "images" / code
        paths = [f"{code}/{j + 1}.png" for j in range(n)]
        require((base / "read.txt").read_bytes() == text[n], "Instruction changed")
        require(
            [sha((folder / "images" / name).read_bytes()) for name in paths] == plan[code]["hashes"],
            "Frame changed",
        )

        if not p["ok"] or len(p["final"]) != 1 or p["paths"] != paths:
            failures[n] += 1
            answer = "unknown"
        else:
            answer = p["final"][0].strip()
            if answer not in OUTPUTS:
                invalid[n] += 1
                answer = "unknown"
        result[code] = answer
    prepared = {}
    seen = set()
    for person in PEOPLE:
        log = key["streams"][str(person)]
        candidates = []
        for event in log["issued"]:
            t = event["frame"]
            two, five = event["keys"]["2"], event["keys"]["5"]
            for k in (two, five):
                require(
                    k not in seen and plan[k]["person"] == person and plan[k]["frame"] == t,
                    "Candidate mismatch",
                )
                seen.add(k)
            require(plan[two]["hashes"] == plan[five]["hashes"][::4], "Different endpoints")
            score = sum(event["votes"][-2:])
            require(event["strict"] == (score >= THRESHOLD), "Threshold changed")
            candidates.append(Candidate(t, score, result[two], result[five]))
        prepared[person] = tuple(candidates)
    require(seen == set(result) == set(plan), "Missing cases")
    summary = {
        str(n): dict(
            prompt=sha(text[n]),
            failed=failures[n],
            invalid=invalid[n],
            readings=sum(m == n for _, m in order),
        )
        for n in (2, 5)
    }
    return key["streams"], prepared, summary


def report(source, folder, receipts):
    logs, prepared, counts = verify_answers(folder, receipts)
    streams = []
    for person, data in open_data(source, PEOPLE):
        log = logs[str(person)]
        require(sha((source / f"{person}_1_crop.mp4").read_bytes()) == log["sha"], "Source changed")
        series = tuple(tuple((int(a), int(b)) for a, b in group) for group in data)
        streams.append(Stream(series, prepared[person], tuple(log["excess"])))
    result = compare(streams)
    return dict(
        schema="sightline-stream/1",
        model=MODEL,
        origin="Codex",
        protocol=PROTOCOL,
        detector=CODE,
        forest=WEIGHTS,
        key=KEY,
        order=ORDER,
        presentations=counts,
        results=result,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=BASE)
    p.add_argument("--folder", type=Path, default=TEST)
    p.add_argument("--receipts", type=Path)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    result = report(args.source, args.folder, args.receipts or args.folder / "receipts-274.json")
    file = args.output or args.folder / "aggregates.json"
    save(file, result)
    print("Rechecked 274 first readings and saved group counts", file)
