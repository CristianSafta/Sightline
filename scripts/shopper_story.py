"""Replay 14 pre-recorded examples in a clean app, restart and compare the saved counts."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory, mkdtemp

from scripts.photo_session import launch
from sightline.app import ROOT
from sightline.files import exclusive_home

OUT = ROOT / ".local" / "shopper-proof"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path: Path):
    return json.loads(path.read_bytes())


def expected() -> dict:
    # Independent of the UI and saved model output. Each first look is followed by
    # every ending. A reach without a lift can be either a grip or a stop short.
    counts = []
    for look in "AB":
        for hand in "AB":
            counts += [
                dict(look=look, reach=hand, item="R", n=1),
                dict(look=look, reach=hand, item="S", n=2),
            ]
        counts.append(dict(look=look, reach="N", item="S", n=1))
    return dict(source="sample", reader="import", counts=counts, total=14)


def verify_library(home: Path, sent: dict):
    with exclusive_home(home), closing(sqlite3.connect(home / "sightline.sqlite3")) as db:
        tables = (
            "media",
            "runs",
            "studies",
            "pending_files",
            "shelf_reports",
            "photo_reports",
            "customer_reports",
        )
        counts = {name: db.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] for name in tables}
        assert list(counts.values()) == [3, 12, 3, 0, 0, 0, 1], counts
        key, created, payload = db.execute("SELECT id,created,report FROM customer_reports").fetchone()
        assert re.fullmatch("[0-9a-f]{32}", key) and isinstance(created, int)
        assert json.loads(payload) == expected()
        assert sent == {k: v for k, v in dict(id=key, **expected()).items() if k != "total"}
        assert not any(
            p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".zip") for p in home.rglob("*")
        )
    return counts


def main():
    if sys.flags.optimize:
        raise RuntimeError("Run without -O.")
    ui = ROOT / "dist"
    if not (ui / "index.html").is_file():
        raise RuntimeError("Build Sightline before capturing a visit.")
    for name in list(os.environ):
        if name.upper().startswith(("SIGHTLINE_", "OPENAI_")):
            del os.environ[name]
    OUT.mkdir(exist_ok=True, parents=True)
    out = Path(mkdtemp(prefix="replay-", dir=OUT))
    print(out, flush=True)
    assets = {p.relative_to(ui).as_posix(): sha(p) for p in sorted(ui.rglob("*")) if p.is_file()}
    with TemporaryDirectory(prefix="work-", dir=OUT) as scratch:
        home = Path(scratch) / "home"
        os.environ["SIGHTLINE_HOME"] = str(home)
        launch("shopper-proof.mjs", "save", ui, out, home, timeout=360)
        browser = read(out / "save.json")
        assert len(browser["posts"]) == 1
        assert len(set(browser["visits"])) == 14
        report = read(out / "counts.json")
        assert report == read(ROOT / "docs/visit-counts.json")
        assert set(report) == {"schema", "legend", "scope", *expected()}
        assert {k: report[k] for k in expected()} == expected()
        assert browser["counts_sha256"] == sha(out / "counts.json")
        stored = verify_library(home, browser["posts"][0])
        launch("shopper-proof.mjs", "reopen", ui, out, home)
        after = read(out / "reopen.json")
        assert not after["posts"] and not after["visits"]
        assert after["counts_sha256"] == browser["counts_sha256"]
        assert (out / "counts.json").read_bytes() == (out / "reopened.json").read_bytes()
        assert stored == verify_library(home, browser["posts"][0])
    summary = {
        "counts_sha256": browser["counts_sha256"],
        "export_bytes": (out / "counts.json").stat().st_size,
        "visits": len(browser["visits"]),
        "posts": len(browser["posts"]),
        "reopened_posts": len(after["posts"]),
        "sqlite": stored,
        "report": report,
    }
    manifest = dict(
        schema="sightline-shopper-proof-v1",
        ui=assets,
        browser=browser,
        reopened=after,
        summary=summary,
        screenshots={p.name: sha(p) for p in sorted(out.glob("*.png"))},
    )
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    (OUT / "last-verified.txt").write_text(out.name + "\n", encoding="ascii")
    print(
        summary["visits"],
        "visits. One write.",
        summary["export_bytes"],
        "identical bytes after restart.",
        summary["counts_sha256"],
    )


if __name__ == "__main__":
    main()
