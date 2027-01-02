"""Inventory the archived benchmark inputs and reports and cross-check scoring denominators."""

import argparse
import hashlib
import json
from pathlib import Path

DOCS = Path(__file__).resolve().parents[1] / "docs"
REPORT = DOCS / "benchmark-audit.json"
# Every published JSON belongs to one family, including answer archives and media manifests.
# Grouping related assets avoids treating different cuts of one panel as independent studies.
GROUPS = {
    "GOO-Real": "blind-choices comparison-control diagnostics extension-choices full-comparison gaze-results head-control page-retail paired-counts paired-results robustness rows-choices rows-results survey-choices survey-results",
    "Camera and detector": "camera-joint camera-results confirmation detector-intel detector-results local-acceptance-cpu local-acceptance-intel placement-results",
    "Retail Gaze": "cross-store detected-gaze encounter-retail page-transfer retail-sequences sequence-cameras sequence-choices sequence-diagnostics",
    "Attention cues": "attention-cues",
    "Controlled looks": "glance glance-alignment glance-close glance-local glance-pixels glance-repeat reach render-baseline render-checks referent referent-sensitivity referent-stress",
    "Head orientation": "elevation elevation-intervals elevation-routing elevation-turn turn-calibration turn-pairs turn-pairs-intervals",
    "Gaze and motion": "attention-order gaze-refresh kit-lift mogaze virtual-shelf workcell",
    "MERL encounters": "encounter-labels encounter-selection encounter-native-reach",
    "MERL gesture recognition": "action-chains action-pilot action-test after stream",
    "Gesture selection": "edge-browser hand-clock hand-timing shelf-events triage visit-windows",
    "Staged visits": "customer visit-poses visit-replies visit-timing",
    "Encounter comparisons": "encounter-checks encounter-density encounter-page encounter-pair encounter-video",
    "ShopBench gaze": "shopbench-dev shopbench-dense shopbench-openings shopbench-opening-readings shopbench-hand shopbench-heldout",
    "ShopBench actions": "shopbench-phase2 shopbench-phase2-readings shopbench-inspection shopbench-reach shopbench-reach-readings shopbench-contact",
    "ShopBench selection and tracking": "shopbench-frames shopbench-timing shopbench-windows shopbench-track",
    "Object paths": "can-films can-path can-results clip-results delayed-check path-control path-results shelf-scale track-results",
    "Reacquisition": "recovery-media recovery-motion recovery-results",
    "Package identity": "aisle-encoder-results aisle-media aisle-results barcode-readings barcode-results carton-ocr-results cartons-results owl-results",
    "Shelf comparison": "angles-choices angles-media angles-readings angles-results fixture-plans fixtures inspection-cases inspection-readings",
    "Geometry": "anchor-results card-scale domain-example domain-proof domain-scan marker-results marker-retry metric-results pose-results robot-results",
    "Application replay": "batch-replay batch-results visit-counts visits",
}


def require(condition, what):
    if not condition:
        raise ValueError(what)


def inventory(docs):
    files = {p.stem for p in docs.glob("*.json") if p.name != REPORT.name}
    listed = [key for names in GROUPS.values() for key in names.split()]
    require(len(set(listed)) == len(listed), "Repeated evidence file")
    require(
        files == set(listed),
        f"Unclassified or missing evidence: {sorted(files.symmetric_difference(listed))}",
    )
    groups = {}
    for group, names in GROUPS.items():
        groups[group] = {}
        for name in names.split():
            # Git and the release builder publish LF. A Windows checkout can
            # have CRLF. Keep every other byte, including JSON formatting.
            raw = (docs / (name + ".json")).read_bytes().replace(b"\r\n", b"\n")
            json.loads(raw)
            groups[group][name] = hashlib.sha256(raw).hexdigest()
    return groups


def grid(data):
    result = {}
    shared = data["shared"]
    for model, values in data["models"].items():
        correct = values["correct"]
        matched = shared[model][-1]
        require(
            0
            <= matched
            <= shared["answered"]
            <= values["answered"]
            <= data["images"]
            == values["total"],
            "Invalid response counts",
        )
        require(
            0 <= correct - matched <= values["answered"] - shared["answered"], "Invalid exclusive hits"
        )
        neg = data["images"] - values["on_total"]
        require(0 <= values["false_shelf"] <= neg, "Invalid outside denominator")
        result[model] = dict(
            all=[correct, data["images"]],
            shared=[matched, shared["answered"]],
            false_shelf=[values["false_shelf"], neg],
        )
    return result


