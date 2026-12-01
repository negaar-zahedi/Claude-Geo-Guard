import http.client
import json
import threading

import pytest

from claude_geo_guard import config, logs
from claude_geo_guard.app.server import ASSETS, make_server
from claude_geo_guard.app.service import GuardService


def test_interface_texts_are_one_editable_json_file():
    data = json.loads((ASSETS / "i18n.json").read_text(encoding="utf-8"))
    assert set(data) == {"en", "fa"}
    assert set(data["en"]) == set(data["fa"])
    assert data["en"]["home.checkNow"]
    assert data["fa"]["home.checkNow"]
    assert "کلود" not in json.dumps(data["fa"], ensure_ascii=False)
    assert data["fa"]["activity.emptyHelp"] == ""
    for key in ("about.bestEffort", "about.bestEffortText", "diagnostics.intro"):
        assert key not in data["en"] and key not in data["fa"]
    # The window must have exactly one source of truth for copy.
    source = (ASSETS / "app.js").read_text(encoding="utf-8")
    assert "GUARD_I18N" not in source
    assert "i18n.json" in source


def test_state_describes_a_fresh_machine(isolated):
    state = GuardService(isolated).state()
    assert state["installed"] is False
    assert state["enabled"] is True
    assert state["config"]["allowed_country"] == config.DEFAULTS["allowed_country"]
    assert state["monitor"]["expected"] is False
    assert "GB" in state["countries"]
    assert state["platform"] in {"darwin", "linux", "win32"}


def test_settings_are_validated_and_persisted(isolated):
    service = GuardService(isolated)
    updated = service.update({"allowed_country": "DE", "interval": 30})
    assert updated["allowed_country"] == "DE"
    assert config.load(isolated)["interval"] == 30
    with pytest.raises(ValueError):
        service.update({"allowed_country": "UK"})
    with pytest.raises(ValueError):
        service.update({"not_a_setting": True})


def test_update_keeps_the_rest_of_the_policy(isolated):
    service = GuardService(isolated)
    service.update({"allowed_country": "DE", "allowed_ips": ["1.1.1.1"]})
    changed = service.update({"interval": 60})
    assert changed["allowed_country"] == "DE"
    assert changed["allowed_ips"] == ["1.1.1.1"]
    assert changed["interval"] == 60


def _request(server, method, path, body=None, headers=None, host=None):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
    headers = dict(headers or {})
    if method == "POST":
        headers.setdefault("Content-Type", "application/json")
        body = json.dumps(body or {}).encode()
    try:
        if host is None:
            connection.request(method, path, body=body, headers=headers)
        else:
            connection.putrequest(method, path, skip_host=True)
            connection.putheader("Host", host)
            for name, value in headers.items():
                connection.putheader(name, value)
            if body is not None:
                connection.putheader("Content-Length", str(len(body)))
            connection.endheaders(body)
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def _serve(server):
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    return worker


def test_server_rejects_missing_token_and_wrong_host(isolated):
    server = make_server(GuardService(isolated), "token-123", port=0)
    worker = _serve(server)
    try:
        port = server.server_address[1]
        status, _ = _request(server, "POST", "/token-123/api/check")
        assert status == 403
        status, body = _request(server, "GET", "/token-123/api/state", host="evil.example")
        assert status == 421
        status, body = _request(server, "GET", "/token-123/api/ping")
        assert status == 200 and json.loads(body)["ok"] is True
        status, _ = _request(server, "GET", "/wrong/api/ping")
        assert status == 404
        status, _ = _request(
            server, "POST", "/token-123/api/detect", headers={"X-Guard-Token": "token-123"}
        )
        assert status == 200
        status, _ = _request(
            server, "POST", "/token-123/api/detect", headers={"X-Guard-Token": "nope"}
        )
        assert status == 403
        assert port
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)


def test_server_never_serves_files_outside_the_allowlist(isolated):
    server = make_server(GuardService(isolated), "token", port=0)
    worker = _serve(server)
    try:
        for name in ("../app.py", "..%2fapp.py", "server.py", "%2e%2e/app.py"):
            status, _ = _request(server, "GET", f"/token/assets/{name}")
            assert status == 404
        status, _ = _request(server, "GET", "/token/assets/app.css")
        assert status == 200
        status, body = _request(server, "GET", "/token/assets/i18n.json")
        assert status == 200 and set(json.loads(body)) == {"en", "fa"}
    finally:
        server.shutdown()
        server.server_close()
        worker.join(timeout=2)


def test_logs_are_parsed_and_filtered(isolated):
    target = logs.path(isolated)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        '2026-01-01T00:00:00Z {"event": "monitor_ready"}\n'
        '2026-02-01T00:00:00Z {"event": "runtime_check", "allowed": true, "reason": "ok"}\n'
    )
    records = logs.entries(isolated)
    assert [record["event"] for record in records] == ["monitor_ready", "runtime_check"]
    assert records[1]["allowed"] is True
    assert [record["event"] for record in logs.entries(isolated, since="2026-01-15")] == [
        "runtime_check"
    ]
    assert "runtime_check" in logs.text(isolated)
