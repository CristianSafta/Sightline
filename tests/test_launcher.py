"""Loopback startup checks. Never open a browser or use the operator's workspace."""

import asyncio
import json
import secrets
import socket
import struct
import sys
from concurrent.futures import Future
from http.client import HTTPConnection
from unittest.mock import Mock

import pytest
import uvicorn

from sightline import __main__ as launcher
from sightline import app
from sightline.files import exclusive_home
from sightline.gaze import intel


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("SIGHTLINE_DEVICE", raising=False)
    monkeypatch.delenv("SIGHTLINE_PORT", raising=False)
    monkeypatch.setenv("SIGHTLINE_MODEL_DIR", str(tmp_path / "models"))
    monkeypatch.setenv("SIGHTLINE_HOME", str(tmp_path / "library"))
    index = tmp_path / "dist" / "index.html"
    index.parent.mkdir()
    index.write_text("Test workspace")
    monkeypatch.setattr(launcher, "INDEX", index)
    monkeypatch.setattr(launcher.webbrowser, "open", Mock())
    monkeypatch.setattr(uvicorn.Config, "configure_logging", lambda self: None)


def test_occupied_port_never_opens_existing_library_or_touches_new_one(tmp_path, capsys):
    with socket.create_server(("127.0.0.1", 0)) as busy:
        port = busy.getsockname()[1]
        with pytest.raises(SystemExit) as exc:
            launcher.main(["--port", str(port), "--open", "--auto-device"])
        assert exc.value.code == 2
        message = capsys.readouterr().err
        assert str(port) in message and "SIGHTLINE_PORT" in message
        launcher.webbrowser.open.assert_not_called()
        assert not (tmp_path / "library").exists()
        busy.setblocking(False)
        with pytest.raises(BlockingIOError):
            busy.accept()


@pytest.mark.parametrize("port", ["0", "65536", "bad"])
def test_invalid_port_has_a_cli_error(monkeypatch, port, capsys):
    monkeypatch.setenv("SIGHTLINE_PORT", port)
    with pytest.raises(SystemExit) as exc:
        launcher.main(["--open"])
    assert exc.value.code == 2
    assert "port" in capsys.readouterr().err
    launcher.webbrowser.open.assert_not_called()


@pytest.mark.parametrize("astra", [False, True])
def test_open_reaches_this_process_after_startup(monkeypatch, tmp_path, capsys, astra):
    opened = Future()
    secret = "sk-" + secrets.token_hex(21)
    prompt = Mock(return_value=secret)
    monkeypatch.setattr(launcher, "visit_api_key", prompt)
    factory = app.create_app

    def workspace(**kwargs):
        return factory(demo=None, ui=launcher.INDEX.parent, **kwargs)

    monkeypatch.setattr(app, "create_app", workspace)
    # Keep the ephemeral port allocated, so no other process can win a race with the test.
    with socket.create_server(("127.0.0.1", 0)) as listener:
        port = listener.getsockname()[1]
        bind = Mock(return_value=listener)
        monkeypatch.setattr(launcher.socket, "create_server", bind)
        monkeypatch.setenv("SIGHTLINE_PORT", str(port))

        def browser(url):
            client = HTTPConnection("127.0.0.1", port, timeout=5)
            try:
                client.request("GET", "/")
                assert client.getresponse().read() == b"Test workspace"
                client.request("GET", "/api/health")
                res = client.getresponse()
                name = json.loads(res.read())["application"]
                client.request("GET", "/api/catalog")
                catalog = client.getresponse().read()
                assert secret.encode() not in catalog
                assert json.loads(catalog)["visit_astra"] is astra
                opened.set_result((url, res.status, name))
            except Exception as exc:
                opened.set_exception(exc)
            finally:
                client.close()
            return True

        async def finish_after_request(server):
            assert server.started
            await asyncio.wait_for(asyncio.wrap_future(opened), 10)

        monkeypatch.setattr(launcher.webbrowser, "open", browser)
        monkeypatch.setattr(uvicorn.Server, "main_loop", finish_after_request)
        launcher.main(["--open", "--astra"] if astra else ["--open"])
        assert prompt.call_count == int(astra)
        captured = capsys.readouterr()
        assert secret not in captured.out + captured.err
        bind.assert_called_once_with(("127.0.0.1", port))
        route = "#/analyze" if astra else ""
        assert opened.result() == (f"http://127.0.0.1:{port}/{route}", 200, "sightline")
        assert (tmp_path / "library").is_dir()
        assert listener.fileno() == -1