def checks(docs):
    def load(name):
        return json.loads((docs / (name + ".json")).read_bytes())

    photo = grid(load("page-retail")["full"])
    transfer = grid(load("page-transfer")["matched"])
    seq = load("retail-sequences")["all"]
    require(seq["returned"] + seq["withheld"] == seq["scored"], "Missing tracker frames")
    hits = seq["iou_gt_0_5"]
    for key, denom in [("fraction_all", "scored"), ("fraction_returned", "returned")]:
        require(abs(hits / seq[denom] - seq[key]) < 0.00001, "Inconsistent tracker score")
    cue = load("attention-cues")
    for task in ["photos", "video"]:
        for mode in ["strict", "extended"]:
            v = cue[task][mode]
            require(
                v["mapped"] + v["declined"] == v["samples"] and v["eyes"] + v["inferred"] == v["mapped"],
                "Lost abstentions",
            )
            if task == "photos":
                require(v["near_05"] <= v["near"] <= v["near_15"] <= v["mapped"], "Radius mismatch")
    native = load("encounter-native-reach")
    selection = load("encounter-selection")
    require(
        native["labeled"] == selection["labeled"] and native["clips"] == selection["clips"],
        "Different MERL panels",
    )
    gestures = {}
    for name, v in [
        ("native", native["native"]),
        ("chosen", selection["chosen"]),
        ("even", selection["even"]),
    ]:
        for k in ["exact", "tolerant"]:
            row = v[k]
            hits = row["matched"]
            require(
                hits + row["missed"] == native["labeled"] and hits + row["unmatched"] == v["reported"],
                "Unbalanced event count",
            )
            require(
                abs(2 * hits / (native["labeled"] + v["reported"]) - row["f1"]) < 1e-6,
                "Incorrect event F1",
            )
        require(v["exact"]["matched"] <= v["tolerant"]["matched"], "Tolerance lost events")
        gestures[name] = [
            v["exact"]["matched"],
            v["tolerant"]["matched"],
            native["labeled"],
            v["reported"],
        ]
    triage = load("triage")
    kept = triage["gate"]["yes"]["hits"]
    available = triage["methods"]["strongest"]["hits"]
    require(available == sum(r["hits"] for r in triage["gate"].values()), "Gate mismatch")
    stream = load("stream")["results"]
    two = stream["methods"]["two"]
    require(
        two["tp"] + two["fp"] == two["alerts"] and two["tp"] + two["fn"] == stream["total"],
        "Alert mismatch",
    )
    astra = load("shopbench-inspection")
    contact = load("shopbench-contact")["modes"]
    require(sum(t["visits"] for t in contact.values()) == astra["readings"], "Wrong archived sample")
    for name, row in astra["methods"].items():
        after = row["after"]
        t = contact[name]
        require(
            (after["clips"], after["path"], after["timed_path"])
            == (t["visits"], t["published_paths"], t["published_timed"]),
            "Changed official score",
        )
        require(
            t["published_timed"] <= t["surface_timed"] <= t["published_paths"],
            "Unexpected contact result",
        )
        require(
            t["touches"]
            == sum(
                t.get(k, 0)
                for k in [
                    "in_window",
                    "no_matching_stamp",
                    "before_surface",
                    "between_surface_and_grip",
                    "early_unresolved",
                ]
            ),
            "Lost touch report",
        )
    held = load("shopbench-heldout")
    require(
        held["split"] == "test" and held["manifest_sha256"] == astra["manifest_sha256"],
        "Wrong ShopBench release",
    )
    for name, row in held["test"].items():
        shoppers = held["by_shopper"][name]
        require(
            len(shoppers) == 18 and row["assessed"] == 432 and row["scheduled"] == 432 * 12,
            "Incomplete test panel",
        )
        require(
            row["eligible"] + row["ignored"] == row["scheduled"]
            and row["answered"] + row["unclear"] == row["eligible"],
            "Changed gaze denominator",
        )
        require(
            row["hits"] == row["target_hits"] + row["away_hits"]
            and row["eligible"] == row["target"] + row["away"],
            "Changed gaze total",
        )
        require(held["distinct_openings"][name]["eligible"] == 360, "Shared opening counted twice")
        for field in ["hits", "eligible"]:
            require(sum(v[field] for v in shoppers.values()) == row[field], "Shopper totals disagree")
            require(
                sum(v[name][field] for v in held["scenarios"].values()) == row[field],
                "Scenario totals disagree",
            )
    return dict(
        goo_real=photo,
        retail_gaze=transfer,
        tracker=dict(hits=seq["iou_gt_0_5"], returned=seq["returned"], all=seq["scored"]),
        overhead=dict(
            strict=cue["video"]["strict"]["mapped"],
            extended=cue["video"]["extended"]["mapped"],
            samples=cue["video"]["extended"]["samples"],
        ),
        merl_exact_tolerant_labeled_reported=gestures,
        triage=dict(kept=kept, available=available, eligible=triage["totals"]["eligible"]),
        stream=dict(timely=two["tp"], alerts=two["alerts"], reaches=stream["total"]),
        visit_replies=load("visit-replies")["summary"],
        contact=contact,
    )


def build(docs=DOCS):
    groups = inventory(docs)
    return dict(
        families=len(groups),
        artifacts=sum(map(len, groups.values())),
        checks=checks(docs),
        sources_sha256=groups,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = build()
    if args.check:
        require(
            result == json.loads(REPORT.read_bytes()),
            "Evidence or scoring changed. Review before refreshing the audit.",
        )
    else:
        REPORT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(result["families"], "families,", result["artifacts"], "JSON files")
