"""Descriptive checks after the paired studies, using only published counts."""

import argparse
import json
from itertools import product
from pathlib import Path

import numpy as np

from scripts.recheck import DRAWS, SEED, SESSION_COLUMNS
from scripts.recheck import verify as verify_counts
from sightline.research import transfer

ROOT = Path(__file__).resolve().parents[1]


def rounded(value):
    """Save rate differences to 0.0001 percentage point."""
    return round(float(value), 6)


def contributors(rows, scope):
    """One triple per person who supplied at least one shared answer in this stratum."""
    data = np.asarray(rows)
    on, off = data[:, :3], data[:, 3:]
    selected = {"all": on + off, "on": on, "off": off}[scope]
    return selected[selected[:, 0] > 0]


def weighting(rows):
    """Compare the pooled difference to an equal-weight average over contributing people."""
    if len(rows) < 2:
        raise ValueError("Need at least two contributing people for a leave-one-out check.")
    n, astra, local = rows.T
    net = astra - local
    individual = net / n
    omitted = (net.sum() - net) / (n.sum() - n)
    draws = np.random.default_rng(SEED).integers(len(rows), size=(DRAWS, len(rows)))
    limits = np.quantile(individual[draws].mean(axis=1), [0.025, 0.975])
    return {
        "shared": int(n.sum()),
        "contributors": len(rows),
        "astra_better": int((net > 0).sum()),
        "tied": int((net == 0).sum()),
        "local_better": int((net < 0).sum()),
        "pooled_difference": rounded(net.sum() / n.sum()),
        "equal_person_difference": rounded(individual.mean()),
        "equal_person_ci": [rounded(x) for x in limits],
        "pooled_leave_one_out_range": [rounded(omitted.min()), rounded(omitted.max())],
    }


def outside_check(rows):
    """Describe the small Retail Gaze outside split without publishing any identifiers."""
    n, astra, local = rows.T
    net = astra - local
    # Tied people have no effect on the sum under either assignment.
    differences = net[net != 0].tolist()
    extreme = sum(
        abs(sum(x * s for x, s in zip(differences, signs, strict=True))) >= abs(sum(differences))
        for signs in product((-1, 1), repeat=len(differences))
    )
    return {
        "largest_shared_count": int(n.max()),
        "omitting_one_largest_contributor": [
            dict(shared=int(count), astra_correct=int(a), local_correct=int(g))
            for count, a, g in rows.sum(axis=0) - rows[n == n.max()]
        ],
        "nonzero_person_differences": len(differences),
        "swap_patterns": 2 ** len(differences),
        "at_least_as_extreme_in_either_direction": extreme,
    }


def missing_bounds(study):
    """Bound target completions with a fixed set of predictions and abstentions."""
    diagnostics = study["diagnostics"]
    result = study["updated"]
    a, g = (diagnostics["predictions"][key]["unlabelled"] for key in ("astra", "detector"))
    missing = result["no_label"]
    if a["total"] != missing or g["total"] != missing or result["images"] + missing != result["sampled"]:
        raise ValueError("Missing-label counts disagree.")
    ac, gc = result["astra"], result["gaze"]
    answered_a, answered_g = missing - a["unknown"], missing - g["unknown"]
    low = max(0, answered_a + answered_g - missing)
    high = min(answered_a, answered_g)
    all_shared = diagnostics["strata"]["detector"]["all"]
    net = all_shared["astra_correct"] - all_shared["gaze_correct"]
    # Adding a shared result worth -1 or +1 moves the rate toward that endpoint.
    most_shared = all_shared["answered"] + high
    off = diagnostics["strata"]["detector"]["off"]
    off_net = off["astra_correct"] - off["gaze_correct"]
    false_gap = ac["false_shelf"] - gc["false_shelf"]
    return {
        "sampled": result["sampled"],
        "missing": missing,
        "astra_correct": [ac["correct"], ac["correct"] + answered_a],
        "local_correct": [gc["correct"], gc["correct"] + answered_g],
        "additional_shared": [low, high],
        "shared_net_correct": [net - high, net + high],
        "shared_rate_difference": [
            rounded((net - high) / most_shared),
            rounded((net + high) / most_shared),
        ],
        # For an outside target, only an off-versus-cell disagreement changes the shared gap.
        "outside_shared_net_correct": [
            off_net - min(a["cell"], g["off"]),
            off_net + min(a["off"], g["cell"]),
        ],
        # Across all opportunities, a cell call can add a false call even if the other side abstains.
        "false_shelf_count_difference": [
            false_gap - min(g["cell"], missing - a["cell"]),
            false_gap + min(a["cell"], missing - g["cell"]),
        ],
    }


def session_comparisons(sessions):
    """All methods share the same denominator within a session, so compare integer errors."""
    values = dict(zip(SESSION_COLUMNS, np.asarray(sessions).T, strict=True))

    def compare(first, second):
        a, b = values[first], values[second]
        return {"lower": int((a < b).sum()), "equal": int((a == b).sum()), "higher": int((a > b).sum())}

    return {
        "sessions": len(sessions),
        "astra_vs_detector": compare("astra_l1", "detector_l1"),
        "detector_vs_flow": compare("detector_l1", "flow_l1"),
    }


def calculate(root: Path):
    docs = root / "docs"
    verify_counts(docs)
    counts = json.loads((docs / "paired-counts.json").read_bytes())
    groups = counts["participants"]
    return {
        "comparison": "Astra minus local. Rates expressed as fractions.",
        "equal_person_bootstrap": {"draws": DRAWS, "seed": SEED, "percentiles": [2.5, 97.5]},
        "shared_answers": {
            name: {scope: weighting(contributors(groups[name], scope)) for scope in scopes}
            for name, scopes in (
                ("full", ("all", "on")),
                ("flow", ("all",)),
                ("detector", ("all", "on", "off")),
            )
        },
        "detector_outside": outside_check(contributors(groups["detector"], "off")),
        "detector_missing_bounds": missing_bounds(transfer(root)),
        "session_share_errors": session_comparisons(counts["sessions"]),
    }


def verify(root: Path):
    actual = calculate(root)
    if actual != json.loads((root / "docs" / "robustness.json").read_bytes()):
        raise ValueError("Robustness results differ from the published counts.")
    return actual


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Replace the published robustness report.")
    if parser.parse_args().write:
        output = json.dumps(calculate(ROOT), indent=2, allow_nan=False) + "\n"
        (ROOT / "docs" / "robustness.json").write_text(output, encoding="utf-8")
    print(json.dumps(verify(ROOT), indent=2))