def test_missing_ui_has_build_instructions_instead_of_opening_a_404(monkeypatch, capsys):
    launcher.INDEX.unlink()
    with socket.create_server(("127.0.0.1", 0)) as listener:
        monkeypatch.setattr(launcher.socket, "create_server", Mock(return_value=listener))
        with pytest.raises(SystemExit) as exc:
            launcher.main(["--open"])
        assert exc.value.code == 2
        assert "pnpm build" in capsys.readouterr().err
        launcher.webbrowser.open.assert_not_called()
        assert listener.fileno() == -1


def test_failed_startup_never_opens_browser_and_releases_port(monkeypatch):
    with socket.create_server(("127.0.0.1", 0)) as listener:
        monkeypatch.setattr(launcher.socket, "create_server", Mock(return_value=listener))
        monkeypatch.setattr(launcher.LocalServer, "run", lambda self, sockets: None)
        with pytest.raises(SystemExit, match="could not start"):
            launcher.main(["--open"])
        launcher.webbrowser.open.assert_not_called()
        assert listener.fileno() == -1


def test_locked_library_on_another_port_never_opens_browser(monkeypatch, tmp_path):
    with socket.create_server(("127.0.0.1", 0)) as listener, exclusive_home(tmp_path / "library"):
        port = listener.getsockname()[1]
        monkeypatch.setattr(launcher.socket, "create_server", Mock(return_value=listener))
        with pytest.raises(SystemExit) as exc:
            launcher.main(["--port", str(port), "--open"])
        assert exc.value.code
        launcher.webbrowser.open.assert_not_called()
        assert listener.fileno() == -1


def test_browser_failure_offers_manual_address(capsys):
    launcher.webbrowser.open.side_effect = OSError("No browser")
    launcher.open_browser("http://127.0.0.1:9876/")
    assert "http://127.0.0.1:9876/" in capsys.readouterr().err


def test_auto_device_respects_configured_model_dir_and_explicit_device(monkeypatch, tmp_path):
    check = Mock(return_value=None)
    monkeypatch.setattr(intel, "setup_error", check)
    launcher.auto_device()
    check.assert_not_called()
    directory = tmp_path / "models"
    directory.mkdir()
    (directory / "gazelle-v1.json").write_text("{}")
    monkeypatch.setenv("SIGHTLINE_DEVICE", "cpu")
    launcher.auto_device()
    check.assert_not_called()
    assert launcher.os.environ["SIGHTLINE_DEVICE"] == "cpu"
    monkeypatch.delenv("SIGHTLINE_DEVICE")
    check.return_value = "Stale manifest"
    launcher.auto_device()
    assert launcher.os.environ.get("SIGHTLINE_DEVICE", "cpu") == "cpu"
    check.return_value = None
    launcher.auto_device()
    assert launcher.os.environ["SIGHTLINE_DEVICE"] == "intel-gpu"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows 3.12 Proactor close race")
def test_reset_after_half_close_releases_library(monkeypatch, tmp_path):
    """Close a keep-alive with FIN then reset while the server still owns it."""
    errors = []
    workspace = app.create_app(demo=None, ui=launcher.INDEX.parent)
    monkeypatch.setattr(app, "create_app", lambda: workspace)

    def disconnect(port):
        with socket.create_connection((launcher.HOST, port), timeout=5) as peer:
            peer.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("HH", 1, 0))
            peer.sendall(b"GET /api/health HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
            reply = bytearray()
            while b"\r\n\r\n" not in reply:
                chunk = peer.recv(1024)
                assert chunk
                reply.extend(chunk)
            assert reply.startswith(b"HTTP/1.1 200")
            peer.shutdown(socket.SHUT_WR)

    async def reset_keepalives(server):
        loop = asyncio.get_running_loop()
        assert isinstance(loop, asyncio.SelectorEventLoop)
        loop.set_exception_handler(lambda _, context: errors.append(context["message"]))
        for _ in range(12):
            await asyncio.to_thread(disconnect, server.config.port)

    original = uvicorn.Server.shutdown

    async def bounded_shutdown(server, sockets=None):
        # Only bound the test. A regression should fail promptly, without a production
        # deadline on active requests or on the library's cleanup.
        await asyncio.wait_for(original(server, sockets=sockets), timeout=10)

    monkeypatch.setattr(uvicorn.Server, "main_loop", reset_keepalives)
    monkeypatch.setattr(uvicorn.Server, "shutdown", bounded_shutdown)
    with socket.create_server((launcher.HOST, 0)) as listener:
        port = listener.getsockname()[1]
        monkeypatch.setattr(launcher.socket, "create_server", Mock(return_value=listener))
        launcher.main(["--port", str(port)])
    assert errors == []
    with exclusive_home(tmp_path / "library"):
        assert (tmp_path / "library" / "sightline.sqlite3").is_file()
