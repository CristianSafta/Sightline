"""Loopback API. The operator may inspect and delete any report in their own library."""

import json
from collections.abc import Callable

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse
from pydantic import Field

from sightline.storage import Missing

from .examples import EXAMPLE, SHOWCASE, load_study, replay
from .models import Mode, Record
from .service import Pipeline, Start

PATH = "/api/encounters"


class Search(Record):
    search: str = Field(default="", max_length=80)
    offset: int = Field(default=0, ge=0, le=1_000_000)
    limit: int = Field(default=24, ge=1, le=100)


def make_router(get: Callable[[], Pipeline]) -> APIRouter:
    router = APIRouter(prefix=PATH)

    @router.get("")
    def history(limit: int = Query(default=24, ge=1, le=100)):
        return get().reports.history(limit=limit)

    @router.post("/search")
    def search(body: Search):
        # Keep potentially sensitive search text out of access logs.
        return get().reports.history(**body.model_dump())

    @router.post("", status_code=202)
    def start(body: Start):
        return {"id": get().start(body)}

    @router.get("/example")
    def example():
        try:
            return json.loads((EXAMPLE / "report.json").read_bytes())
        except (ValueError, OSError):
            raise Missing("The recorded example is unavailable in this build.") from None

    @router.get("/example/{asset}")
    def asset(asset: str):
        if asset not in SHOWCASE:
            raise Missing("Unknown preview file.")
        name, mime = SHOWCASE[asset]
        if not (EXAMPLE / name).is_file():
            raise Missing("The preview is unavailable in this build.")
        return FileResponse(EXAMPLE / name, media_type=mime)

    @router.get("/example/{case}/{mode}")
    def saved(case: str, mode: Mode):
        try:
            return replay(load_study(EXAMPLE), case, mode)
        except (ValueError, OSError):
            raise Missing("This recorded analysis is unavailable in this build.") from None

    @router.get("/{rid}")
    def detail(rid: str):
        return get().reports.detail(rid)

    @router.post("/{rid}/cancel", status_code=204)
    def cancel(rid: str):
        get().cancel(rid)

    @router.delete("/{rid}", status_code=204)
    def remove(rid: str):
        get().reports.remove(rid)

    return router
