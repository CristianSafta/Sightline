"""Ephemeral loopback server for browser tests. No user's data, key or model weights."""

import json
import os
import shutil
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

import av
import numpy as np
import uvicorn
from PIL import Image

from sightline.__main__ import LOCAL_LOOP
from sightline.app import ROOT, create_app
from sightline.contracts import Analysis, Clip, Layout, Observation
from sightline.media import inspect_movie


def fixture(folder: Path, rotated: bool = False):
    folder.mkdir(exist_ok=True)
    path = folder / "scene.mp4"
    with av.open(path, "w") as output:
        video = output.add_stream("libx264", rate=12)
        video.codec_context.width = 640
        video.codec_context.height = 360
        video.codec_context.pix_fmt = "yuv420p"
        for i in range(36):
            data = np.zeros((360, 640, 3), np.uint8)
            data[:, :, :] = [30, (80 if rotated else 50) + i, 75]
            data[50:300, 250:610] = [80, 150, 120]
            if i == 0:
                Image.fromarray(data).save(path.with_suffix(".webp"))
            frame = av.VideoFrame.from_ndarray(data, format="rgb24")
            for packet in video.encode(frame):
                output.mux(packet)
        for packet in video.encode(None):
            output.mux(packet)
    movie = inspect_movie(path)
    layout = Layout(
        corners=[(0.4, 0.15), (0.95, 0.13), (0.94, 0.86), (0.42, 0.8)],
        head=(0.1, 0.25, 0.25, 0.5),
        names={"A1": "Apples", "B2": "Berries", "A3": "Grapes"},
    )
    clip = Clip(path, movie.duration_ms, layout)
    expected = ["A1", "unknown", "B2", "B2", "A3", "off"]
    observed = ["A1", "off", "B2", "unknown", "A1", "off"]
    if rotated:
        observed[0] = "A2"
        layout.names["A1"] = "Lemons"
    scene = {
        "title": "Rotated stock" if rotated else "Browser fixture",
        "duration_ms": 3000,
        "layout": layout.model_dump(),
        "labels": [
            dict(start_ms=a, end_ms=b, zone=z)
            for (a, b), z in zip(clip.windows(), expected, strict=True)
        ],
    }
    run = Analysis(
        model="Browser fixture",
        version="test",
        observations=[
            Observation(
                start_ms=a, end_ms=b, zone=z, reason=f"Window {a}", head=layout.head, point=(0.55, 0.45)
            )
            for (a, b), z in zip(clip.windows(), observed, strict=True)
        ],
    )
    (folder / "scene.json").write_text(json.dumps(scene))
    (folder / "result.json").write_text(run.model_dump_json())
    (folder / "manifest.json").write_text(
        json.dumps(
            dict(movie=asdict(movie), runs=[dict(method="gaze", file="result.json", elapsed_ms=1241)])
        )
    )


if __name__ == "__main__":
    ui = Path(os.environ.get("SIGHTLINE_TEST_UI") or ROOT / "dist").resolve()
    if not (ui / "index.html").is_file():
        raise SystemExit("Run pnpm build before browser testing")
    os.environ.pop("OPENAI_API_KEY", None)
    os.environ["SIGHTLINE_DEVICE"] = "cpu"
    with TemporaryDirectory() as root:
        folder = Path(root)
        os.environ["SIGHTLINE_MODEL_DIR"] = str(folder / "empty")
        fixture(folder)
        fixture(folder / "rotation", rotated=True)
        # The domain exercise checks this exact photo against its measured
        # corners. Keep the three-second mock movies independent of its study.
        (folder / "stills").mkdir()
        shutil.copyfile(ROOT / "demo/stills/demo-00250.jpg", folder / "stills/demo-00250.jpg")
        uvicorn.run(
            create_app(folder / "private", demo=folder, ui=ui),
            host="127.0.0.1",
            port=int(os.environ.get("SIGHTLINE_TEST_PORT", "18918")),
            log_level="warning",
            loop=LOCAL_LOOP,
        )
