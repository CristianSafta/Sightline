"""Read-only browser access to the optional local, synthetic video bundle."""

import re
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

from sightline.storage import Missing

VIEWER = Path(__file__).resolve().parents[2] / "tools/scene/shopbench/gallery.js"


def available(demo: Path | None) -> bool:
    if demo is None:
        return False
    folder = demo / "shopbench"
    return (
        all((folder / name).is_file() for name in ("index.html", "manifest.json")) and VIEWER.is_file()
    )


def make_router(demo: Path | None) -> APIRouter:
    router = APIRouter(prefix="/api/shopbench")

    @router.get("/{asset:path}")
    def read(asset: str):
        if not available(demo):
            raise Missing("ShopBench is unavailable in this build.")
        if asset == "gallery.js":
            # Use the application script, never executable code from a dataset.
            return FileResponse(VIEWER, media_type="text/javascript")
        if asset == "index.html":
            mime = "text/html"
        elif asset == "manifest.json" or re.fullmatch(r"truth/[0-9a-f]{12}\.json", asset):
            mime = "application/json"
        elif re.fullmatch(r"videos/[0-9a-f]{12}\.mp4", asset):
            mime = "video/mp4"
        else:
            raise Missing("Unknown benchmark file.")
        path = demo.absolute() / "shopbench" / asset
        if path.resolve() != path or not path.is_file():
            raise Missing("Missing benchmark file.")
        return FileResponse(path, media_type=mime)

    return router
