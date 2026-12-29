"""Recreate paired intervals and session errors with NumPy and published counts only."""

import json
from pathlib import Path

import numpy as np

DOCS = Path(__file__).resolve().parents[1] / "docs"
COLUMNS = [
    "on_answered",
    "on_astra_correct",
    "on_local_correct",
    "off_answered",
    "off_astra_correct",
    "off_local_correct",
]
SESSION_COLUMNS = ["labelled", "astra_l1", "flow_l1", "detector_l1", "given_box_l1"]
DRAWS = 10000
SEED = 712301


def require(ok, context):
    if not ok:
        raise ValueError("Evidence mismatch in " + context)


def paired(rows, scope):
    """One row per person. Omit a draw only when the pair has no shared answer."""
    if scope not in ("all", "on", "off"):
        raise ValueError("Unknown scope.")
    a = np.asarray(rows)
    require(
        a.ndim == 2 and len(a) > 0 and a.shape[1] == 6 and a.dtype.kind in "iu" and np.all(a >= 0),
        "counts",
    )
    on, off = a[:, :3], a[:, 3:]
    require(all(np.all(x[:, 1:] <= x[:, :1]) for x in (on, off)), "hits")
    subset = {"all": on + off, "on": on, "off": off}[scope]
    n, astra, local = subset.sum(axis=0).tolist()
    rng = np.random.default_rng(SEED)
    sample = subset[rng.integers(len(subset), size=(DRAWS, len(subset)))].sum(axis=1)
    valid = sample[sample[:, 0] > 0]
    ci = None
    if np.count_nonzero(subset[:, 0]) > 1:
        differences = (valid[:, 1] - valid[:, 2]) / valid[:, 0]
        ci = np.quantile(differences, [0.025, 0.975]).tolist()
    return dict(
        answered=n, astra_correct=astra, gaze_correct=local, difference_ci=ci, valid_draws=len(valid)
    )


def share_errors(rows):
    counts = np.asarray(rows)
    require(
        counts.ndim == 2
        and len(counts) > 0
        and counts.shape[1] == 5
        and counts.dtype.kind in "iu"
        and np.all(counts[:, 0] > 0)
        and np.all(counts[:, 1:] >= 0)
        and np.all(counts[:, 1:] <= 2 * counts[:, :1]),
        "session counts",
    )
    return np.mean(counts[:, 1:] / (6 * counts[:, :1]), axis=0)


def verify_camera(docs=DOCS):
    """Independently reconstruct the selected-photo comparison, including detector skips."""
    study = json.loads((docs / "camera-results.json").read_bytes())
    data = np.asarray(study["participants"])
    require(
        data.shape == (20, 3)
        and data.dtype.kind in "iu"
        and np.all(data >= 0)
        and np.all(data[:, 1:] <= data[:, :1])
        and sorted(data[:, 0]) == [2] + [4] * 19,
        "camera participants",
    )
    selected, astra, local = data.sum(axis=0).tolist()
    require(
        study["schema"] == "sightline-field-study-v1"
        and [c["selected"] for c in study["cameras"]] == [40, 38],
        "camera panel",
    )
    for method, correct in (("astra", astra), ("gaze", local)):
        totals = np.zeros((3, 5), dtype=np.int64)
        keys = ("A1", "B1", "off")
        for c in study["cameras"]:
            m = c[method]["matrix"]
            counts = np.asarray(
                [[m[t][a] for a in (*keys, "unknown")] + [c["skipped"][t]] for t in keys]
            )
            require(
                counts.dtype.kind in "iu" and np.all(counts >= 0) and counts.sum() == c["selected"],
                "camera counts",
            )
            totals += counts
        require(totals.trace() == correct and totals[:, 4].sum() == 4, "camera track")
        published = study["totals"][method]
        require(
            published
            == {
                "correct": correct,
                "wrong": selected - correct - int(totals[:, 3:].sum()),
                "withheld": int(totals[:, 3].sum()),
                "unprocessed": int(totals[:, 4].sum()),
                "lower": {
                    "intended": int(totals[1].sum()),
                    "assigned": int(totals[:, 1].sum()),
                    "matched": int(totals[1, 1]),
                },
                "outside": int(totals[2].sum()),
                "false_shelf": int(totals[2, :2].sum()),
            },
            "camera matrix",
        )
    # Weighted participant counts avoid treating repeat pictures as independent.
    rng = np.random.default_rng(51209)
    draws = rng.choice(len(data), size=(10000, len(data)))
    weights = np.stack([(draws == i).sum(axis=1) for i in range(len(data))], axis=1)
    n, a, b = (weights @ data).T
    ci = np.quantile((a - b) / n, [0.025, 0.975]).tolist()
    result = dict(
        selected=selected, astra=astra, gaze=local, difference=(astra - local) / selected, interval=ci
    )
    require(result == study["paired"], "camera interval")
    return result


