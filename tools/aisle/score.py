"""Grade paired crop reads, including budgets, transitions, ties and neighbour effects."""

from __future__ import annotations

import argparse
import json
from collections import Counter

from tools.aisle.cases import ARMS, PLAN, PRIVATE, ROOT, cue, schedule
from tools.aisle.draw import FAMILIES
from tools.aisle.local import METHODS, ORDER, decision, queue
from tools.aisle.source import REVISION
from tools.packs.cases import dump, keep, need, normalized, sha
from tools.packs.score import MODEL, parse, unique

PRED = "b7faed5d8fc3f04a6727938e3173ef60a883b7b040ed396ef909e62f719bfbb5"
ARCHIVE = "a67dda7ae313998b01bc7d36589ba069339b90b7c540ae4195428ba4ad5c4c8d"
READERS = ("astra", *METHODS)
GRADES = ("hit", "wrong", "false", "defer", "invalid")


def neighbour(row):
    if not row["overlap"]:
        return "none"
    if row["near"] == row["label"]:
        return "same"
    return "rival" if row["near"] in row["options"] else "outside"


def trial(case, answer):
    if answer["flag"] == "invalid":
        return "invalid"
    if case["label"] not in case["options"]:
        return "false"
    return "hit" if case["label"] == answer["guess"] else "wrong"


def local_value(scores, options):
    best, accept, margin = decision(scores)
    return dict(
        guess=options[best], accept=accept, rank=margin, flag="match" if accept else "defer", cue=None
    )


def summarize(labels):
    counts = Counter(labels)
    return {k: counts[k] for k in GRADES}


def budget(rows, arm, method):
    def value(r):
        return r["decisions"][arm][method]

    def rank(r):
        return value(r)["rank"]

    def order(r):
        return -rank(r), sha(("sightline-aisle-rank-1/" + r["source"]).encode("ascii"))

    ordered = sorted(rows, key=order)
    threshold = rank(ordered[2])
    better = [r for r in rows if rank(r) > threshold]
    tied = [r for r in rows if rank(r) == threshold]

    def hits(group):
        return sum(value(r)["best"] == "hit" for r in group)

    k = 3 - len(better)
    certain = hits(better)
    options = hits(tied)
    return dict(
        **summarize(value(r)["best"] for r in ordered[:3]),
        low=certain + max(0, k + options - len(tied)),
        high=certain + min(k, options),
        selected=[r["index"] for r in ordered[:3]],
        ties=len(tied),
        slots=k,
        boundary=threshold,
    )


def rates(rows, method, arm):
    groups = {}
    for name, flag in [("listed", True), ("missing", False)]:
        answers = [r["decisions"][arm][method] for r in rows if r["listed"] == flag]
        groups[name] = dict(
            n=len(answers),
            **summarize(a["grade"] for a in answers),
            forced=sum(a["best"] == "hit" for a in answers),
        )
    return groups


def changes(rows, method):
    transitions = Counter(tuple(r["decisions"][a][method]["grade"] for a in ARMS) for r in rows)
    return {k: {end: transitions[k, end] for end in GRADES} for k in GRADES}


def aggregates(rows, methods=READERS):
    result = {}
    for method in methods:
        family = {}
        adjacent = {}
        for label in FAMILIES:
            group = [r for r in rows if r["family"] == label]
            need(len(group) == 12 and sum(r["listed"] for r in group) == 6, "Incorrect family balance")
            family[label] = {
                arm: dict(**rates(group, method, arm), budget=budget(group, arm, method)) for arm in ARMS
            }
        for key in ("none", "same", "rival", "outside"):
            group = [r for r in rows if r["neighbour"] == key]
            adjacent[key] = {a: rates(group, method, a) for a in ARMS}
        totals = {}
        for arm in ARMS:
            groups = [f[arm]["budget"] for f in family.values()]
            capped = {k: sum(g[k] for g in groups) for k in (*GRADES, "low", "high")}
            capped["leave_one_out"] = {
                f: capped["hit"] - family[f][arm]["budget"]["hit"] for f in family
            }
            totals[arm] = dict(**rates(rows, method, arm), budget=capped)
        result[method] = dict(
            groups=family, neighbours=adjacent, totals=totals, transitions=changes(rows, method)
        )
    return result


def score(order, raw, local, root=ROOT):
    text = cue(root)
    need(sha(dump(order)) == ORDER and sha(dump(local)) == PRED, "Changed inputs")
    plan = order["plan"]
    photos = {x["id"]: x for x in order["photos"]}
    deck = schedule(plan, order["photos"], text)
    need(deck == order["requests"], "Reader schedule")
    need({q["key"] for q in deck} == set(raw) == set(local["scores"]), "Mismatched keys")
    rows = [
        dict(
            index=i,
            source=photos[c["image"]]["jpeg"],
            family=c["family"],
            listed=c["label"] in c["options"],
            neighbour=neighbour(c),
            decisions={},
        )
        for i, c in enumerate(plan["cases"])
    ]
    for item in deck:
        index, key = item["index"], item["key"]
        case = plan["cases"][index]
        options = case["options"]
        answers = {"astra": parse(raw[key], options)}
        for m in METHODS:
            answers[m] = local_value(local["scores"][key][m], options)
        for a in answers.values():
            a["best"] = trial(case, a)
            a["grade"] = a["best"] if a["accept"] or a["best"] == "invalid" else "defer"
        rows[index]["decisions"][item["arm"]] = answers
    return dict(
        schema="sightline-aisle/1",
        model=MODEL,
        reader="Codex",
        source=REVISION,
        protocol=PLAN,
        order=order,
        raw=raw,
        local=local,
        rows=rows,
        metrics=aggregates(rows),
    )


def collect():
    original = queue()
    text = cue()
    receipts = json.loads((PRIVATE / "receipts-96.json").read_bytes(), object_pairs_hook=unique)
    audit = json.loads((PRIVATE / "full-log-checks.json").read_bytes(), object_pairs_hook=unique)
    need(len(receipts) == len({r["threadId"] for r in receipts.values()}) == 96, "Repeated session")
    raw = {}
    for i, req in enumerate(original["requests"], 1):
        k = req["key"]
        r = receipts[str(i)]
        folder = PRIVATE / "images" / k
        need(k == r["key"] and r["model"] == MODEL, "Receipt identity")
        need((folder / "read.txt").read_bytes() == text, "Prompt changed")
        for j, png in enumerate(req["pictures"], 1):
            need(sha((folder / f"{j}.png").read_bytes()) == png, "Input PNG mismatch")
        checks = audit[k]
        ok = (
            r["ok"]
            and len(r["final"]) == 1
            and len(checks) == 6
            and all(v is True for v in checks.values())
        )
        raw[k] = r["final"][0] if ok else None
    return score(
        original, raw, json.loads((PRIVATE / "predictions.json").read_bytes(), object_pairs_hook=unique)
    )


def verify(root=ROOT):
    data = normalized(root / "docs/aisle-results.json")
    need(sha(data) == ARCHIVE, "Aisle archive changed")
    report = json.loads(data, object_pairs_hook=unique)
    need(
        data == dump(score(report["order"], report["raw"], report["local"], root)),
        "Aisle decision mismatch",
    )
    return {k: m["totals"] for k, m in report["metrics"].items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", action="store_true")
    if parser.parse_args().collect:
        archive = collect()
        keep(PRIVATE / "results.json", dump(archive))
        print(sha(dump(archive)))
        for k, m in archive["metrics"].items():
            print(k, json.dumps(m["totals"]))
    else:
        print(json.dumps(verify()))
