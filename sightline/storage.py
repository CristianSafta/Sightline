"""Single-machine SQLite store. Each run owns an immutable layout via its study."""

import json
import logging
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from sightline.contracts import Analysis, AnalysisError, Clip, Layout
from sightline.files import assets, restore, stage_removal
from sightline.geometry import zone_polygons
from sightline.media import Movie
from sightline.metrics import report

Method = Literal["astra", "gaze", "manual"]
ACTIVE = ("queued", "running", "cancelling")
SAMPLES = {"scene": "demo", "rotation": "rotation", "subtle": "subtle"}
logger = logging.getLogger(__name__)
MIGRATION = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS media(
    id TEXT PRIMARY KEY, created INTEGER NOT NULL, width INTEGER NOT NULL, height INTEGER NOT NULL,
    duration_ms INTEGER NOT NULL, digest TEXT NOT NULL, byte_size INTEGER NOT NULL, demo INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS pending_files(
    id TEXT PRIMARY KEY, state TEXT NOT NULL CHECK(state IN ('writing','upload','removing'))
);
CREATE TABLE IF NOT EXISTS studies(
    id TEXT PRIMARY KEY, media_id TEXT NOT NULL REFERENCES media(id), created INTEGER NOT NULL,
    title TEXT NOT NULL, layout TEXT NOT NULL, reference TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 0,
    reference_kind TEXT NOT NULL CHECK(reference_kind IN ('scripted','review')),
    first_enqueue_revision INTEGER, cue_review TEXT
);
CREATE TABLE IF NOT EXISTS runs(
    id TEXT PRIMARY KEY, study_id TEXT NOT NULL REFERENCES studies(id) ON DELETE CASCADE, created INTEGER NOT NULL,
    method TEXT NOT NULL CHECK(method IN ('gaze','astra','manual')),
    status TEXT NOT NULL CHECK(status IN ('queued','running','cancelling','cancelled','done','failed')),
    progress INTEGER NOT NULL DEFAULT 0, elapsed_ms INTEGER, error TEXT, result TEXT, bundled INTEGER DEFAULT 0,
    reference_revision_at_enqueue INTEGER, reference_complete_at_enqueue INTEGER
);
CREATE INDEX IF NOT EXISTS by_study ON runs(study_id, created DESC);
CREATE UNIQUE INDEX IF NOT EXISTS unique_active ON runs(study_id, method)
WHERE status IN ('queued','running','cancelling');
CREATE TABLE IF NOT EXISTS photo_reports(
    id TEXT PRIMARY KEY, title TEXT NOT NULL, created INTEGER NOT NULL, report TEXT NOT NULL
);
"""


def uid() -> str:
    return uuid.uuid4().hex


def now() -> int:
    return time.time_ns() // 1_000_000


class Missing(Exception):
    pass


class Conflict(Exception):
    pass


def one(conn: sqlite3.Connection, sql: str, *args) -> dict:
    row = conn.execute(sql, args).fetchone()
    if row is None:
        raise Missing("This item no longer exists.")
    return dict(row)


class Store:
    def __init__(self, home: Path, demo: Path | None = None):
        from sightline.customer_counts import MIGRATION as CUSTOMER_MIGRATION
        from sightline.encounters import repository
        from sightline.inspection.journal import MIGRATION as INSPECTION_MIGRATION
        from sightline.shelf_reports import MIGRATION as REPORTS_MIGRATION

        self.home = home
        self.demo = demo
        self.home.mkdir(parents=True, exist_ok=True)
        with self.connection() as con:
            con.executescript(
                MIGRATION
                + REPORTS_MIGRATION
                + INSPECTION_MIGRATION
                + CUSTOMER_MIGRATION
                + repository.MIGRATION
            )
            # SQLite commits prior transactions before executescript. Keep upgrades
            # atomic. For a pre-upgrade study even deleted attempts are unknowable.
            con.execute("BEGIN IMMEDIATE")
            repository.recover(con)
            study_columns = {r["name"] for r in con.execute("PRAGMA table_info(studies)")}
            if "first_enqueue_revision" not in study_columns:
                con.execute("ALTER TABLE studies ADD COLUMN first_enqueue_revision INTEGER")
                con.execute("UPDATE studies SET first_enqueue_revision=-1")
            if "cue_review" not in study_columns:
                con.execute("ALTER TABLE studies ADD COLUMN cue_review TEXT")
            run_columns = {r["name"] for r in con.execute("PRAGMA table_info(runs)")}
            for column in ("reference_revision_at_enqueue", "reference_complete_at_enqueue"):
                if column not in run_columns:
                    con.execute(f"ALTER TABLE runs ADD COLUMN {column} INTEGER")
            con.execute(
                "UPDATE runs SET status = 'failed', error = 'Server restarted. Check provider usage before retrying.' "
                "WHERE status IN ('running','cancelling','queued')"
            )
            # A live media row means SQLite rolled back an interrupted removal.
            for row in con.execute("SELECT id FROM media WHERE demo=0"):
                restore(self.path(row["id"]))
            con.execute("UPDATE pending_files SET state='upload' WHERE state='writing'")
        self.expire_uploads()

    @contextmanager
    def connection(self, write=False):
        con = sqlite3.connect(self.home / "sightline.sqlite3", timeout=10)
        con.row_factory = sqlite3.Row
        try:
            con.execute("PRAGMA foreign_keys=ON")
            con.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            with con:
                yield con
        finally:
            con.close()

    def path(self, media_id: str) -> Path:
        if media_id in SAMPLES and self.demo is not None:
            folder = self.demo if media_id == "scene" else self.demo / media_id
            return folder / "scene.mp4"
        # Only ids from persisted rows or uid(), never supplied filenames.
        if len(media_id) != 32 or any(c not in "0123456789abcdef" for c in media_id):
            raise Missing("Invalid clip ID.")
        return self.home / f"{media_id}.mp4"

    @contextmanager
    def uploading(self):
        # Record ownership before the encoder writes anything. Do not guess which
        # unregistered files belong to us by scanning a user-selected directory.
        mid = uid()
        with self.connection(write=True) as con:
            if any(p.exists() for pair in assets(self.path(mid)) for p in pair):
                raise Conflict("A clip with that identifier already exists. Please retry.")
            con.execute("INSERT INTO pending_files VALUES (?, 'writing')", (mid,))
        try:
            yield mid
        finally:
            with self.connection(write=True) as con:
                if con.execute(
                    "UPDATE pending_files SET state='upload' WHERE id=? AND state='writing'", (mid,)
                ).rowcount:
                    self._purge(con, mid)

    def add_media(self, media_id: str, movie: Movie, *, demo=False) -> dict:
        with self.connection(write=True) as con:
            con.execute(
                "INSERT INTO media VALUES (?,?,?,?,?,?,?,?)",
                (
                    media_id,
                    now(),
                    movie.width,
                    movie.height,
                    movie.duration_ms,
                    movie.digest,
                    movie.byte_size,
                    demo,
                ),
            )
            con.execute("DELETE FROM pending_files WHERE id=? AND state='writing'", (media_id,))
            return one(con, "SELECT * FROM media WHERE id=?", media_id)

    def _purge(self, con: sqlite3.Connection, mid: str | None = None):
        queue = con.execute(
            "SELECT id, state FROM pending_files WHERE state!='writing' AND (? IS NULL OR id=?) "
            "AND id NOT IN (SELECT id FROM media)",
            (mid, mid),
        ).fetchall()
        for row in queue:
            if row["id"] in SAMPLES:
                continue
            try:
                for original, staged in assets(self.path(row["id"])):
                    (staged if row["state"] == "removing" else original).unlink(missing_ok=True)
            except OSError:
                logger.warning("File cleanup deferred. Sightline will retry automatically.")
                continue
            con.execute("DELETE FROM pending_files WHERE id=?", (row["id"],))

    @contextmanager
    def removing(self):
        """Only unlink after commit. Both names can be restored on rollback."""
        mid = None

        def retire(media_id: str):
            nonlocal mid
            mid = media_id
            con.execute("INSERT INTO pending_files VALUES (?, 'removing')", (mid,))
            con.execute("DELETE FROM media WHERE id=?", (mid,))
            stage_removal(self.path(mid))

        try:
            with self.connection(write=True) as con:
                yield con, retire
        except BaseException:
            if mid:
                restore(self.path(mid))
            raise
        if mid:
            with self.connection(write=True) as con:
                self._purge(con, mid)

    def expire_uploads(self):
        with self.connection(write=True) as con:
            self._purge(con)
            # Abandoned uploads have no linked study. Never age out completed studies.
            old = con.execute(
                "SELECT id FROM media WHERE demo=0 AND created<? AND id NOT IN (SELECT media_id FROM studies) "
                "AND id NOT IN (SELECT media_id FROM encounters)",
                (now() - 3_600_000,),
            ).fetchall()
        for row in old:
            try:
                self.discard(row["id"])
            except (Conflict, PermissionError):
                # The clip was saved or opened since the initial check.
                continue

    def media(self, media_id: str) -> dict:
        with self.connection() as con:
            return one(con, "SELECT * FROM media WHERE id=?", media_id)

    @staticmethod
    def in_use(con: sqlite3.Connection, mid: str) -> bool:
        return (
            con.execute(
                "SELECT 1 FROM media WHERE id=? AND demo=1 UNION ALL "
                "SELECT 1 FROM studies WHERE media_id=? UNION ALL "
                "SELECT 1 FROM encounters WHERE media_id=? LIMIT 1",
                (mid, mid, mid),
            ).fetchone()
            is not None
        )

    def discard(self, media_id: str):
        with self.removing() as (con, retire):
            media = con.execute("SELECT demo FROM media WHERE id=?", (media_id,)).fetchone()
            if not media:
                return
            if self.in_use(con, media_id):
                raise Conflict("That clip is already in the library.")
            retire(media_id)

    def create_study(
        self, media_id: str, title: str, layout: Layout, scripted: list[str] | None = None
    ) -> str:
        sid = SAMPLES.get(media_id, "demo") if scripted is not None else uid()
        with self.connection(write=True) as con:
            media = one(con, "SELECT * FROM media WHERE id=?", media_id)
            clip = Clip(self.path(media_id), media["duration_ms"], layout)
            reference = scripted if scripted is not None else [None] * len(clip.windows())
            if len(reference) != len(clip.windows()):
                raise ValueError("Invalid reference length")
            con.execute(
                "INSERT INTO studies (id,media_id,created,title,layout,reference,revision,reference_kind) "
                "VALUES (?,?,?,?,?,?,0,?)",
                (
                    sid,
                    media_id,
                    now(),
                    title,
                    layout.model_dump_json(),
                    json.dumps(reference),
                    "scripted" if scripted is not None else "review",
                ),
            )
        return sid

    def remove_study(self, sid: str):
        if sid in SAMPLES.values():
            raise Conflict("The built-in study is read-only.")
        with self.removing() as (con, retire):
            study = one(con, "SELECT * FROM studies WHERE id=?", sid)
            if con.execute(
                "SELECT 1 FROM runs WHERE study_id=? AND status IN (?,?,?)", (sid, *ACTIVE)
            ).fetchone():
                raise Conflict("Stop the running analyses before deleting this study.")
            con.execute("DELETE FROM studies WHERE id=?", (sid,))
            mid = study["media_id"]
            if not self.in_use(con, mid):
                retire(mid)

    def catalog(self) -> list[dict]:
        with self.connection() as con:
            studies = {}
            for row in con.execute(
                "SELECT s.id,s.media_id,s.created,s.title,s.reference_kind,m.demo,m.duration_ms,m.width,m.height,s.layout "
                "FROM studies s JOIN media m ON s.media_id=m.id ORDER BY s.created DESC,s.rowid DESC"
            ):
                item = dict(row)
                item["layout"] = json.loads(item["layout"])
                item["runs"] = []
                studies[item["id"]] = item
            # Fetch every run summary in index order in the same read transaction.
            for row in con.execute(
                "SELECT study_id,id,method,status,progress,created,bundled, "
                "CASE WHEN bundled=1 THEN json_extract(result, '$.metadata.source') END AS source, "
                "CASE WHEN method='gaze' THEN json_extract(result, '$.metadata.tracking') END AS tracking "
                "FROM runs ORDER BY study_id,created DESC"
            ):
                run = dict(row)
                studies[run.pop("study_id")]["runs"].append(run)
            return list(studies.values())

    def active_runs(self) -> list[dict]:
        """Use the partial unique_active index without reading historical results."""
        with self.connection() as con:
            return [
                dict(row)
                for row in con.execute(
                    "SELECT id,status,progress FROM runs WHERE status IN ('queued','running','cancelling')"
                )
            ]

    def _study(self, con: sqlite3.Connection, sid: str) -> tuple[dict, Clip]:
        study = one(con, "SELECT * FROM studies WHERE id=?", sid)
        movie = one(con, "SELECT * FROM media WHERE id=?", study["media_id"])
        clip = Clip(
            self.path(movie["id"]),
            movie["duration_ms"],
            Layout.model_validate_json(study["layout"]),
            digest=movie["digest"],
        )
        study.update(
            media=movie, layout=clip.layout.model_dump(), reference=json.loads(study["reference"])
        )
        if study["cue_review"]:
            study["cue_review"] = json.loads(study["cue_review"])
        else:
            del study["cue_review"]
        return study, clip

    def clip(self, sid: str) -> Clip:
        with self.connection() as con:
            return self._study(con, sid)[1]

    def detail(self, sid: str) -> dict:
        with self.connection() as con:
            study, clip = self._study(con, sid)
            runs = []
            for row in con.execute("SELECT * FROM runs WHERE study_id=? ORDER BY created DESC", (sid,)):
                run = dict(row)
                if run["reference_complete_at_enqueue"] is not None:
                    run["reference_complete_at_enqueue"] = bool(run["reference_complete_at_enqueue"])
                if run["result"]:
                    analysis = Analysis.model_validate_json(run["result"])
                    run["result"] = analysis.model_dump()
                    run["metrics"] = report(clip, analysis, study["reference"])
                runs.append(run)
        return dict(study, polygons=zone_polygons(clip.layout), windows=clip.windows(), runs=runs)

    @staticmethod
    def cue_eligible(study, clip):
        if (
            study["reference_kind"] != "review"
            or study["media"]["demo"]
            or (clip.duration_ms, clip.layout.rows, clip.layout.cols) != (20000, 2, 3)
        ):
            raise Conflict("Use a new uploaded 20-second clip with two rows and three columns.")
        if (
            study["revision"] != 0
            or any(study["reference"])
            or study["first_enqueue_revision"] is not None
        ):
            raise Conflict("Import a cue review before saving any labels or starting an analysis.")

    def check_cues(self, sid: str):
        with self.connection() as con:
            self.cue_eligible(*self._study(con, sid))

    def reference(self, sid: str, revision: int, values: list[str | None], *, cues: dict | None = None):
        with self.connection(write=True) as con:
            study, clip = self._study(con, sid)
            if study["reference_kind"] == "scripted":
                raise Conflict("Scripted labels are fixed. Create a copy to record your own.")
            if study["revision"] != revision:
                raise Conflict("Another review changed these labels. Reload before saving.")
            if cues is not None:
                # Recheck under the write lock. A run may have begun after preview.
                self.cue_eligible(study, clip)
            if len(values) != len(clip.windows()) or not set(values) <= {
                None,
                "unknown",
                "off",
                *clip.layout.zones,
            }:
                raise AnalysisError("Labels must match this layout and sample count.")
            con.execute(
                "UPDATE studies SET reference=?, revision=revision+1 WHERE id=?",
                (json.dumps(values), sid),
            )
            if cues is not None:
                con.execute("UPDATE studies SET cue_review=? WHERE id=?", (json.dumps(cues), sid))

    def enqueue(self, sid: str, method: Method) -> str:
        rid = uid()
        with self.connection(write=True) as con:
            study = one(con, "SELECT revision,reference FROM studies WHERE id=?", sid)
            # Keep the first attempt even if cancelled or deleted. Later exports
            # use the latest labels and can tell if review continued after enqueue.
            con.execute(
                "UPDATE studies SET first_enqueue_revision=revision "
                "WHERE id=? AND first_enqueue_revision IS NULL",
                (sid,),
            )
            complete = None not in json.loads(study["reference"])
            try:
                con.execute(
                    "INSERT INTO runs (id,study_id,created,method,status,reference_revision_at_enqueue,"
                    "reference_complete_at_enqueue) VALUES(?,?,?,?,'queued',?,?)",
                    (rid, sid, now(), method, study["revision"], complete),
                )
            except sqlite3.IntegrityError as exc:
                raise Conflict("This estimator is already running for this clip.") from exc
        return rid

    def cancel(self, rid: str):
        with self.connection(write=True) as con:
            row = one(con, "SELECT status FROM runs WHERE id=?", rid)
            if row["status"] in ACTIVE:
                status = "cancelled" if row["status"] == "queued" else "cancelling"
                con.execute("UPDATE runs SET status=? WHERE id=?", (status, rid))

    def delete_run(self, rid: str):
        with self.connection(write=True) as con:
            row = one(con, "SELECT status, bundled FROM runs WHERE id=?", rid)
            if row["bundled"] or row["status"] in ACTIVE:
                raise Conflict("Only finished, user-created runs can be removed.")
            con.execute("DELETE FROM runs WHERE id=?", (rid,))

    def progress(self, rid: str, percent: int) -> bool:
        with self.connection(write=True) as con:
            cur = con.execute(
                "UPDATE runs SET progress=max(progress,?),status='running' WHERE id=? AND status IN ('running','queued')",
                (max(0, min(99, percent)), rid),
            )
            return cur.rowcount == 1

    def finish(
        self,
        rid: str,
        elapsed_ms: int | None,
        *,
        result: Analysis | None = None,
        error: str | None = None,
        bundled: bool = False,
    ):
        with self.connection(write=True) as con:
            row = con.execute("SELECT status FROM runs WHERE id=?", (rid,)).fetchone()
            if not row or row["status"] not in ACTIVE:
                return
            if row["status"] == "cancelling":
                if result and not error:
                    warning = result.metadata.get("cleanup_warning")
                    if isinstance(warning, str):
                        error = warning
                con.execute(
                    "UPDATE runs SET status='cancelled',elapsed_ms=?,error=? WHERE id=?",
                    (elapsed_ms, error, rid),
                )
                return
            con.execute(
                "UPDATE runs SET status=?,progress=?,elapsed_ms=?,error=?,result=?,bundled=? WHERE id=?",
                (
                    "done" if result else "failed",
                    100 if result else 0,
                    elapsed_ms,
                    error,
                    result.model_dump_json() if result else None,
                    bundled,
                    rid,
                ),
            )
