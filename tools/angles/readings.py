"""Bind choice and review replies to the exact packets without releasing private receipts."""

from __future__ import annotations

import argparse
import json
import re

from tools.angles import measure, trial
from tools.packs.cases import dump, keep, need, normalized, sha
from tools.packs.embed import ROOT
from tools.packs.score import MODEL, unique

MEASURE = "c700a2dc3062cd6ff5c7a65923f4ce92bfb179b09fffeb1502208019eb64de45"
TRIAL = "7761589b6f3b8cee68df6342bbd879e84e01ce705bdf429bad8c1da9bbd80b8d"
REQUESTS = "78b2e228b94316d5352f15187d82f5bf3561c325d9f22a94e0d7ded1cbbef90e"
OBSERVATIONS = "3a45e4fffdf571392b4352a3f760c56dd87aaf0899214ebed9354aa229171049"


def parse(task, raw):
    need(task in trial.TASKS, "Unknown task")
    if not isinstance(raw, str):
        return None
    if task != "request":
        return raw.strip() if re.fullmatch("[NSWU]{3}", raw.strip()) else None
    try:
        obj = json.loads(raw, object_pairs_hook=unique)
        need(isinstance(obj, dict) and set(obj) == {"row", "priority"}, "Request fields")
        need(type(obj["row"]) is int and obj["row"] in (1, 2, 3), "Unknown row")
        need(type(obj["priority"]) is int and 0 <= obj["priority"] <= 100, "Priority bounds")
        return obj
    except (TypeError, ValueError, RecursionError):
        return None


def check_source(root):
    trial.prompts(root)
    need(sha(normalized(root / "tools/angles/measure.py")) == MEASURE, "Measurement implementation")
    need(sha(normalized(root / "tools/angles/trial.py")) == TRIAL, "Packet implementation")


def read(path):
    return json.loads(normalized(path), object_pairs_hook=unique)


def replies(task, records, directory, seen):
    files = trial.queue(records, task)
    private = directory / task
    proof = read(private / f"receipts-{len(files)}.json")
    audit = read(private / "full-log-checks.json")
    need(len(proof) == len(files) and set(audit) == set(files), "Missing receipt")
    question = trial.prompts()[task]
    result = {}
    for i, (key, digests) in enumerate(files.items(), 1):
        record = proof[str(i)]
        who = record["threadId"]
        need(who and who not in seen, "Repeated session")
        seen.add(who)
        need(record["key"] == key and record["model"] == MODEL, "Reader or packet mismatch")
        folder = private / "images" / key
        need((folder / "read.txt").read_bytes() == question, "Changed prompt")
        for j, digest in enumerate(digests, 1):
            need(sha((folder / f"{j}.png").read_bytes()) == digest, "Changed picture")
        checks = audit[key]
        need(set(checks) == {"single", "model", "tools", "prompt", "paths", "final"}, "Audit fields")
        exact = record["ok"] and len(record["final"]) == 1 and all(x is True for x in checks.values())
        result[key] = dict(raw=record["final"][0] if record["final"] else None, valid=bool(exact))
    return result


def decisions(raw, answers):
    queue = trial.queue(raw, "request")
    need(set(queue) == set(answers), "Wrong responses")
    result = []
    for r in raw:
        answer = answers[r["request"]["key"]]
        value = parse("request", answer["raw"]) if answer["valid"] else None
        result.append(dict(**r, reading=answer, astra=value))
    return dict(protocol=trial.DOC, measure=MEASURE, trial=TRIAL, model=MODEL, windows=result)


def packets(records, task, question):
    for key, digests in trial.queue(records, task).items():
        need(len(digests) == (3 if task == "single" else 5), "Wrong number of pictures")
        need(all(re.fullmatch("[0-9a-f]{64}", d) for d in digests), "Packet digest")
        need(key == sha(question + b"".join(bytes.fromhex(d) for d in digests))[:12], "Packet key")


