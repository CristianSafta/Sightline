"""Build a read-only static site ZIP from the reviewer snapshot, with no server or private library."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import subprocess
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from PIL import Image

from scripts.showcase import ROOT, inline_html, snapshot

OUTPUT = ROOT / "release/Sightline-site.zip"
EXTENSIONS = {
    "image/jpeg": "jpg",
    "image/webp": "webp",
    "image/png": "png",
    "video/mp4": "mp4",
    "application/pdf": "pdf",
    "application/wasm": "wasm",
    "text/plain": "txt",
}
STILL = re.compile(r"/api/photo-study/(?:demo|subtle)/\d+\.jpg")
PUBLISHED = re.compile(r"media/([0-9a-f]{64})\.(?:jpg|webp|png|mp4|pdf|wasm|txt)")


def thumbnails(data: dict) -> dict[str, bytes]:
    photos = {url: item["data"] for url, item in data["assets"].items() if STILL.fullmatch(url)}
    if len(photos) != 12 or data["json"]["/api/catalog"]["astra"]:
        raise ValueError("Expected the public sample study without model access.")
    p = subprocess.run(
        ["node", "scripts/web-thumbnails.mjs"],
        cwd=ROOT,
        input=json.dumps(list(photos.values())).encode(),
        stdout=subprocess.PIPE,
        check=True,
        timeout=120,
    )
    out = {}
    for url, preview in zip(photos, json.loads(p.stdout), strict=True):
        blob = base64.b64decode(preview, validate=True)
        with Image.open(BytesIO(blob)) as info:
            if info.size != (240, 135) or info.format != "WEBP":
                raise ValueError("Invalid film strip thumbnail.")
        out[url] = blob
    return out


def split(data: dict, previews: dict[str, bytes]):
    """Extract immutable media only. The JSON data layer stays local on all routes."""
    media, files, assets = {}, {}, {}

    def put(raw: bytes, ext: str):
        name = f"media/{hashlib.sha256(raw).hexdigest()}.{ext}"
        media[name] = raw
        return name

    for url, item in data["assets"].items():
        kind = item["type"]
        if kind in {"text/csv", "image/svg+xml"}:
            assets[url] = item
            continue
        if kind not in EXTENSIONS:
            raise ValueError("Unsupported public file type.")
        raw = base64.b64decode(item["data"], validate=True)
        files[url] = {"file": put(raw, EXTENSIONS[kind]), "bytes": len(raw), "type": kind}
        if STILL.fullmatch(url):
            if kind != "image/jpeg" or url not in previews:
                raise ValueError("The sample is missing its preview.")
            files[url]["preview"] = put(previews[url], "webp")
    if set(previews) != {name for name in files if STILL.fullmatch(name)}:
        raise ValueError("Unexpected preview input.")
    return {"assets": assets, "json": data["json"], "files": files}, media


def verify(path: Path):
    with ZipFile(path) as archive:
        names = archive.namelist()
        if len(set(names)) != len(names) or "index.html" not in names:
            raise ValueError("Missing index or duplicate entry.")
        html = archive.read("index.html").decode("utf-8")
        if "connect-src 'self'" not in html or "sightline-demo" not in html:
            raise ValueError("The page lacks its site policy or public data.")
        start = html.index('id="sightline-demo">') + len('id="sightline-demo">')
        bundle = json.loads(html[start : html.index("</script>", start)])
        published = bundle["files"]
        expected = {"index.html"}
        for item in published.values():
            if item["type"] not in EXTENSIONS or not item["file"].endswith(
                "." + EXTENSIONS[item["type"]]
            ):
                raise ValueError("Invalid media type.")
            expected.add(item["file"])
            if "preview" in item:
                expected.add(item["preview"])
        if set(names) != expected:
            raise ValueError("The site and media list differ.")
        for name in expected - {"index.html"}:
            match = PUBLISHED.fullmatch(name)
            if not match or hashlib.sha256(archive.read(name)).hexdigest() != match[1]:
                raise ValueError("Invalid or altered media.")
        for item in published.values():
            if archive.getinfo(item["file"]).file_size != item["bytes"]:
                raise ValueError("Incorrect media size.")
        return len(names), archive.getinfo("index.html").file_size


def build(output: Path):
    data = snapshot(ROOT / "demo")
    reader = (ROOT / "node_modules/zxing-wasm/dist/reader/zxing_reader.wasm").read_bytes()
    data["assets"]["/api/reader.wasm"] = {
        "type": "application/wasm",
        "data": base64.b64encode(reader).decode("ascii"),
    }
    public, files = split(data, thumbnails(data))
    with TemporaryDirectory(prefix="sightline-site-") as directory:
        subprocess.run(["node", "scripts/web-site.mjs", directory], cwd=ROOT, check=True, timeout=120)
        files["index.html"] = inline_html(public, dist=Path(directory)).encode("utf-8")
    output.parent.mkdir(exist_ok=True, parents=True)
    staged = output.with_suffix(".partial")
    with ZipFile(staged, "w") as archive:
        for name, raw in sorted(files.items()):
            entry = ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            # The index is at the root so the whole ZIP can be used by a static host.
            archive.writestr(
                entry,
                raw,
                compress_type=ZIP_DEFLATED if name.endswith((".html", ".txt", ".wasm")) else ZIP_STORED,
            )
    n, size = verify(staged)
    staged.replace(output)
    print(
        f"Static site: {output.name}, {n} files, {size / 1e6:.2f} MB HTML, {output.stat().st_size / 1e6:.2f} MB total ZIP"
    )


def preview(archive: Path, port: int):
    """Serve only the verified reviewer bundle, including byte ranges for seeking."""
    import uvicorn
    from starlette.middleware.trustedhost import TrustedHostMiddleware
    from starlette.staticfiles import StaticFiles

    from sightline.__main__ import LOCAL_LOOP

    if not 0 < port <= 65535:
        raise ValueError("Choose a preview port from 1 to 65535.")
    with TemporaryDirectory(prefix="sightline-preview-") as directory:
        with archive.open("rb") as data:
            verify(data)
            data.seek(0)
            with ZipFile(data) as source:
                source.extractall(directory)
        app = TrustedHostMiddleware(
            StaticFiles(directory=directory, html=True), allowed_hosts=["127.0.0.1", "localhost"]
        )
        uvicorn.run(
            app, host="127.0.0.1", port=port, access_log=False, proxy_headers=False, loop=LOCAL_LOOP
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument(
        "--preview", action="store_true", help="Serve an existing ZIP on loopback without rebuilding."
    )
    parser.add_argument("--port", type=int, default=8766, help="Loopback preview port.")
    options = parser.parse_args()
    if options.preview:
        preview(options.output, options.port)
    else:
        build(options.output)
