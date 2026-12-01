"""Open the Claude Guard window: one local server, one browser tab, one owner."""

import http.client
import json
import os
import secrets
import webbrowser
from urllib.parse import urlsplit

from ..storage import atomic_write, json_bytes, read
from .server import make_server, serve_idle
from .service import GuardService

RECORD = "app.json"


def record_path(paths):
    return paths.manifest.parent / RECORD


def _existing(paths):
    try:
        data = json.loads(read(record_path(paths)) or b"null")
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("url"), str):
        return None
    return data


def _alive(url):
    """Never use urllib here: a proxy variable must not receive the token."""
    try:
        parts = urlsplit(url)
        connection = http.client.HTTPConnection(parts.hostname, parts.port, timeout=1.5)
        try:
            connection.request("GET", parts.path + "api/ping")
            return connection.getresponse().status == 200
        finally:
            connection.close()
    except (OSError, ValueError, http.client.HTTPException):
        return False


def _pid_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        try:
            from ..platforms import backend

            return backend("processes").inspect(pid) is not None
        except Exception:  # noqa: BLE001
            return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _write(paths, url, token, port):
    atomic_write(
        record_path(paths),
        json_bytes({"pid": os.getpid(), "url": url, "token": token, "port": port}),
    )


def _remove(paths, token):
    try:
        data = json.loads(read(record_path(paths)) or b"null")
        if isinstance(data, dict) and data.get("token") == token:
            record_path(paths).unlink(missing_ok=True)
    except (OSError, ValueError):
        pass


def open_window(paths, port=0, browser=True, idle_timeout=1800):
    if not isinstance(port, int) or not 0 <= port <= 65535:
        raise ValueError("port must be between 0 and 65535")
    existing = _existing(paths)
    if existing and _pid_alive(existing.get("pid")) and _alive(existing["url"]):
        if browser:
            webbrowser.open(existing["url"])
        else:
            print(existing["url"], flush=True)
        return 0
    token = secrets.token_urlsafe(32)
    service = GuardService(paths)
    server = make_server(service, token, port=port)
    url = f"http://127.0.0.1:{server.server_address[1]}/{token}/"
    _write(paths, url, token, server.server_address[1])
    if browser and idle_timeout and idle_timeout > 0:
        serve_idle(server, idle_timeout)
    if browser:
        webbrowser.open(url)
    else:
        print(url, flush=True)
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
        server.server_close()
        _remove(paths, token)
    return 0
