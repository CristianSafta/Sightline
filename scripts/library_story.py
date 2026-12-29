"""Drive the real application twice against one disposable, local-only study library."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import socket
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

from sightline.__main__ import HOST, LOCAL_LOOP_FACTORY, LocalServer
from sightline.app import ROOT
from sightline.files import exclusive_home

OUT = ROOT / ".local" / "library-proof"


def verify_saved(home: Path):
    with exclusive_home(home), closing(sqlite3.connect(home / "sightline.sqlite3")) as db:
        rows = db.execute("SELECT title,report FROM photo_reports").fetchall()
        if len(rows) != 1:
            raise ValueError("Expected one saved report.")
        title, body = rows[0]
        parsed = json.loads(body)
        if (title, parsed) != (
            json.loads((OUT / "report.json").read_bytes())["title"],
            json.loads((OUT / "report.json").read_bytes())["report"],
        ):
            raise ValueError("Database differs from browser export.")
        # Compare the count of every stored entity to the three bundled studies.
        counts = {
            table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in ("media", "runs", "studies", "photo_reports", "pending_files", "shelf_reports")
        }
        if (
            counts["media"],
            counts["runs"],
            counts["studies"],
            counts["pending_files"],
            counts["shelf_reports"],
        ) != (3, 12, 3, 0, 0):
            raise ValueError(f"Unexpected extra writes: {counts}")
        files = [
            p.name
            for p in home.rglob("*")
            if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png"}
        ]
        if files:
            raise ValueError("Unexpected stored images.")
        print("Verified SQLite after shutdown:", counts, flush=True)


async def phase(action: str):
    with socket.create_server((HOST, 0)) as listener:
        port = listener.getsockname()[1]
        config = uvicorn.Config(
            "sightline.app:create_app",
            factory=True,
            host=HOST,
            port=port,
            log_level="warning",
            proxy_headers=False,
            access_log=False,
        )
        server = LocalServer(config, launch_browser=False)
        task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            while not server.started:
                if task.done():
                    await task
                    raise RuntimeError("Server unavailable.")
                await asyncio.sleep(0.05)
            await asyncio.to_thread(
                subprocess.run,
                ["node", "scripts/library-proof.mjs", action, str(port)],
                cwd=ROOT,
                check=True,
                timeout=200,
            )
        finally:
            server.should_exit = True
            await task


def main():
    if sys.flags.optimize:
        raise SystemExit("Run without -O.")
    OUT.mkdir(exist_ok=True, parents=True)
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("OPENAI_", "SIGHTLINE_HOME", "SIGHTLINE_PORT"))
    }
    with TemporaryDirectory(prefix="shelf ", dir=OUT) as temporary:
        path = Path(temporary)
        env["SIGHTLINE_HOME"] = str(path)
        for action in ("save", "reopen"):
            subprocess.run(
                [sys.executable, "-m", "scripts.library_story", "--phase", action],
                check=True,
                cwd=ROOT,
                env=env,
                timeout=240,
            )
            verify_saved(path)
    assets = sorted(p for p in (ROOT / "dist").rglob("*") if p.is_file())
    record = {a.relative_to(ROOT).as_posix(): hashlib.sha256(a.read_bytes()).hexdigest() for a in assets}
    (OUT / "ui.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=["save", "reopen"], help=argparse.SUPPRESS)
    mode = parser.parse_args().phase
    if mode:
        working = Path(os.environ["SIGHTLINE_HOME"]).resolve()
        if (
            working.parent != OUT.resolve()
            or not working.name.startswith("shelf ")
            or os.environ.get("OPENAI_API_KEY")
        ):
            raise SystemExit("Use the temporary proof driver.")
        asyncio.run(phase(mode), loop_factory=LOCAL_LOOP_FACTORY)
    else:
        main()