def verify(docs=DOCS):
    def read(stem):
        return json.loads((docs / (stem + ".json")).read_bytes())

    data = read("paired-counts")
    require(
        data["columns"] == COLUMNS
        and data["session_columns"] == SESSION_COLUMNS
        and data["seed"] == SEED
        and data["draws"] == DRAWS,
        "design",
    )
    goo = read("diagnostics")
    retail = read("sequence-diagnostics")["strata"]
    verified = {}
    for name in ("pilot", "extension", "full", "flow", "detector", "control"):
        rows = data["participants"][name]
        first = name in ("pilot", "extension", "full")
        require(len(rows) == (30 if first else 11), name + " number of participants")
        for scope in ("all", "on") if first else ("all", "on", "off"):
            published = (
                goo[name]["joint" if scope == "all" else "joint_on"] if first else retail[name][scope]
            )
            actual = paired(rows, scope)
            for key, value in actual.items():
                if key == "valid_draws" and first:
                    continue
                if key == "difference_ci":
                    same = np.allclose(value, published[key], atol=1e-12, rtol=0)
                else:
                    same = value == published[key]
                require(same, f"{name} {scope} {key}")
            verified[name + " " + scope] = actual
    counts = data["participants"]
    require(
        np.array_equal(np.add(counts["pilot"], counts["extension"]), counts["full"]),
        "pilot and extension",
    )
    base, new = read("cross-store"), read("detected-gaze")
    sessions = data["sessions"]
    require(
        len(sessions) == base["sessions"] == new["sessions"]
        and sum(s[0] for s in sessions) == base["images"] == new["images"],
        "sessions",
    )
    errors = share_errors(sessions)
    expected = [
        base["share_error"]["astra"],
        base["share_error"]["tracked"],
        new["share_error"]["tracked"],
        base["share_error"]["annotated_head"],
    ]
    require(np.allclose(errors, expected, atol=1e-12, rtol=0), "session errors")
    return verified, errors


if __name__ == "__main__":
    verified, errors = verify()
    print("Shared answers        Astra   Local    Difference (95% participant interval)")
    for name, row in verified.items():
        n = row["answered"]
        a, b = row["astra_correct"], row["gaze_correct"]
        lower, upper = row["difference_ci"]
        print(f"{name:17} {a:4}/{n:<3} {b:4}/{n:<3}  {(a - b) / n:+6.1%}  ({lower:+.1%}, {upper:+.1%})")
    print("Mean error in cell shares for Astra, flow, detector and supplied boxes")
    print(" / ".join(f"{x * 100:.2f} pp" for x in errors))
    panel = verify_camera()
    low, high = panel["interval"]
    print(
        f"Detected heads, all {panel['selected']} selected photos: Astra {panel['astra']}, "
        f"local {panel['gaze']}, difference {panel['difference'] * 100:+.1f} pp "
        f"({low * 100:+.2f} to {high * 100:+.2f} pp)"
    )
