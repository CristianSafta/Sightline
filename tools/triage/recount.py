"""An independent tally of the MERL one-choice study on a private research copy.

Use frame masks instead of endpoint predicates. Build original proposal and
gesture tables before aggregating. Run only after publishing the locked score.
"""

from collections import Counter, defaultdict
from io import BytesIO
from zipfile import ZipFile

import numpy as np

from tools.shelf_events.recount import DATA, LABELS, ROOT, equal, load, timeline

HOME = DATA / "triage"
CATS = ("other", "reach", "withdraw", "inside", "product", "shelf")


def responses():
    folder = HOME / "panel"
    ref = load(folder / "records.json")
    out = defaultdict(dict)
    for r in load(folder / "receipts.json"):
        m = ref.pop(r["id"])
        arm = m["arm"]
        words = ("yes", "no", "unknown") if arm == "gate" else (*CATS, "unknown")
        a = r["reply"].strip()
        if a not in words or r["model"] != "gpt-6.3-astra" or not all(r["audit"].values()):
            a = "invalid"
        out[m["part"]][arm] = a
    equal(len(ref), 0)
    return out


def labels(source, length):
    events, layers, safe, with_prior = timeline(source, length)
    any_overlap = layers.sum(axis=0) > 1
    plain = layers & ~any_overlap[None, :]
    # Use the action alphabet to identify candidates without assuming an intervening inside label.
    flow = "".join(str(e[2]) for e in events)
    links = {}
    for r in range(len(flow)):
        if not flow.startswith(("12", "132"), r):
            continue
        w = flow.index("2", r)
        gaps = [events[k + 1][0] - events[k][1] for k in range(r, w)]
        if events[w][1] - events[r][0] <= 450 and min(gaps) >= 0 and max(gaps) <= 30:
            links[r] = w
    equal({i: links[i] for i in with_prior}, with_prior)

    def classify(j):
        present = np.flatnonzero(safe[:, j])
        if len(present):
            return CATS[events[present[0]][2]]
        return None if layers[:, max(0, j - 2) : j + 3].any() else "other"

    def match(frames):
        a, b, c, d, e = np.asarray(frames) - 1

        def find(mask):
            return next((i for i, j in links.items() if mask[i, b] and mask[j, d]), None)

        exact = find(safe)
        partial = [
            i for i, j in links.items() if safe[i, [b, c, d, e]].any() and safe[j, [b, c, d, e]].any()
        ]
        if exact is not None:
            equal(exact in partial, True)
        anywhere = exact if exact is not None else min(partial, default=None)
        return dict(
            hits=exact,
            inclusive=find(plain),
            anywhere=anywhere,
            opening=exact if exact in with_prior and safe[exact - 1, a] else None,
            ending=classify(e),
        )

    return events, links, with_prior, match


def audit_pair(left, right, space, expected):
    equal(len(left | right | space), len(space))
    equal(
        [len(left & right), len(left - right), len(right - left), len(space) - len(left | right)],
        [expected[k] for k in ("together", "gain", "loss", "neither")],
    )
    ids = list(range(9, 27))
    draws = np.random.default_rng(27122692).integers(9, 27, (20000, len(ids)))
    weights = np.stack([(draws == i).sum(axis=1) for i in ids], axis=1)

    def amounts(keys):
        c = Counter(k[0] for k in keys)
        return np.array([c[i] for i in ids])

    denom = weights @ amounts(space)
    ok = denom > 0
    equal(int((~ok).sum()), expected["missing"])
    delta = (weights @ (amounts(left) - amounts(right)))[ok] / denom[ok] * 100
    bounds = (
        [round(float(x), 4) for x in np.quantile(delta, [0.025, 0.975])] if len(delta) else [None, None]
    )
    equal(bounds, [expected["low"], expected["high"]])


