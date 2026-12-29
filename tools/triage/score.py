"""Score the one-choice study, reading reference labels only after sealing the tasks."""

from __future__ import annotations

import io
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import pairwise
from zipfile import ZipFile

import numpy as np

from tools.merl.chains import INSIDE, REACH, SHELF, WITHDRAW
from tools.merl.prepare import BASE, CLASSES, LABEL_FILE, LABELS, require, sha
from tools.merl.windows import Action, linked
from tools.triage.cut import PEOPLE
from tools.triage.prepare import best

WORDS = (*CLASSES, "unknown", "invalid")
GATE = ("yes", "no", "unknown", "invalid")
OPTIONS = ("all", "first", "strongest", "last", "gate", "matched", "oracle")
OUTCOMES = ("offers", "hits", "duplicates", "extra", "opening", "anywhere", "inclusive", "clipped")
TOTALS = (
    "people",
    "frames",
    "clips",
    "unreadable",
    "empty",
    "single",
    "multiple",
    "same",
    "reaches",
    "eligible",
    "linked",
    "intact",
)
DRAWS = 20000
SEED = 27122692


@dataclass(frozen=True)
class Sequence:
    reach: Action
    leave: Action
    prior: Action | None


def actions():
    from scipy.io import loadmat

    raw = (BASE / (LABEL_FILE + ".zip")).read_bytes()
    require(sha(raw) == LABELS, "Changed annotations")
    with ZipFile(io.BytesIO(raw)) as files:
        out = {}
        for p in PEOPLE:
            data = files.read(f"{LABEL_FILE}/{p}_2_label.mat")
            labels = loadmat(io.BytesIO(data), variable_names=("tlabs",))["tlabs"]
            require(labels.shape == (5, 1), "Unexpected classes")
            out[p] = sorted(
                Action(int(a), int(b), k) for k, group in enumerate(labels.flat, 1) for a, b in group
            )
        return out


def gestures(events):
    result = []
    for i, a in enumerate(events[:-1]):
        if a.kind != REACH:
            continue
        j = i + 1 + int(events[i + 1].kind == INSIDE)
        if j == len(events) or events[j].kind != WITHDRAW or events[j].end - a.start > 450:
            continue
        if not all(linked(x, y) for x, y in pairwise(events[i : j + 1])):
            continue
        prior = events[i - 1] if i and events[i - 1].kind == SHELF and linked(events[i - 1], a) else None
        result.append(Sequence(a, events[j], prior))
    return result


def label(t, events, margin=2):
    hit = [e for e in events if e.start <= t <= e.end]
    if len(hit) == 1 and hit[0].start + margin <= t <= hit[0].end - margin:
        return hit[0]
    return None


def ending(t, events):
    visible = label(t, events)
    if visible is not None:
        return CLASSES[visible.kind]
    if any(e.start - 2 <= t <= e.end + 2 for e in events):
        return None
    return "other"


@dataclass(frozen=True)
class View:
    part: int
    slot: int
    strength: float
    clipped: bool
    exact: Sequence | None
    opening: bool
    anywhere: Sequence | None
    inclusive: Sequence | None
    last: str | None


def inspect(part, slot, row, events, targets):
    f = row["picked"]
    observed = [label(i, events) for i in f]
    relaxed = [label(i, events, 0) for i in f]

    def choose(r, w):
        return next((x for x in targets if x.reach == r and x.leave == w), None)

    timed = choose(observed[1], observed[3])
    possible = [c for c in targets if c.reach in observed[1:] and c.leave in observed[1:]]
    # Two different complete reaches would need all four remaining views.
    # The cue and its proposed return decide the match if one is exact.
    any_hit = timed or next(iter(possible), None)
    return View(
        part,
        slot,
        row["strength"],
        row["clipped"],
        timed,
        bool(timed and timed.prior and observed[0] == timed.prior),
        any_hit,
        choose(relaxed[1], relaxed[3]),
        ending(f[4], events),
    )


def allocate(views):
    """One motion award per occurrence, counting all excess offers."""
    wins = set()
    counts = Counter(dict.fromkeys(OUTCOMES, 0))
    for view in sorted(views, key=lambda v: (v.part, v.slot)):
        counts["offers"] += 1
        counts["clipped"] += int(view.clipped)
        if view.exact:
            if view.exact in wins:
                counts["duplicates"] += 1
            else:
                wins.add(view.exact)
                counts["opening"] += int(view.opening)
    counts["hits"] = len(wins)
    counts["extra"] = len(views) - len(wins)
    for k in ("anywhere", "inclusive"):
        counts[k] = len({getattr(v, k) for v in views} - {None})
    return counts, wins


def paired(a, b, n):
    return dict(together=len(a & b), gain=len(a - b), loss=len(b - a), neither=n - len(a | b))


def interval(pairs, draw):
    p = np.array([[c[k] for k in ("together", "gain", "loss", "neither")] for c in pairs])
    total = p.sum(axis=0)
    estimate = (100 * (total[1] - total[2]) / total.sum()) if total.sum() else None
    sums = p[draw].sum(axis=1)
    n = sums.sum(axis=1)
    scores = 100 * (sums[:, 1] - sums[:, 2])[n > 0] / n[n > 0]
    bounds = np.percentile(scores, [2.5, 97.5], method="linear") if scores.size else (None, None)

    def display(x):
        return round(float(x), 4) if x is not None else None

    return dict(
        together=int(total[0]),
        gain=int(total[1]),
        loss=int(total[2]),
        neither=int(total[3]),
        delta=display(estimate),
        low=display(bounds[0]),
        high=display(bounds[1]),
        missing=int((n == 0).sum()),
    )


