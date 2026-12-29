"""Validate the local run and export only categorical outcomes, grouped by participant code."""

import argparse
import math
from collections import Counter

import numpy as np

from tools.customer.trial import ROOT, check, dump, load, sha
from tools.elevation import window
from tools.elevation.design import AUDITS, MODES, OPPOSITE, TASK_COUNT, design, sequence
from tools.elevation.packets import LOCK, MASK_LOCK, MASKS, SOURCE_LOCK, WORK, instructions
from tools.glance.packets import code_for
from tools.referent.score import audited, interpret

ORDER = "069042d93c57ebcab2a9d9438846f787e20f66b5f95f423d8b003720c7532710"
RECORDS = "5b2b0c1ef51bbcddd5f1fb0c3df979055f0a15d87072120ab283aa40f9931226"
GEOMETRY = "487d0d95254881c09712b121c2b7c2d1510d27477c57d42b0e40f1a69a0c57ce"
MODES_LOCAL = ("gaze", "pose_only", "shared_pose", "unaligned")
CUTS = (2, 5)
ESTIMATES = (*MODES_LOCAL, *(f"gaze{n}" for n in CUTS))


def inputs(work):
    geometry = load(work / "geometry.json")
    for name, digest in (("order", ORDER), ("records", RECORDS), ("geometry", GEOMETRY)):
        check(sha((work / f"{name}.json").read_bytes()) == digest, f"Changed {name}")
    records = load(work / "records.json")
    question = instructions()
    for code, row in records.items():
        check(
            code == code_for(row["png"], question) and row["text"] == sha(question.encode("ascii")),
            "Different image or instruction",
        )
    return geometry


def run_replies(work):
    rows = audited(work, ordering=sequence, expected=TASK_COUNT)
    results = {}
    failed, invalid = [], []
    for row in rows:
        name, mode = row["name"], row["mode"]
        line = results.setdefault(name, {})
        check(mode not in line, "Repeated condition")
        if not row["audited"]:
            failed.append([name, mode])
        elif row["raw"].strip() not in OPPOSITE:
            invalid.append([name, mode])
        line[mode] = interpret(row)
    return results, dict(attempts=len(rows), failed=failed, malformed=invalid)


def _choice(down_a_minus_b):
    check(math.isfinite(down_a_minus_b), "Non-finite difference")
    return "A" if down_a_minus_b > 0 else "B" if down_a_minus_b < 0 else "U"


def _local(row):
    if row["status"] == "unresolved":
        check(bool(row["failures"]), "Missing failure reason")
        return dict.fromkeys(ESTIMATES, "U")
    check(row["status"] == "ok", "Invalid local prediction")
    output = {}
    for key in MODES_LOCAL:
        pair = row[key]
        if pair["steeper"] == "unresolved":
            check(key in ("shared_pose", "unaligned"), "Unsupported partial failure")
            output[key] = "U"
            continue
        a, b = pair["down_deg"]
        gap = a - b
        answer = _choice(gap)
        check(
            pair["a_minus_b_deg"] == gap and pair["steeper"] == {"A": "a", "B": "b", "U": "tie"}[answer],
            "Inconsistent local ranking",
        )
        output[key] = answer
        if key == "gaze":
            output.update({f"gaze{n}": answer if abs(gap) >= n else "U" for n in CUTS})
    return output


def _stats(samples):
    def values(seq):
        x = np.asarray(seq)
        check(np.isfinite(x).all(), "Non-finite geometry")
        return np.round(np.percentile(x, [0, 50, 100]), 5).tolist()

    fields = (
        "target_elevation_delta_deg",
        "target_yaw_delta_deg",
        "target_depth_delta_m",
        "target_in_head_elevation_delta_deg",
        "camera_elevation_delta_deg",
        "head_elevation_delta_deg",
        "head_rotation_deg",
        "head_shift_mm",
        "camera_shift_mm",
        "camera_rotation_deg",
        "elapsed_ms",
        "max_sync_ms",
    )
    metrics = {k: values([v[k] for v in samples]) for k in fields}
    metrics["absolute_target_elevation_delta_deg"] = values(
        [abs(v["target_elevation_delta_deg"]) for v in samples]
    )
    return metrics


def _flags(angles, *, pilot, missing_face):
    d = angles["target_elevation_delta_deg"]
    check(d > 0 and d > abs(angles["target_yaw_delta_deg"]), "Unexpected reference")
    return dict(
        smallPitch=abs(angles["head_elevation_delta_deg"]) <= 1,
        smallRotation=angles["head_rotation_deg"] <= 2,
        cameraMoved=angles["camera_shift_mm"] > 1 or angles["camera_rotation_deg"] > 1,
        cameraAgrees=angles["camera_elevation_delta_deg"] > 0,
        relativeAgrees=angles["target_in_head_elevation_delta_deg"] > 0,
        steeperLater=angles["elapsed_ms"] > 0,
        pilot=pilot,
        fallback=missing_face,
    )


def public_rows(geometry, results, estimates):
    labels = load(MASKS.with_name("window.json"))
    check(sha(window.encode(labels)) == window.PIN, "Different head timing classes")
    rows = []
    for (person, _), plan in design().items():
        name = plan["group"] + "-" + plan["pose"]
        observed = results[name]
        angles = geometry[name]["changed"]
        local = estimates[name]["changed"]
        h = angles["head_elevation_delta_deg"]
        ans = plan["answer"]
        methods = {k: observed[k] for k in MODES}
        methods["head"] = ans if h > 0 else OPPOSITE[ans] if h < 0 else "U"
        methods.update(_local(local))
        missing = local["status"] != "ok"
        flags = _flags(angles, pilot=person == 1, missing_face=missing)
        row = dict(
            group=plan["group"],
            pose=plan["pose"],
            answer=ans,
            methods=methods,
            flags=flags,
            stability=labels[name],
        )
        if "control" in plan:
            same = geometry[name]["same"]
            row["audit"] = dict(
                **plan["control"],
                withinDegree=abs(same["target_elevation_delta_deg"]) <= 1,
                swapped=observed["swapped"],
                same=observed["same"],
                localSame=_local(estimates[name]["same"]),
            )
        check(
            set(observed) == set(MODES + (AUDITS if "control" in plan else ())), "Incomplete conditions"
        )
        rows.append(row)
    check(len(geometry) == len(results) == len(estimates) == len(rows) == 150, "Missing or extra pair")
    return rows


def study(work=WORK):
    geometry = inputs(work)
    results, audit = run_replies(work)
    estimates = load(work / "local.json")
    rows = public_rows(geometry, results, estimates)
    bounds = {
        group: _stats([sample[group] for sample in geometry.values() if group in sample])
        for group in ("changed", "same")
    }
    failures = {}
    for group in ("changed", "same"):
        reasons = Counter(
            reason
            for session in estimates.values()
            if group in session
            for reason in session[group].get("failures", {}).values()
        )
        failures[group] = dict(reasons)
    return dict(
        schema="sightline-elevation/1",
        source="Gaze4HRI, Sezer et al., CC BY 4.0, https://gazeforhri.github.io/",
        sha256=dict(
            protocol=LOCK,
            masks=MASK_LOCK,
            source=SOURCE_LOCK,
            order=ORDER,
            records=RECORDS,
            window=window.PIN,
        ),
        receiptAudit=audit,
        localFailuresByFrame=failures,
        minMedianMax=bounds,
        rows=rows,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    data = study()
    if args.publish:
        dump(ROOT / "docs/elevation.json", data)
    else:
        check(data == load(ROOT / "docs/elevation.json"), "Published readings differ")
    print("Reproduced all 550 first replies and 200 local comparisons.")
