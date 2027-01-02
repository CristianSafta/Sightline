"""Local-only media library, APIs and production UI entry point."""

import asyncio
import json
import logging
import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from typing import Literal
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import Field, StrictBool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from sightline import astra, cue_review, examples, gaze, playback
from sightline.astra import connection, visits
from sightline.contracts import AnalysisError, Layout, Record, Zone
from sightline.customer_counts import make_router as customer_router
from sightline.demo import install_demo
from sightline.encounters import routes as encounter_routes
from sightline.encounters import shopbench
from sightline.encounters.examples import QR_MOVIES, REACH_MOVIES
from sightline.encounters.models import GAZE_RATES, SINGLE_LIMIT
from sightline.encounters.service import Pipeline
from sightline.export import csv_run, export_run
from sightline.files import exclusive_home
from sightline.frames import handoff
from sightline.gaze import detector, page
from sightline.geometry import guide_image
from sightline.inspection.journal import make_router as inspection_router
from sightline.interactions import MEDIA as INTERACTIONS
from sightline.jobs import Workers
from sightline.media import MAX_BYTES, movie_bytes, normalize
from sightline.photos import make_router as photo_router
from sightline.registration import REGISTRATION
from sightline.research import transfer
from sightline.sensitivity import sensitivity
from sightline.shelf_reports import make_router
from sightline.storage import Conflict, Method, Missing, Store

ROOT = Path(__file__).resolve().parents[1]
LOCAL_HOSTS = ["127.0.0.1", "localhost"]


class NewStudy(Record):
    media_id: str = Field(min_length=1, max_length=40)
    title: str = Field(min_length=1, max_length=80)
    layout: Layout


class RunRequest(Record):
    method: Method
    tracker: Literal["flow", "detector"] | None = None
    consent: StrictBool = False
    revision: int | None = Field(default=None, ge=0, strict=True)
    answer: str = Field(default="", max_length=32000)


class Labels(Record):
    revision: int = Field(ge=0)
    values: list[Zone | None] = Field(min_length=1, max_length=90)


def problem(detail: str, code: int):
    return JSONResponse({"detail": detail}, status_code=code)


async def expire(store: Store, stop: asyncio.Event):
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=600)
        except TimeoutError:
            try:
                await asyncio.to_thread(store.expire_uploads)
            except (OSError, sqlite3.Error):
                logging.getLogger(__name__).warning("Upload cleanup failed. Will retry in ten minutes.")


