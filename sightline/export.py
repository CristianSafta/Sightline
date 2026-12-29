"""Portable per-interval evidence with spreadsheet-safe free text."""

import csv
import io

from sightline.storage import Conflict, Missing


def export_run(study: dict, rid: str) -> dict:
    found = next((r for r in study["runs"] if r["id"] == rid), None)
    if not found:
        raise Missing("No such run.")
    if found["status"] != "done":
        raise Conflict("Wait for the run to finish.")
    payload = {k: v for k, v in study.items() if k != "runs"}
    return {"schema": "sightline/1", **payload, "run": found}


def csv_text(value: str) -> str:
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def csv_run(data: dict) -> str:
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(
        [
            "run_id",
            "model",
            "version",
            "clip_sha256",
            "layout_id",
            "start_ms",
            "end_ms",
            "target",
            "area",
            "reason",
            "score",
            "reference",
            "reference_kind",
            "revision",
        ]
    )
    run = data["run"]
    result = run["result"]
    for obs, ref in zip(result["observations"], data["reference"], strict=True):
        name = data["layout"]["names"].get(obs["zone"], "")
        writer.writerow(
            [
                run["id"],
                csv_text(result["model"]),
                csv_text(result["version"]),
                data["media"]["digest"],
                data["id"],
                obs["start_ms"],
                obs["end_ms"],
                obs["zone"],
                csv_text(name),
                csv_text(obs["reason"]),
                obs["score"],
                ref,
                data["reference_kind"],
                data["revision"],
            ]
        )
    return buf.getvalue()
