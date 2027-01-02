"""Exercise a trusted, locally produced application ZIP outside of the working tree."""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

import httpx

from scripts.encounter_demo import EXAMPLE_ROUTE, public_visit
from scripts.package import APP, ROOT, production_files, verify
from sightline.encounters.examples import MODES, QR_MOVIES, REACH_MOVIES, SHOWCASE, load_study, replay

HOST = "127.0.0.1"


def check_assets(html: str, root: Path, read):
    """Check the actual references, including Vite's inlined favicon."""
    data = re.findall(r'<link rel="icon" href="data:image/svg\+xml;base64,([^"]+)"', html)
    if len(data) != 1 or base64.b64decode(data[0], validate=True) != (root / "mark.svg").read_bytes():
        raise ValueError("Inline icon differs from mark.svg")
    assets = set(re.findall(r'(?:src|href)="(/[^"]+)"', html))
    if not {".css", ".js"}.issubset({Path(s).suffix for s in assets}):
        raise ValueError("Missing JavaScript or stylesheet in app")
    fonts = set()

    def check_file(route):
        if not re.fullmatch(r"/assets/[\w.-]+\.(css|js|woff2)", route):
            raise ValueError("Unexpected app asset " + route)
        data = read(route)
        if not data or data != (root / route.lstrip("/")).read_bytes():
            raise ValueError("Different asset bytes for " + route)
        return data

    for route in sorted(assets):
        body = check_file(route)
        if route.endswith(".css"):
            fonts.update(re.findall(r"""url\(["']?(/assets/[\w.-]+\.woff2)["']?\)""", body.decode()))
    shipped = {"/assets/" + p.name for p in (root / "assets").glob("*.woff2")}
    if not fonts or fonts != shipped:
        raise ValueError("Unresolved app fonts")
    for route in sorted(fonts):
        check_file(route)
    if (root / "assets.json").is_file():
        for name in sorted(production_files(root)):
            if name.startswith("assets/") and "/" + name not in assets | fonts:
                check_file("/" + name)


def request_checks(port):
    with httpx.Client(base_url=f"http://{HOST}:{port}", trust_env=False, timeout=12) as client:

        def get(route):
            return client.get(route).raise_for_status()

        assert get("/api/health").json()["application"] == "sightline"
        catalog = get("/api/catalog").json()
        assert get("/api/capabilities").json() == {k: v for k, v in catalog.items() if k != "studies"}
        assert get("/api/runs/active").json() == []
        assert catalog["photo_study"] and not catalog["astra"] and not catalog["gaze"]
        assert {row["id"] for row in catalog["studies"]} == {"demo", "rotation", "subtle"}
        assert len(get("/api/photo-study").json()["photos"]) == 12
        assert get("/api/survey-study").json()["scores"]["all"]["survey"]["correct"] == 35
        assert get("/api/rows-study").json()["scores"]["all"]["direct"]["correct"] == 45
        assert get("/api/camera-study").json()["paired"]["selected"] == 78
        assert get("/api/batch-study").json()["replay"]["report"]["photos"] == 8
        assert get("/api/comparison-control").json()["cameras"][1]["pairs"] == 95
        assert get("/api/photos/reports").json() == []
        assert get("/api/pose.wasm").content.startswith(b"\x00asm")
        assert get("/api/studies/demo").json()["windows"][0] == [0, 500]
        assert get("/api/customer-reports").json() == []
        assert get("/api/encounters").json() == {"items": [], "total": 0}
        assert get(EXAMPLE_ROUTE).json() == public_visit(ROOT / "demo")
        saved = load_study(verify_media=True)
        for case in saved.films:
            for mode in MODES:
                assert get(f"{EXAMPLE_ROUTE}/{case}/{mode}").json() == replay(saved, case, mode)
        for asset, (filename, mime) in SHOWCASE.items():
            sample = get(f"{EXAMPLE_ROUTE}/{asset}")
            assert sample.headers["content-type"] == mime
            assert sample.content == (ROOT / "demo/encounters" / filename).read_bytes()
        assert get("/assets.json").content == (ROOT / "dist/assets.json").read_bytes()
        check_assets(get("/").text, ROOT / "dist", lambda ref: get(ref).content)
        for movie in (*("qr/" + name for name in QR_MOVIES), *REACH_MOVIES):
            response = get("/" + movie)
            assert response.headers["content-type"] == "video/mp4"
            assert response.content == (ROOT / "demo/encounters" / movie).read_bytes()
        for filename, mime in (("moment-02.webp", "image/webp"), ("visit-A-reachB.mp4", "video/mp4")):
            response = get("/api/interactions/" + filename)
            assert response.headers["content-type"] == mime
            assert response.content == (ROOT / "demo/customer" / filename).read_bytes()
        frame = get("/api/interactions/snack-10000.png")
        assert frame.headers["content-type"] == "image/png"
        assert frame.content == (ROOT / "demo/shelf-scale/snack-10000.png").read_bytes()
        crop = client.get("/api/interactions/table.mp4", headers={"Range": "bytes=1200-1299"})
        assert crop.status_code == 206 and crop.headers["content-type"] == "video/mp4"
        assert crop.content == (ROOT / "demo/workcell/table.mp4").read_bytes()[1200:1300]
        video = client.get("/api/media/scene/video.mp4", headers={"Range": "bytes=0-1023"})
        assert video.status_code == 206 and len(video.content) == 1024
        assert b"ftyp" in video.content
        print(
            "Fresh runtime verified the example report and movie, empty history, inline icon, scripts, styles, fonts, shopper video and still, range video, studies, reports and WebAssembly."
        )


