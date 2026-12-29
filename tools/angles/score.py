"""Evaluate equal-time and fixed-budget review rules on the frozen three-row study."""

from __future__ import annotations

import argparse
from collections import Counter

from tools.angles import measure, readings
from tools.packs.cases import dump, keep, need, normalized, sha
from tools.packs.embed import ROOT

RULES = ("astra", "motion", "difference", "fixed")
LABELS = ("k1", "k2", "both")
STATES = "NWSU?"
CLASSES = ("new", "waiting", "duplicate", "unresolved", "unchanged", "invalid")
LIMIT = 10


def judgment(a, b, c):
    """K2 change plus paired confirmation after the first reader could not establish it."""
    for state in (a, b, c):
        need(state in tuple(STATES), "Unsupported state")
    if "?" in (a, b, c):
        return "invalid"
    if b == c == "N":
        if a == "N":
            return "duplicate"
        return "waiting" if a == "W" else "new"
    if a == b == c == "S":
        return "unchanged"
    return "unresolved"


def combine(requests, reviews):
    rows = []

    def value(task, p):
        answer = reviews["answers"][task][p["key"]]
        return (readings.parse(task, answer["raw"]) if answer["valid"] else None) or "???"

    for r, v in zip(requests["windows"], reviews["windows"], strict=True):
        need(r["pair"] == v["pair"] and r["t"] == v["t"], "Incompatible window")
        a, b = (value("single", p) for p in v["single"])
        c = value("together", v["together"])
        cats = [judgment(*cell) for cell in zip(a, b, c, strict=True)]
        astra = r["astra"] or {"row": None, "priority": -1}
        scores = dict(astra=astra["priority"], motion=max(r["motion"]), difference=max(r["difference"]))
        choices = dict(**r["choices"], astra=astra["row"])
        result = dict(
            pair=r["pair"],
            t=r["t"],
            check=r["check"],
            choices=choices,
            scores=scores,
            k1=a,
            k2=b,
            both=c,
            labels=cats,
            pixels=v["pixels"],
            qualifies=[i for i, s in enumerate(cats, 1) if s == "new"],
        )
        rows.append(result)
    return rows


def hit(r, method):
    return r["choices"][method] in r["qualifies"]


def full_view(rows):
    triples = Counter(
        zip(
            "".join(r["k1"] for r in rows),
            "".join(r["k2"] for r in rows),
            "".join(r["both"] for r in rows),
            strict=True,
        )
    )
    # One entry per physical row in one window. Do not treat these as independent observations.
    eligible = sum(len(r["qualifies"]) for r in rows)
    result = dict(
        windows=len(rows),
        eligible=eligible,
        ceiling=sum(bool(r["qualifies"]) for r in rows),
        k1Unclear=sum(n for (a, b, c), n in triples.items() if (a, b, c) == ("U", "N", "N")),
        k1Steady=sum(n for (a, b, c), n in triples.items() if (a, b, c) == ("S", "N", "N")),
        k1Only=sum(n for (a, b, c), n in triples.items() if a == c == "N" and b in ("U", "S")),
        k2Confirmed=sum(n for (_, b, c), n in triples.items() if b == c == "N"),
        wait=sum(n for (a, b, c), n in triples.items() if (a, b, c) == ("W", "N", "N")),
        duplicate=sum(n for (a, b, c), n in triples.items() if a == b == c == "N"),
        reverseWait=sum(n for (a, b, c), n in triples.items() if a == c == "N" and b == "W"),
        agreement={"".join(codes): n for codes, n in triples.items()},
        uniformRow=eligible / 3,
    )
    return result


def rank(rows, rule, limit=LIMIT):
    n = len(rows)
    need(0 < limit <= n, "Insufficient opportunities")
    if rule == "fixed":
        selected = [rows[(2 * j + 1) * n // (limit * 2)] for j in range(limit)]
        total = sum(hit(r, rule) for r in selected)
        return selected, dict(tied=0, minimum=total, maximum=total)

    def score(r):
        return r["scores"][rule]

    def order(r):
        return -score(r), sha(f"{r['pair']}/{r['t']}".encode("ascii"))

    ordered = sorted(rows, key=order)
    threshold = score(ordered[limit - 1])
    higher = [r for r in rows if score(r) > threshold]
    tied = [r for r in rows if score(r) == threshold]
    base = sum(hit(r, rule) for r in higher)
    hits = sum(hit(r, rule) for r in tied)
    available = limit - len(higher)
    return ordered[:limit], dict(
        cutoff=threshold,
        above=len(higher),
        tied=len(tied),
        minimum=base + max(0, available - (len(tied) - hits)),
        maximum=base + min(hits, available),
    )


def describe(chosen, rule):
    total = len(chosen)
    counts = Counter()
    wins = []
    overlaps = Counter()
    for r in chosen:
        selected = r["choices"][rule]
        if selected is None:
            counts["invalid"] += 1
        else:
            i = selected - 1
            state = r["labels"][i]
            counts[state] += 1
            if state == "new":
                wins.append(r["t"])
                overlaps["previous" + r["k1"][i]] += 1
            for level in ("stable", "nominal"):
                overlaps[level] += int(r["pixels"][level][i] >= 0.1)
            overlaps["k2Confirmed"] += int(r["k2"][i] == r["both"][i] == "N")
        overlaps["missedWindow"] += int(bool(r["qualifies"]) and not hit(r, rule))
    return dict(
        **{k: counts[k] for k in CLASSES},
        **{
            k: overlaps[k]
            for k in ("previousU", "previousS", "stable", "nominal", "k2Confirmed", "missedWindow")
        },
        times=[r["t"] for r in chosen],
        wins=wins,
        checks=total,
        perTen=10 * counts["new"] / total if total else None,
    )


def summary(rows):
    common = [r for r in rows if r["check"]]
    all_times, triggered = full_view(rows), full_view(common)
    methods = {}
    for rule in RULES:
        at_trigger = describe(common, rule)
        all_hits = sum(hit(r, rule) for r in rows)
        only = [
            r["t"] for r in common if hit(r, rule) and not any(hit(r, o) for o in RULES if rule != o)
        ]
        selected, spread = rank(rows, rule)
        methods[rule] = dict(
            **at_trigger,
            only=only,
            allHits=all_hits,
            uniformTime=len(common) / len(rows) * all_hits,
            budget=dict(**describe(selected, rule), **spread),
        )
    return dict(all=all_times, triggered=triggered, methods=methods)


def grade(requests, reviews):
    rows = combine(requests, reviews)
    runs = {pair: summary([r for r in rows if r["pair"] == pair]) for pair in measure.FRAMES}
    winners = [
        m
        for m in RULES
        if all(
            run["methods"][m]["new"] > max(run["methods"][j]["new"] for j in RULES if j != m)
            for run in runs.values()
        )
    ]
    return dict(
        version="sightline-angles/1",
        choices=readings.REQUESTS,
        reviews=readings.OBSERVATIONS,
        runs=runs,
        rows=rows,
        winners=winners,
    )


def verify(root=ROOT, *, write=False):
    data = grade(readings.locked_choices(root), readings.locked_reviews(root))
    path = root / "docs/angles-results.json"
    if write:
        keep(path, dump(data))
    need(normalized(path) == dump(data), "Review results do not replay")
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    result = verify(write=parser.parse_args().write)
    for pair, run in result["runs"].items():
        print(pair, run["triggered"]["windows"], {k: d["new"] for k, d in run["methods"].items()})
    print("Methods meeting criterion", result["winners"])
