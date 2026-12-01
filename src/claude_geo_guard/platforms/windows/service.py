"""Per-user background monitor: a hidden logon command in HKCU, not an admin service."""

import subprocess
import time

from . import processes
from .environment import broadcast_environment

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "ClaudeGeoGuard"
VBS = "claude-geo-guard.vbs"


def vbs(paths):
    return paths.bin / VBS


def contents(paths):
    command = str(paths.bin / "claude-geo-guard.cmd")
    escaped = command.replace('"', '""')
    return (
        'Set shell = CreateObject("WScript.Shell")\r\n'
        f'shell.Run """{escaped}"" monitor", 0, False\r\n'
    ).encode()


def logon_command(paths):
    return subprocess.list2cmdline(["wscript.exe", "//B", "//Nologo", str(vbs(paths))])


def read():
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return winreg.QueryValueEx(key, VALUE)[0]
    except OSError:
        return None


def write(value):
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if value is None:
            try:
                winreg.DeleteValue(key, VALUE)
            except OSError:
                pass
        else:
            winreg.SetValueEx(key, VALUE, 0, winreg.REG_SZ, value)
    broadcast_environment()


def installed(paths):
    return read() == logon_command(paths)


def start(paths):
    if not vbs(paths).is_file():
        raise ValueError("monitor launcher is missing; rerun install")
    subprocess.Popen(
        ["wscript.exe", "//B", "//Nologo", str(vbs(paths))],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
    )
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if healthy(paths):
            return
        time.sleep(0.1)
    raise ValueError("Windows monitor did not report that it is ready")


def stop(paths):
    pid = monitor_pid(paths)
    if pid is None:
        return
    current = processes.inspect(pid)
    if current is not None:
        processes.terminate([current], grace=3)
    for _ in range(50):
        if not healthy(paths):
            return
        time.sleep(0.1)


def monitor_pid(paths):
    import json

    from ...storage import read as read_file

    try:
        data = json.loads(read_file(paths.monitor_health) or b"{}")
    except (OSError, ValueError):
        return None
    pid = data.get("pid")
    return pid if isinstance(pid, int) else None


def healthy(paths):
    from ...health import current

    try:
        return current(paths)[0] == "ready"
    except (OSError, ValueError):
        return False


def active(paths):
    return installed(paths) and healthy(paths)


def status(paths):
    if not installed(paths):
        return ""
    return "running" if healthy(paths) else "installed"


def best_effort(*_args):
    return False


__all__ = [
    "RUN_KEY",
    "VALUE",
    "VBS",
    "active",
    "best_effort",
    "contents",
    "healthy",
    "installed",
    "logon_command",
    "read",
    "start",
    "status",
    "stop",
    "vbs",
    "write",
]
