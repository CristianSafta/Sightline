"""Validate in-memory prediction receipts and persist only the requested totals."""

import base64
import hmac
import json
from collections import Counter
from collections.abc import Callable
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter
from pydantic import UUID4, Field, StringConstraints, model_validator

from sightline.contracts import AnalysisError, Layout, Record, Zone
from sightline.storage import Conflict, Method, Store, now, one, uid

from .review import Prediction

Token = Annotated[str, StringConstraints(min_length=1, max_length=1024, strip_whitespace=False)]


Minute = Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}$")]


class Period(Record):
    """Optional setup for a repeat survey. This never reaches the model."""

    view: str = Field(min_length=1, max_length=60)
    display: str = Field(min_length=1, max_length=60)
    start: Minute
    end: Minute

    @model_validator(mode="after")
    def ordered(self):
        if any(not label.isprintable() for label in (self.view, self.display)):
            raise ValueError("Use plain text for the view and display.")
        if datetime.fromisoformat(self.end) <= datetime.fromisoformat(self.start):
            raise ValueError("The survey must end after it starts.")
        return self


FileCount = Annotated[int, Field(ge=0, le=100, strict=True)]


class Selection(Record):
    """Anonymous client-supplied counts. Files without estimates never reach the server."""

    selected: FileCount
    pending: FileCount
    duplicate: FileCount
    different_size: FileCount
    unreadable: FileCount


class Save(Record):
    save_id: UUID4 | None = None
    title: str = Field(min_length=1, max_length=80)
    layout: Layout
    tokens: list[Token] = Field(min_length=1, max_length=100)
    period: Period | None = None
    selection: Selection | None = None

    @model_validator(mode="after")
    def matching_selection(self):
        s = self.selection
        if (
            s
            and s.selected
            != len(self.tokens) + s.duplicate + s.pending + s.different_size + s.unreadable
        ):
            raise ValueError("The selected total must include every counted or excluded photo.")
        return self


class _Receipt(Record):
    photo: str
    calibration: str
    size: tuple[int, int]
    method: Method
    model: str
    version: str
    zone: Zone


def _calibration(secret: bytes, layout: Layout) -> str:
    value = json.dumps(layout.model_dump(exclude={"head"}), sort_keys=True, separators=(",", ":"))
    return hmac.digest(secret, b"layout:" + value.encode(), "sha256").hex()


def issue(
    secret: bytes,
    layout: Layout,
    digest: bytes,
    size: tuple[int, int],
    method: Method,
    result: Prediction,
) -> str:
    # Authenticate only what aggregation needs. No head, point, names or raw image hash.
    receipt = _Receipt(
        photo=hmac.digest(secret, b"photo:" + digest, "sha256").hex(),
        calibration=_calibration(secret, layout),
        size=size,
        method=method,
        model=result.model,
        version=result.version,
        zone=result.zone,
    )
    data = receipt.model_dump_json().encode()
    return base64.b64encode(hmac.digest(secret, data, "sha256") + data).decode("ascii")


def _verify(secret: bytes, token: str) -> _Receipt:
    try:
        raw = base64.b64decode(token, validate=True)
        signature, data = raw[:32], raw[32:]
        if base64.b64encode(raw).decode("ascii") != token or not hmac.compare_digest(
            signature, hmac.digest(secret, data, "sha256")
        ):
            raise ValueError
        return _Receipt.model_validate_json(data)
    except ValueError:
        raise AnalysisError(
            "Invalid photo result or restarted server. Analyze the photo again."
        ) from None


def _aggregate(secret: bytes, body: Save) -> dict:
    layout = body.layout
    calibration = _calibration(secret, layout)
    choices = {*layout.zones, "off", "unknown"}
    receipts = [_verify(secret, token) for token in body.tokens]
    first = receipts[0]
    for item in receipts:
        if item.calibration != calibration or item.size != first.size or item.zone not in choices:
            raise Conflict("Use the same photo dimensions, shelf corners, grid and zone names.")
        if (item.method, item.model, item.version) != (first.method, first.model, first.version):
            raise Conflict("Use one method, model and version per photo report.")
    if len({item.photo for item in receipts}) != len(receipts):
        raise Conflict("Count each distinct photo only once, even if its marked head changes.")
    totals = Counter(item.zone for item in receipts)
    result = {
        "method": first.method,
        "model": first.model,
        "version": first.version,
        "rows": layout.rows,
        "cols": layout.cols,
        "photos": len(receipts),
        "on_shelf": sum(totals[z] for z in layout.zones),
        "off": totals["off"],
        "unknown": totals["unknown"],
        "zones": [{"id": z, "name": layout.names.get(z, ""), "count": totals[z]} for z in layout.zones],
    }
    if body.selection:
        result["selection"] = body.selection.model_dump()
    if body.period:
        # Use the authenticated dimensions and grid. Do not accept overrides,
        # source identifiers, subject rectangles or observation-level metadata.
        result["period"] = {
            **body.period.model_dump(),
            "width": first.size[0],
            "height": first.size[1],
            "corners": layout.model_dump(mode="json", include={"corners"})["corners"],
        }
    return result


def add_reports(router: APIRouter, db: Callable[[], Store], secret: bytes) -> None:
    @router.post("/reports", status_code=201)
    def save(body: Save):
        report = _aggregate(secret, body)
        key = body.save_id.hex if body.save_id else uid()
        encoded = json.dumps(report, separators=(",", ":"))
        with db().connection(write=True) as con:
            # BEGIN IMMEDIATE serializes retries. Compare only the saved counts
            # and title so no receipt or photo fingerprint needs to be retained.
            existing = con.execute("SELECT * FROM photo_reports WHERE id=?", (key,)).fetchone()
            if existing:
                if existing["title"] != body.title or existing["report"] != encoded:
                    raise Conflict("A different survey already uses this save ID. Check the Library.")
                return dict(existing, report=report)
            created = now()
            con.execute(
                "INSERT INTO photo_reports(id,title,created,report) VALUES (?,?,?,?)",
                (key, body.title, created, encoded),
            )
        return {"id": key, "title": body.title, "created": created, "report": report}

    @router.get("/reports")
    def saved():
        with db().connection() as con:
            rows = con.execute("SELECT * FROM photo_reports ORDER BY created DESC, rowid DESC")
            return [dict(row, report=json.loads(row["report"])) for row in rows]

    @router.delete("/reports/{id}", status_code=204)
    def remove(id: Annotated[str, StringConstraints(max_length=40)]):
        with db().connection(write=True) as con:
            one(con, "SELECT id FROM photo_reports WHERE id=?", id)
            con.execute("DELETE FROM photo_reports WHERE id=?", (id,))
