import sys
from importlib import import_module

SYSTEMS = {"linux": "linux", "darwin": "macos", "win32": "windows"}
# Adapters that only exist where the operating system provides the primitive.
LIMITS = {
    "darwin": {
        "environment",
        "networking",
        "dialogs",
        "processes",
        "service",
        "application",
    },
    "win32": {
        "environment",
        "networking",
        "dialogs",
        "processes",
        "service",
        "application",
        "containment",
        "path_env",
    },
    "linux": {
        "environment",
        "networking",
        "dialogs",
        "processes",
        "service",
        "containment",
        "desktop_entries",
        "systemd",
    },
}


class Unroutable(RuntimeError):
    """Public destinations are deliberately unreachable, e.g. a VPN kill switch."""


def backend(name):
    if sys.platform not in SYSTEMS:
        raise ValueError("supported platforms: Linux, macOS and Windows")
    if name not in LIMITS[sys.platform]:
        label = "macOS" if sys.platform == "darwin" else "Windows"
        if sys.platform == "darwin":
            raise ValueError(f"{label} Desktop support is unavailable; use --skip-desktop")
        raise ValueError(f"{label} does not provide the {name} adapter")
    return import_module(f"{__name__}.{SYSTEMS[sys.platform]}.{name}")


def snapshot():
    return backend("networking").snapshot()


def scan(*args):
    return backend("processes").scan(*args)


def terminate(*args, **kwargs):
    return backend("processes").terminate(*args, **kwargs)


def pause(processes, binaries=frozenset()):
    """Freeze network-capable processes where supported; returns those paused."""
    adapter = backend("processes")
    return adapter.pause(processes, binaries) if hasattr(adapter, "pause") else []


def resume(processes):
    adapter = backend("processes")
    if hasattr(adapter, "resume"):
        adapter.resume(processes)


def watch(callback):
    """Call back on kernel routing changes, or return None when unsupported."""
    adapter = backend("networking")
    return adapter.Watcher(callback) if hasattr(adapter, "Watcher") else None