def audit():
    from scipy.io import loadmat

    report = load(ROOT / "docs/triage.json")
    data = load(HOME / "sealed.json")
    replies = responses()
    offers = {}
    picks = defaultdict(set)
    multi = set()
    gestures = set()
    totals = Counter()
    with ZipFile(DATA / (LABELS + ".zip")) as source:
        for recording in data["trials"]:
            p = recording["person"]
            length = recording["frames"]
            raw = BytesIO(source.read(f"{LABELS}/{p}_2_label.mat"))
            events, links, prior, check = labels(loadmat(raw)["tlabs"], length)
            gestures.update((p, i) for i in links)
            totals.update(
                people=1,
                frames=length,
                linked=len(prior),
                reaches=sum(e[2] == 1 for e in events),
                eligible=len(links),
            )
            clips = np.concatenate([np.full(c["size"], c["part"]) for c in recording["cases"]])
            totals["intact"] += sum(
                int(clips[events[i][0]] == clips[events[j][1]]) for i, j in links.items()
            )

            for clip in recording["cases"]:
                number = clip["part"]
                rows = clip["rows"]
                totals.update(
                    clips=1,
                    unreadable=int(clip["failed"]),
                    empty=int(not rows),
                    single=int(len(rows) == 1),
                    multiple=int(len(rows) > 1),
                )
                if not rows:
                    continue
                keys = []
                for pos, row in enumerate(rows):
                    key = p, number, pos
                    keys.append(key)
                    offers[key] = {
                        **check(row["picked"]),
                        "strength": row["strength"],
                        "clipped": row["clipped"],
                    }
                top = min(keys, key=lambda k: (-offers[k]["strength"], k))
                picks["all"].update(keys)
                picks["strongest"].add(top)
                picks["first"].add(keys[0])
                picks["last"].add(keys[-1])
                picks["oracle"].add(min(keys, key=lambda k: offers[k]["hits"] is None))
                if replies[number]["gate"] == "yes":
                    picks["gate"].add(top)
                totals["same"] += int(top == keys[0])
                totals["sameMultiple"] += int(len(keys) > 1 and top == keys[0])
                if len(keys) > 1:
                    multi.update(keys)
    equal(totals, Counter(report["totals"]))
    equal(set(replies), {q[1] for q in picks["strongest"]})
    ranked = sorted(picks["strongest"], key=lambda k: (-offers[k]["strength"], k))
    picks["matched"].update(ranked[: len(picks["gate"])])

    def unique(selected, field):
        return {(k[0], offers[k][field]) for k in selected if offers[k][field] is not None}

    found = {}
    for label, keys in picks.items():
        found[label] = unique(keys, "hits")
        for section, selected in (("methods", keys), ("multiple", keys & multi)):
            first = set()
            opening = 0
            for k in sorted(selected):
                marker = k[0], offers[k]["hits"]
                if marker[1] is not None and marker not in first:
                    opening += int(offers[k]["opening"] is not None)
                    first.add(marker)
            hits = len(first)
            count = dict(
                offers=len(selected),
                hits=hits,
                extra=len(selected) - hits,
                opening=opening,
                anywhere=len(unique(selected, "anywhere")),
                inclusive=len(unique(selected, "inclusive")),
                duplicates=sum(offers[k]["hits"] is not None for k in selected) - hits,
                clipped=sum(offers[k]["clipped"] for k in selected),
            )
            equal(count, report[section][label])

    for column, a, b in (("strongestFirst", "strongest", "first"), ("gateMatched", "gate", "matched")):
        audit_pair(found[a], found[b], gestures, report["comparisons"][column])
    for word, tally in report["gate"].items():
        keys = {k for k in ranked if replies[k[1]]["gate"] == word}
        equal((len(keys), len(unique(keys, "hits"))), (tally["offers"], tally["hits"]))
    valid = {k for k in ranked if offers[k]["ending"] is not None}
    focus = {k for k in valid if offers[k]["ending"] in ("product", "shelf")}
    equal(len(ranked) - len(valid), report["excluded"])
    success = {}
    for arm in ("still", "context"):
        success[arm] = {k for k in valid if replies[k[1]][arm] == offers[k]["ending"]}
        for target in (*CATS, None):
            count = Counter(replies[k[1]][arm] for k in ranked if offers[k]["ending"] == target)
            table = report["omitted"][arm] if target is None else report["terminal"][arm][target]
            equal(count, Counter(table))
    for name, group in (("all", valid), ("inspecting", focus)):
        audit_pair(
            success["context"] & group, success["still"] & group, group, report["comparisons"][name]
        )
    print(
        "Independent tally matched all seven selectors, two confusion matrices and four paired intervals."
    )


if __name__ == "__main__":
    audit()