def create_app(
    home: Path | None = None,
    demo: Path | None = ROOT / "demo",
    ui: Path | None = ROOT / "dist",
    *,
    visit_key: str | None = None,
):
    openai = connection.Connection(visit_key)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        directory = home or Path(os.environ.get("SIGHTLINE_HOME") or ROOT / ".local" / "data")
        with exclusive_home(directory):
            store = Store(directory, demo)
            install_demo(store)
            app.state.store = store
            app.state.playback_slots = asyncio.Semaphore(2)
            app.state.workers = Workers(store, openai)
            app.state.encounters = Pipeline(store, openai, app.state.workers)
            stop = asyncio.Event()
            cleanup = asyncio.create_task(expire(store, stop))
            try:
                yield
            finally:
                # Keep the lock until filesystem work and all active runs have stopped.
                stop.set()
                try:
                    await cleanup
                finally:
                    openai.disconnect()
                    try:
                        await asyncio.to_thread(app.state.encounters.close)
                    finally:
                        await asyncio.to_thread(app.state.workers.close)

    app = FastAPI(title="Sightline", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)
    normalizing = Lock()
    packing = Lock()

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        # Allow a link to open the public shell in its own top-level tab, including
        # links followed from a browser extension. No cross-site API reads, embeds
        # or writes. The shell never starts a model from a URL parameter.
        landing = (
            request.method == "GET"
            and request.url.path in {"/", "/index.html"}
            and request.headers.get("sec-fetch-mode") == "navigate"
            and request.headers.get("sec-fetch-dest") == "document"
        )
        if request.headers.get("sec-fetch-site") == "cross-site" and not landing:
            return problem("Local access only.", 403)
        if request.method not in ("GET", "HEAD"):
            origin = request.headers.get("origin")
            if origin and urlparse(origin).netloc != request.headers.get("host"):
                return problem("Use the local app to make changes.", 403)
            if request.headers.get("x-sightline") != "1":
                return problem("Missing application header.", 403)
            length = request.headers.get("content-length")
            max_length = MAX_BYTES + 1024 * 1024 if request.url.path == "/api/uploads" else 128 * 1024
            if request.url.path.startswith(connection.PATH + "/"):
                max_length = 384
            if request.url.path.startswith(visits.PATH + "/"):
                max_length = visits.LIMIT.get(request.url.path.split("/")[-1], 128 * 1024)
                if request.headers.get("content-type", "").split(";")[0] != "application/json":
                    return problem("Expected visit pictures as JSON.", 415)
            if request.url.path in {
                "/api/photos/guide",
                "/api/photos/predict",
                "/api/photos/suggest-head",
            }:
                max_length = 4 * 1024 * 1024
            if request.url.path.endswith(("/reference/cues", "/reference/cues/preview")):
                max_length = 24576
            if not length and request.method in {"PUT", "POST"}:
                return problem("Content length required.", 411)
            if length and (not length.isnumeric() or int(length) > max_length):
                return problem("Request too large.", 413)
        result = await call_next(request)
        if request.url.path.startswith("/api/"):
            result.headers["Cache-Control"] = "private, no-store"
        result.headers["X-Content-Type-Options"] = "nosniff"
        result.headers["Referrer-Policy"] = "no-referrer"
        result.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        result.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; "
            "img-src 'self' blob: data:; media-src 'self' blob:; "
            "style-src 'self' 'unsafe-inline'; worker-src 'self' blob:; "
            "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        return result

    @app.exception_handler(AnalysisError)
    async def failed_analysis(_, exc: AnalysisError):
        return problem(str(exc), 422)

    @app.exception_handler(RequestValidationError)
    async def failed_validation(request: Request, exc: RequestValidationError):
        if request.url.path.startswith(visits.PATH + "/"):
            return problem("Invalid visit analysis request.", 422)
        first = exc.errors()[0]
        return problem(f"{first['loc'][-1]} — {first['msg']}", 422)

    @app.exception_handler(Conflict)
    async def conflict(_, exc: Conflict):
        return problem(str(exc), 409)

    @app.exception_handler(Missing)
    async def missing(_, exc: Missing):
        return problem(str(exc), 404)

    @app.exception_handler(PermissionError)
    async def locked(_, exc: PermissionError):
        return problem("This clip is in use. Close other players and try again.", 409)

    def db() -> Store:
        return app.state.store

    @app.get("/api/health")
    def health():
        return {"application": "sightline", "schema": 1}

    @app.get("/api/pose.wasm")
    def pose_module():
        return FileResponse(ROOT / "spatial" / "sightline_pose.wasm", media_type="application/wasm")

    @app.get("/api/pose-credits.txt")
    def pose_credits():
        return FileResponse(ROOT / "spatial" / "NOTICE.txt", media_type="text/plain")

    @app.get("/api/interactions/{file}")
    def interaction_example(file: str):
        if file not in INTERACTIONS:
            raise Missing("Unknown shelf interaction.")
        path, mime = INTERACTIONS[file]
        return FileResponse(ROOT / path, media_type=mime)

    @app.get("/api/registration/{file}")
    def registration_asset(file: str):
        if file not in REGISTRATION:
            raise Missing("Unknown calibration resource.")
        path, mime = REGISTRATION[file]
        return FileResponse(ROOT / path, media_type=mime)

    @app.get("/api/capabilities")
    def capabilities():
        status = gaze.status()
        connected = bool(openai.key())
        return {
            "photo_study": examples.available(demo),
            **({"shopbench": True} if shopbench.available(demo) else {}),
            "gaze": status["available"],
            "page": page.available(),
            "detector": detector.ready(),
            "device": status["device"],
            "gaze_error": status["error"],
            "astra": connected,
            "visit_astra": connected,
            "encounter_video": True,
            "encounter_shelf": True,
            "astra_every_frame": True,
            "astra_gaze": {"rates": GAZE_RATES, "single_limit": SINGLE_LIMIT},
            "local_every_frame": True,
        }

    @app.get("/api/catalog")
    def catalog():
        return {"studies": db().catalog(), **capabilities()}

    @app.get("/api/runs/active")
    def active_runs():
        return db().active_runs()

    @app.get("/api/photo-study")
    def photo_examples():
        try:
            return examples.photo_study(db())
        except (OSError, ValueError) as exc:
            raise Missing("The bundled photo examples could not be verified.") from exc

    @app.get("/api/photo-study/{sid}/{at}.jpg")
    def photo_example(sid: str, at: int):
        return FileResponse(examples.picture_path(demo, sid, at), media_type="image/jpeg")

    @app.get("/api/visit-study")
    def visit_examples():
        try:
            return examples.visit_study(ROOT, demo)
        except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise Missing("The sample surveys do not match this build.") from exc

    @app.get("/api/visit-study/{at}.jpg")
    def rotated_example(at: int):
        return FileResponse(examples.rotated_picture(demo, at), media_type="image/jpeg")

    @app.get("/api/benchmark")
    def benchmark():
        file = ROOT / "docs" / "gaze-results.json"
        if not file.exists():
            raise Missing("This build does not include benchmark data.")
        return json.loads(file.read_bytes())

    @app.get("/api/transfer")
    def transfer_results():
        try:
            return transfer(ROOT)
        except (FileNotFoundError, ValueError) as exc:
            raise Missing("Moving shopper study unavailable in this build.") from exc

    @app.get("/api/paired")
    def paired():
        file = ROOT / "docs" / "paired-results.json"
        if not file.exists():
            raise Missing("This build does not include the paired study.")
        return json.loads(file.read_bytes())

    @app.get("/api/sensitivity")
    def compare():
        return sensitivity(db())

    @app.get("/api/diagnostics")
    def diagnostics():
        file = ROOT / "docs" / "diagnostics.json"
        if not file.exists():
            raise Missing("No detailed benchmark results in this build.")
        return json.loads(file.read_bytes())

    @app.get("/api/survey-study")
    def survey_study():
        file = ROOT / "docs" / "survey-results.json"
        if not file.exists():
            raise Missing("No survey comparison in this build.")
        return json.loads(file.read_bytes())

    @app.get("/api/rows-study")
    def rows_study():
        file = ROOT / "docs" / "rows-results.json"
        if not file.exists():
            raise Missing("No row comparison in this build.")
        return json.loads(file.read_bytes())

    @app.get("/api/batch-study")
    def batch_study():
        return examples.batch_study(ROOT)

    @app.get("/api/camera-study")
    def camera_study():
        file = ROOT / "docs" / "camera-results.json"
        if not file.exists():
            raise Missing("No retail camera check in this build.")
        return json.loads(file.read_bytes())

    @app.get("/api/comparison-control")
    def comparison_control():
        file = ROOT / "docs" / "comparison-control.json"
        if not file.exists():
            raise Missing("No matched photo comparison in this build.")
        return json.loads(file.read_bytes())

    @app.get("/api/full-comparison")
    def full_comparison():
        file = ROOT / "docs" / "full-comparison.json"
        if not file.exists():
            raise Missing("No extended comparison in this build.")
        return json.loads(file.read_bytes())

    @app.get("/shopbench-stop-{version}.mp4")
    def reach_preview(version: str):
        name = f"shopbench-stop-{version}.mp4"
        if name not in REACH_MOVIES:
            raise Missing("Unknown reach preview.")
        path = ROOT / "demo" / "encounters" / name
        if not path.is_file():
            raise Missing("Reach preview unavailable.")
        return FileResponse(path, media_type="video/mp4")

    @app.get("/qr/{asset}")
    def qr_movie(asset: str):
        if asset not in QR_MOVIES:
            raise Missing("Unknown QR clip.")
        path = ROOT / "demo" / "encounters" / "qr" / asset
        if not path.is_file():
            raise Missing("The QR clip is unavailable in this build.")
        return FileResponse(path, media_type="video/mp4")

    @app.post("/api/uploads", status_code=201)
    def upload(file: UploadFile):
        if not normalizing.acquire(blocking=False):
            raise Conflict("Already preparing a clip. Try again in a moment.")
        try:
            with db().uploading() as mid:
                movie = normalize(file.file, db().path(mid))
                return db().add_media(mid, movie)
        finally:
            normalizing.release()

    @app.delete("/api/uploads/{mid}", status_code=204)
    def discard(mid: str):
        db().discard(mid)

    async def playback_slot():
        # Hold through the final response chunk, including cancellation. A long
        # library page must never load all its movies into memory at once.
        async with app.state.playback_slots:
            yield

    @app.get("/api/media/{mid}/{asset}", dependencies=[Depends(playback_slot)])
    def media(mid: str, asset: str, request: Request):
        digest = db().media(mid)["digest"]
        path = db().path(mid)
        if asset == "video.mp4":
            return playback.replay(request, movie_bytes(path, digest), digest)
        if asset == "frame.webp":
            return playback.poster(movie_bytes(path, digest))
        if asset == "empty.webp" and mid in {"scene", "rotation"} and path.with_name(asset).exists():
            return FileResponse(path.with_name(asset), media_type="image/webp")
        raise Missing("Unknown media asset.")

    @app.post("/api/studies", status_code=201)
    def create(body: NewStudy):
        return {"id": db().create_study(body.media_id, body.title, body.layout)}

    @app.get("/api/studies/{sid}")
    def detail(sid: str):
        return db().detail(sid)

    @app.delete("/api/studies/{sid}", status_code=204)
    def remove(sid: str):
        db().remove_study(sid)

    @app.put("/api/studies/{sid}/reference")
    def reference(sid: str, body: Labels):
        db().reference(sid, body.revision, body.values)
        return db().detail(sid)

    @app.post("/api/studies/{sid}/reference/cues/preview")
    def preview_cues(sid: str, body: cue_review.CueFiles):
        db().check_cues(sid)
        return cue_review.check(body).preview()

    @app.put("/api/studies/{sid}/reference/cues")
    def import_cues(sid: str, body: cue_review.CueSave):
        summary = cue_review.check(body).confirm(body)
        db().reference(sid, body.revision, list(body.values), cues=summary)
        return db().detail(sid)

    @app.get("/api/studies/{sid}/guide.png")
    def guide(sid: str):
        return Response(guide_image(db().clip(sid)), media_type="image/png")

    @app.get("/api/studies/{sid}/frames.zip")
    def frame_package(sid: str):
        if not packing.acquire(blocking=False):
            raise Conflict("Another set of frames is being prepared. Please retry in a moment.")
        try:
            return Response(
                handoff(db().clip(sid)),
                media_type="application/zip",
                headers={"Content-Disposition": 'attachment; filename="sightline-frames.zip"'},
            )
        finally:
            packing.release()

    @app.get("/api/studies/{sid}/prompt")
    def prompt(sid: str):
        return {"prompt": astra.manual_prompt(db().clip(sid))}

    @app.post("/api/studies/{sid}/runs", status_code=202)
    def start(sid: str, body: RunRequest):
        return {"id": app.state.workers.submit(sid, **body.model_dump())}

    @app.post("/api/runs/{rid}/cancel", status_code=204)
    def cancel(rid: str):
        app.state.workers.cancel(rid)

    @app.delete("/api/runs/{rid}", status_code=204)
    def delete_run(rid: str):
        db().delete_run(rid)

    @app.get("/api/studies/{sid}/export/{rid}.{fmt}")
    def export(sid: str, rid: str, fmt: str):
        data = export_run(db().detail(sid), rid)
        if fmt not in {"csv", "json"}:
            raise Missing("Unknown format.")
        text = csv_run(data) if fmt == "csv" else json.dumps(data, indent=2, ensure_ascii=False)
        return Response(
            text,
            media_type="text/csv" if fmt == "csv" else "application/json",
            headers={"Content-Disposition": f'attachment; filename="sightline-{rid[:12]}.{fmt}"'},
        )

    app.include_router(make_router(db))
    app.include_router(customer_router(db))
    app.include_router(connection.make_router(openai))
    app.include_router(visits.make_router(openai))
    app.include_router(encounter_routes.make_router(lambda: app.state.encounters))
    app.include_router(shopbench.make_router(demo))
    app.include_router(inspection_router(db))
    app.include_router(photo_router(db, lambda: app.state.workers))

    if ui and ui.exists():
        app.mount("/", StaticFiles(directory=ui, html=True))
    return app
