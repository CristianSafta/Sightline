"""Replay the METRIC rotation challenge from frozen correspondences, entirely offline."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from hashlib import sha256
from itertools import combinations

import numpy as np

from tools.metric.geometry import RULES, estimate, rotation_angle
from tools.metric.plan import (
    DETECTOR,
    FOLLOWUP,
    PANELS,
    PROTOCOL,
    RIGS,
    ROOT,
    SOURCE,
    VISIBLE,
    check_plan,
    pairs,
    read_text_bytes,
    require,
)

OBSERVATIONS = "b051f24f9206aa75f7a5a4abeb83a270cf7c2b7c254d1bd50d6d6a494e5f0645"
VISIBLE_OBSERVATIONS = "c118bc969a6dd31c20804247c5daae44c5d6b2aaed13c040c040c205ff7d589a"
DIAGNOSTIC = "2d38dc32d5b6fa9d1ae3591c2701c29ab4824483c46346a0cbe2d7d5c18a255b"


def encoder(frame):
    r = np.asarray(frame["rotation"], dtype=float)
    require(
        r.shape == (3, 3)
        and np.allclose(r.T @ r, np.eye(3), atol=1e-7, rtol=0)
        and abs(np.linalg.det(r) - 1) <= 1e-7,
        "Expected a proper encoder rotation",
    )
    return r


def compare(a, b, reference):
    if a.status != "ok" or b.status != "ok":
        return None
    angle = rotation_angle(a.rotation, b.rotation)
    return {
        "ids": [list(a.ids), list(b.ids)],
        "visual_deg": angle,
        "error_deg": abs(reference - angle),
        "residual_px": max(a.residual_px, b.residual_px),
    }


def evaluate_run(panel, rig, run, *, visible=False):
    frames = run["photos"]
    indices = (VISIBLE if visible else PANELS)[panel]
    require([row["frame"] for row in frames] == list(indices), "METRIC trial selection changed")
    visual = {f["frame"]: estimate(f["tags"], run["camera"]) for f in frames}
    reference = {f["frame"]: encoder(f) for f in frames}

    def comparison(i, j):
        truth = rotation_angle(reference[i], reference[j])
        result = {rule: compare(visual[i][rule], visual[j][rule], truth) for rule in RULES}
        return dict(rig=rig, frames=[i, j], encoder_deg=truth, **result)

    rows = [comparison(i, j) for i, j in pairs(indices)]
    conditional = []
    if not visible:
        eligible = [i for i in indices if visual[i]["single"].status == "ok"]
        conditional = [comparison(i, j) for i, j in combinations(eligible, 2)]
    return list(visual.values()), rows, conditional


def errors(measurements):
    values = [e["error_deg"] for e in measurements]
    return {
        "within_5": sum(x <= 5 for x in values),
        "over_5_through_10": sum(5 < x <= 10 for x in values),
        "over_10": sum(x > 10 for x in values),
        "median_deg": round(float(np.median(values)), 3) if values else None,
        "p90_deg": round(float(np.percentile(values, 90)), 3) if values else None,
    }


def paired(rows, other):
    common = [r for r in rows if r["single"] and r[other]]
    return {
        "common": len(common),
        "single": errors([r["single"] for r in common]),
        other: errors([r[other] for r in common]),
        "gains": sum(r["single"]["error_deg"] > 5 >= r[other]["error_deg"] for r in common),
        "losses": sum(r[other]["error_deg"] > 5 >= r["single"]["error_deg"] for r in common),
    }


def gate(measurements):
    kept = [e for e in measurements if e["residual_px"] <= 1]
    return {"eligible": len(kept), "over_10": sum(e["error_deg"] > 10 for e in kept)}


def diagnostic(rows, other):
    def subset(records):
        stats = paired(records, other)
        stats["contributing_photos"] = len({i for r in records for i in r["frames"]})
        for rule in ("single", other):
            stats[rule]["one_pixel_gate"] = gate([r[rule] for r in records])
        return stats

    common = [r for r in rows if r["single"] and r[other]]
    repeated = [r for r in common if r["single"]["ids"][0] == r["single"]["ids"][1]]
    return {"all": subset(common), "same_single_id": subset(repeated)}


def worst_under_one_pixel(rows):
    candidates = [r for r in rows if all(r[rule] for rule in RULES) and r["single"]["residual_px"] <= 1]
    if not candidates:
        return None
    row = max(candidates, key=lambda r: r["single"]["error_deg"])
    result = dict(rig=row["rig"], frames=row["frames"], encoder_deg=round(row["encoder_deg"], 3))
    for rule in RULES:
        result[rule] = {k: round(v, 3) if isinstance(v, float) else v for k, v in row[rule].items()}
    return result


def summarize(frames, estimates, rows):
    counts = Counter()
    ignored = 0
    for f in frames:
        detected = [tag[0] for tag in f["tags"] if 0 <= tag[0] <= 9]
        counts[str(len(set(detected)))] += 1
        ignored += len(f["tags"]) - len(detected)
    methods = {}
    for rule in RULES:
        found = [row[rule] for row in rows if row[rule]]
        methods[rule] = {
            "frames": dict(Counter(e[rule].status for e in estimates)),
            "eligible": len(found),
            "missing": len(rows) - len(found),
            **errors(found),
            "one_pixel_gate": gate(found),
        }
    return {
        "photos": len(frames),
        "detected_ids_per_photo": dict(counts),
        "off_board_detections": ignored,
        "attempts": len(rows),
        "methods": methods,
        "paired": {rule: paired(rows, rule) for rule in RULES if rule != "single"},
    }


def evaluate(data, *, visible=False, show_pairs=False):
    plan = VISIBLE if visible else PANELS
    protocol = FOLLOWUP if visible else PROTOCOL
    require(data["source"] == SOURCE and data["protocol_sha256"] == protocol, "Wrong source or protocol")
    require(
        data["detector"] == DETECTOR and set(data["panels"]) == set(plan), "Unexpected METRIC inputs"
    )
    panels = {}
    for panel in plan:
        require(set(data["panels"][panel]) == set(RIGS), "Missing or extra camera")
        all_frames, all_estimates, all_rows = [], [], []
        sensors, readable, cases = {}, {}, []
        for rig in RIGS:
            run = data["panels"][panel][rig]
            estimates, rows, conditional = evaluate_run(panel, rig, run, visible=visible)
            if show_pairs:
                for row in rows:
                    print(json.dumps(dict(panel=panel, **row), allow_nan=False))
            sensors[rig] = summarize(run["photos"], estimates, rows)
            if not visible:
                readable[rig] = {rule: diagnostic(conditional, rule) for rule in ("fixed", "spread")}
                cases.extend(conditional)
            all_frames.extend(run["photos"])
            all_estimates.extend(estimates)
            all_rows.extend(rows)
        panels[panel] = {
            "overall": summarize(all_frames, all_estimates, all_rows),
            "sensors": sensors,
        }
        if not visible:
            panels[panel]["readable_diagnostic"] = readable
            panels[panel]["largest_single_disagreement_under_one_pixel"] = worst_under_one_pixel(cases)
    report = {
        "source": SOURCE,
        "protocol_sha256": protocol,
        "observations_sha256": VISIBLE_OBSERVATIONS if visible else OBSERVATIONS,
        "panels": panels,
    }
    if not visible:
        report["diagnostic_sha256"] = DIAGNOSTIC
    return report


def verify_study(root=ROOT, *, visible=False, write=False, show_pairs=False):
    check_plan(root, visible=visible)
    prefix = "visible-" if visible else ""
    raw = read_text_bytes(root / f"tools/metric/{prefix}observations.json")
    digest = VISIBLE_OBSERVATIONS if visible else OBSERVATIONS
    require(sha256(raw).hexdigest() == digest, "METRIC observations changed")
    if not visible:
        require(
            sha256(read_text_bytes(root / "tools/metric/diagnostic.md")).hexdigest() == DIAGNOSTIC,
            "METRIC diagnostic changed",
        )
    report = evaluate(json.loads(raw), visible=visible, show_pairs=show_pairs)
    path = root / ("tools/metric/visible-results.json" if visible else "docs/metric-results.json")
    encoded = (json.dumps(report, sort_keys=True, allow_nan=False, indent=2) + "\n").encode()
    if write and not path.exists():
        with path.open("xb") as out:
            out.write(encoded)
    require(read_text_bytes(path) == encoded, "METRIC results do not replay")
    return report


def verify(root=ROOT):
    """Verify both immutable records, returning the original experiment."""
    report = verify_study(root)
    verify_study(root, visible=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Create a missing aggregate record")
    parser.add_argument(
        "--pairs", action="store_true", help="Show the selected comparisons as JSON lines"
    )
    parser.add_argument("--visible", action="store_true", help="Select the disjoint-photo follow-up")
    args = parser.parse_args()
    report = verify_study(visible=args.visible, write=args.write, show_pairs=args.pairs)
    if not args.pairs:
        for panel, result in report["panels"].items():
            panel_data = result["overall"]
            print(panel, panel_data["attempts"], "pairs")
            for rule, stats in panel_data["methods"].items():
                print(rule, stats["within_5"], "within 5 degrees,", stats["missing"], "missing")
