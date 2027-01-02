"""Exercise the four public videos through the real upload, Gaze-LLE and SQLite paths offline."""

from __future__ import annotations

import argparse
import hashlib
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi.testclient import TestClient

from sightline.__main__ import auto_device
from sightline.app import create_app
from sightline.encounters.examples import Film, load_study
from sightline.encounters.models import TICKS, sample_times
from sightline.encounters.routes import PATH


def require(ok: bool, message: str) -> None:
    if not ok:
        raise SystemExit(message)


def session(home: Path) -> TestClient:
    # No listener, user database or configured cloud connection.
    return TestClient(
        create_app(home, demo=None, ui=None),
        base_url="http://127.0.0.1",
        headers={"x-sightline": "1"},
    )


def upload(client: TestClient, case: str, film: Film) -> tuple[str, bool]:
    asset = "video.mp4" if case == "A" else case.lower() + ".mp4"
    source = client.get(f"{PATH}/example/{asset}").raise_for_status().content
    require(hashlib.sha256(source).hexdigest() == film.sha256, f"Wrong source for {case}.")
    data = client.post("/api/uploads", files={"file": ("visit.mp4", source)}).raise_for_status().json()
    mid = data["id"]
    video = client.get(f"/api/media/{mid}/video.mp4").raise_for_status().content
    digest = hashlib.sha256(video).hexdigest()
    require(digest == client.app.state.store.media(mid)["digest"], "The stored digest changed.")
    return mid, digest == film.normalized_sha256


def run(client: TestClient, case: str, mid: str) -> dict:
    body = dict(request_key=uuid4().hex, media_id=mid, title=f"Film {case}", local=True, astra=False)
    rid = client.post(PATH, json=body).raise_for_status().json()["id"]
    again = client.post(PATH, json=body).raise_for_status().json()["id"]
    require(again == rid, "A repeated start created another report.")
    end = time.monotonic() + 240
    while time.monotonic() < end:
        report = client.get(f"{PATH}/{rid}").raise_for_status().json()
        require(set(report["lanes"]) == {"local"} and not report["approved"], "Unexpected cloud job.")
        lane = report["lanes"]["local"]
        if lane["status"] == "done":
            result = lane["result"]
            require(result["model"] == "Gaze-LLE" and lane["event_count"] is None, "Wrong model.")
            times = [s["ms"] for s in result["gaze"]]
            require(times == sample_times(report["duration_ms"]), "Missing or mistimed samples.")
            return report
        require(lane["status"] in {"queued", "running"}, f"Local analysis failed for {case}.")
        time.sleep(0.2)
    raise SystemExit(f"Local analysis timed out for {case}.")


def check_history(home: Path, reports: list[dict]) -> None:
    with session(home) as client:
        history = client.get(PATH).raise_for_status().json()
        require(history["total"] == len(reports), "Wrong report count after restart.")
        for saved in reports:
            url = PATH + "/" + saved["id"]
            actual = client.get(url).raise_for_status().json()
            require(actual == saved, "A saved result changed across restarts.")
            media = f"/api/media/{actual['media_id']}/video.mp4"
            require(client.get(media, headers={"Range": "bytes=0-3"}).status_code == 206, "Lost video.")
            client.delete(url).raise_for_status()
            require(client.get(media).status_code == 404, "Unreferenced recording still accessible.")
        require(client.get(PATH).raise_for_status().json()["total"] == 0, "Cleanup left reports.")
    print(f"Restored, replayed and deleted {len(reports)} reports in a temporary library.")


def verify(home: Path, *, media_only: bool, require_match: bool) -> None:
    study = load_study(verify_media=True)
    reports = []
    same = True
    with session(home) as client:
        require(client.get(PATH).raise_for_status().json()["total"] == 0, "Expected an empty library.")
        if not media_only:
            ready = client.get("/api/catalog").raise_for_status().json()
            require(ready["gaze"] and ready["detector"], "Install both models or use --media-only.")
        for case in sorted(study.films):
            film = study.films[case]
            mid, exact = upload(client, case, film)
            same &= exact
            message = f"{case} · model input {'identical' if exact else 'differs'}"
            if media_only:
                client.delete(f"/api/uploads/{mid}").raise_for_status()
            else:
                report = run(client, case, mid)
                reports.append(report)
                lane = report["lanes"]["local"]
                result = lane["result"]
                reference = film.local.model_dump(mode="json")["gaze"]
                # Include abstentions and head boxes. Matching the total alone could hide drift.
                equal = sum(a == b for a, b in zip(reference, result["gaze"], strict=True))
                same &= equal == TICKS
                message += (
                    f" · {lane['mapped']}/{TICKS} mapped · {equal}/{TICKS} identical samples"
                    f" · {result['device']}"
                )
            print(message, flush=True)
    if reports:
        check_history(home, reports)
    if not same:
        message = "The reference differs. Compare video encoders, model versions and inference devices."
        require(not require_match, message)
        print(message)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--media-only", action="store_true", help="Check the uploads without model files."
    )
    parser.add_argument(
        "--require-match", action="store_true", help="Fail on any digest or sample drift."
    )
    args = parser.parse_args()
    if not args.media_only:
        auto_device()
    with TemporaryDirectory(prefix="sightline-check-") as folder:
        verify(Path(folder), media_only=args.media_only, require_match=args.require_match)


if __name__ == "__main__":
    main()
