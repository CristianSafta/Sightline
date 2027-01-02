"""A bounded, serial worker per local process. Paid requests are never auto-retried."""

import logging
import time
from collections.abc import Callable, Iterator
from concurrent.futures import CancelledError, Future, ThreadPoolExecutor
from contextlib import contextmanager
from functools import partial
from threading import RLock

from sightline import astra, gaze
from sightline.astra.connection import Connection
from sightline.contracts import Analysis, AnalysisError, Clip
from sightline.gaze import detector
from sightline.storage import Conflict, Method, Store

Estimator = Callable[[Clip, Callable[[int], None]], Analysis]
Schedule = Callable[[str, Callable[[], None]], Future[None]]
logger = logging.getLogger(__name__)


class Cancelled(Exception):
    pass


class Workers:
    def __init__(self, store: Store, openai: Connection | None = None):
        self.openai = openai or Connection()
        self.store = store
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="estimate")
        self._futures: dict[str, Future[None]] = {}
        # A finished future can invoke its callback inline during registration or cancel().
        self._lock = RLock()
        self._closing = False
        self._photo_active = False

    def one_shot[T](self, predict: Callable[[], T]) -> T:
        """Run one still on the same worker, without queueing uploads or creating a video run."""
        with self._lock:
            if self._closing:
                raise Conflict("The server is shutting down.")
            if self._futures or self._photo_active:
                raise Conflict("Another analysis is in progress. Wait for it to finish.")
            try:
                future = self.pool.submit(predict)
            except RuntimeError:
                raise Conflict("Could not schedule this photo. Check the server.") from None
            self._photo_active = True
        try:
            return future.result()
        except CancelledError:
            raise Conflict("The server is shutting down.") from None
        finally:
            with self._lock:
                self._photo_active = False

    @contextmanager
    def reserve(self) -> Iterator[Schedule]:
        """Hold one place across the database insert and dispatch on the shared serial worker."""
        with self._lock:
            if self._closing:
                raise Conflict("The server is shutting down.")
            if len(self._futures) + self._photo_active >= 5:
                raise Conflict("The queue is full. Wait for an analysis to finish.")
            yield self._schedule

    def _schedule(self, rid: str, work: Callable[[], None]) -> Future[None]:
        future = self.pool.submit(work)
        self._futures[rid] = future
        future.add_done_callback(lambda _: self._forget(rid))
        return future

    def submit(
        self,
        sid: str,
        method: Method,
        *,
        consent: bool = False,
        revision: int | None = None,
        answer: str = "",
        tracker: str | None = None,
    ) -> str:
        if tracker is not None and (method != "gaze" or tracker not in ("flow", "detector")):
            raise AnalysisError("Select a tracker only for local gaze estimation.")
        clip = self.store.clip(sid)
        if method == "manual":
            data = astra.parse_manual(clip, answer).check(clip)
            rid = self.store.enqueue(sid, method)
            self.store.finish(rid, None, result=data)
            return rid
        if method == "astra":
            if not consent:
                raise AnalysisError("Confirm permission to send the silent clip and guide to OpenAI.")
            approved = self.openai.require_revision(revision)

            def estimate(clip, progress):
                def get_key():
                    progress(1)  # Recheck cancellation at dispatch without lowering progress.
                    return self.openai.key(approved)

                self.openai.key(approved)  # Reject disconnected jobs before doing expensive work.
                return astra.analyze(clip, progress, get_key=get_key)
        else:
            status = gaze.status()
            if not status["available"]:
                raise Conflict(status["error"] or "Install the local model before starting an analysis.")
            if tracker == "detector" and not detector.ready():
                raise Conflict("Install the local head detector before choosing this tracker.")
            estimate = gaze.analyze_detection if tracker == "detector" else gaze.analyze
        with self.reserve() as schedule:
            rid = self.store.enqueue(sid, method)
            try:
                schedule(rid, partial(self._work, rid, clip, estimate))
            except Exception as exc:
                message = "Could not schedule this analysis. Check the server before retrying."
                self.store.finish(rid, None, error=message)
                raise Conflict(message) from exc
            return rid

    def _forget(self, rid: str):
        with self._lock:
            del self._futures[rid]

    def cancel(self, rid: str):
        with self._lock:
            # Persist cancellation first. If the worker just claimed the job, its
            # next progress check stops it and the slot stays held through cleanup.
            self.store.cancel(rid)
            future = self._futures.get(rid)
            if future is not None:
                future.cancel()

    def _work(self, rid: str, clip: Clip, estimate: Estimator):
        start = time.monotonic()
        error = None
        result = None

        def progress(percent: int):
            if not self.store.progress(rid, int(percent)):
                raise Cancelled

        try:
            progress(1)
            result = estimate(clip, progress).check(clip)
        except Cancelled:
            pass
        except AnalysisError as exc:
            error = str(exc)
        except Exception as exc:
            logger.error("Run %s stopped with %s", rid, type(exc).__name__)
            error = "Analysis failed. Check the clip and model setup before retrying."
        finally:
            self.store.finish(rid, round((time.monotonic() - start) * 1000), result=result, error=error)

    def close(self):
        with self._lock:
            self._closing = True
        # The worker and shutdown callbacks must be able to take the registry lock.
        self.pool.shutdown(wait=True, cancel_futures=True)
