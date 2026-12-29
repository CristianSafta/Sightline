"""Score a witnessed return. This public replay does not need any private readers or videos."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from scripts.can_study import encode_png, freeze, replay_matches, require, sha
from scripts.path_study import (
    GAP,
    LAST,
    PROTOCOL,
    ROOT,
    check_answer,
    design,
    dump,
    frame_file,
    prompts,
    sequence,
    task,
)

RESULT = "2684842b5df8608ecf6eb5c0fc6f15ce95dec49c312a2e90598cff8ab1e7cfdb"
ORDER = "92607f93393dd2efa552f304b5a574115b3680f6a1e2cbf0fdca3832560879dc"
KEY = "b11fd10dbd2d5856f4e39b79fcb062a6f4b31f5f3e606bf614625525646eaf28"
METHODS = ("even", "adaptive", "video", "local")


def receipts(root, folder, job):
    source, _, tasks, _, order, _ = job
    raw = (folder / "private.json").read_bytes()
    require(sha(raw) == KEY and sha((folder / "order.json").read_bytes()) == ORDER, "Wrong trial")
    entries = json.loads(raw)["entries"]
    replies = json.loads((folder / "receipts-26.json").read_bytes())
    require(
        len(set(item["threadId"] for item in replies.values())) == len(replies) == len(order) == 26,
        "Non-unique reader",
    )
    cues = prompts(root)
    records = []
    for n, k in enumerate(order, 1):
        code = k[:12]
        item = tasks[k]
        log = replies[str(n)]
        path = folder / "images" / code
        require(
            log["key"] == code and entries[code]["signature"] == k and log["model"] == "gpt-6.3-astra",
            "Mismatched reader",
        )
        require((path / "read.txt").read_bytes() == task(cues, item["offered"]), "Prompt changed")
        hashes = entries[code]["hashes"]
        if item["offered"] is None:
            require(hashes == [sha((path / "clip.mkv").read_bytes())], "Video changed")
        else:
            for i, key in enumerate(item["ids"]):
                data = (path / f"{i + 1}.png").read_bytes()
                require(data == encode_png(source[key]) and sha(data) == hashes[i], "Still changed")
        records.append(
            dict(
                text=log["final"][0] if log["ok"] and len(log["final"]) == 1 else None,
                commands=len(log["cmds"]),
                previews=len(log["views"]),
                verified=bool(log["ok"]),
            )
        )
    return records


def judge(record, case, offered):
    available = case["state"]
    visible = set(case["support"])
    if offered is not None:
        visible.intersection_update(offered)
        available = "return" if visible else "unknown"
    try:
        if not record["verified"]:
            raise ValueError("Invalid input")
        answer = check_answer(record["text"], offered if offered is not None else range(LAST + 1))
    except (TypeError, ValueError):
        answer = {"result": "invalid", "frame": None}
    returned = answer["result"] == "return"
    supported = returned and answer["frame"] in visible
    return dict(
        **answer,
        available=available,
        supported=supported,
        correct=available == answer["result"] and (not returned or supported),
    )


def totals(rows, method):
    def group(state):
        return [c["answers"][method] for c in rows if c["state"] == state]

    all_rows = [c["answers"][method] for c in rows]
    controls = group("unknown") + group("stayed")
    return dict(
        witnessed=sum(r["supported"] for r in group("return")),
        visible=sum(r["available"] == "return" for r in group("return")),
        false_returns=sum(r["result"] == "return" for r in controls),
        stationary=sum(r["result"] == "stayed" for r in group("stayed")),
        unresolved=sum(r["result"] == "unknown" for r in group("unknown")),
        unsupported=sum(r["result"] == "return" and not r["supported"] for r in all_rows),
        evidence_correct=sum(r["correct"] for r in all_rows),
        failed=sum(r["result"] == "invalid" for r in all_rows),
    )


def summarize(root, job, replies):
    _, _, tasks, cases, order, measurements = job
    require(len(replies) == len(order) == 26, "Missing replies")
    records = []
    by_sig = {}
    for idx, (key, record) in enumerate(zip(order, replies, strict=True)):
        item = tasks[key]
        if item["offered"] is not None:
            require(
                not record["verified"] or (record["commands"] == 1 and record["previews"] == 5),
                "Changed still budget",
            )
        records.append(
            dict(signature=key, prompt=item["prompt"], video=item["offered"] is None, **record)
        )
        by_sig[key] = idx
    scores = {}
    for name, case in cases.items():
        answers = {}
        for m in METHODS:
            if m == "local":
                src = dict(text=dump(case["local"]), verified=True)
                answers[m] = judge(src, case, None)
            else:
                idx = by_sig[case["keys"][m]]
                answers[m] = dict(index=idx, **judge(records[idx], case, case.get(m)))
        scores[name] = dict(
            state=case["state"],
            support=case["support"],
            phases=case["phases"],
            even=case["even"],
            adaptive=case["adaptive"],
            difference=case["difference"],
            answers=answers,
        )
    rows = list(scores.values())
    stats = {m: totals(rows, m) for m in METHODS}
    diff = sum(bool(set(c["difference"]) & set(c["support"])) for c in rows)
    measured = {}
    for slot in ("A", "B"):
        subset = sequence(slot, "second")
        measured[slot] = {str(i): measurements[slot][i] for i in sorted(set(subset)) if i != GAP}
    return dict(
        schema="sightline-path/1",
        model="gpt-6.3-astra",
        origin="Codex",
        protocol=PROTOCOL,
        cases=scores,
        inputs=records,
        metrics=stats,
        difference_ceiling=diff,
        signal=measured,
        sources={
            j: sha(frame_file(root, int(j)).read_bytes()) for items in measured.values() for j in items
        },
    )


def verify(root=ROOT):
    raw = (root / "docs/path-results.json").read_bytes().replace(b"\r\n", b"\n")
    require(sha(raw) == RESULT, "Changed path result")
    data = json.loads(raw)
    rows = [{k: r[k] for k in ("text", "commands", "previews", "verified")} for r in data["inputs"]]
    calc = summarize(root, design(root), rows)
    require(replay_matches(calc, data), "Path replay mismatch")
    return dict(
        cases=len(calc["cases"]),
        presentations=len(rows),
        metrics=calc["metrics"],
        difference=calc["difference_ceiling"],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipts", type=Path)
    args = parser.parse_args()
    if args.receipts is None:
        print(json.dumps(verify(), indent=2))
    else:
        job = design(ROOT)
        result = summarize(ROOT, job, receipts(ROOT, args.receipts, job))
        raw = dump(result)
        freeze(args.receipts / "aggregates.json", raw)
        print(sha(raw), result["metrics"], result["difference_ceiling"])
