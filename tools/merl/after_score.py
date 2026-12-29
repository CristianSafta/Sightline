"""Score the matched inspections privately. Ship the summary without any subject rows."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict

import numpy as np

from tools.merl.after import FOLDER, PROTOCOL, VIEWS
from tools.merl.baseline import load_reference
from tools.merl.prepare import DOCS, digest, require, save, sha

KEY = "38eee6b04d82704bb32a4953e2c497e5223060ae005078eea72f359afbde6634"
ORDER = "9ebf98dacc0ae8b1a3615935837ad2fe398c83727ffc19670b738adce406c6f8"
MODEL = "gpt-6.3-astra"
CLASSES = ("product", "shelf")
WORDS = (*CLASSES, "reach", "withdraw", "inside", "other", "unknown")
SEED = 1176029


def read(path):
    return json.loads(path.read_bytes())


def answer(valid, raw):
    if not valid:
        return "failed"
    word = raw.strip()
    return word if word in WORDS else "invalid"


def results():
    data = read(FOLDER / "key.json")
    order = read(FOLDER / "order.json")
    require(digest(data) == KEY and digest(order) == ORDER, "Source lock")
    proof = read(FOLDER / f"receipts-{len(order)}.json")
    audit = read(FOLDER / "full-log-checks.json")
    require(len(proof) == len(audit) == len(order) == 80, "Wrong run")
    require(len({p["threadId"] for p in proof.values()}) == len(order), "Repeated model context")
    sessions = defaultdict(dict)
    specialist = load_reference()
    for i, (key, count) in enumerate(order, 1):
        receipt = proof[str(i)]
        plan = data["plan"][key]
        view = plan["view"]
        require(receipt["key"] == key and len(VIEWS[view]) == count, "Wrong packet")
        folder = FOLDER / "images" / key
        require(sha((folder / "read.txt").read_bytes()) == plan["instruction"], "Different prompt")
        hashes = [sha((folder / f"{j + 1}.png").read_bytes()) for j in range(count)]
        require(hashes == plan["images"], "Different photographs")
        log = audit[key]
        require(set(log) == {"single", "model", "prompt", "final", "paths", "tools"}, "Incomplete logs")
        fresh = receipt["ok"] and receipt["model"] == MODEL and all(v is True for v in log.values())
        valid = (
            fresh
            and len(receipt["final"]) == 1
            and receipt["paths"] == [f"{key}/{k + 1}.png" for k in range(count)]
        )
        who, take, k = plan["person"], plan["session"], plan["label"]
        pair = sessions[who, take]
        sample = pair.setdefault(k, {"image": hashes[-1]})
        require(hashes[-1] == sample["image"] and view not in sample, "Final image mismatch")
        sample[view] = answer(valid, receipt["final"][0] if valid else "")
        if view == "still":
            n = data["sources"][f"{who}_{take}"]["frames"]
            sample["trained"] = specialist.predict(who, take, plan["interval"][1] + 30, n).robust_label
    return sessions, data["counts"]


def success(pair, which):
    return sum(pair[cls][which] == cls for cls in CLASSES)


def tabulate(pairs, which):
    confusion = {label: dict(Counter(p[label][which] for p in pairs)) for label in CLASSES}
    skipped = sum(
        r.get(word, 0) for r in confusion.values() for word in ("unknown", "invalid", "failed")
    )
    return dict(
        correct=sum(success(p, which) for p in pairs),
        complete=sum(success(p, which) == 2 for p in pairs),
        answered=2 * len(pairs) - skipped,
        confusion=confusion,
    )


def overview(pairs, trained=False):
    groups = Counter()
    for p in pairs:
        a, b = (success(p, name) == 2 for name in VIEWS)
        groups["both" if a and b else "still" if a else "context" if b else "neither"] += 1
    return dict(
        n=len(pairs),
        full_pairs=groups,
        **{m: tabulate(pairs, m) for m in ((*VIEWS, "trained") if trained else tuple(VIEWS))},
    )


def intervals(data):
    rows = []
    for person in sorted({p for p, _ in data}):
        pairs = [pair for (p, _), pair in data.items() if person == p]

        def values(k, pairs=pairs):
            counts = [success(pair, k) for pair in pairs]
            return np.array(
                [counts.count(2), sum(counts), sum(pair["shelf"][k] == "product" for pair in pairs)]
            )

        rows.append([len(pairs), *(values("context") - values("still")).tolist()])
    draws = np.random.default_rng(SEED).integers(len(rows), size=(20000, len(rows)))
    totals = np.asarray(rows)[draws].sum(axis=1)
    samples = totals[:, 1:] / totals[:, :1] / [1, 2, 1]
    q = np.quantile(samples, [0.025, 0.975], axis=0)
    return {
        name: dict(delta=round(float(d), 6), ci=ci.round(6).tolist())
        for name, d, ci in zip(
            ("pairs", "individual", "false_product"),
            np.sum(rows, axis=0)[1:] / sum(x[0] for x in rows) / [1, 2, 1],
            q.T,
            strict=True,
        )
    }


def summarize(groups, counts):
    pairs = list(groups.values())
    all_pairs = overview(pairs)
    a, b = all_pairs["still"], all_pairs["context"]
    success_gate = b["complete"] > a["complete"] and b["confusion"]["shelf"].get("product", 0) <= a[
        "confusion"
    ]["shelf"].get("product", 0)
    shared = [p for p in pairs if all(p[k]["trained"] in WORDS for k in CLASSES)]
    return dict(
        protocol=PROTOCOL,
        model=MODEL,
        n_people=len({p for p, _ in groups}),
        n_pairs=len(pairs),
        counts=counts,
        all=all_pairs,
        first=overview([v for (_, j), v in groups.items() if j == 1]),
        later=overview([v for (_, j), v in groups.items() if j > 1]),
        trained_comparison=overview(shared, True),
        context_gate=success_gate,
        paired_differences=intervals(groups),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    options = parser.parse_args()
    record = summarize(*results())
    target = DOCS / "after.json"
    if options.write:
        save(target, record)
    require(read(target) == record, "Aggregate mismatch")
    print(json.dumps(record))
