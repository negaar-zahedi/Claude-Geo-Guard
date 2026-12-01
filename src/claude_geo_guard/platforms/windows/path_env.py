"""The user PATH entry that makes the guarded `claude` command win."""

import os
from pathlib import Path

from .environment import broadcast_environment

KEY = r"Environment"


def read():
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as key:
            value, _kind = winreg.QueryValueEx(key, "Path")
            return str(value)
    except OSError:
        return ""


def write(value):
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, KEY) as key:
        if value:
            winreg.SetValueEx(key, "Path", 0, winreg.REG_EXPAND_SZ, value)
        else:
            try:
                winreg.DeleteValue(key, "Path")
            except OSError:
                pass
    broadcast_environment()


def entries(value=None):
    raw = read() if value is None else value
    return [part.strip('"') for part in raw.split(";") if part.strip()]


def contains(directory, value=None):
    target = os.path.normcase(str(Path(directory).resolve()))
    return any(os.path.normcase(str(Path(part).resolve())) == target for part in entries(value))


def add(directory):
    """Put the guard first so `claude` resolves to the wrapper, not npm's shim."""
    value = read()
    parts = [part for part in entries(value) if not _same(part, directory)]
    updated = os.pathsep.join([str(directory), *parts]) if parts else str(directory)
    if updated != value:
        write(updated)
    return value


def remove(directory):
    value = read()
    parts = [part for part in entries(value) if not _same(part, directory)]
    updated = os.pathsep.join(parts)
    if updated != value:
        write(updated)


def _same(left, right):
    try:
        target = Path(os.path.expandvars(right))
        return os.path.normcase(str(Path(os.path.expandvars(left)).resolve())) == os.path.normcase(
            str(target.resolve())
        )
    except OSError:
        return False
