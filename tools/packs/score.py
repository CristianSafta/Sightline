"""Replay the published carton decisions and all prespecified coverage comparisons."""

from __future__ import annotations

import argparse
import json
import math
from itertools import combinations
from pathlib import Path

from tools.packs.cases import (
    FOLDER,
    LETTERS,
    PLAN,
    cue,
    draw,
    dump,
    keep,
    key_for,
    need,
    normalized,
    terms,
    verify_order,
)
from tools.packs.classify import FAMILIES, MIN_GAP
from tools.packs.embed import PUBLISHER, ROOT, sha
from tools.packs.local import FEATURES, ORDER, queue

LOCAL_RESULTS = "ea78fbe74516c498a25197a483140a9e3cc135e04a78911e1f2a1c31d23ec457"
MODEL = "gpt-6.3-astra"
SCHEMA = "sightline-cartons/1"
METHODS = ("astra", "colour", "plain")
ARCHIVE = "d926f3bc043bff69444ffeedc7796df0508e2177eb6cd3fa11899d3541a93d52"


def unique(pairs):
    need(len(dict(pairs)) == len(pairs), "Duplicate field")
    return dict(pairs)


def parse(text, options):
    try:
        obj = json.loads(text, object_pairs_hook=unique)
        need(
            isinstance(obj, dict) and set(obj) == {"guess", "decision", "support", "cue"},
            "Invalid fields",
        )
        guess = obj["guess"]
        need(guess in list(LETTERS[: len(options)]), "Invalid option")
        need(obj["decision"] in ("match", "unclear", "other"), "Unknown decision")
        need(obj["cue"] in ("words", "appearance", "both", "none"), "Unknown cue")
        need(type(obj["support"]) is int and 0 <= obj["support"] <= 100, "Support range")
        return dict(
            guess=options[LETTERS.index(guess)],
            accept=obj["decision"] == "match",
            rank=obj["support"],
            flag=obj["decision"],
            cue=obj["cue"],
        )
    except (ValueError, TypeError):
        return dict(guess=None, accept=False, rank=-1, flag="invalid", cue=None)


def local_value(scores, options):
    need(
        len(scores) == len(options)
        and all(type(s) in (int, float) and math.isfinite(s) for s in scores),
        "Local prediction",
    )
    order = sorted(zip(scores, sorted(options), strict=True), key=lambda p: (-p[0], p[1]))
    gap = order[0][0] - order[1][0]
    ok = gap >= MIN_GAP
    return dict(guess=order[0][1], accept=ok, rank=gap, flag="match" if ok else "defer", cue=None)


def outcome(case, answer):
    if answer["flag"] == "invalid":
        return "invalid"
    if not answer["accept"]:
        return "defer"
    if case["omitted"] == case["target"]:
        return "false"
    return "hit" if case["target"] == answer["guess"] else "wrong"


def ranking_key(row, method):
    return (
        -row["answers"][method]["rank"],
        sha(("sightline-carton-order-1/" + row["source"]).encode("ascii")),
    )


def budget(rows, method, k=6):
    ordered = sorted(rows, key=lambda r: ranking_key(r, method))
    cut = ordered[k - 1]["answers"][method]["rank"]
    better = [r for r in ordered if r["answers"][method]["rank"] > cut]
    tied = [r for r in ordered if r["answers"][method]["rank"] == cut]

    def count(cases):
        return sum(r["answers"][method]["guess"] == r["target"] for r in cases)

    got = count(better)
    hits = count(tied)
    slots = k - len(better)
    return dict(
        count=k,
        correct=count(ordered[:k]),
        low=got + max(0, slots - len(tied) + hits),
        high=got + min(slots, hits),
        ties=len(tied),
        slots=slots,
        boundary=cut,
        selected=[r["key"] for r in ordered[:k]],
    )


def counts(rows, method):
    present = [r for r in rows if r["target"] != r["omitted"]]
    missing = [r for r in rows if r["target"] == r["omitted"]]

    def count(cases):
        guesses = [r["answers"][method] for r in cases]
        return dict(
            total=len(cases),
            **{
                k: sum(a["grade"] == k for a in guesses)
                for k in ("hit", "wrong", "false", "defer", "invalid")
            },
            other=sum(a["flag"] == "other" for a in guesses),
            unclear=sum(a["flag"] == "unclear" for a in guesses),
        )

    return dict(
        present=count(present),
        missing=count(missing),
        forced=sum(r["target"] == r["answers"][method]["guess"] for r in present),
    )


def pairs(rows, first, second):
    out = {}
    for grade, positive in [("hit", True), ("wrong", True), ("false", False)]:
        table = dict(both=0, first_only=0, second_only=0, neither=0)
        for row in rows:
            if positive != (row["omitted"] != row["target"]):
                continue
            a, b = [row["answers"][name]["grade"] == grade for name in (first, second)]
            table["both" if a and b else "first_only" if a else "second_only" if b else "neither"] += 1
        out[grade] = table
    return out


