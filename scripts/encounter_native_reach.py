"""Compare private native video receipts with two frozen MERL stills schedules offline."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from statistics import median

from scripts import encounter_selection as prior
from scripts.encounter_labels import path_hash, save_or_match
from sightline.astra.protocol import MODEL
from sightline.encounters.models import Reading
from sightline.encounters.native_protocol import EYES_ONLY_VERSION as VERSION
from tools.merl.prepare import ROOT, require

HOME = prior.HOME.parent / "native-eight"
PROTOCOL = "docs/encounter-native-reach-protocol.md"
REPORT = "docs/encounter-native-reach.json"
REFERENCE = "docs/encounter-selection.json"
MODES = ("exact", "tolerant")
FIELDS = {"normalized_sha256", "protocol_sha256", "status", "elapsed_ms", "result"}
SCHEMA = "sightline.merl-video.v1"


def protocol_hash(root: Path = ROOT) -> str:
    return prior.sha((root / PROTOCOL).read_bytes().replace(b"\r\n", b"\n"))


def grade(record: dict, receipt: dict, digest: str, plan: str) -> dict:
    require(set(receipt) == FIELDS, "Unexpected receipt fields.")
    require(receipt["normalized_sha256"] == digest, "Different movie from the stills experiment.")
    require(receipt["protocol_sha256"] == plan, "Scoring plan changed.")
    elapsed = receipt["elapsed_ms"]
    require(type(elapsed) is int and elapsed >= 0, "Missing elapsed time.")
    if receipt["status"] == "failed" and receipt["result"] is None:
        return {
            "elapsed_ms": elapsed,
            "reads": 0,
            "frames": 0,
            "deleted": False,
            "estimate": None,
            **prior.reading(record, None, []),
        }
    require(receipt["status"] == "done", "Unfinished or cancelled run.")
    try:
        result = Reading.model_validate_json(json.dumps(receipt["result"])).checked(18_000, "astra")
    except (TypeError, ValueError):
        raise ValueError("Invalid evidence in a private video result.") from None
    require(
        result.version == VERSION
        and result.model == MODEL
        and result.requests == 1
        and result.video
        and result.frames == len(result.video.full_ms),
        "Expected the native shopper workflow and verified frame counts.",
    )
    return {
        "elapsed_ms": elapsed,
        "reads": result.video.reads,
        "frames": result.frames,
        "deleted": result.video.remote_deleted,
        "estimate": result.cost_usd,
        **prior.reading(record, result.events, result.video.full_ms),
    }


def paired(rows: list[dict], other: str, mode: str) -> dict:
    """Match interval IDs within each clip. Equal counts can represent different reaches."""
    total = sum(row["labeled"] for row in rows)
    both = video_only = other_only = wins = losses = 0
    for row in rows:
        a, b = (set(row[arm][mode]) for arm in ("native", other))
        require((a | b) <= set(range(row["labeled"])), "Unknown labeled interval.")
        both += len(a & b)
        video_only += len(a - b)
        other_only += len(b - a)
        wins += len(a) > len(b)
        losses += len(a) < len(b)
    return {
        "both": both,
        "native_only": video_only,
        "stills_only": other_only,
        "neither": total - both - video_only - other_only,
        "people_native_more": wins,
        "people_stills_more": losses,
        "people_tied": len(rows) - wins - losses,
    }


def summarize(rows: list[dict], plan: str) -> dict:
    require(len(rows) == 8, "A complete trial needs eight attempted reports.")
    n = sum(row["labeled"] for row in rows)
    reports = [r["native"] for r in rows]
    estimates = [r["estimate"] for r in reports if r["estimate"] is not None]
    counts = {
        key: sum(item[key] for item in reports)
        for key in (
            "selected",
            "usable",
            "reported",
            "covered",
            "two_inside",
            "reads",
            "frames",
            "deleted",
        )
    }
    for mode in MODES:
        hits = sum(len(item[mode]) for item in reports)
        counts[mode] = prior.measure(n, counts["reported"], hits)
    return {
        "schema": SCHEMA,
        "protocol_sha256": plan,
        "model": MODEL,
        "version": VERSION,
        "clips": len(rows),
        "seconds_per_clip": 18,
        "labeled": n,
        "native": counts
        | {
            "priced": len(estimates),
            "estimated_usd": round(sum(estimates), 8) if estimates else None,
            "elapsed_ms": sum(r["elapsed_ms"] for r in reports),
            "median_ms": median(r["elapsed_ms"] for r in reports),
        },
        "paired": {arm: {mode: paired(rows, arm, mode) for mode in MODES} for arm in prior.ARMS},
    }


def score(home: Path = HOME, inputs: Path = prior.HOME) -> dict:
    """Require the original verified selection, frozen stills and unique matching video inputs."""
    manifest = prior.load(inputs)
    labels = prior.read(inputs / "private/labels.json")
    stills = prior.read(inputs / "private/scored.json")
    require(set(manifest) == set(labels) == set(stills), "Unpaired material.")
    require(list(labels.values()) == prior.select(), "Different sources or selection.")
    require(len({m["normalized"] for m in manifest.values()}) == 8, "Duplicate clip.")
    require(prior.summarize(list(stills.values())) == prior.read(ROOT / REFERENCE), "Stills changed.")
    plan = protocol_hash()
    rows = []
    for code, item in sorted(manifest.items()):
        require(path_hash(inputs / "survey" / code / "visit.mp4") == item["normalized"], "MP4 changed.")
        file = home / code / "receipt.json"
        require(file.is_file(), "An attempt has no receipt. Do not publish a partial batch.")
        result = grade(labels[code], prior.read(file), item["normalized"], plan)
        require(stills[code]["labeled"] == len(labels[code]["intervals"]), "Wrong reference count.")
        rows.append(stills[code] | {"native": result})
    return summarize(rows, plan)


def opportunities(home: Path = HOME, inputs: Path = prior.HOME) -> dict:
    """Exploratory. How many extra matches were impossible on the stills reader's clock?"""
    manifest = prior.load(inputs)
    labels = prior.read(inputs / "private/labels.json")
    stills = prior.read(inputs / "private/scored.json")
    file = inputs / "private/pairs.json"
    require(prior.read(inputs / "detail.json")["seal"] == path_hash(file), "Changed stills timing.")
    pairs = prior.read(file)
    summary = {
        arm: {"no_frame": 0, "native_hit_without_frame": 0, "native_only_with_frame": 0}
        for arm in prior.ARMS
    }
    gaze = {"requested": 0, "supported": 0, "unclear": 0}
    for code, record in labels.items():
        receipt = prior.read(home / code / "receipt.json")
        result = grade(
            record,
            receipt,
            manifest[code]["normalized"],
            protocol_hash(),
        )
        if report := receipt["result"]:
            gaze["requested"] += len(report["video"]["gaze_ms"])
            gaze["supported"] += sum(ms is not None for ms in report["video"]["gaze_ms"])
            gaze["unclear"] += sum(g["state"] == "unclear" for g in report["gaze"])
        for arm in prior.ARMS:
            times = pairs[code][arm]["receipt"]["times_ms"]
            frames = [prior.source(record["start"], ms) for ms in times]
            for index, (a, b) in enumerate(record["intervals"]):
                seen = any(a <= t <= b for t in frames)
                native_hit = index in result["exact"]
                still_hit = index in stills[code][arm]["exact"]
                require(seen or not still_hit, "Still-image match without a picture.")
                summary[arm]["no_frame"] += not seen
                summary[arm]["native_hit_without_frame"] += native_hit and not seen
                summary[arm]["native_only_with_frame"] += native_hit and seen and not still_hit
    return summary | {"native_gaze": gaze}


