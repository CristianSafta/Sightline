"""Score only the sealed offline predictions on the uncut recording clock."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import pairwise

import numpy as np

from tools.merl.chains import INSIDE, REACH, WITHDRAW
from tools.merl.prepare import digest, require, save
from tools.merl.windows import Action, chains, coverage, phases
from tools.shelf_events.picker import Proposal, distinct
from tools.shelf_events.predict import ARMS, BASIC, EDGES, OUTPUT, SESSIONS, SOURCE, archive_inputs, pins

SEALED = "d6189c969dfc96c52c8dba72af2bbe611a7a624459587ed7d5e86144eaa2746f"
PUBLIC = SOURCE / "docs/shelf-events.json"
PAIRS = (
    ("paired", "fixed"),
    *(
        (name, "paired")
        for name in ("median", "direct", "even", "earlier", "later", "wide", "edge46", "specialist")
    ),
    *((name, "edge46") for name in EDGES if name != "edge46"),
)
REVIEW = (
    "offers",
    "clipped",
    "span_steps",
    "unique_steps",
    "duplicate",
    "inactive",
    "matches",
    "timely",
    "late",
    "failed",
    "fallback",
)
RESULTS = (
    "found",
    "reach",
    "withdraw",
    "both",
    "prior",
    "prior_both",
    "both_inside",
    "both_following",
    "exact",
    "five",
    "before",
    "after",
    "others",
    "different",
    "no_pause_both",
    "short_both",
    "any_repair",
    "fallback_hit",
    "without_reverse",
    "with_reverse",
)
SEED = 27122688
DRAWS = 20000


@dataclass
class Outcome:
    costs: Counter
    stats: Counter
    success: set[Action]


def index(rows, n):
    """Validate times before access to any evaluation labels."""
    out = []
    prev = 0
    for source in rows:
        times = source["picked"]
        require(
            len(times) == 5
            and all(type(i) is int and 1 <= i <= n for i in times)
            and all(a < b for a, b in pairwise(times)),
            "Bad five-picture set",
        )
        cue = source["cue"]
        require(
            type(cue) is int and prev < cue <= n and type(source["clipped"]) is bool,
            "Invalid forward cue",
        )
        b = source["backward"]
        require(b is None or type(b) is int and cue < b <= n, "Invalid return cue")
        out.append(Proposal(cue, tuple(times), b, source["clipped"]))
        prev = cue
    return out


def validate(doc):
    require(digest(doc) == SEALED and doc["pins"] == pins(), "Predictions or source changed")
    require([tuple(m["key"]) for m in doc["recordings"]] == list(SESSIONS), "Missing recordings")
    for record in doc["recordings"]:
        n = record["frames"]
        require(type(n) is int and n > 60 and set(record["methods"]) == set(ARMS), "Invalid recording")
        allarms = {name: index(rows, n) for name, rows in record["methods"].items()}
        f = [q.cue for q in allarms["paired"]]
        require(
            record["counts"]["forward"] == len(f)
            and all([q.cue for q in allarms[m]] == f for m in BASIC),
            "Different forward list",
        )
        for name in ("paired", "direct"):
            for cue, next_f in zip(allarms[name], f[1:] + [n + 1] if f else [], strict=True):
                b = cue.backward
                require(
                    b is None or cue.cue + 9 <= b < next_f and b <= cue.cue + 450,
                    "Return cue crosses a guard",
                )
    return True


def match(rows, reaches):
    """One proposal to at most one event. The hand-action clock is inclusive."""
    used = {}
    costs = Counter(dict.fromkeys(REVIEW, 0))
    right = 0
    for lo, hi in sorted((q.picked[0], q.picked[-1]) for q in rows):
        costs["unique_steps"] += max(0, hi - max(lo, right))
        right = max(right, hi)
    for row in rows:
        f = row.cue
        lo, hi = row.picked[0], row.picked[-1]
        costs["offers"] += 1
        costs["clipped"] += int(row.clipped)
        costs["span_steps"] += hi - lo
        active = sorted((r for r in reaches if r.start <= f <= r.end), key=lambda r: (r.end, r.start))
        selected = next((r for r in active if r not in used), None)
        if selected is None:
            costs["duplicate" if active else "inactive"] += 1
            continue
        used[selected] = row
        costs["matches"] += 1
        costs["timely" if f - selected.start < 30 else "late"] += 1
    costs["failed"] = costs["inactive"] + costs["duplicate"]
    return costs, used


def role_scores(events, chain, frames):
    slots = phases(events, chain, frames)
    result = coverage(slots)
    result["exact"] = result["prior_both"] and slots[1] == "reach" and slots[3] == "withdraw"
    result["five"] = slots == ["prior", "reach", "inside", "withdraw", "following"]
    return result


def possible(events, targets, rows, matched, n):
    """Optimistic isolation of the price of a fixed cue, the context time and the guard."""
    limits = {a.cue: b.cue for a, b in pairwise(rows)}
    ceilings = Counter(dict.fromkeys(("found", "prior", "both", "prior_both", "exact"), 0))
    for reach, chain in targets.items():
        if reach not in matched:
            continue
        f = matched[reach].cue
        stop = min(f + 451, limits.get(f, n + 1))
        feasible = set()
        for b in [f + 30, *range(f + 9, stop)]:
            pictures = distinct((f - 30, f, (f + b) // 2, b, b + 30), n)
            hits = role_scores(events, chain, pictures)
            feasible.update(k for k in ceilings if hits.get(k))
            if "exact" in feasible:
                break
        ceilings["found"] += 1
        ceilings.update(feasible)
    return ceilings


def measure(name, rows, events, targets):
    costs, matched = match(rows, [e for e in events if e.kind == REACH])
    paired = name in ("paired", "direct")
    if paired:
        costs["fallback"] = sum(a.backward is None for a in rows)
    wins = set()
    stats = Counter(dict.fromkeys(RESULTS, 0))
    for reach, chain in targets.items():
        if reach not in matched:
            continue
        q = matched[reach]
        picked = q.picked
        stats["found"] += 1
        hits = role_scores(events, chain, picked)
        stats.update({key: int(value) for key, value in hits.items()})
        if hits["prior_both"]:
            wins.add(reach)
        if not chain.inside and hits["both"]:
            stats["no_pause_both"] += 1
        if reach.end - reach.start + 1 < 21 and hits["both"]:
            stats["short_both"] += 1
        stats["any_repair"] += int(q.clipped)
        for key, shift in (("before", -3), ("after", 3)):
            stats[key] += int(role_scores(events, chain, [t + shift for t in picked])["prior_both"])
        hand = [e for e in events if e.kind in (REACH, INSIDE, WITHDRAW) and e not in chain]
        stats["others"] += int(any(e.start <= picked[-1] and e.end >= picked[0] for e in hand))
        proposed = q.backward if q.backward is not None else picked[3]
        stats["different"] += int(any(e.kind == WITHDRAW and e.start <= proposed <= e.end for e in hand))
        if paired:
            stats["fallback_hit"] += int(q.backward is None and hits["prior_both"])
            stats["without_reverse" if q.backward is None else "with_reverse"] += 1
    return Outcome(costs, stats, wins), matched


def pair_counts(a, b, universe):
    return Counter(together=len(a & b), gain=len(a - b), loss=len(b - a), neither=universe - len(a | b))


def intervals(values):
    valid = values[np.isfinite(values)]
    low, high = np.percentile(valid, [2.5, 97.5], method="linear")
    return dict(low=round(float(low), 4), high=round(float(high), 4), missing=DRAWS - int(valid.size))


def effects(people, universe):
    totals = [people[k] for k in sorted(people)]
    choices = np.random.default_rng(SEED).integers(0, len(totals), size=(DRAWS, len(totals)))
    values = {}
    denominator = np.asarray([r["events"] for r in totals])[choices].sum(axis=1)
    for arm in ARMS:
        raw = np.asarray([r[arm] for r in totals])
        samples = raw[choices].sum(axis=1)
        values[arm] = np.divide(
            100 * samples, denominator, out=np.full(DRAWS, np.nan), where=denominator > 0
        )
    return {
        pair: dict(
            **cell,
            delta_pp=round(100 * (cell["gain"] - cell["loss"]) / sum(cell.values()), 4),
            interval=intervals(values[a] - values[b]),
        )
        for a, b in PAIRS
        for pair in (a + "-" + b,)
        for cell in (universe[pair],)
    }


def summarize(doc, labels):
    counts = Counter()
    hardware = Counter()
    reference = Counter()
    session_effects = defaultdict(Counter)
    people = defaultdict(Counter)
    arms = {m: dict(cost=Counter(), score=Counter()) for m in ARMS}
    ceiling = Counter()
    clean = Counter()
    for rec, (p, s, groups) in zip(doc["recordings"], labels, strict=True):
        require(rec["key"] == [p, s], "Unexpected label order")
        n = rec["frames"]
        events = sorted(Action(int(a), int(b), k) for k, group in enumerate(groups, 1) for a, b in group)
        require(
            len(set(events)) == len(events) and all(1 <= a.start <= a.end <= n for a in events),
            "Unusable label",
        )
        eligible = {c.reach: c for c in chains(events, counts)}
        counts.update(
            sessions=1,
            frames=n,
            inside=sum(x.inside is not None for x in eligible.values()),
            following=sum(x.following is not None for x in eligible.values()),
            both_extra=sum(x.inside is not None and x.following is not None for x in eligible.values()),
            short=sum(k.end - k.start + 1 < 21 for k in eligible),
        )
        for i, k in enumerate(("forward", "reverse", "withdrawal")):
            hardware[k] += rec["counts"][k]
            hardware[k + "_over_cap"] += rec["counts"]["over_cap"][i]
        ref = rec["reference"]
        reference.update(
            chunks=ref["chunks"],
            unknown=ref["unknown"],
            flagged=int(bool(ref["warnings"])),
            extra_steps=ref["extra"],
        )
        reference.update(ref["warnings"])
        person = people[p]
        person["events"] += len(eligible)
        winners = {}
        for name in ARMS:
            rows = index(rec["methods"][name], n)
            observed, matched = measure(name, rows, events, eligible)
            arms[name]["cost"].update(observed.costs)
            arms[name]["score"].update(observed.stats)
            person[name] += len(observed.success)
            winners[name] = observed.success
            if name == "paired":
                ceiling.update(possible(events, eligible, rows, matched, n))
            if name == "specialist" and not ref["warnings"]:
                clean.update(
                    recordings=1, events=len(eligible), offers=len(rows), success=len(observed.success)
                )
        for a, b in PAIRS:
            session_effects[a + "-" + b].update(pair_counts(winners[a], winners[b], len(eligible)))
    counts["people"] = len(people)
    require(
        [
            counts[k]
            for k in ("people", "sessions", "reaches", "events", "inside", "following", "both_extra")
        ]
        == [15, 28, 425, 138, 50, 101, 38],
        "Different study population",
    )
    return dict(
        protocol=doc["pins"]["protocol"],
        sealed=digest(doc),
        counts=counts,
        alerts=hardware,
        reference=reference,
        no_warnings=clean,
        ceiling=ceiling,
        arms=arms,
        seed=SEED,
        draws=DRAWS,
        comparisons=effects(people, session_effects),
    )


def score():
    from tools.merl.after import annotated

    archive_inputs()
    doc = json.loads(OUTPUT.read_bytes())
    validate(doc)
    return summarize(doc, annotated())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    result = score()
    if args.publish:
        save(PUBLIC, result)
    print(json.dumps(result, indent=2))
