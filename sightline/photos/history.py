"""Read saved photo counts by the store's local observation times."""

import json
import unicodedata
from collections.abc import Callable
from datetime import datetime

from fastapi import APIRouter, Query, Request
from pydantic import ConfigDict, Field, field_validator, model_validator

from sightline.contracts import AnalysisError, Record
from sightline.storage import Method, Store

from .reports import Minute


def _canonical(label: str) -> str:
    # Match comparison.ts, including JS whitespace and lowercasing (not case folding).
    text = unicodedata.normalize("NFC", label).replace("\ufeff", " ")
    return " ".join(text.split()).lower()


class History(Record):
    # Estimator identifiers and fixed-width times must match exactly.
    model_config = ConfigDict(str_strip_whitespace=False)

    view: str | None = Field(default=None, max_length=60)
    display: str | None = Field(default=None, max_length=60)
    method: Method | None = None
    model: str | None = Field(default=None, max_length=150)
    version: str | None = Field(default=None, max_length=220)
    start: Minute | None = None
    end: Minute | None = None
    offset: int = Field(default=0, ge=0, strict=True)
    limit: int = Field(default=20, ge=1, le=100, strict=True)

    @field_validator("view", "display")
    @classmethod
    def label(cls, value: str | None) -> str | None:
        return _canonical(value) if value is not None else None

    @field_validator("view", "display", "model", "version")
    @classmethod
    def name(cls, value: str | None) -> str | None:
        if value is not None and (not value.strip() or not value.isprintable()):
            raise ValueError("Use a nonempty, plain text name.")
        return value

    @model_validator(mode="after")
    def ordered(self):
        start = datetime.fromisoformat(self.start) if self.start else None
        end = datetime.fromisoformat(self.end) if self.end else None
        if start and end and end <= start:
            raise ValueError("The search must end after it starts.")
        return self


# Saved periods use validated, fixed-width local minutes, so string order is chronological.
# Keep the report payload out of the sort, including when skipping a large offset.
_VISITS = """
WITH visits AS (
    SELECT rowid AS seq,
           json_extract(report, '$.period.start') AS started,
           json_extract(report, '$.period.end') AS ended,
           json_extract(report, '$.period.view') AS view,
           json_extract(report, '$.period.display') AS display,
           json_extract(report, '$.method') AS method,
           json_extract(report, '$.model') AS model,
           json_extract(report, '$.version') AS version
    FROM photo_reports WHERE json_type(report, '$.period') = 'object'
)
"""
_MATCH = """
    (:start IS NULL OR started >= :start) AND (:end IS NULL OR ended <= :end)
    AND (:method IS NULL OR method = :method)
    AND (:model IS NULL OR model = :model)
    AND (:version IS NULL OR version = :version)
    AND (:view IS NULL OR canonical(view) = :view)
    AND (:display IS NULL OR canonical(display) = :display)
"""
_COUNTS = (
    _VISITS
    + f"""
SELECT count(*) AS dated, (SELECT count(*) FROM photo_reports) - count(*) AS undated,
       count(*) FILTER (WHERE {_MATCH}) AS matched
FROM visits
"""
)
_VIEWS = (
    _VISITS
    + """
SELECT view FROM (
    SELECT view, started, seq,
           row_number() OVER (PARTITION BY canonical(view) ORDER BY started DESC, seq DESC) AS recency
    FROM visits
) WHERE recency = 1 ORDER BY started DESC, seq DESC
"""
)
_ESTIMATORS = (
    _VISITS + "SELECT DISTINCT method, model, version FROM visits ORDER BY method, model, version"
)
_PAGE = (
    _VISITS
    + f"""
SELECT p.id, p.title, p.created, p.report FROM (
    SELECT seq, started FROM visits WHERE {_MATCH}
    ORDER BY started DESC, seq DESC LIMIT :limit OFFSET :offset
) AS page JOIN photo_reports AS p ON p.rowid = page.seq
ORDER BY page.started DESC, page.seq DESC
"""
)


def add_history(router: APIRouter, db: Callable[[], Store]) -> None:
    @router.get("/recent")
    def recent(include: str | None = Query(default=None, pattern=r"^[a-f0-9]{32}$")):
        """Bound both dropdowns together, keeping the library selection even if it is older."""
        with db().connection() as con:
            rows = con.execute(
                """
                SELECT p.* FROM (
                    SELECT rowid AS seq FROM photo_reports
                    WHERE json_type(report, '$.period') = 'object'
                    ORDER BY id IS ? DESC, created DESC, rowid DESC LIMIT 12
                ) AS page JOIN photo_reports AS p ON p.rowid = page.seq
                ORDER BY p.created DESC, p.rowid DESC
                """,
                (include,),
            )
            return [dict(row, report=json.loads(row["report"])) for row in rows]

    @router.post("/history")
    def history(body: History, request: Request):
        if request.query_params:
            raise AnalysisError("Send survey filters in the request body.")
        params = body.model_dump()
        with db().connection() as con:
            con.create_function("canonical", 1, _canonical, deterministic=True)
            counts = con.execute(_COUNTS, params).fetchone()
            views = [row["view"] for row in con.execute(_VIEWS)]
            estimators = [dict(row) for row in con.execute(_ESTIMATORS)]
            items = []
            if body.offset < counts["matched"]:
                rows = con.execute(_PAGE, params)
                items = [dict(row, report=json.loads(row["report"])) for row in rows]
            return dict(counts, views=views, estimators=estimators, items=items)