def verify(data: dict, stills: dict, plan: str) -> dict:
    """Audit the published arithmetic without clips, timestamps, identities or network access."""
    require(
        set(data)
        == {
            "schema",
            "protocol_sha256",
            "model",
            "version",
            "clips",
            "seconds_per_clip",
            "labeled",
            "native",
            "paired",
        },
        "Unexpected study fields.",
    )
    require(data["schema"] == SCHEMA and data["protocol_sha256"] == plan, "Unexpected study protocol.")
    require((data["model"], data["version"]) == (MODEL, VERSION), "Unexpected workflow.")
    n, size = data["labeled"], data["clips"]
    require((size, n, data["seconds_per_clip"]) == (8, 20, 18), "Wrong study size.")
    require(
        all(data[k] == stills[k] for k in ("labeled", "clips", "seconds_per_clip")), "Unpaired studies."
    )
    video = data["native"]
    keys = {
        "selected",
        "usable",
        "reported",
        "covered",
        "two_inside",
        "reads",
        "frames",
        "deleted",
        "priced",
        "elapsed_ms",
    }
    require(set(video) == keys | set(MODES) | {"estimated_usd", "median_ms"}, "Unexpected video fields.")
    require(all(type(video[k]) is int and video[k] >= 0 for k in keys), "Invalid count.")
    for key in ("estimated_usd", "median_ms"):
        value = video[key]
        if key == "estimated_usd" and not video["priced"]:
            require(value is None, "A missing price is not a zero charge.")
            continue
        require(
            type(value) in (int, float) and math.isfinite(value) and value >= 0, "Invalid run summary."
        )
    require(video["median_ms"] <= video["elapsed_ms"], "Implausible run time.")
    done = video["selected"]
    require(
        max(video["usable"], video["deleted"], video["priced"]) <= done <= size,
        "Wrong completion count.",
    )
    require(video["two_inside"] <= video["covered"] <= n, "Invalid visual coverage.")
    require(
        done <= video["reads"] <= done * 8 and done <= video["frames"] <= done * prior.SAMPLES,
        "Invalid reads.",
    )
    require(
        video["exact"]["matched"] <= video["tolerant"]["matched"], "More time cannot reduce matches."
    )
    require(set(data["paired"]) == set(prior.ARMS), "Wrong stills controls.")
    for arm in prior.ARMS:
        require(set(data["paired"][arm]) == set(MODES), "Unknown timing rule.")
        for mode in MODES:
            pairs = data["paired"][arm][mode]
            hits = pairs["both"] + pairs["native_only"]
            require(
                set(pairs)
                == {
                    "both",
                    "native_only",
                    "stills_only",
                    "neither",
                    "people_native_more",
                    "people_stills_more",
                    "people_tied",
                },
                "Unexpected pair fields.",
            )
            require(all(type(x) is int and x >= 0 for x in pairs.values()), "Invalid paired count.")
            require(hits + pairs["stills_only"] + pairs["neither"] == n, "Unbalanced interval pairs.")
            require(
                pairs["people_native_more"] + pairs["people_stills_more"] + pairs["people_tied"] == size,
                "Unbalanced person counts.",
            )
            require(
                pairs["people_native_more"] <= pairs["native_only"]
                and pairs["people_stills_more"] <= pairs["stills_only"],
                "Invalid person comparison.",
            )
            require(
                hits <= video["reported"] and prior.measure(n, video["reported"], hits) == video[mode],
                "Invalid video score.",
            )
            reference = prior.measure(n, stills[arm]["reported"], pairs["both"] + pairs["stills_only"])
            require(reference == stills[arm][mode], "Comparison is inconsistent with the stills result.")
    return video


def audit(root: Path = ROOT) -> dict:
    return verify(prior.read(root / REPORT), prior.read(root / REFERENCE), protocol_hash(root))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--private", action="store_true", help="Recompute using the private research cache."
    )
    parser.add_argument("--write", action="store_true", help="Save verified aggregate counts only.")
    parser.add_argument(
        "--coverage", action="store_true", help="Analyze additional matches by input availability."
    )
    args = parser.parse_args()
    if (args.write or args.coverage) and not args.private:
        parser.error("This operation requires the private cache.")
    if args.private:
        data = score()
        verify(data, prior.read(ROOT / REFERENCE), protocol_hash())
        if args.write:
            save_or_match(ROOT / REPORT, data)
        require(prior.read(ROOT / REPORT) == data, "Public counts differ from the private trial.")
        if args.coverage:
            print(json.dumps(opportunities(), indent=2))
    print(json.dumps(audit(), indent=2))


if __name__ == "__main__":
    main()
