import sys
from pathlib import Path

import pytest

from claude_geo_guard import installer, paths as paths_module, timezone
from claude_geo_guard.paths import Paths
from claude_geo_guard.platforms import Unroutable, backend
from claude_geo_guard.platforms.windows import application, networking, processes, service

WINDOWS_ROUTES = {
    "routes": [
        {
            "AddressFamily": 2,
            "DestinationPrefix": "0.0.0.0/0",
            "NextHop": "192.0.2.1",
            "InterfaceIndex": 7,
            "RouteMetric": 25,
        },
        {
            "AddressFamily": "IPv6",
            "DestinationPrefix": "::/0",
            "NextHop": "fe80::1",
            "InterfaceIndex": 7,
            "RouteMetric": 25,
        },
        {
            "AddressFamily": 2,
            "DestinationPrefix": "192.0.2.0/24",
            "NextHop": "0.0.0.0",
            "InterfaceIndex": 7,
            "RouteMetric": 0,
        },
    ],
    "addresses": [
        {
            "AddressFamily": 2,
            "InterfaceIndex": 7,
            "IPAddress": "192.0.2.5",
            "PrefixLength": 24,
            "AddressState": "Preferred",
        },
        {
            "AddressFamily": 23,
            "InterfaceIndex": 7,
            "IPAddress": "2001:db8::5",
            "PrefixLength": 64,
            "AddressState": "Preferred",
        },
    ],
    "adapters": [{"InterfaceIndex": 7, "Status": "Up"}],
}


def test_backend_routes_to_windows(monkeypatch):
    monkeypatch.setattr("claude_geo_guard.platforms.sys.platform", "win32")
    module = backend("environment")
    assert module.__name__.endswith("platforms.windows.environment")


def test_macos_only_adapters_are_not_offered(monkeypatch):
    monkeypatch.setattr("claude_geo_guard.platforms.sys.platform", "win32")
    with pytest.raises(ValueError):
        backend("desktop_entries")


def test_snapshot_reports_both_families(monkeypatch):
    monkeypatch.setattr(networking, "_proxy", dict)
    monkeypatch.setattr(networking, "_query", lambda: WINDOWS_ROUTES)
    state = networking.snapshot()
    assert state.families == (4, 6)
    assert "192.0.2.5" in state.fingerprint


def test_snapshot_detects_a_kill_switch(monkeypatch):
    data = dict(WINDOWS_ROUTES)
    data["routes"] = [
        route
        for route in WINDOWS_ROUTES["routes"]
        if route["DestinationPrefix"] not in {"0.0.0.0/0", "::/0"}
    ]
    monkeypatch.setattr(networking, "_proxy", dict)
    monkeypatch.setattr(networking, "_query", lambda: data)
    with pytest.raises(Unroutable):
        networking.snapshot()


def test_loopback_default_route_is_not_internet(monkeypatch):
    data = dict(WINDOWS_ROUTES)
    data["addresses"] = [
        {
            "AddressFamily": 2,
            "InterfaceIndex": 7,
            "IPAddress": "127.0.0.1",
            "PrefixLength": 8,
            "AddressState": "Preferred",
        }
    ]
    data["routes"] = [WINDOWS_ROUTES["routes"][0]]
    monkeypatch.setattr(networking, "_proxy", dict)
    monkeypatch.setattr(networking, "_query", lambda: data)
    with pytest.raises(Unroutable):
        networking.snapshot()


def test_process_names_survive_windows_path_normalization(monkeypatch):
    # Windows normcase rewrites "/" to "\"; the basename set must still be names.
    monkeypatch.setattr(
        processes.os.path, "normcase", lambda value: str(value).replace("/", "\\").lower()
    )
    assert processes._names({r"C:\Users\me\AppData\Local\AnthropicClaude\claude.exe"}) == {
        "claude.exe"
    }