def verify_source(root, exe, offline, kwargs):
    """Verify the actual source in the archive in a second, developer-style install."""
    pnpm = shutil.which("pnpm")
    if not pnpm:
        raise SystemExit("Source verification needs pnpm on PATH.")
    frozen = ["--offline"] if offline else []

    def assets():
        return {
            p.relative_to(root).as_posix(): p.read_bytes()
            for p in (root / "dist").rglob("*")
            if p.is_file()
        }

    shipped = assets()
    print("Installing the locked development environment from the archive.", flush=True)
    subprocess.run(
        ["uv", "sync", "--frozen", "--link-mode", "copy", *frozen], check=True, timeout=360, **kwargs
    )
    subprocess.run([pnpm, "install", "--frozen-lockfile", *frozen], check=True, timeout=360, **kwargs)
    # A hidden Windows child can lose its console. Capture diagnostics before
    # the temporary installation and its test logs are cleaned up.
    print("Running the full non-browser verification plan on the extracted source.", flush=True)
    result = subprocess.run(
        [str(exe), "-m", "scripts.verify", "--no-browser"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=1800,
        **kwargs,
    )
    print(result.stdout.decode("utf-8", errors="replace").strip(), flush=True)
    result.check_returncode()
    rebuilt = assets()
    if not shipped or shipped != rebuilt:
        mismatched = sorted(
            name for name in shipped.keys() | rebuilt.keys() if shipped.get(name) != rebuilt.get(name)
        )
        raise ValueError(
            "Production assets differ after rebuilding from the ZIP. " + ", ".join(mismatched)
        )
    print(f"Rebuilt {len(shipped)} identical production assets from the packaged source.")


def run(path: Path, offline: bool = True, *, source: bool = False):
    if sys.flags.optimize:
        raise RuntimeError("Run without -O to enable release checks.")
    packaged = verify(path)
    print(f"Verified {len(packaged)} members in {path.name}")
    (ROOT / ".local").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="release smoke ", dir=ROOT / ".local") as tmp:
        root = Path(tmp) / "Sightline"
        with ZipFile(path) as z:
            z.extractall(tmp)
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(
                ("SIGHTLINE_", "OPENAI_", "PYTHON", "VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT")
            )
        }
        env.update(
            PYTHONUTF8="1",
            SIGHTLINE_HOME=str(Path(tmp) / "private"),
            SIGHTLINE_MODEL_DIR=str(Path(tmp) / "empty"),
        )
        args = ["uv", "sync", "--frozen", "--no-dev", "--link-mode", "copy"]
        if offline:
            args.append("--offline")
        kwargs = dict(cwd=root, env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        subprocess.run(args, check=True, timeout=360, **kwargs)
        exe = root / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
        for module in ["scripts.audit_release", "scripts.recheck", "scripts.pilot"]:
            params = [str(exe), "-m", module] + (["--practice"] if module == "scripts.pilot" else [])
            # The evidence audit decodes the complete film archive. It can exceed
            # two minutes on a busy CPU even when all the underlying checks pass.
            timeout = 600 if module == "scripts.audit_release" else 120
            print(f"Running {module} on the extracted files.", flush=True)
            check = subprocess.run(params, stdout=subprocess.PIPE, check=True, timeout=timeout, **kwargs)
            if module == "scripts.pilot":
                assert json.loads(check.stdout)["practice"]
            print("Passed", module, flush=True)
        start = subprocess.run(
            [str(exe), "-c", "from scripts.verify_package import check_runtime; check_runtime()"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=90,
            **kwargs,
        )
        print(start.stdout.decode(errors="replace").strip())
        start.check_returncode()
        assert b"Clean shutdown released the trial library." in start.stdout
        if source:
            verify_source(root, exe, offline, kwargs)


def check_runtime():
    """Run on a private socket with the unpacked package's own interpreter and lifespan."""
    import uvicorn

    from sightline.__main__ import LOCAL_LOOP_FACTORY, LocalServer, auto_device

    auto_device()
    with socket.create_server((HOST, 0)) as listener:
        port = listener.getsockname()[1]
        config = uvicorn.Config(
            "sightline.app:create_app",
            factory=True,
            host=HOST,
            port=port,
            proxy_headers=False,
            workers=1,
            access_log=False,
            log_level="warning",
        )
        server = LocalServer(config, launch_browser=False)

        async def inspect():
            task = asyncio.create_task(server.serve(sockets=[listener]))
            try:
                while not server.started:
                    if task.done():
                        await task
                        raise RuntimeError("The release could not start.")
                    await asyncio.sleep(0.05)
                await asyncio.to_thread(request_checks, port)
            finally:
                server.should_exit = True
                await task

        asyncio.run(inspect(), loop_factory=LOCAL_LOOP_FACTORY)
    # Confirm the SQLite directory is available before the parent discards it.
    from sightline.files import exclusive_home

    with exclusive_home(Path(os.environ["SIGHTLINE_HOME"])):
        print("Clean shutdown released the trial library.", flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--allow-downloads", action="store_true", help="Allow uv to fetch missing packages."
    )
    cli.add_argument(
        "--source",
        action="store_true",
        help="Install locked development tools, rerun offline checks and compare the rebuilt production UI byte for byte.",
    )
    options = cli.parse_args()
    run(APP, offline=not options.allow_downloads, source=options.source)
