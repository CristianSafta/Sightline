"""Local shelf totals. A saved report has no links back to its source studies."""

import hashlib
import json
import sqlite3
import unicodedata
from collections.abc import Callable
from itertools import combinations
from typing import Annotated

from fastapi import APIRouter, Response
from pydantic import UUID4, Field, StringConstraints, model_validator

from sightline.contracts import Analysis, Clip, Layout, Record
from sightline.metrics import report
from sightline.storage import Conflict, Store, now, one, uid

MIGRATION = """
CREATE TABLE IF NOT EXISTS shelf_reports(
    id TEXT PRIMARY KEY, title TEXT NOT NULL, created INTEGER NOT NULL, report TEXT NOT NULL
);
"""

Identifier = Annotated[str, StringConstraints(min_length=1, max_length=40)]


class Selection(Record):
    runs: list[Identifier] = Field(min_length=1, max_length=100)


class Save(Selection):
    title: str = Field(min_length=1, max_length=80)
    save_id: UUID4 | None = None
    reviewed: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")

    @model_validator(mode="after")
    def require_both(self):
        # Older local API clients can still request a fresh snapshot each time.
        if (self.save_id is None) != (self.reviewed is None):
            raise ValueError("Supply the report preview and save ID together.")
        return self


def _revision(runs: list[str], report: dict) -> str:
    """Compare exactly what was reviewed, without retaining a link to the clips."""
    encoded = json.dumps([runs, report], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


_COLUMNS = """
       r.id, r.created, r.method, r.bundled, r.status, s.title, s.layout,
       m.id AS media_id, m.duration_ms, m.digest, m.width, m.height,
       m.digest IN (SELECT digest FROM media WHERE demo=1) AS synthetic
FROM runs r JOIN studies s ON r.study_id=s.id JOIN media m ON s.media_id=m.id
"""
_RUN = "SELECT r.result, s.reference, " + _COLUMNS
# Omit other shoppers' observations and review labels when listing possible matches.
_OPTION = "SELECT json_remove(r.result, '$.observations') AS result, " + _COLUMNS

# Match estimator settings, never per-clip evidence, timing, usage or cleanup status.
_SETTINGS = (
    "sample_ms",
    "minimum_score",
    "score_definition",
    "backbone_sha256",
    "decoder_sha256",
    "detector_sha256",
    "detector_device",
    "detector_backend",
    "minimum_detection",
    "device",
    "backend",
    "resolved_model",
    "settings",
)


def _label(name: str) -> str:
    return unicodedata.normalize("NFC", " ".join(name.split()).casefold())


class _Run:
    def __init__(self, row: dict):
        if row["status"] != "done" or not row["result"]:
            raise Conflict("Choose a completed analysis for each clip.")
        self.row = row
        self.option = {k: row[k] for k in ("id", "title", "created", "duration_ms")}
        self.digest = row["digest"]
        self.synthetic = bool(row["synthetic"])
        self.size = row["width"], row["height"]
        self.layout = Layout.model_validate_json(row["layout"])
        self.result = json.loads(row["result"])
        meta = self.result.get("metadata", {})
        self.method = self.source = row["method"]
        if (
            self.source == "manual"
            and row["bundled"]
            and meta.get("source") in ("codex_frame_review", "codex_video_review")
        ):
            self.source = "codex"
        self.profile = (
            self.source,
            self.result["model"],
            self.result["version"],
            tuple(meta.get(key) for key in _SETTINGS),
            self.layout.rows,
            self.layout.cols,
            self.layout.corners,
            {zone: _label(name) for zone, name in self.layout.names.items()},
        )

    def matches(self, other: "_Run") -> bool:
        if self.synthetic or other.synthetic or self.profile != other.profile:
            return False
        # Normalization rounds dimensions down to even pixels. Allow one such step.
        w, h = self.size
        x, y = other.size
        return abs(w * y - x * h) <= 2 * max(w, h, x, y)


def _summary(store: Store, runs: list[_Run]) -> dict:
    first = runs[0]
    if len({run.digest for run in runs}) != len(runs):
        raise Conflict("Choose only one analysis per distinct clip.")
    # Aspect tolerance is not transitive. Check every pair so ordering cannot change eligibility.
    if any(not a.matches(b) for a, b in combinations(runs, 2)):
        raise Conflict("Use the same shelf grid, framing and analysis settings on non-demo clips.")

    layout = first.layout
    zones = [
        {
            "id": z,
            "name": layout.names.get(z, ""),
            "duration_ms": 0,
            "clips": 0,
            "scored_ms": 0,
        }
        for z in layout.zones
    ]
    totals = dict.fromkeys(
        (
            "windows",
            "duration_ms",
            "on_shelf_ms",
            "off_ms",
            "unknown_ms",
            "scorable_ms",
            "unscored_shelf_ms",
            "scored",
            "answered",
            "correct",
        ),
        0,
    )
    for run in runs:
        clip = Clip(store.path(run.row["media_id"]), run.row["duration_ms"], run.layout)
        result = Analysis.model_validate(run.result)
        stats = report(clip, result, json.loads(run.row["reference"]))
        durations = stats["durations"]
        totals["windows"] += len(result.observations)
        totals["duration_ms"] += clip.duration_ms
        totals["off_ms"] += durations["off"]
        totals["unknown_ms"] += durations["unknown"]
        for key in ("on_shelf_ms", "scorable_ms", "scored", "answered", "correct"):
            totals[key] += stats[key]
        for zone in zones:
            elapsed = durations[zone["id"]]
            zone["duration_ms"] += elapsed
            zone["clips"] += elapsed > 0
            measured = stats["predicted_ms"][zone["id"]]
            zone["scored_ms"] += measured
            totals["unscored_shelf_ms"] += elapsed - measured

    return {
        "schema_version": 1,
        "source": first.source,
        "model": first.result["model"],
        "version": first.result["version"],
        "synthetic": first.synthetic,
        "rows": layout.rows,
        "cols": layout.cols,
        "clips": len(runs),
        "zones": zones,
        **totals,
    }


def packet(store: Store, sid: str, rid: str) -> dict:
    """Describe one run and offer the newest compatible result for each other clip."""
    with store.connection() as con:
        first = _Run(one(con, _RUN + " WHERE r.id=? AND r.study_id=?", rid, sid))
        data = {"report": _summary(store, [first]), "options": [], "duplicate_count": 0}
        if first.synthetic:
            return data
        seen = {first.digest}
        rows = con.execute(
            _OPTION + " WHERE r.method=? AND r.id!=? AND r.status='done' AND r.result IS NOT NULL "
            "ORDER BY r.created DESC, r.rowid DESC",
            (first.method, rid),
        )
        for row in rows:
            other = _Run(dict(row))
            if not first.matches(other):
                continue
            if other.digest in seen:
                data["duplicate_count"] += 1
                continue
            seen.add(other.digest)
            data["options"].append(other.option)
        return data


def _selected(store: Store, con: sqlite3.Connection, body: Selection) -> dict:
    return _summary(store, [_Run(one(con, _RUN + " WHERE r.id=?", rid)) for rid in body.runs])


def _saved(row: dict) -> dict:
    return dict(row, report=json.loads(row["report"]))


def make_router(db: Callable[[], Store]) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.get("/studies/{sid}/summary/{rid}")
    def summary(sid: Identifier, rid: Identifier, response: Response):
        data = packet(db(), sid, rid)
        response.headers["X-Sightline-Preview"] = _revision([rid], data["report"])
        return data

    @router.post("/reports/preview")
    def preview(body: Selection, response: Response):
        store = db()
        with store.connection() as con:
            result = _selected(store, con, body)
        response.headers["X-Sightline-Preview"] = _revision(body.runs, result)
        return result

    @router.post("/reports", status_code=201)
    def save(body: Save):
        store = db()
        key = body.save_id.hex if body.save_id else uid()
        with store.connection(write=True) as con:
            # Resolve a lost acknowledgement before reading mutable labels.
            # A committed snapshot may even have outlived its source clips.
            if body.save_id:
                row = con.execute("SELECT * FROM shelf_reports WHERE id=?", (key,)).fetchone()
                if row:
                    previous = _saved(dict(row))
                    if (
                        previous["title"] != body.title
                        or _revision(body.runs, previous["report"]) != body.reviewed
                    ):
                        raise Conflict(
                            "A different report already uses this save ID. Check the Library."
                        )
                    return previous
            result = _selected(store, con, body)
            if body.reviewed and _revision(body.runs, result) != body.reviewed:
                raise Conflict(
                    "The report changed since your preview. Refresh the totals before saving."
                )
            created = now()
            con.execute(
                "INSERT INTO shelf_reports(id,title,created,report) VALUES (?,?,?,?)",
                (key, body.title, created, json.dumps(result, separators=(",", ":"))),
            )
            return {"id": key, "title": body.title, "created": created, "report": result}

    @router.get("/reports")
    def saved():
        with db().connection() as con:
            rows = con.execute("SELECT * FROM shelf_reports ORDER BY created DESC, rowid DESC")
            return [_saved(dict(row)) for row in rows]

    @router.get("/reports/{id}")
    def retrieve(id: Identifier):
        with db().connection() as con:
            return _saved(one(con, "SELECT * FROM shelf_reports WHERE id=?", id))

    @router.delete("/reports/{id}", status_code=204)
    def remove(id: Identifier):
        with db().connection(write=True) as con:
            one(con, "SELECT id FROM shelf_reports WHERE id=?", id)
            con.execute("DELETE FROM shelf_reports WHERE id=?", (id,))

    return router
