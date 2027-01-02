"""A report owns two independent results and shares its movie with explicit re-runs."""

import json
import sqlite3
from typing import TYPE_CHECKING, Literal

from sightline.storage import Conflict, now, one, uid

from .models import GazeMode, LocalModel, Mode, Reading

if TYPE_CHECKING:
    from sightline.storage import Store

Lane = Literal["local", "astra"]
ACTIVE = ("queued", "running", "cancelling")
MIGRATION = """
CREATE TABLE IF NOT EXISTS encounters(
    id TEXT PRIMARY KEY,
    media_id TEXT NOT NULL REFERENCES media(id),
    created INTEGER NOT NULL,
    title TEXT NOT NULL,
    request_key TEXT NOT NULL UNIQUE,
    approved INTEGER NOT NULL CHECK(approved IN (0,1)),
    shelf TEXT CHECK(shelf IS NULL OR json_valid(shelf)),
    local_every_frame INTEGER NOT NULL DEFAULT 0 CHECK(local_every_frame IN (0,1)),
    local_model TEXT NOT NULL DEFAULT 'gazelle' CHECK(local_model IN ('gazelle','page')),
    astra_every_frame INTEGER NOT NULL DEFAULT 0 CHECK(astra_every_frame IN (0,1)),
    astra_density TEXT CHECK(astra_density IN ('standard','detailed','high','every')),
    astra_mode TEXT NOT NULL DEFAULT 'stills' CHECK(astra_mode IN ('stills','video'))
);
CREATE INDEX IF NOT EXISTS encounter_order ON encounters(created DESC, id DESC);
CREATE INDEX IF NOT EXISTS encounter_movie ON encounters(media_id);
CREATE TABLE IF NOT EXISTS retired_encounter_requests(
    request_key TEXT PRIMARY KEY,
    media_id TEXT NOT NULL REFERENCES media(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS retired_encounter_movie ON retired_encounter_requests(media_id);
CREATE TABLE IF NOT EXISTS encounter_results(
    encounter_id TEXT NOT NULL REFERENCES encounters(id) ON DELETE CASCADE,
    lane TEXT NOT NULL CHECK(lane IN ('local','astra')),
    status TEXT NOT NULL CHECK(status IN ('queued','running','cancelling','cancelled','done','failed')),
    progress INTEGER NOT NULL DEFAULT 0 CHECK(progress BETWEEN 0 AND 100),
    stage TEXT NOT NULL DEFAULT 'Waiting to start',
    elapsed_ms INTEGER,
    error TEXT,
    result TEXT CHECK(result IS NULL OR json_valid(result)),
    PRIMARY KEY(encounter_id, lane)
);
"""

SUMMARY = """
SELECT e.id, e.created, e.media_id, e.title, e.approved, e.astra_mode, e.local_every_frame, e.local_model,
       e.astra_every_frame, e.astra_density, e.shelf, m.duration_ms, m.width, m.height
FROM encounters e JOIN media m ON m.id=e.media_id
"""
RESULT_COLUMNS = """
lane, status, progress, stage, elapsed_ms, error,
CASE WHEN json_type(result,'$.events')='array' THEN json_array_length(result, '$.events') END AS event_count,
json_array_length(result, '$.gaze') AS gaze_count,
json_extract(result, '$.video.verified_requests') < json_extract(result, '$.requests') AS incomplete_video,
(SELECT count(*) FROM json_each(result,'$.gaze') WHERE value->>'state'='target') AS mapped
"""


