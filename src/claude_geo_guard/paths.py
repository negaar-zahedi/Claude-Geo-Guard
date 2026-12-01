import os
import sys
from dataclasses import dataclass
from pathlib import Path

_installed = None


@dataclass(frozen=True)
class Paths:
    home: Path
    data: Path
    config: Path
    state: Path
    # Set by the installed bootstrap: the caller's environment no longer selects files.
    installed: bool = False
    # Per-user tmpfs for frequently rewritten, disposable state.
    runtime: Path | None = None

    @classmethod
    def current(cls):
        if _installed is not None:
            return _installed
        home = Path.home()
        if sys.platform == "darwin":
            support = home / "Library/Application Support"
            return cls(home, support, support, support / "claude-geo-guard/state")
        if sys.platform == "win32":
            appdata = Path(os.environ.get("APPDATA") or home / "AppData/Roaming")
            local = Path(os.environ.get("LOCALAPPDATA") or home / "AppData/Local")
            return cls(home, local, appdata, local)

        def xdg(name, fallback):
            value = Path(os.environ.get(name) or fallback)
            return value if value.is_absolute() else Path(fallback)

        runtime = os.environ.get("XDG_RUNTIME_DIR")
        return cls(
            home,
            xdg("XDG_DATA_HOME", home / ".local/share"),
            xdg("XDG_CONFIG_HOME", home / ".config"),
            xdg("XDG_STATE_HOME", home / ".local/state"),
            runtime=Path(runtime) if runtime and Path(runtime).is_absolute() else None,
        )

    @classmethod
    def pin(cls, home, data, config, state, runtime=None):
        global _installed
        _installed = cls(
            Path(home),
            Path(data),
            Path(config),
            Path(state),
            installed=True,
            runtime=Path(runtime) if runtime else None,
        )
        return _installed

    @property
    def root(self):
        root = self.data / "claude-geo-guard"
        return root / "runtime" if sys.platform == "darwin" else root

    @property
    def bin(self):
        return (
            (self.data / "claude-geo-guard/bin") if sys.platform == "darwin" else self.root / "bin"
        )

    @property
    def manifest(self):
        if sys.platform == "darwin":
            return self.state / "manifest.json"
        return self.state / "claude-geo-guard/manifest.json"

    @property
    def guard_launcher(self):
        name = "claude-geo-guard.cmd" if sys.platform == "win32" else "claude-geo-guard"
        return self.bin / name

    @property
    def hook_command(self):
        """The hook executable recorded in settings.json.

        On Windows a native interpreter or frozen executable is used instead of
        the .cmd shim, so Claude's shell does not have to quote a path with spaces.
        """
        if sys.platform == "win32":
            return sys.executable
        return str(self.guard_launcher)

    @property
    def hook_args(self):
        if sys.platform != "win32" or getattr(sys, "frozen", False):
            return ["hook"]
        bootstrap = str(self.root / "lib/bootstrap.py").replace("\\", "/")
        return ["-I", "-B", bootstrap, "hook"]

    @property
    def guard_config(self):
        return self.config / "claude-geo-guard/config.json"

    @property
    def settings(self):
        return self.home / ".claude/settings.json"

    @property
    def monitor_health(self):
        return self.manifest.parent / "monitor-health.json"

    @property
    def verdict(self):
        if self.runtime is None:
            return self.manifest.parent / "verdict"
        return self.runtime / "claude-geo-guard/verdict"
