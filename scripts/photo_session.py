"""Run a photographic survey exercise in a fresh loopback server and browser."""

import asyncio
import multiprocessing
import os
import socket
import subprocess
import sys
from pathlib import Path

import uvicorn

from sightline.__main__ import HOST, LOCAL_LOOP_FACTORY, LocalServer
from sightline.app import ROOT, create_app


async def phase(driver: str, action: str, ui: Path, paths: tuple[Path, ...], timeout: int):
    with socket.create_server((HOST, 0)) as listener:
        port = listener.getsockname()[1]
        config = uvicorn.Config(
            create_app(ui=ui),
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
                ["node", "scripts/" + driver, action, str(port), *paths],
                cwd=ROOT,
                check=True,
                timeout=timeout,
            )
        finally:
            server.should_exit = True
            await task


def serve(*args):
    blocked = []

    def local_only(event, values):
        if event == "socket.connect" and values[1][0] != HOST:
            blocked.append(event)
            raise PermissionError("Nonlocal connection blocked.")

    for key in list(os.environ):
        if key.upper().startswith("OPENAI_"):
            del os.environ[key]
    sys.addaudithook(local_only)
    asyncio.run(phase(*args), loop_factory=LOCAL_LOOP_FACTORY)
    assert not blocked


def launch(driver: str, action: str, ui: Path, *paths: Path, timeout: int = 180):
    if driver not in {"batch-proof.mjs", "field-browser.mjs", "visit-browser.mjs", "shopper-proof.mjs"}:
        raise ValueError("Unknown browser exercise.")
    if not os.environ.get("SIGHTLINE_HOME"):
        raise ValueError("Set a temporary library before launch.")
    args = (driver, action, ui, paths, timeout)
    # Each server gets a new process, application, browser, and loopback port.
    process = multiprocessing.get_context("spawn").Process(target=serve, args=args)
    process.start()
    process.join(timeout + 35)
    if process.is_alive():
        process.terminate()
        process.join()
        raise TimeoutError("Proof did not finish.")
    if process.exitcode:
        raise SystemExit(process.exitcode)
