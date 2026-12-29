"""Bind a single recorded shelf event to alternate, explicitly simulated review histories."""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path

from .policy import CAPTURE, CONFIRM, FIXTURE, ITEM, SITE, Case, Photo, Plan, graph, locate

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "sightline-inspection/1"


def encode(data: object) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def source(root: Path):
    readings = json.loads((root / "docs/inspection-readings.json").read_bytes())
    can = json.loads((root / "docs/can-results.json").read_bytes())
    video = json.loads((root / "docs/can-films.json").read_bytes())["movies"]["AB"]
    berry = can["blocks"]["berry"]
    trial = berry["trials"]["AB_two"]
    if not (
        trial["valid"]
        and trial["source"] == [0, 132]
        and trial["answer"] == trial["control"]["answer"] == dict(start="A", end="B", flavour="berry")
        and can["model"] == readings["model"]
    ):
        raise ValueError("Initial observation changed.")
    start, end = (berry["frames"][str(n)] for n in trial["source"])
    evidence = {
        "site": SITE,
        "fixture": FIXTURE,
        "item": ITEM,
        "at": CAPTURE,
        "plan": 7,
        "slots": ["A"],
        "trial": "AB_two",
        "model": can["model"],
        "astra": trial["answer"],
        "local": trial["control"]["answer"],
        "film": {"file": video["file"], "sha256": video["sha256"]},
        "initial": [
            {"file": f["file"], "sha256": f["webp"], "frame": n}
            for f, n in zip((start, end), trial["source"], strict=True)
        ],
        "questions": [trial["prompt"], readings["protocol"]],
    }
    views = {
        name: {"file": v["file"], "sha256": v["webp"], "observed": v["observed"], "key": v["key"]}
        for name, v in readings["views"].items()
    }
    for folder, entries in (
        ("transfer", [*evidence["initial"], evidence["film"]]),
        ("revisit", views.values()),
    ):
        for meta in entries:
            if Path(meta["file"]).name != meta["file"]:
                raise ValueError("Expected a filename.")
            payload = (root / "demo" / folder / meta["file"]).read_bytes()
            if hashlib.sha256(payload).hexdigest() != meta["sha256"]:
                raise ValueError("A shelf inspection photo or clip changed.")
    return evidence, views


def scenarios(evidence, pictures):
    first, last = evidence["initial"]
    original = Photo("incident", FIXTURE, CAPTURE, last["sha256"], evidence["astra"]["end"])

    def photo(name, minute, fixture=FIXTURE):
        data = pictures[name]
        return Photo(name, fixture, minute, data["sha256"], locate(data["observed"]))

    def branch(slug, title, sequence, revisit=None, *, effective=60, location=FIXTURE):
        # The shifts differ only in plan schedule and what an inspection returns.
        return Case(
            slug,
            title,
            (Plan(7, -60, ("A",)), Plan(8, effective, ("A", "B"), announced=3)),
            tuple(photo(name, 11 + i * 2, location) for i, name in enumerate(sequence)),
            photo(revisit, CONFIRM) if revisit else None,
            original,
            first["sha256"],
        )

    return (
        branch("recheck", "Verify a move", ("front-b", "side-b"), "side-a"),
        branch("revised", "A new shelf plan", (), effective=5),
        branch("clear", "Before staff arrive", ("front-a", "side-a")),
        branch("sign", "Blocked by a sign", ("blocked", "side-b"), "side-a"),
        branch("remaining", "A disputed move", ("front-b",), "side-b"),
        branch("location", "A similar cooler", ("front-b",), location="Cooler 09"),
        branch("late", "Plan changes after work", ("front-b",), "side-a", effective=17),
        branch("schedule", "Missing effective time", (), effective=None),
    )


def build(root: Path = ROOT):
    observation, views = source(root)
    cases = scenarios(observation, views)
    data = dict(
        schema=SCHEMA,
        simulated=True,
        clock="Minutes after 09:00 on a simulated day",
        observation=observation,
        views=views,
        cases=[graph(case) for case in cases],
    )
    data["binding"] = hashlib.sha256(encode(data)).hexdigest()
    return data, {c.slug: c for c in cases}


def validate(root: Path = ROOT):
    expected = (root / "docs/inspection-cases.json").read_bytes().replace(b"\r\n", b"\n")
    data, cases = build(root)
    if encode(data) + b"\n" != expected:
        raise ValueError("Saved review and current evidence or rules differ. Rebuild the application.")
    return data["binding"], cases


@lru_cache(maxsize=1)
def installed():
    return validate(ROOT)
