"""A loopback-only HTTP surface with an unguessable path token.

Nothing is ever served from an arbitrary path: the asset names are a fixed
allowlist, the Host header must name loopback, and state-changing requests must
carry the token in a header as well as in the URL.
"""

import hmac
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from .service import Busy

ASSETS = Path(__file__).with_name("assets")
TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".json": "application/json; charset=utf-8",
    ".woff2": "font/woff2",
}
FILES = {"index.html", "app.css", "app.js", "i18n.json", "logo.svg", "favicon.svg"}
MAX_BODY = 256 * 1024

SECURITY = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; "
        "frame-ancestors 'none'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Opener-Policy": "same-origin",
}


class GuardServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, service, token):
        super().__init__(address, Handler)
        self.service = service
        self.token = token
        self.touched = time.monotonic()
        self.stopping = threading.Event()

    def ping(self):
        self.touched = time.monotonic()

    def stop(self):
        if not self.stopping.is_set():
            self.stopping.set()
            threading.Thread(target=self.shutdown, daemon=True).start()


class Handler(BaseHTTPRequestHandler):
    server_version = "ClaudeGuard"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def log_message(self, *_args):
        pass

    def do_GET(self):
        self._dispatch("GET")

    def do_POST(self):
        self._dispatch("POST")

    def _dispatch(self, method):
        self.server.ping()
        try:
            status, headers, body = self._route(method)
        except Busy as error:
            status, headers, body = self._json(409, {"ok": False, "error": str(error)})
        except ValueError as error:
            status, headers, body = self._json(400, {"ok": False, "error": str(error)})
        except Exception as error:  # noqa: BLE001 - never leak a traceback to the page
            status, headers, body = self._json(
                500, {"ok": False, "error": f"{type(error).__name__}: {error}"}
            )
        self._send(status, headers, body)

    def _send(self, status, headers, body):
        try:
            self.send_response(status)
            for name, value in {**SECURITY, **headers}.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, status, payload):
        return (
            status,
            {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store"},
            json.dumps(payload, ensure_ascii=False).encode(),
        )

    def _host_ok(self):
        host = (self.headers.get("Host") or "").strip().lower()
        port = self.server.server_address[1]
        return host in {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}

    def _route(self, method):
        if not self._host_ok():
            return self._json(421, {"ok": False, "error": "unexpected host"})
        url = urlsplit(self.path)
        token = f"/{self.server.token}"
        path = unquote(url.path)
        if path == token:
            return 302, {"Location": token + "/"}, b""
        if not path.startswith(token + "/"):
            return self._json(404, {"ok": False, "error": "not found"})
        rest = path[len(token) + 1 :]
        if method == "GET":
            return self._get(rest, parse_qs(url.query))
        return self._post(rest)

    def _get(self, rest, query):
        service = self.server.service
        if rest in {"", "index.html"}:
            return self._asset("index.html")
        if rest.startswith("assets/"):
            name = rest[len("assets/") :]
            if name not in FILES:
                return self._json(404, {"ok": False, "error": "not found"})
            return self._asset(name)
        if rest == "api/ping":
            return self._json(200, {"ok": True})
        if rest == "api/state":
            return self._json(200, {"ok": True, "result": service.state()})
        if rest == "api/logs":
            try:
                lines = int((query.get("lines") or ["200"])[0])
            except ValueError:
                lines = 200
            return self._json(200, {"ok": True, "result": service.logs(lines)})
        return self._json(404, {"ok": False, "error": "not found"})

    def _post(self, rest):
        supplied = self.headers.get("X-Guard-Token", "")
        if not hmac.compare_digest(supplied, self.server.token):
            return self._json(403, {"ok": False, "error": "missing token"})
        if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
            return self._json(415, {"ok": False, "error": "expected application/json"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length < 0 or length > MAX_BODY:
            return self._json(413, {"ok": False, "error": "request too large"})
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw or b"{}")
        except ValueError:
            return self._json(400, {"ok": False, "error": "invalid JSON"})
        if not isinstance(payload, dict):
            return self._json(400, {"ok": False, "error": "expected an object"})
        service = self.server.service
        routes = {
            "api/check": lambda: service.check_now(),
            "api/settings": lambda: service.update(payload.get("settings")),
            "api/enabled": lambda: service.set_enabled(payload.get("enabled")),
            "api/install": lambda: service.install(payload.get("options") or {}),
            "api/uninstall": lambda: service.uninstall(),
            "api/diagnostics": lambda: service.diagnostics(),
            "api/detect": lambda: service.detect(),
        }
        if rest == "api/quit":
            self.server.stop()
            return self._json(200, {"ok": True, "result": {"closing": True}})
        handler = routes.get(rest)
        if handler is None:
            return self._json(404, {"ok": False, "error": "not found"})
        return self._json(200, {"ok": True, "result": handler()})

    def _asset(self, name):
        path = ASSETS / name
        try:
            body = path.read_bytes()
        except OSError:
            return self._json(404, {"ok": False, "error": "not found"})
        mime = TYPES.get(path.suffix, "application/octet-stream")
        return 200, {"Content-Type": mime, "Cache-Control": "no-cache"}, body


def make_server(service, token, port=0, host="127.0.0.1"):
    return GuardServer((host, port), service, token)


def serve_idle(server, timeout, poll=5.0):
    def watch():
        while not server.stopping.is_set():
            if time.monotonic() - server.touched >= timeout:
                server.stop()
                return
            server.stopping.wait(poll)

    worker = threading.Thread(target=watch, daemon=True)
    worker.start()
    return worker
