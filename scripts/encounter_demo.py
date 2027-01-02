"""Validate the one public video report without opening a user's report database."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Literal

from PIL import Image
from pydantic import Field

from sightline.encounters.models import Reading, Record, sample_times
from sightline.encounters.routes import PATH, SHOWCASE

EXAMPLE_ROUTE = PATH + "/example"


class _Finished(Record):
    status: Literal["done"]
    progress: Literal[100]
    stage: Literal["Complete"]
    elapsed_ms: int | None = Field(ge=0)
    error: None
    result: Reading
    mapped: int
    gaze_count: int | None = None
    event_count: int | None


class _PublicVisit(Record):
    id: Literal["example"]
    media_id: Literal["example"]
    title: str = Field(min_length=1, max_length=80)
    created: Literal[0]
    approved: Literal[False]
    source: Literal["api", "codex"]
    duration_ms: Literal[12000]
    width: Literal[1280]
    height: Literal[720]
    lanes: dict[Literal["local", "astra"], _Finished]


def validate_report(data: bytes) -> dict:
    """Reject raw database rows, credentials, unknown fields and inconsistent totals."""
    try:
        report = _PublicVisit.model_validate_json(data)
        if set(report.lanes) != {"local", "astra"}:
            raise ValueError
        for name, job in report.lanes.items():
            result = job.result.checked(report.duration_ms, name)
            if job.mapped != sum(s.state == "target" for s in result.gaze):
                raise ValueError
            if job.gaze_count is not None and job.gaze_count != len(result.gaze):
                raise ValueError
            if job.event_count != (None if result.events is None else len(result.events)):
                raise ValueError
            if name == "astra" and (report.source == "api") != bool(result.requests):
                raise ValueError
        if re.search(
            r"(?i)sk-[\w.-]{12,}|bearer\s+[a-z0-9._-]{8,}|[a-z]:[\\/]|/users/|/home/",
            report.model_dump_json(),
        ):
            raise ValueError
    except ValueError:
        # Never echo malformed input, even in a packaging failure.
        raise ValueError("Expected a sanitized, completed example with consistent results.") from None
    return report.model_dump(mode="json", exclude_unset=True)


def public_visit(demo: Path) -> dict:
    """Check that the example still belongs to the two published synthetic fixtures."""
    folder = demo / "encounters"
    report = validate_report((folder / "report.json").read_bytes())
    for filename, script in (
        (SHOWCASE["video.mp4"][0], "script.json"),
        ("two-drinks-control.mp4", "script-secondary.json"),
    ):
        meta = json.loads((folder / script).read_bytes())
        expected = {
            "filename": filename,
            "synthetic": True,
            "sha256": hashlib.sha256((folder / filename).read_bytes()).hexdigest(),
            **{key: report[key] for key in ("width", "height", "duration_ms")},
        }
        if any(meta.get(key) != value for key, value in expected.items()):
            raise ValueError("The example film and its published script differ.")
        if [p["ms"] for p in meta["gaze"]] != sample_times(report["duration_ms"]):
            raise ValueError("The example gaze times no longer match the two analyses.")
    with Image.open(folder / SHOWCASE["frame.webp"][0]) as poster:
        if poster.size != (report["width"], report["height"]) or poster.format != "WEBP":
            raise ValueError("Unexpected example poster format.")
        poster.load()
    return report
