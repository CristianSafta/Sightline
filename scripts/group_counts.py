"""Extract anonymous aggregate components from the original two study caches."""

import json
from collections import Counter

from scripts import cross_store, detector_transfer, diagnostics, extension, paired
from scripts.recheck import COLUMNS, DOCS, DRAWS, SEED, SESSION_COLUMNS, verify
from scripts.retail_sequences import targets


def group(rows):
    counts = {p: [0] * 6 for p in sorted({p for p, *_ in rows})}
    for p, t, a, g in rows:
        if a in (None, "unknown") or g in (None, "unknown"):
            continue
        i = 3 if t == "off" else 0
        counts[p][i] += 1
        counts[p][i + 1] += int(a == t)
        counts[p][i + 2] += int(g == t)
    return list(counts.values())


def counts():
    source = diagnostics.read_results(diagnostics.CACHE / "test.jsonl")
    paired.verify_order([r.example for r in source])
    panel, split = diagnostics.align(
        source, json.loads(paired.PICKS.read_bytes()), json.loads(extension.EXTRA.read_bytes())
    )
    data = {}
    for name, subset in (("pilot", panel[:split]), ("extension", panel[split:]), ("full", panel)):
        data[name] = group([(r.subject, r.truth, r.astra, r.gaze) for r in subset])
    sequences = cross_store.ordered()
    answers = json.loads(cross_store.PICKS.read_bytes())
    ref = targets()
    runs = {}
    for key, path, profile in (
        ("flow", cross_store.CACHE / "local.jsonl", None),
        ("detector", detector_transfer.RESULTS, detector_transfer.CONDITION),
    ):
        local = cross_store.read_runs(sequences, path, profile)
        _, rows = cross_store.observations(sequences, answers, local, ref)
        data[key] = group([(r["subject"], r["target"], r["astra"], r["tracked"]) for r in rows])
        runs[key] = rows
    rows = runs["detector"]
    data["control"] = group([(r["subject"], r["target"], r["astra"], r["control"]) for r in rows])
    for row, baseline in zip(rows, runs["flow"], strict=True):
        if any(
            row[k] != baseline[k] for k in ("view", "ordinal", "subject", "target", "astra", "control")
        ):
            raise ValueError("Expected identical comparison sets.")
        row["flow"] = baseline["tracked"]
    sessions = []
    for sid in {row["view"] for row in rows}:
        session = [r for r in rows if r["view"] == sid]
        truth = Counter(r["target"] for r in session)
        row = [len(session)]
        for method in ("astra", "flow", "tracked", "control"):
            predicted = Counter(r[method] for r in session)
            row.append(sum(abs(predicted[k] - truth[k]) for k in cross_store.ZONES))
        sessions.append(row)
    return dict(
        columns=COLUMNS,
        session_columns=SESSION_COLUMNS,
        seed=SEED,
        draws=DRAWS,
        participants=data,
        sessions=sorted(sessions),
    )


if __name__ == "__main__":
    (DOCS / "paired-counts.json").write_text(json.dumps(counts(), indent=2) + "\n", encoding="utf-8")
    verify()
    print("Public counts agree with the two studies.")
