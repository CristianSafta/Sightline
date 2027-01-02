"""Local summaries of customer observations. No individual events or media."""

import json
from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import ConfigDict, Field, StringConstraints, field_validator, model_validator

from sightline.contracts import Record
from sightline.storage import Conflict, Store, now, one

MIGRATION = """
CREATE TABLE IF NOT EXISTS customer_reports(
    id TEXT PRIMARY KEY, created INTEGER NOT NULL, report TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS customer_reports_created ON customer_reports(created);
"""

Identifier = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
MAX_OBSERVATIONS = 1000


class _ReportFields(Record):
    model_config = ConfigDict(strict=True, str_strip_whitespace=False)

    @model_validator(mode="before")
    @classmethod
    def known_fields(cls, data):
        # The app displays the last field in validation errors. Keep arbitrary
        # client-supplied keys out of that location, including inside counts.
        if isinstance(data, dict) and not data.keys() <= cls.model_fields.keys():
            raise ValueError("Only the specified aggregate fields are accepted.")
        return data


class Count(_ReportFields):
    look: Literal["A", "B", "X", "U"]
    reach: Literal["A", "B", "N", "U"]
    item: Literal["R", "H", "S", "U"]
    n: int = Field(ge=1, le=MAX_OBSERVATIONS)


class Save(_ReportFields):
    id: Identifier
    source: Literal["local", "sample"]
    reader: Literal["operator", "import", "astra"]
    counts: list[Count] = Field(min_length=1, max_length=64, fail_fast=True)

    @field_validator("counts")
    @classmethod
    def canonical_counts(cls, counts: list[Count]) -> list[Count]:
        # These are independent estimates. Keep disagreements and unknowns.
        cells = {(c.look, c.reach, c.item): c for c in counts}
        if len(cells) != len(counts):
            raise ValueError("Each combination may appear only once.")
        if sum(c.n for c in counts) > MAX_OBSERVATIONS:
            raise ValueError(f"A report can contain at most {MAX_OBSERVATIONS} observations.")
        return [cells[key] for key in sorted(cells)]


def _saved(row) -> dict:
    return dict(id=row["id"], created=row["created"], **json.loads(row["report"]))


def make_router(db: Callable[[], Store]) -> APIRouter:
    router = APIRouter(prefix="/api/customer-reports")

    @router.post("", status_code=201)
    def save(body: Save):
        report = body.model_dump(exclude={"id"})
        report["total"] = sum(c.n for c in body.counts)
        # BEGIN IMMEDIATE serializes concurrent saves of the same report.
        with db().connection(write=True) as con:
            row = con.execute("SELECT * FROM customer_reports WHERE id=?", (body.id,)).fetchone()
            if row:
                if json.loads(row["report"]) != report:
                    raise Conflict("A different customer report already uses this save ID.")
                return dict(id=body.id, created=row["created"], **report)
            created = now()
            con.execute(
                "INSERT INTO customer_reports(id,created,report) VALUES (?,?,?)",
                (body.id, created, json.dumps(report, separators=(",", ":"))),
            )
            return dict(id=body.id, created=created, **report)

    @router.get("")
    def saved(
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
        offset: Annotated[int, Query(ge=0, le=2**63 - 1)] = 0,
    ):
        with db().connection() as con:
            rows = con.execute(
                "SELECT * FROM customer_reports ORDER BY created DESC, rowid DESC LIMIT ? OFFSET ?",
                (limit, offset),
            )
            return [_saved(row) for row in rows]

    @router.get("/{id}")
    def retrieve(id: Identifier):
        with db().connection() as con:
            return _saved(one(con, "SELECT * FROM customer_reports WHERE id=?", id))

    @router.delete("/{id}", status_code=204)
    def remove(id: Identifier):
        with db().connection(write=True) as con:
            one(con, "SELECT id FROM customer_reports WHERE id=?", id)
            con.execute("DELETE FROM customer_reports WHERE id=?", (id,))

    return router