def test_process_scan_keeps_only_registered_paths_and_children(monkeypatch):
    executable = r"C:\Users\me\AppData\Local\AnthropicClaude\claude.exe"
    found = {
        10: processes.Process(10, 100, 0, executable),
        11: processes.Process(11, 110, 10, executable),
        12: processes.Process(12, 90, 0, executable),
        20: processes.Process(20, 120, 0, r"C:\Windows\notepad.exe"),
    }
    snapshot = [
        (10, 0, "claude.exe"),
        (11, 10, "claude.exe"),
        (12, 0, "claude.exe"),
        (20, 0, "notepad.exe"),
    ]
    monkeypatch.setattr(processes, "_snapshot", lambda: snapshot)
    monkeypatch.setattr(processes, "inspect", lambda pid, check_user=True: found.get(pid))
    selected = processes.scan({executable})
    assert {process.pid for process in selected} == {10, 11, 12}
    assert all(process.executable == executable for process in selected)


def test_refresh_keeps_the_saved_shortcut_and_updates_the_executable(monkeypatch, tmp_path):
    executable = tmp_path / "Claude.exe"
    executable.write_bytes(b"MZ")
    record = {
        "path": "C:/Users/me/Start Menu/Claude.lnk",
        "executable": str(executable),
        "size": 1,
        "modified": 1,
        "publisher": "CN=Anthropic, O=Anthropic",
        "shortcut": {"target": str(executable), "arguments": ""},
    }
    monkeypatch.setattr(
        application,
        "_signature",
        lambda _path: {"status": "Valid", "subject": "CN=Anthropic, O=Anthropic"},
    )
    refreshed = application.refresh(record)
    assert refreshed["path"] == record["path"]
    assert refreshed["shortcut"] == record["shortcut"]
    assert refreshed["size"] == 2
    assert refreshed["modified"] == executable.stat().st_mtime_ns


def test_monitor_launcher_is_hidden(isolated):
    text = service.contents(isolated).decode()
    assert "monitor" in text
    assert text.startswith("Set shell = CreateObject")
    assert ", 0, False" in text


def test_desktop_launcher_waits_for_the_guard(isolated):
    text = application.launcher_contents(isolated).decode()
    assert "desktop" in text
    assert ", 0, True" in text


def test_windows_wrapper_marks_and_forwards_arguments(isolated):
    text = installer.wrapper_contents(isolated, ("code", "--"), windows=True).decode()
    assert "CLAUDE_GEO_GUARD_WRAPPER" in text
    assert text.endswith(" %*\r\n")
    assert "\n" not in text.replace("\r\n", "")


def test_hook_command_uses_a_native_interpreter(monkeypatch):
    monkeypatch.setattr(paths_module.sys, "platform", "win32")
    monkeypatch.setattr(paths_module.sys, "frozen", False, raising=False)
    windows = Paths(
        Path("C:/Users/me"),
        Path("C:/Users/me/AppData/Local"),
        Path("C:/Users/me/AppData/Roaming"),
        Path("C:/Users/me/AppData/Local"),
        installed=True,
    )
    assert windows.hook_command == sys.executable
    assert windows.hook_args[:2] == ["-I", "-B"]
    assert windows.hook_args[-1] == "hook"
    assert "\\" not in windows.hook_args[2]


def test_timezone_override_is_rejected_on_windows(monkeypatch):
    monkeypatch.setattr(timezone.sys, "platform", "win32")
    with pytest.raises(ValueError, match="Windows"):
        timezone.normalize_timezone("Europe/London")
    assert timezone.normalize_timezone("inherit") is None


def test_windows_paths_use_appdata(monkeypatch, tmp_path):
    monkeypatch.setattr(paths_module.sys, "platform", "win32")
    monkeypatch.setattr(paths_module, "_installed", None)
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    current = Paths.current()
    assert current.config == tmp_path / "Roaming"
    assert current.data == tmp_path / "Local"
    assert current.bin == tmp_path / "Local/claude-geo-guard/bin"
    assert current.guard_config.name == "config.json"
    assert current.manifest == tmp_path / "Local/claude-geo-guard/manifest.json"
