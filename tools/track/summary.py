"""Audit pooled counts and paired comparisons without any raw tracks or recordings."""

from __future__ import annotations

import hashlib
import json
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = "7d9de2dbbc6490c70e0f954199eac9d45e1a296a1618b997e1b8a1ba4ac4638c"
TRACKER = "d8750bad70baf7519baf7f2e7e3ba00ec73fb071a3dc5dfa9476ef3c951fbffb"
METADATA = "ed4cafb80e779a481f0452f581be1aebab218364771c8791142b0f27983eeffe"
MANIFEST = "6ede9330612ba8ce4b8a7e12f3c25f8d50519c164972337ad82033269782da8e"
REV = "bc0dc38cafc0737505c42592401efa342c3f4fa5"
SOURCE = "https://huggingface.co/datasets/allenai/RoboTrack-Bench"
NOTICE = (
    "Contains information from RoboTrack-Bench by Ai2 and the University of Washington, "
    "available under the Open Data Commons Attribution License 1.0. "
    "https://opendatacommons.org/licenses/by/1-0/ "
    "https://huggingface.co/datasets/allenai/RoboTrack-Bench "
    "Shao et al. (2026), https://arxiv.org/abs/2611.35306. "
    "Source videos: https://huggingface.co/datasets/allenai/MolmoAct2-BimanualYAM-Dataset "
    "(Apache 2.0). No videos or individual tracks included."
)
METHODS = ("tracker", "fixed", "flow")
MOTION = ("large", "small", "no_visible")
GAPS = ("untextured", "ambiguous", "missing")
PAIRS = ("selected_only", "even_only", "both", "neither")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def normalized(path):
    return sha(path.read_bytes().replace(b"\r\n", b"\n"))


def require(condition, issue):
    if not condition:
        raise ValueError(issue)


def encode(obj):
    return (
        json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))
        + "\n"
    ).encode()


def check_hashes(root=ROOT):
    require(normalized(root / "docs/track-protocol.md") == PROTOCOL, "Plan digest mismatch")
    require(normalized(root / "ui/productTrack.ts") == TRACKER, "Tracker digest mismatch")
    require(normalized(root / "tools/track/sources.json") == MANIFEST, "Source manifest digest mismatch")


def empty():
    counts = {
        "tracks": 0,
        "visible": 0,
        "hidden": 0,
        "far": 0,
        "initial": dict.fromkeys((*GAPS, "observed"), 0),
        "gaps": dict.fromkeys(GAPS, 0),
        "five": dict.fromkeys((*PAIRS, "tracked_witness"), 0),
    }
    for name in METHODS:
        counts[name] = dict(
            correct=0, misplaced=0, false_visible=0, bad_tracks=0, far_correct=0, far_misplaced=0
        )
    return counts


def add(a, b):
    require(a.keys() == b.keys(), "Wrong fields")
    for key, value in b.items():
        if isinstance(a[key], dict):
            add(a[key], value)
        else:
            require(type(value) is int and value >= 0, "Bad count")
            a[key] += value
    return a


def combine(rows):
    counts = empty()
    for row in rows:
        add(counts, row)
    return counts


def audit(counts, group):
    n = counts["tracks"]
    visible = counts["visible"]
    hidden = counts["hidden"]
    far = counts["far"]
    require(sum(counts["initial"].values()) == n, "Wrong start count")
    require(far <= visible, "Too many large displacements")
    if group == "large":
        require(far >= n, "Missing large displacement")
    else:
        require(not far and not sum(counts["five"].values()), "Wrong motion split")
    if group == "no_visible":
        require(not visible, "Unexpected visibility")
    else:
        require(visible >= n, "Missing visibility")
    p = counts["five"]
    require(
        sum(p[key] for key in PAIRS) <= n and p["tracked_witness"] <= p["selected_only"] + p["both"],
        "Invalid pairs",
    )
    for name in METHODS:
        m = counts[name]
        visible_predictions = m["correct"] + m["misplaced"]
        far_predictions = m["far_correct"] + m["far_misplaced"]
        require(visible_predictions <= visible and m["false_visible"] <= hidden, "Excess reports")
        require(m["bad_tracks"] <= min(n, m["misplaced"] + m["false_visible"]), "Excess bad tracks")
        require(
            (m["bad_tracks"] == 0) == (m["misplaced"] + m["false_visible"] == 0),
            "Uncounted false reports",
        )
        require(
            m["far_correct"] <= m["correct"] and m["far_misplaced"] <= m["misplaced"],
            "Excess far reports",
        )
        require(
            far_predictions <= far and visible_predictions - far_predictions <= visible - far,
            "Inconsistent far count",
        )
        withheld = visible + hidden - visible_predictions - m["false_visible"]
        if name == "tracker":
            require(sum(counts["gaps"].values()) == withheld, "Wrong abstention count")
        if name == "fixed":
            require(
                not withheld and not m["far_correct"] and m["far_misplaced"] == far,
                "Wrong fixed baseline",
            )