def recover(con: sqlite3.Connection):
    """An interrupted paid request is never scheduled again at startup."""
    columns = {r[1] for r in con.execute("PRAGMA table_info(encounters)")}
    if "shelf" not in columns:
        con.execute(
            "ALTER TABLE encounters ADD COLUMN shelf TEXT CHECK(shelf IS NULL OR json_valid(shelf))"
        )
    if "local_model" not in columns:
        con.execute(
            "ALTER TABLE encounters ADD COLUMN local_model TEXT NOT NULL DEFAULT 'gazelle' "
            "CHECK(local_model IN ('gazelle','page'))"
        )
    if "local_every_frame" not in columns:
        con.execute(
            "ALTER TABLE encounters ADD COLUMN local_every_frame INTEGER NOT NULL DEFAULT 0 "
            "CHECK(local_every_frame IN (0,1))"
        )
    if "astra_every_frame" not in columns:
        con.execute(
            "ALTER TABLE encounters ADD COLUMN astra_every_frame INTEGER NOT NULL DEFAULT 0 "
            "CHECK(astra_every_frame IN (0,1))"
        )
    if "astra_density" not in columns:
        con.execute(
            "ALTER TABLE encounters ADD COLUMN astra_density TEXT "
            "CHECK(astra_density IN ('standard','detailed','high','every'))"
        )
    if "astra_mode" not in columns:
        con.execute(
            "ALTER TABLE encounters ADD COLUMN astra_mode TEXT NOT NULL DEFAULT 'stills' "
            "CHECK(astra_mode IN ('stills','video'))"
        )
    con.execute(
        "UPDATE encounter_results SET status='failed', stage='Interrupted', error=CASE "
        "WHEN lane='astra' AND encounter_id IN (SELECT id FROM encounters WHERE astra_mode='video') "
        "THEN 'Interrupted. Check API usage. Remote deletion unconfirmed. Uploads request one-hour expiry.' "
        "WHEN lane='astra' THEN 'Server restarted. Check API usage before starting a new report.' "
        "ELSE 'Server restarted before the local model finished.' END "
        "WHERE status IN (?,?,?)",
        ACTIVE,
    )


def _serialize(con: sqlite3.Connection, items: list[dict], *, detail: bool = False) -> list[dict]:
    if not items:
        return []
    reports = {}
    for item in items:
        shelf = item.pop("shelf")
        if detail and shelf is not None:
            item["shelf"] = json.loads(shelf)
        reports[item["id"]] = dict(
            item,
            approved=bool(item["approved"]),
            astra_every_frame=bool(item["astra_every_frame"]),
            local_every_frame=bool(item["local_every_frame"]),
            lanes={},
        )
    columns = RESULT_COLUMNS + (", result" if detail else "")
    placeholders = ",".join("?" for _ in reports)
    for row in con.execute(
        f"SELECT encounter_id,{columns} FROM encounter_results WHERE encounter_id IN ({placeholders})",
        tuple(reports),
    ):
        part = dict(row)
        part["incomplete_video"] = bool(part["incomplete_video"])
        lanes = reports[part.pop("encounter_id")]["lanes"]
        if detail and part["result"] is not None:
            part["result"] = json.loads(part["result"])
        lanes[part.pop("lane")] = part
    return list(reports.values())