def summarize(rows, methods=METHODS):
    groups = {}
    leave_one_out = {}
    for family in FAMILIES:
        name = str(family[0])
        members = [row for row in rows if row["target"] in family]
        other = [row for row in rows if row["target"] not in family]
        need(len(members) == 24, "Missing family rows")
        groups[name] = {m: dict(**counts(members, m), budget=budget(members, m)) for m in methods}
        leave_one_out[name] = {m: counts(other, m) for m in methods}

    totals = {}
    for m in methods:
        at_budget = {
            k: sum(g[m]["budget"][k] for g in groups.values())
            for k in ("count", "correct", "low", "high")
        }
        totals[m] = dict(**counts(rows, m), budget=at_budget)
    paired = {a + "_vs_" + b: pairs(rows, a, b) for a, b in combinations(methods, 2)}
    return dict(families=groups, leave_one_out=leave_one_out, totals=totals, pairs=paired)


def evaluate(trial, local, raw, root: Path = ROOT):
    raw_keys = set(raw)
    need(sha(dump(trial)) == ORDER, "Queue changed")
    need(
        sha(dump(local)) == LOCAL_RESULTS and local["features"] == FEATURES, "Changed classifier scores"
    )
    need(
        raw_keys == set(local["predictions"]) == {r["key"] for r in trial["cases"]},
        "Different photo keys",
    )
    lists = draw(trial["test_labels"])
    verify_order(trial["cases"])
    spec = terms(root)
    rows = []
    for plan, case in zip(lists, trial["cases"], strict=True):
        need(all(case[k] == v for k, v in plan.items()), "Wrong list or allocation")
        options = case["options"]
        prompt = cue(spec, case["omitted"], options)
        key = case["key"]
        need(key_for(prompt, case["png"]) == key, "Prompt or PNG changed")
        scores = local["predictions"][key]
        answers = {"astra": parse(raw[key], options)}
        for m in METHODS[1:]:
            answers[m] = local_value(scores[m], options)
        for a in answers.values():
            a["grade"] = outcome(case, a)
        rows.append(dict(**case, raw=raw[key], scores=scores, answers=answers))
    return dict(
        schema=SCHEMA,
        protocol=PLAN,
        model=MODEL,
        reader="Codex",
        source=PUBLISHER,
        features=FEATURES,
        test_labels=trial["test_labels"],
        cases=rows,
        **summarize(rows),
    )


def collect():
    trial = queue()
    spec = terms()
    receipts = json.loads((FOLDER / "receipts-96.json").read_bytes())
    audit = json.loads((FOLDER / "full-log-checks.json").read_bytes())
    need(len(receipts) == len({r["threadId"] for r in receipts.values()}) == 96, "One context per query")
    replies = {}
    for i, row in enumerate(trial["cases"], 1):
        key = row["key"]
        loc = FOLDER / "images" / key
        r = receipts[str(i)]
        need(r["key"] == key and r["model"] == MODEL, "Context identity")
        need(sha((loc / "1.png").read_bytes()) == row["png"], "Different input")
        need(
            (loc / "read.txt").read_bytes() == cue(spec, row["omitted"], row["options"]),
            "Different question",
        )
        replies[key] = (
            r["final"][0] if r["ok"] and len(r["final"]) == 1 and all(audit[key].values()) else None
        )
    return evaluate(trial, json.loads((FOLDER / "local.json").read_bytes()), replies)


def rebuild(record, root=ROOT):
    trial = dict(cases=[], test_labels=record["test_labels"])
    raw = {}
    local = dict(features=record["features"], predictions={})
    for row in record["cases"]:
        key = row["key"]
        raw[key] = row["raw"]
        local["predictions"][key] = row["scores"]
        trial["cases"].append({k: v for k, v in row.items() if k not in ("raw", "scores", "answers")})
    return evaluate(trial, local, raw, root)


def verify(root=ROOT):
    raw = normalized(root / "docs/cartons-results.json")
    need(sha(raw) == ARCHIVE, "Catalogue results changed")
    record = json.loads(raw, object_pairs_hook=unique)
    need(raw == dump(rebuild(record, root)), "Catalogue replay changed")
    return record["totals"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", action="store_true")
    if parser.parse_args().collect:
        record = collect()
        need(dump(record) == dump(rebuild(record)), "Receipt replay changed")
        keep(FOLDER / "results.json", dump(record))
        print(sha(dump(record)))
        print(json.dumps(record["totals"], indent=2))
    else:
        print(json.dumps(verify(), indent=2))
