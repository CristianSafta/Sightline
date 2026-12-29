"""Score continuous shelf alerts with participant pairing and an explicit observation clock."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import numpy as np

from scripts.action_metrics import CLASSES, OUTPUTS, fraction

FPS = 30
WINDOW = 1_800
THRESHOLD = 38
SAMPLES = 20_000
SEED = 302026
METHODS = ("gate", "strict", "two", "five", "rescue_two", "rescue_five", "confirm_two", "confirm_five")
COMPARISONS = (("strict", "two"), ("gate", "two"), ("strict", "five"), ("gate", "five"), ("two", "five"))


@dataclass(frozen=True)
class Candidate:
    frame: int
    score: int
    two: str
    five: str


@dataclass(frozen=True)
class Stream:
    # Five lists of original inclusive one-based intervals in publisher order.
    intervals: tuple[tuple[tuple[int, int], ...], ...]
    candidates: tuple[Candidate, ...]
    excess: tuple[int, ...] = ()

    @property
    def reaches(self):
        return tuple(sorted((a, b) for a, b in self.intervals[0] if a <= WINDOW))


def match(events, points, *, whole=False):
    """Maximize timely matches by earliest deadline. Never backdate a point."""
    credited = {}
    false = []
    for p in sorted(points):
        if not 1 <= p <= WINDOW:
            raise ValueError("Point outside recording")
        available = []
        for i, (a, b) in enumerate(events):
            deadline = min(b, WINDOW) if whole else min(b, WINDOW, a + 29)
            if i not in credited and a <= p <= deadline:
                available.append((deadline, a, i))
        if available:
            _, start, index = min(available)
            credited[index] = p - start
        else:
            false.append(p)
    return credited, false


def choose(items, method):
    points = []
    calls = 0
    for c in items:
        hi = c.score >= THRESHOLD
        if method == "gate" or method == "strict":
            keep = method == "gate" or hi
        elif isinstance(method, int):
            keep = c.score >= method
        elif method in METHODS:
            rule, _, arm = method.rpartition("_")
            if rule == "rescue" and hi:
                keep = True
            elif rule == "confirm" and not hi:
                keep = False
            else:
                calls += 1
                keep = getattr(c, arm) == "reach"
        else:
            raise ValueError("Unrecognized review rule")
        if keep:
            points.append(c.frame)
    return points, calls


def count(stream, method, whole=False):
    events = stream.reaches
    if method == "uncapped":
        pts = [c.frame for c in stream.candidates] + list(stream.excess)
        calls = 0
    else:
        pts, calls = choose(stream.candidates, method)
    delays, false = match(events, pts, whole=whole)
    error = Counter()
    for t in false:
        actions = {
            CLASSES[i + 1]
            for i, series in enumerate(stream.intervals)
            if any(a <= t <= b for a, b in series)
        }
        error.update(actions or {"other"})
        if len(actions) > 1:
            error["multiple"] += 1
        if "reach" in actions:
            error["duplicate" if any(a <= t <= min(a + 29, b) for a, b in events) else "late"] += 1
    return dict(
        tp=len(delays),
        fp=len(false),
        fn=len(events) - len(delays),
        calls=calls,
        delays=list(delays.values()),
        errors=error,
        short_tp=sum(events[i][1] - events[i][0] + 1 < 21 for i in delays),
    )


def population(rows, method):
    def add(k):
        return sum(r[k] for r in rows)

    tp, fp, fn = add("tp"), add("fp"), add("fn")
    calls = add("calls")
    lag = [x / FPS for row in rows for x in row["delays"]]

    def q(p):
        return round(float(np.percentile(lag, p)), 6) if lag else None

    errors = sum((row["errors"] for row in rows), Counter())
    return dict(
        tp=tp,
        fp=fp,
        fn=fn,
        alerts=tp + fp,
        recall=fraction(tp, tp + fn),
        precision=fraction(tp, tp + fp),
        f1=fraction(2 * tp, 2 * tp + fp + fn),
        fp_per_minute=fraction(fp, len(rows)),
        short_tp=add("short_tp"),
        median_delay_s=q(50),
        p90_delay_s=q(90),
        calls=calls,
        images=calls * (2 if str(method).endswith("two") else 5),
        errors={k: errors[k] for k in (*CLASSES, "multiple", "late", "duplicate")},
    )


def opportunity(streams):
    phases = []
    for start in range(1, 91):
        points = list(range(start, WINDOW + 1, 90))
        phases.append(sum(len(match(s.reaches, points)[0]) for s in streams))
    return dict(
        minimum=min(phases), maximum=max(phases), mean=round(sum(phases) / len(phases), 6), hits=phases
    )


def bootstrap(records):
    n = len(records["gate"])
    rng = np.random.default_rng(SEED)
    indices = rng.integers(0, n, size=(SAMPLES, n))

    def interval(numerator, denominator):
        valid = denominator != 0
        sample = 100 * numerator[valid] / denominator[valid]
        lo, hi = (
            [round(float(v), 6) for v in np.percentile(sample, [2.5, 97.5])]
            if sample.size
            else (None, None)
        )
        return dict(low=lo, high=hi, undefined=SAMPLES - int(valid.sum()))

    def sample(a, key):
        return np.asarray([r[key] for r in records[a]])[indices].sum(axis=1)

    output = {}
    for a, b in COMPARISONS:
        hits = sample(a, "tp")
        x, y = sample(a, "fp"), sample(b, "fp")
        output[a + "_to_" + b] = dict(
            recall_pp=interval(sample(b, "tp") - hits, hits + sample(a, "fn")),
            false_reduction_pct=interval(x - y, x),
        )
    return output


def decision(scores, uncertainty):
    strict = scores["strict"]["fp"]
    primary = scores["two"]
    truth = primary["tp"] + primary["fn"]
    if strict == 0 or not truth:
        return "inconclusive"
    if 4 * primary["fp"] > 3 * strict or 20 * (scores["gate"]["tp"] - primary["tp"]) > truth:
        return "miss"
    r = uncertainty["gate_to_two"]["recall_pp"]
    f = uncertainty["strict_to_two"]["false_reduction_pct"]
    if strict < 20 or r["undefined"] or f["undefined"] or r["low"] < -5 or f["low"] < 25:
        return "inconclusive"
    return "larger_test"


def compare(streams):
    if not streams:
        raise ValueError("Missing recordings")
    for s in streams:
        times = [c.frame for c in s.candidates]
        if len(s.intervals) != 5 or any(
            a > b or a < 1 for intervals in s.intervals for a, b in intervals
        ):
            raise ValueError("Invalid intervals")
        if times != sorted(set(times)) or len(times) > 20 or set(times) & set(s.excess):
            raise ValueError("Invalid trigger order")
        if any(
            not 0 <= c.score <= 96 or c.two not in OUTPUTS or c.five not in OUTPUTS for c in s.candidates
        ):
            raise ValueError("Invalid result")
    records = {m: [count(s, m) for s in streams] for m in (*METHODS, "uncapped")}
    scores = {m: population(r, m) for m, r in records.items()}
    bands = bootstrap(records)
    sensitivity = {}
    for m in METHODS:
        a = population([count(s, m, whole=True) for s in streams], m)
        sensitivity[m] = {k: a[k] for k in ("tp", "fp", "fn", "recall", "precision", "f1")}
    frontier = []
    for t in range(97):
        a = population([count(s, t) for s in streams], t)
        frontier.append({k: a[k] for k in ("tp", "fp")})
    candidates = [c for s in streams for c in s.candidates]
    pair_counts = Counter((c.two, c.five) for c in candidates)
    all_events = [r for s in streams for r in s.reaches]
    return dict(
        minutes=len(streams),
        total=len(all_events),
        short=sum(b - a + 1 < 21 for a, b in all_events),
        truncated=sum(b > WINDOW for a, b in all_events),
        proposals=len(candidates),
        over_cap=sum(len(s.excess) for s in streams),
        methods=scores,
        whole_event=sensitivity,
        frontier=frontier,
        grid=opportunity(streams),
        outputs=list(OUTPUTS),
        replies=[[pair_counts[i, j] for j in OUTPUTS] for i in OUTPUTS],
        resamples=SAMPLES,
        seed=SEED,
        contrasts=bands,
        outcome=decision(scores, bands),
    )
