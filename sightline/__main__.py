"""Start one local Sightline workspace and open only this process's listener."""

import argparse
import asyncio
import getpass
import os
import socket
import sys
import warnings
import webbrowser
from pathlib import Path
from threading import Thread

import uvicorn

HOST = "127.0.0.1"
# A Windows 3.12 Proactor close after a peer reset can skip server detach.
# Uvicorn then waits forever before releasing the library. This desktop server
# only needs sockets. Keep normal draining for real requests and jobs.
LOCAL_LOOP = "asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto"
# Tests that embed the ASGI server call asyncio.run themselves, bypassing Config.loop.
LOCAL_LOOP_FACTORY = asyncio.SelectorEventLoop if sys.platform == "win32" else None
INDEX = Path(__file__).resolve().parents[1] / "dist" / "index.html"


def auto_device():
    """The Windows launcher may select a prepared Intel graph. Explicit settings win."""
    if os.environ.get("SIGHTLINE_DEVICE"):
        return
    os.environ.pop("SIGHTLINE_DEVICE", None)
    from sightline.gaze.intel import GRAPH, setup_error
    from sightline.gaze.weights import model_dir

    if (model_dir() / f"{GRAPH}.json").is_file():
        if setup_error() is None:
            os.environ["SIGHTLINE_DEVICE"] = "intel-gpu"
        else:
            print("Intel setup unavailable. Using the default CPU configuration.", flush=True)


def open_browser(url: str):
    try:
        if webbrowser.open(url):
            return
    except (OSError, webbrowser.Error):
        pass
    print(f"Could not start the browser. Open {url} manually.", file=sys.stderr, flush=True)


def visit_api_key() -> str:
    """Fail closed rather than falling back to echoed input or command-line arguments."""
    if not sys.stdin or not sys.stdin.isatty():
        raise SystemExit("Start the Astra launcher in an interactive terminal.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            key = getpass.getpass("OpenAI project key for this session (hidden, press Enter): ").strip()
        except (getpass.GetPassWarning, OSError, EOFError, KeyboardInterrupt):
            raise SystemExit("Secure key entry cancelled or unavailable.") from None
    if not (
        key.startswith("sk-")
        and 20 <= len(key) <= 4096
        and key.isascii()
        and key.isprintable()
        and " " not in key
    ):
        raise SystemExit("Expected an OpenAI project key. No connection was made.")
    return key


class LocalServer(uvicorn.Server):
    def __init__(self, config: uvicorn.Config, *, launch_browser: bool, shopper: bool = False):
        super().__init__(config)
        self.launch_browser = launch_browser
        self.shopper = shopper

    async def main_loop(self):
        # Uvicorn enters this loop after lifespan startup and listener registration.
        url = f"http://{HOST}:{self.config.port}/"
        if self.shopper and INDEX.is_file():
            url += "#/analyze"
        endpoint = url if INDEX.is_file() else url + "api/health"
        print(f"Sightline is ready at {endpoint} (Ctrl+C to stop).", flush=True)
        if self.launch_browser:
            Thread(target=open_browser, args=(url,), daemon=True).start()
        await super().main_loop()


def main(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(
        prog="python -m sightline", description="Start the loopback-only Sightline workspace."
    )
    parser.add_argument("--open", action="store_true", help="Open a local browser after startup.")
    parser.add_argument(
        "--astra", action="store_true", help="Open video analysis with a hidden session key."
    )
    parser.add_argument(
        "--port",
        type=int,
        default=os.getenv("SIGHTLINE_PORT") or "8765",
        help="Listen on this local port. Defaults to SIGHTLINE_PORT or 8765.",
    )
    parser.add_argument(
        "--auto-device", action="store_true", help="Use a verified Intel GPU setup if available."
    )
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error("Choose a TCP port between 1 and 65535.")

    # Reserve the port before touching any data. An existing Sightline server could
    # be running a different build, library or API configuration.
    try:
        listener = socket.create_server((HOST, args.port))
    except OSError:
        parser.error(
            f"Port {args.port} on {HOST} is busy or unavailable. Close the other server or "
            "choose another port with --port or SIGHTLINE_PORT."
        )
    with listener:
        if args.open and not INDEX.is_file():
            parser.error(
                "The interface is missing. Run pnpm install --frozen-lockfile and pnpm build "
                "in the project folder before using --open."
            )
        if args.auto_device:
            auto_device()
        factory = "sightline.app:create_app"
        if args.astra:
            from sightline.app import create_app
            from sightline.astra.client import available

            if not available():
                key = visit_api_key()

                def with_visit_key():
                    nonlocal key
                    app = create_app(visit_key=key)
                    key = None
                    return app

                factory = with_visit_key
        config = uvicorn.Config(
            factory,
            factory=True,
            host=HOST,
            port=args.port,
            proxy_headers=False,
            access_log=False,
            loop=LOCAL_LOOP,
            workers=1,
        )
        server = LocalServer(config, launch_browser=args.open, shopper=args.astra)
        try:
            server.run(sockets=[listener])
        except KeyboardInterrupt:
            return
        if not server.started:
            raise SystemExit("Sightline could not start. Check the messages above.")


if __name__ == "__main__":
    main()
