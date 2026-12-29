"""Drive the local app in a disposable library using only the included synthetic film.

Loads real installed weights. No API key, live service, or user recordings.
Run after model setup with the dev dependency group available.
"""

import base64
import json
import os
import tempfile
import time
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import av
import cv2
from fastapi.testclient import TestClient

from sightline.app import ROOT, create_app


def run_video(client, tracker, path):
    rid = (
        client.post(path + "/runs", json={"method": "gaze", "tracker": tracker})
        .raise_for_status()
        .json()["id"]
    )
    deadline = time.monotonic() + 600
    last = -1
    while time.monotonic() < deadline:
        study = client.get(path).raise_for_status().json()
        row = next(r for r in study["runs"] if r["id"] == rid)
        if row["status"] == "done":
            break
        if row["status"] not in ("running", "queued"):
            raise RuntimeError(row["error"] or row["status"])
        if row["progress"] // 10 != last:
            last = row["progress"] // 10
            print(tracker, row["progress"], flush=True)
        time.sleep(0.2)
    else:
        raise TimeoutError("Analysis did not complete within ten minutes.")
    meta = row["result"]["metadata"]
    metrics = row["metrics"]
    assert len(row["result"]["observations"]) == 40 and metrics["scored"] == 31
    assert sum(metrics["durations"].values()) == study["media"]["duration_ms"]
    assert meta["tracking"] == tracker
    for suffix in ("csv", "json"):
        assert client.get(path + "/export/" + rid + "." + suffix).raise_for_status().content
    fields = ("scored", "answered", "correct", "on_shelf_ms", "dwell_delta_ms", "false_shelf")
    return rid, {
        "elapsed_ms": row["elapsed_ms"],
        "tracked": meta["tracked_samples"],
        "device": meta["device"],
        "backend": meta["backend"],
        "version": row["result"]["version"],
        **{k: metrics[k] for k in fields},
    }


def verify(client, home):
    catalog = client.get("/api/catalog").raise_for_status().json()
    assert not catalog["astra"]
    if not (catalog["gaze"] and catalog["detector"]):
        raise RuntimeError("Install Gaze-LLE and --detector before this check.")
    source = client.get("/api/studies/demo").raise_for_status().json()
    layout = source["layout"]
    movie = ROOT / "demo" / "scene.mp4"
    start = time.monotonic()
    with movie.open("rb") as f:
        media = (
            client.post("/api/uploads", files={"file": ("check.mp4", f, "video/mp4")})
            .raise_for_status()
            .json()
        )
    ingest_ms = round(1000 * (time.monotonic() - start))
    assert media["duration_ms"] == 20000
    sid = (
        client.post(
            "/api/studies", json={"media_id": media["id"], "title": "Verification", "layout": layout}
        )
        .raise_for_status()
        .json()["id"]
    )
    route = "/api/studies/" + sid
    client.put(
        route + "/reference", json={"revision": 0, "values": source["reference"]}
    ).raise_for_status()
    with ZipFile(BytesIO(client.get(route + "/frames.zip").raise_for_status().content)) as handoff:
        assert len(json.loads(handoff.read("frames.json"))["frames"]) == 80
    output = {
        "source_sha256": source["media"]["digest"],
        "normalized_sha256": media["digest"],
        "ingest_ms": ingest_ms,
    }
    for tracker in ("flow", "detector"):
        rid, output[tracker] = run_video(client, tracker, route)
        saved = (
            client.post("/api/reports", json={"title": tracker, "runs": [rid]}).raise_for_status().json()
        )
        assert (
            saved["report"]["duration_ms"] == 20000
            and saved["report"]["correct"] == output[tracker]["correct"]
        )
        assert rid not in json.dumps(saved)
    client.delete(route).raise_for_status()
    assert client.get(route).status_code == 404
    assert not any(home.glob("*.mp4")) and not any(home.glob("*.webp"))
    assert len(client.get("/api/reports").json()) == 2
    with av.open(movie) as src:
        frame = next(src.decode(video=0)).to_ndarray(format="bgr24")
    ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 94])
    assert ok
    packet = {"layout": layout, "image": base64.b64encode(encoded).decode(), "permission": True}
    prompt = client.post("/api/photos/guide", json=packet).raise_for_status().json()
    assert "check" in prompt["prompt"] and "Raspberry" not in prompt["prompt"]
    estimate = (
        client.post(
            "/api/photos/predict", json={**packet, "method": "gaze", "consent": False, "answer": ""}
        )
        .raise_for_status()
        .json()
    )
    report = (
        client.post(
            "/api/photos/reports",
            json={"tokens": [estimate["token"]], "layout": layout, "title": "Single photo"},
        )
        .raise_for_status()
        .json()["report"]
    )
    assert report["photos"] == report["on_shelf"] + report["off"] + report["unknown"] == 1
    assert "token" not in report and "head" not in report and "duration_ms" not in report
    output["photo"] = {k: estimate[k] for k in ("model", "zone", "elapsed_ms")}
    return output


def main():
    os.environ.pop("OPENAI_API_KEY", None)
    with tempfile.TemporaryDirectory() as folder:
        home = Path(folder)

        def app():
            return TestClient(
                create_app(home), base_url="http://127.0.0.1", headers={"X-Sightline": "1"}
            )

        with app() as client:
            result = verify(client, home)
        with app() as client:
            for path, count in [("/api/photos/reports", 1), ("/api/reports", 2)]:
                reports = client.get(path).raise_for_status().json()
                assert len(reports) == count
                for r in reports:
                    client.delete(path + "/" + r["id"]).raise_for_status()
                assert client.get(path).json() == []
    out = ROOT / ".local" / "acceptance.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Verified full local analysis, persistence and deletion. Saved metrics in {out}.")


if __name__ == "__main__":
    main()