def check_schedule(records):
    expected = [(p, s // 30 + 5) for p in measure.FRAMES for s in measure.starts(p)]
    need([(r["pair"], r["t"]) for r in records] == expected, "Missing opportunity or reordered run")


def locked_choices(root=ROOT, *, verify_digest=True):
    check_source(root)
    data = normalized(root / "docs/angles-choices.json")
    need(not verify_digest or sha(data) == REQUESTS, "Request lock")
    recorded = json.loads(data, object_pairs_hook=unique)
    rows = recorded["windows"]
    check_schedule(rows)
    packets(rows, "request", trial.prompts(root)["request"])
    raw, answers = [], {}
    for row in rows:
        r = dict(row)
        answers[row["request"]["key"]] = r.pop("reading")
        r.pop("astra")
        d, m = r["difference"], r["motion"]
        need(len(d) == len(m) == 3 and all(0 <= x <= 1 for x in d + m), "Region metrics")
        need(r["check"] is (max(d + m) >= 0.04), "Different trigger")
        need(
            r["choices"] == dict(difference=measure.choose(d), motion=measure.choose(m), fixed=2),
            "Row rule",
        )
        raw.append(r)
    need(dump(decisions(raw, answers)) == data, "Inconsistent frozen requests")
    return recorded


def lock(directory=trial.OUT, root=ROOT, *, reveal=False):
    check_source(root)
    seen = set()
    raw = read(directory / "proposals.json")
    check_schedule(raw)
    answer = replies("request", raw, directory, seen)
    frozen = decisions(raw, answer)
    p = dump(frozen)
    keep(root / "docs/angles-choices.json", p)
    locked_choices(root, verify_digest=reveal)
    if not reveal:
        return sha(p)
    views = read(directory / "outcomes.json")
    checks = {}
    for task in trial.TASKS[1:]:
        checks[task] = replies(task, views["windows"], directory, seen)
    result = dump(dict(choices=REQUESTS, **views, answers=checks))
    keep(root / "docs/angles-readings.json", result)
    locked_reviews(root, verify_digest=False)
    return sha(result)


def locked_reviews(root=ROOT, *, verify_digest=True):
    check_source(root)
    data = normalized(root / "docs/angles-readings.json")
    need(not verify_digest or sha(data) == OBSERVATIONS, "Observation lock")
    recorded = json.loads(data, object_pairs_hook=unique)
    need(recorded["choices"] == REQUESTS, "Different frozen run")
    rows = recorded["windows"]
    check_schedule(rows)
    for task in trial.TASKS[1:]:
        packets(rows, task, trial.prompts(root)[task])
        need(set(trial.queue(rows, task)) == set(recorded["answers"][task]), "Missing result")
    for r in rows:
        p = r["pixels"]
        need(len(p["nominal"]) == len(p["stable"]) == 3, "Missing row measure")
        need(
            all(0 <= x <= y <= 1 for x, y in zip(p["stable"], p["nominal"], strict=True)), "Persistence"
        )
    for s in trial.SOURCES.values():
        cam = recorded["clocks"][s.pair]["cameras"][s.camera - 1]
        need(cam["source"] == s.sha256 and cam["frames"] == measure.FRAMES[s.pair], "Camera source")
    return recorded


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=("freeze", "collect", "verify", "replay"))
    mode = parser.parse_args().task
    if mode in ("freeze", "collect"):
        print(lock(reveal=mode == "collect"))
    else:
        requests, reviews = locked_choices(), locked_reviews()
        if mode == "replay":
            import cv2

            cv2.setNumThreads(1)
            initial = [
                {k: v for k, v in r.items() if k not in ("reading", "astra")}
                for r in requests["windows"]
            ]
            need(trial.proposals() == initial, "Changed requests")
            need(
                trial.complete() == dict(windows=reviews["windows"], clocks=reviews["clocks"]),
                "Changed reveal",
            )
        print("Verified", len(requests["windows"]), "paired windows")