def quantile(sorted_values, p):
    x = (len(sorted_values) - 1) * p
    floor = math.floor(x)
    return sorted_values[floor] + (x - floor) * (sorted_values[math.ceil(x)] - sorted_values[floor])


def comparison(clips, other):
    differences = [
        (row["tracker"]["correct"] - row[other]["correct"]) / row["visible"]
        for row in clips
        if row["visible"]
    ]
    require(differences, "No eligible clips")
    gen = random.Random(2637188)
    n = len(differences)
    boot = sorted(math.fsum(gen.choices(differences, k=n)) / n for _ in range(20000))
    return dict(
        clips=n,
        excluded=len(clips) - n,
        won=sum(v > 0 for v in differences),
        lost=sum(v < 0 for v in differences),
        tied=differences.count(0),
        mean=round(math.fsum(differences) / n, 8),
        interval=[round(quantile(boot, q), 8) for q in (0.025, 0.975)],
    )


def summarize(items):
    clips = []
    require(len(items) == 24 and sum(i["frames"] for i in items) == 7188, "Population changed")
    require(len(set(i["source"] for i in items)) == len(items), "Repeated source")
    require(len(set(i["input"] for i in items)) == len(items), "Repeated input")
    for item in items:
        parts = item["motion"]
        require(set(parts) == set(MOTION), "Bad split")
        row = combine(parts.values())
        for name, value in parts.items():
            audit(value, name)
        require(row["tracks"] == item["points"], "Missing queries")
        require(
            row["visible"] + row["hidden"] <= row["tracks"] * ((item["frames"] - 1) // 2),
            "Sample overflow",
        )
        clips.append(row)
    total = combine(clips)
    require(total["tracks"] == 263, "Track count changed")
    rates = {}
    for name in METHODS:
        scores = [row[name]["correct"] / row["visible"] for row in clips if row["visible"]]
        require(scores, "No eligible clips")
        rates[name] = dict(
            eligible=len(scores),
            mean=round(math.fsum(scores) / len(scores), 8),
            any_false=sum(r[name]["bad_tracks"] > 0 for r in clips),
        )
    return dict(
        total=total,
        motion={key: combine(c["motion"][key] for c in items) for key in MOTION},
        clips=rates,
        pairs={name: comparison(clips, name) for name in ("fixed", "flow")},
    )


REPORT = "a03dc909ef057180e96aa3d171b70cfe17889a89a036f5256a0b730268ab4c48"


def verify(root=ROOT):
    """Check the frozen evidence and recompute summaries of the 24 public per-clip tables."""
    check_hashes(root)
    data = (root / "docs/track-results.json").read_bytes().replace(b"\r\n", b"\n")
    require(sha(data) == REPORT, "Tracking result changed")
    report = json.loads(data)
    for key, value in dict(
        schema="sightline-track/1",
        protocol=PROTOCOL,
        tracker=TRACKER,
        manifest=MANIFEST,
        revision=REV,
        metadata=METADATA,
        notice=NOTICE,
    ).items():
        require(report[key] == value, f"Incorrect {key}")
    items = report["clips"]
    manifest = json.loads((root / "tools/track/sources.json").read_bytes())
    expected = {f"{c['source']}/{name}" for c in items for name in ("point_tracks.npz", "video.mp4")}
    require(expected == manifest.keys(), "Incorrect video list")
    require({r["rate"] for r in items} == {"30"}, "Source rate changed")
    stats = summarize(items)
    require(stats == report["summary"], "Clip summary changed")
    counts = stats["total"]
    samples = counts["visible"] + counts["hidden"]
    require(report["timings"]["samples"] == samples, "Timing denominator changed")
    five = counts["five"]
    return dict(
        clips=len(items),
        points=counts["tracks"],
        samples=samples,
        visible=counts["visible"],
        hidden=counts["hidden"],
        correct={name: counts[name]["correct"] for name in METHODS},
        eligible=sum(five[key] for key in PAIRS),
        selected=five["both"] + five["selected_only"],
        even=five["both"] + five["even_only"],
        tracked=five["tracked_witness"],
    )


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