class Reports:
    def __init__(self, store: "Store"):
        self.store = store

    def lookup(
        self,
        request_key: str,
        mid: str,
        title: str,
        lanes: tuple[Lane, ...],
        mode: Mode = "stills",
        local_every_frame: bool = False,
        local_model: LocalModel = "gazelle",
        astra_every_frame: bool = False,
        shelf: str | None = None,
        astra_density: GazeMode | None = None,
    ) -> str | None:
        with self.store.connection() as con:
            row = con.execute("SELECT * FROM encounters WHERE request_key=?", (request_key,)).fetchone()
            if not row:
                if con.execute(
                    "SELECT 1 FROM retired_encounter_requests WHERE request_key=?", (request_key,)
                ).fetchone():
                    raise Conflict(
                        "That report was deleted. Start a new analysis to run this clip again."
                    )
                return None
            matched = {
                s[0]
                for s in con.execute(
                    "SELECT lane FROM encounter_results WHERE encounter_id=?", (row["id"],)
                )
            }
            if (
                row["media_id"] != mid
                or row["title"] != title
                or matched != set(lanes)
                or row["astra_mode"] != mode
                or bool(row["astra_every_frame"]) != astra_every_frame
                or row["astra_density"] != astra_density
                or bool(row["local_every_frame"]) != local_every_frame
                or row["local_model"] != local_model
                or (row["shelf"] or "null") != (shelf or "null")
            ):
                raise Conflict("This request belongs to a different report. Reload History.")
            return row["id"]

    def add(
        self,
        request_key: str,
        mid: str,
        title: str,
        lanes: tuple[Lane, ...],
        mode: Mode = "stills",
        local_every_frame: bool = False,
        local_model: LocalModel = "gazelle",
        astra_every_frame: bool = False,
        shelf: str | None = None,
        astra_density: GazeMode | None = None,
    ) -> tuple[str, int]:
        rid = uid()
        with self.store.connection(write=True) as con:
            if con.execute(
                "SELECT 1 FROM retired_encounter_requests WHERE request_key=?", (request_key,)
            ).fetchone():
                raise Conflict("That report was deleted. Start a new analysis to run this clip again.")
            movie = one(con, "SELECT * FROM media WHERE id=?", mid)
            if not self.store.path(mid).is_file():
                raise Conflict("This video is no longer available. Choose it again.")
            con.execute(
                "INSERT INTO encounters (id,media_id,created,title,request_key,approved,astra_mode,"
                "local_every_frame,local_model,astra_every_frame,shelf,astra_density) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    rid,
                    mid,
                    now(),
                    title,
                    request_key,
                    int("astra" in lanes),
                    mode,
                    int(local_every_frame),
                    local_model,
                    int(astra_every_frame),
                    # SQL NULL identifies pre-upgrade records. JSON null is an explicit opt-out.
                    shelf or "null",
                    astra_density,
                ),
            )
            con.executemany(
                "INSERT INTO encounter_results (encounter_id,lane,status) VALUES (?,?,'queued')",
                [(rid, lane) for lane in lanes],
            )
        return rid, movie["duration_ms"]

    def detail(self, rid: str) -> dict:
        with self.store.connection() as con:
            return _serialize(con, [one(con, SUMMARY + " WHERE e.id=?", rid)], detail=True)[0]

    def history(self, offset: int = 0, limit: int = 24, search: str = "") -> dict:
        where = " WHERE instr(lower(e.title),lower(?))>0"
        with self.store.connection() as con:
            count = con.execute("SELECT COUNT(*) FROM encounters e" + where, (search,)).fetchone()[0]
            items = [
                dict(row)
                for row in con.execute(
                    SUMMARY + where + " ORDER BY e.created DESC,e.id DESC LIMIT ? OFFSET ?",
                    (search, limit, offset),
                )
            ]
            return {"items": _serialize(con, items), "total": count}

    def progress(self, rid: str, lane: Lane, percent: int, stage: str) -> bool:
        with self.store.connection(write=True) as con:
            cursor = con.execute(
                "UPDATE encounter_results SET status='running', progress=max(progress,?), stage=? "
                "WHERE encounter_id=? AND lane=? AND status IN ('queued','running')",
                (max(0, min(99, int(percent))), stage[:128], rid, lane),
            )
            return cursor.rowcount == 1

    def finish(self, rid: str, lane: Lane, elapsed: int, result: Reading | None, error: str | None):
        with self.store.connection(write=True) as con:
            row = one(
                con, "SELECT status FROM encounter_results WHERE encounter_id=? AND lane=?", rid, lane
            )
            if row["status"] not in ACTIVE:
                return
            if row["status"] == "cancelling":
                # Cancellation cannot recall an in-flight upload. Preserve any cleanup warning.
                warning = error if error and "expiry" in error else None
                if result and result.video and not result.video.remote_deleted:
                    warning = "Remote file deletion was unconfirmed. A one-hour expiry was requested."
                state, stage, result, error = "cancelled", "Stopped", None, warning
            elif result is not None:
                state, stage = "done", "Complete"
            else:
                state, stage = "failed", "Could not finish"
            con.execute(
                "UPDATE encounter_results SET status=?, stage=?, elapsed_ms=?, result=?, error=?, "
                "progress=CASE WHEN ?='done' THEN 100 ELSE progress END WHERE encounter_id=? AND lane=?",
                (
                    state,
                    stage,
                    elapsed,
                    result.model_dump_json() if result else None,
                    error,
                    state,
                    rid,
                    lane,
                ),
            )

    def cancel(self, rid: str):
        with self.store.connection(write=True) as con:
            one(con, "SELECT id FROM encounters WHERE id=?", rid)
            con.execute(
                "UPDATE encounter_results SET status='cancelling', stage='Stopping' "
                "WHERE encounter_id=? AND status IN ('queued','running')",
                (rid,),
            )

    def remove(self, rid: str):
        with self.store.removing() as (con, retire):
            mid = one(con, "SELECT media_id FROM encounters WHERE id=?", rid)["media_id"]
            if con.execute(
                "SELECT 1 FROM encounter_results WHERE encounter_id=? AND status IN (?,?,?)",
                (rid, *ACTIVE),
            ).fetchone():
                raise Conflict("Stop analysis and wait for both models before deleting the report.")
            # A delayed POST must not bill again if another report still owns this movie.
            # The opaque key expires with the movie, without keeping a title or results.
            con.execute(
                "INSERT INTO retired_encounter_requests (request_key,media_id) "
                "SELECT request_key,media_id FROM encounters WHERE id=?",
                (rid,),
            )
            con.execute("DELETE FROM encounters WHERE id=?", (rid,))
            if not self.store.in_use(con, mid):
                retire(mid)
