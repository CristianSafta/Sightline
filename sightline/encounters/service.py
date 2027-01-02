"""Bound each provider separately. A slow network never stalls a local estimate."""

import re
from concurrent.futures import Future, ThreadPoolExecutor, wait
from contextlib import nullcontext
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from threading import Event, RLock
from time import monotonic

from pydantic import Field, field_validator, model_validator

from sightline import gaze
from sightline.astra.connection import Connection
from sightline.contracts import AnalysisError
from sightline.gaze import detector, page
from sightline.jobs import Cancelled, Workers
from sightline.media import movie_bytes
from sightline.storage import Conflict, Store

from .models import Density, GazeMode, LocalModel, Mode, Reading, Record, Shelf, gaze_plan, sample_times
from .repository import Lane, Reports

SECRET = re.compile(r"(?i)sk-[\w.-]{12,}|bearer\s+[a-z0-9._-]{8,}")


class Start(Record):
    media_id: str = Field(pattern="^[0-9a-f]{32}$")
    request_key: str = Field(pattern="^[0-9a-f]{32}$")
    title: str = Field(min_length=1, max_length=80)
    local: bool
    local_model: LocalModel = "gazelle"
    local_every_frame: bool = False
    astra: bool
    consent: bool = False
    astra_mode: Mode = "stills"
    astra_every_frame: bool = False
    astra_density: Density = "standard"
    astra_requests: int = Field(default=1, ge=1, le=2)
    video_consent: bool = False
    shelf: Shelf | None = None
    revision: int | None = Field(default=None, ge=0)

    @field_validator("title")
    @classmethod
    def title_ok(cls, value: str) -> str:
        if SECRET.search(value) or not value.strip() or not value.isprintable():
            raise ValueError("Use a short title without private details.")
        return value.strip()

    @model_validator(mode="after")
    def confirm(self):
        if not self.local and (self.local_every_frame or self.local_model != "gazelle"):
            raise ValueError("Enable local analysis before choosing a local model or frame schedule.")
        if not self.local and not self.astra:
            raise ValueError("Choose at least one model.")
        if self.astra and (not self.consent or self.revision is None):
            raise ValueError("Approve the selected input and OpenAI API usage first.")
        if self.astra_mode == "video" and (not self.astra or not self.video_consent):
            raise ValueError("Approve uploading the entire silent video to OpenAI first.")
        if self.video_consent and self.astra_mode != "video":
            raise ValueError("Video permission is for a video request only.")
        if self.astra_every_frame and self.astra_mode != "video":
            raise ValueError("Astra can request every frame only with native video.")
        if self.astra_density != "standard" and (self.astra_mode != "video" or self.astra_every_frame):
            raise ValueError("Choose a gaze density only for adaptive video.")
        if self.astra_requests > 1 and self.astra_mode != "video":
            raise ValueError("Split requests are for native video only.")
        return self

    @property
    def gaze_mode(self) -> GazeMode | None:
        if self.astra_mode != "video":
            return None
        return "every" if self.astra_every_frame else self.astra_density

    @property
    def lanes(self) -> tuple[Lane, ...]:
        enabled: list[Lane] = []
        if self.local:
            enabled.append("local")
        if self.astra:
            enabled.append("astra")
        return tuple(enabled)


def _local(path, times, progress, digest, *, local_model: LocalModel = "gazelle"):
    from .local import analyze

    return analyze(movie_bytes(path, digest), times, progress, local_model=local_model)


def _astra(path, times, progress, get_key, digest):
    from .cloud import analyze

    return analyze(path, times, progress, get_key, digest)


def _video(path, times, progress, get_key, digest, *, every_frame, density):
    from .native import analyze

    return analyze(path, times, progress, get_key, digest, every_frame=every_frame, density=density)


@dataclass(frozen=True)
class _Task:
    stop: Event
    future: Future[None]


