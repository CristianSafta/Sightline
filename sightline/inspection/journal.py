"""Single-machine, append-only journal for the simulated shelf review."""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Annotated, Literal

from fastapi import APIRouter
from pydantic import Field

from sightline.contracts import Record
from sightline.storage import Conflict, Missing, Store, now

from .examples import installed
from .policy import Case, advance, begin

MIGRATION = """
CREATE TABLE IF NOT EXISTS inspection_events(
    binding TEXT NOT NULL,
    scenario TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK (revision > 0),
    action TEXT NOT NULL,
    created INTEGER NOT NULL,
    PRIMARY KEY(binding, scenario, revision)
) WITHOUT ROWID;
"""


class Decision(Record):
    binding: str = Field(pattern="^[0-9a-f]{64}$")
    revision: Annotated[int, Field(strict=True, ge=0, le=2**53 - 2)]
    action: Literal[
        "inspect",
        "retake",
        "slot-a",
        "slot-b",
        "unclear",
        "withdraw",
        "check-plan",
        "report",
        "check",
        "restart",
    ]


def _current(conn: sqlite3.Connection, binding: str, case: Case):
    # One branch has at most seven actions. An explicit restart opens a fresh attempt
    # without erasing any earlier decisions or reducing the concurrency token.
    records = conn.execute(
        "SELECT revision, action FROM inspection_events WHERE binding=? AND scenario=? "
        "ORDER BY revision DESC LIMIT 16",
        (binding, case.slug),
    )
    revision = None
    actions = []
    most_recent = None
    for row in records:
        if revision is None:
            revision, most_recent = row["revision"], row["action"]
        if row["revision"] != revision - len(actions):
            raise Conflict("This practice record has a missing entry.")
        if row["action"] == "restart":
            break
        actions.append(row["action"])
    else:
        if revision is not None and len(actions) != revision:
            raise Conflict("Could not locate the start of the current attempt.")
    actions.reverse()
    state = begin(case)
    for command in actions:
        try:
            state = advance(case, state, command)
        except ValueError as e:
            raise Conflict("This practice record cannot be replayed.") from e
    return revision or 0, most_recent, actions, state


def snapshot(conn: sqlite3.Connection, binding: str, case: Case):
    revision, _, actions, state = _current(conn, binding, case)
    return dict(
        case=case.slug, binding=binding, revision=revision, actions=actions, state=state.fields()
    )


def record(store: Store, slug: str, event: Decision):
    binding, cases = installed()
    if slug not in cases:
        raise Missing("Unknown practice case.")
    case = cases[slug]
    if event.binding != binding:
        raise Conflict("The review examples changed. Reload the app to open the latest version.")
    with store.connection(write=True) as conn:
        revision, last, _, state = _current(conn, binding, case)
        if revision == event.revision + 1 and last == event.action:
            # Identical retry after an interrupted response. Never count a second click twice.
            return snapshot(conn, binding, case)
        if event.revision != revision:
            raise Conflict("Another tab changed this case. Reload the saved steps before continuing.")
        if event.action == "restart":
            if revision == 0 or last == "restart":
                raise Conflict("This case is already at the start.")
        else:
            try:
                advance(case, state, event.action)
            except ValueError as exc:
                raise Conflict(str(exc)) from exc
        conn.execute(
            "INSERT INTO inspection_events VALUES(?,?,?,?,?)",
            (binding, slug, revision + 1, event.action, now()),
        )
        return snapshot(conn, binding, case)


def make_router(db: Callable[[], Store]):
    router = APIRouter(prefix="/api/inspections")

    @router.get("")
    def list_cases():
        binding, cases = installed()
        with db().connection() as conn:
            return [snapshot(conn, binding, case) for case in cases.values()]

    @router.post("/{scenario}")
    def save_step(scenario: str, decision: Decision):
        return record(db(), scenario, decision)

    return router