def one_session(rec, events, answers):
    require(
        events == sorted(set(events)) and all(1 <= a.start <= a.end <= rec["frames"] for a in events),
        "Changed reference clock",
    )
    targets = gestures(events)
    totals = Counter(dict.fromkeys(TOTALS, 0))
    totals.update(
        people=1,
        frames=rec["frames"],
        reaches=sum(e.kind == REACH for e in events),
        eligible=len(targets),
        linked=sum(t.prior is not None for t in targets),
    )
    chosen = {k: [] for k in OPTIONS}
    first_same = 0
    for c in rec["cases"]:
        rows = c["rows"]
        part = c["part"]
        totals.update(
            clips=1,
            unreadable=int(c["failed"]),
            empty=int(not rows),
            single=int(len(rows) == 1),
            multiple=int(len(rows) > 1),
        )
        totals["intact"] += sum(
            c["start"] < t.reach.start and t.leave.end <= c["start"] + c["size"] for t in targets
        )
        if not rows:
            continue
        views = [inspect(part, i, r, events, targets) for i, r in enumerate(rows)]
        high = views[rows.index(best(rows))]
        totals["same"] += int(high.slot == 0)
        first_same += int(high.slot == 0 and len(rows) > 1)
        chosen["all"].extend(views)
        chosen["strongest"].append(high)
        chosen["first"].append(views[0])
        chosen["last"].append(views[-1])
        chosen["oracle"].append(next((v for v in views if v.exact), views[0]))
        if answers[part]["gate"] == "yes":
            chosen["gate"].append(high)
    totals["sameMultiple"] = first_same
    return totals, chosen


def quality(trials, annotations, answers):
    totals = Counter()
    participants = {}
    ranked = []
    for rec in trials:
        p = rec["person"]
        require(p not in participants, "Repeated person")
        row, picks = one_session(rec, annotations[p], answers)
        participants[p] = (row, picks)
        ranked.extend((p, x) for x in picks["strongest"])
        totals.update(row)
    require(
        set(participants) == set(annotations)
        and set(answers) == {x.part for _, x in ranked}
        and len(ranked) == len(answers),
        "Changed panel population",
    )
    kept = sum(len(chosen["gate"]) for _, chosen in participants.values())
    for p, view in sorted(ranked, key=lambda item: (-item[1].strength, item[0], item[1].part))[:kept]:
        participants[p][1]["matched"].append(view)
    comparisons = defaultdict(list)
    results = {k: Counter() for k in OPTIONS}
    plural = {k: Counter() for k in OPTIONS}
    decisions = {k: Counter(offers=0, hits=0) for k in GATE}
    tables = {
        kind: {key: Counter(dict.fromkeys(WORDS, 0)) for key in CLASSES} for kind in ("still", "context")
    }
    reasons = Counter(excluded=0)
    omitted = {k: Counter(dict.fromkeys(WORDS, 0)) for k in tables}
    budget = Counter(parts=0, read=0)
    for p in sorted(participants):
        row, picks = participants[p]
        wins = {}
        groups = Counter(v.part for v in picks["all"])
        for name, views in picks.items():
            summary, hits = allocate(views)
            wins[name] = hits
            results[name].update(summary)
            many = [v for v in views if groups[v.part] > 1]
            plural[name].update(allocate(many)[0])
        require(
            len(wins["strongest"]) == sum(bool(v.exact) for v in picks["strongest"]),
            "Repeated exact hit across nonoverlapping clips",
        )
        comparisons["strongestFirst"].append(paired(wins["strongest"], wins["first"], row["eligible"]))
        comparisons["gateMatched"].append(paired(wins["gate"], wins["matched"], row["eligible"]))
        samples = defaultdict(set)
        for v in picks["strongest"]:
            answer = answers[v.part]
            require(
                set(answer) == {"gate", "still", "context"}
                and answer["gate"] in GATE
                and all(answer[arm] in WORDS for arm in tables),
                "Unknown assignment",
            )
            gate = decisions[answer["gate"]]
            gate.update(offers=1, hits=int(v.exact is not None))
            budget.update(parts=1, read=11)
            if v.last is None:
                reasons["excluded"] += 1
                for arm in tables:
                    omitted[arm][answer[arm]] += 1
                continue
            samples["all"].add(v.part)
            if v.last in ("product", "shelf"):
                samples["inspecting"].add(v.part)
            for arm, table in tables.items():
                table[v.last][answer[arm]] += 1
                if v.last == answer[arm]:
                    samples[arm].add(v.part)
        for key in ("all", "inspecting"):
            group = samples[key]
            comparisons[key].append(
                paired(samples["context"] & group, samples["still"] & group, len(group))
            )
    ordered = np.random.default_rng(SEED).integers(len(participants), size=(DRAWS, len(participants)))
    contrasts = {k: interval(v, ordered) for k, v in comparisons.items()}
    retained = results["gate"]["hits"]
    return dict(
        totals=totals,
        methods=results,
        multiple=plural,
        gate=decisions,
        terminal=tables,
        excluded=reasons["excluded"],
        omitted=omitted,
        budget=budget,
        comparisons=contrasts,
        seed=SEED,
        draws=DRAWS,
        recommend=bool(
            retained * 10 >= 9 * results["strongest"]["hits"] and retained > results["matched"]["hits"]
        ),
    )