class Pipeline:
    def __init__(self, store: Store, connection: Connection, workers: Workers):
        self.reports = Reports(store)
        self.connection = connection
        self.workers = workers
        self._lock = RLock()
        self._closing = False
        self._active: dict[str, dict[Lane, _Task]] = {}
        self._cloud = ThreadPoolExecutor(max_workers=1, thread_name_prefix="visit-astra")

    def start(self, body: Start) -> str:
        with self._lock:
            if self._closing:
                raise Conflict("Sightline is shutting down.")
            params = (
                body.request_key,
                body.media_id,
                body.title,
                body.lanes,
                body.astra_mode,
                body.local_every_frame,
                body.local_model,
                body.astra_every_frame,
                body.shelf.model_dump_json() if body.shelf else None,
                body.gaze_mode,
            )
            existing = self.reports.lookup(*params)
            if existing:
                return existing
            if body.gaze_mode:
                duration = self.reports.store.media(body.media_id)["duration_ms"]
                planned = len(gaze_plan(duration, body.gaze_mode))
                if planned != body.astra_requests:
                    raise Conflict(
                        f"This setting requires {planned} paid Astra request{'s' if planned > 1 else ''}. "
                        "Refresh and approve the current request count."
                    )
            if len(self._active) >= 4:
                raise Conflict("Four visits are in progress. Wait for a report to finish.")
            if body.local:
                ready = page.available() if body.local_model == "page" else gaze.available()
                if not (ready and detector.ready()):
                    name = "PaGE" if body.local_model == "page" else "Gaze-LLE"
                    raise Conflict(f"Install both {name} and the head detector, or use Astra alone.")
            if body.astra and not self.connection.key(body.revision):
                raise Conflict("Connect OpenAI before starting an Astra analysis.")
            # Admit local work first. If the worker is full, neither a report nor
            # a paid job is created. A busy worker can queue an admitted visit.
            with self.workers.reserve() if body.local else nullcontext() as schedule:
                rid, duration = self.reports.add(*params)
                path = self.reports.store.path(body.media_id)
                tasks: dict[Lane, _Task] = {}
                for lane in body.lanes:
                    stop = Event()
                    work = partial(self._work, rid, lane, path, duration, body, stop)
                    try:
                        if lane == "local":
                            assert schedule is not None
                            future = schedule("visit:" + rid, work)
                        else:
                            future = self._cloud.submit(work)
                    except RuntimeError:
                        # Never submit a paid comparison after a local dispatch failure.
                        for pending in body.lanes:
                            if pending not in tasks:
                                self.reports.finish(
                                    rid, pending, 0, None, "Could not schedule this analysis."
                                )
                        break
                    tasks[lane] = _Task(stop, future)
                if tasks:
                    self._active[rid] = tasks
            return rid

    def _forget(self, rid: str, lane: Lane):
        with self._lock:
            self._active[rid].pop(lane)
            if not self._active[rid]:
                del self._active[rid]

    def cancel(self, rid: str):
        with self._lock:
            self.reports.cancel(rid)
            for lane, task in list(self._active.get(rid, {}).items()):
                task.stop.set()
                if task.future.cancel():
                    # A queued job has no worker to finish it. Running jobs keep
                    # their slots through the provider's cleanup and final write.
                    self.reports.finish(rid, lane, 0, None, None)
                    self._forget(rid, lane)

    def _work(self, rid: str, lane: Lane, path: Path, duration: int, body: Start, stop: Event):
        start = monotonic()
        result: Reading | None = None
        error = None

        def progress(percent: int, stage: str):
            if stop.is_set() or not self.reports.progress(rid, lane, percent, stage):
                raise Cancelled

        def get_key() -> str:
            if stop.is_set():
                raise Cancelled
            key = self.connection.key(body.revision)
            if not key:
                raise AnalysisError("OpenAI was disconnected. Check usage before trying again.")
            return key

        try:
            progress(1, "Preparing the video")
            every_frame = lane == "local" and body.local_every_frame
            times = sample_times(duration, every_frame=every_frame)
            digest = self.reports.store.media(body.media_id)["digest"]
            if lane == "local":
                options = {"local_model": body.local_model} if body.local_model == "page" else {}
                reading = _local(path, times, progress, digest, **options)
            elif body.astra_mode == "video":
                get_key()
                reading = _video(
                    path,
                    times,
                    progress,
                    get_key,
                    digest,
                    every_frame=body.astra_every_frame,
                    density=body.astra_density,
                )
                if reading.video is None:
                    raise AnalysisError("Astra did not confirm any video reads. Check API usage.")
                if reading.video.density != body.gaze_mode or reading.requests != body.astra_requests:
                    raise AnalysisError("The video result does not match the approved sampling plan.")
            else:
                get_key()
                reading = _astra(path, times, progress, get_key, digest)
            result = reading.checked(duration, lane, every_frame=every_frame)
        except Cancelled:
            error = "Analysis stopped."
        except (AnalysisError, Conflict) as exc:
            error = str(exc) if not SECRET.search(str(exc)) else "Could not verify the response."
        except Exception:
            # Do not log third-party exceptions, response text, request bodies or local paths.
            error = (
                "Astra could not finish. Check your API usage before starting again."
                if lane == "astra"
                else "Local analysis stopped. Check the model files and clip."
            )
        finally:
            with self._lock:
                try:
                    elapsed = round((monotonic() - start) * 1000)
                    self.reports.finish(rid, lane, elapsed, result, error)
                finally:
                    self._forget(rid, lane)

    def close(self):
        with self._lock:
            self._closing = True
            for rid in list(self._active):
                self.cancel(rid)
            running = [task.future for tasks in self._active.values() for task in tasks.values()]
        self._cloud.shutdown(wait=True)
        wait(running)
