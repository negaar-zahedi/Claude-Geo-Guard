"""Everything the window may do, expressed as plain methods with validated input.

The HTTP layer stays thin: it authenticates, decodes JSON, calls one method and
serializes the result. Every method raises ValueError for a user-fixable problem.
"""

import json
import logging
import platform
import sys
import threading
import time
from pathlib import Path

from .. import cli_launcher, config, installer, logs
from ..checker import check
from ..diagnostics import diagnostics
from ..health import current as health_current
from ..policy import COUNTRIES
from ..storage import atomic_write, json_bytes, read

ACTION_TIMEOUT = 120
CHECK_TIMEOUT = 40


class Busy(RuntimeError):
    pass


def _platform_label():
    return {"darwin": "macOS", "win32": "Windows", "linux": "Linux"}.get(sys.platform, sys.platform)


class GuardService:
    def __init__(self, paths):
        self.paths = paths
        self.action = threading.Lock()
        self.checking = threading.Lock()
        self.last_check = None

    # ---- read-only -----------------------------------------------------

    def state(self):
        manifest = self._manifest()
        preferences, error = self._preferences()
        monitor, monitor_reason = self._monitor()
        expected = bool(
            manifest
            and (manifest.get("windows_app") or manifest.get("mac_app") or manifest.get("desktops"))
        )
        if not expected and monitor == "stopped":
            monitor = "off"
        return {
            "version": _version(),
            "platform": sys.platform,
            "platform_label": _platform_label(),
            "architecture": platform.machine(),
            "python": platform.python_version(),
            "paths": {
                "config": str(self.paths.guard_config),
                "data": str(self.paths.root),
                "log": str(logs.path(self.paths)),
            },
            "installed": bool(manifest),
            "enabled": preferences.get("enabled", True),
            "config": preferences,
            "config_error": error,
            "monitor": {
                "status": monitor,
                "reason": monitor_reason,
                "expected": expected,
            },
            "desktop": self._desktop(manifest),
            "claude": self._claude(manifest),
            "last_check": self._last_check(),
            "capabilities": {
                "desktop": sys.platform in {"darwin", "win32", "linux"},
                "notifications": True,
                "pause": sys.platform in {"linux", "win32"},
            },
            "countries": sorted(COUNTRIES),
        }

    def detect(self):
        manifest = self._manifest()
        result = {"cli": self._claude(manifest), "desktop": self._desktop(manifest)}
        result["ready"] = bool(result["cli"].get("found"))
        return result

    def diagnostics(self):
        report = diagnostics(self.paths)
        return report

    def logs(self, lines=200):
        try:
            lines = max(1, min(int(lines), 2000))
        except (TypeError, ValueError):
            lines = 200
        return logs.entries(self.paths, lines)

    # ---- actions -------------------------------------------------------

    def check_now(self):
        if not self.checking.acquire(blocking=False):
            raise Busy("a check is already running")
        try:
            verdict = check()
            record = {"time": time.time(), "verdict": verdict.as_dict()}
            self._save_last(record)
            self._log_check(verdict)
            return record
        finally:
            self.checking.release()

    def update(self, values):
        if not isinstance(values, dict) or not values:
            raise ValueError("no settings were provided")
        unknown = set(values) - set(config.DEFAULTS)
        if unknown:
            raise ValueError("unknown setting: " + ", ".join(sorted(unknown)))
        with self._action():
            current = config.load(self.paths)
            merged = config.validate({**current, **values})
            if merged != current:
                installer.write_config(self.paths, merged)
            return merged

    def set_enabled(self, enabled):
        if not isinstance(enabled, bool):
            raise ValueError("enabled must be true or false")
        with self._action():
            installer.set_enabled(self.paths, enabled)
            return {"enabled": enabled}

    def install(self, options):
        if not isinstance(options, dict):
            raise ValueError("invalid installation options")
        with self._action(timeout=ACTION_TIMEOUT):
            plan = installer.preflight(
                self.paths,
                claude_binary=options.get("claude_binary") or None,
                skip_desktop=bool(options.get("skip_desktop", True)),
                interval=options.get("interval"),
                grace=options.get("grace"),
                country=options.get("country"),
                split_tunnel=options.get("split_tunnel"),
                allowed_ips=options.get("allowed_ips"),
                success_notifications=options.get("success_notifications"),
                offline_notifications=options.get("offline_notifications"),
                timezone=options.get("timezone", "inherit"),
                desktop_app=options.get("desktop_app") or None,
                enabled=options.get("enabled", True),
            )
            result = installer.install(self.paths, plan)
            self._clear_last()
            return result

    def uninstall(self):
        with self._action(timeout=ACTION_TIMEOUT):
            result = installer.uninstall(self.paths)
            self._clear_last()
            return result

    # ---- helpers -------------------------------------------------------

    def _action(self, timeout=30):
        service = self

        class _Action:
            def __enter__(self):
                if not service.action.acquire(timeout=timeout):
                    raise Busy("another guard action is already running")
                return self

            def __exit__(self, *_):
                service.action.release()

        return _Action()

    def _manifest(self):
        try:
            return installer.load_manifest(self.paths)
        except (OSError, ValueError):
            return None

    def _preferences(self):
        try:
            return config.load(self.paths), None
        except (OSError, ValueError) as error:
            return dict(config.DEFAULTS), str(error)

    def _monitor(self):
        try:
            status, reason = health_current(self.paths)
        except (OSError, ValueError, RuntimeError) as error:
            return "unknown", str(error)
        if status == "stopped":
            # Protection runs only while Claude is open on some platforms; the
            # monitor is still expected to be installed.
            manifest = self._manifest()
            if not manifest or not (
                manifest.get("windows_app") or manifest.get("mac_app") or manifest.get("desktops")
            ):
                return "off", None
        return status, reason

    def _claude(self, manifest):
        try:
            binary = cli_launcher.discover(self.paths.bin, (manifest or {}).get("claude_binary"))
        except (ValueError, OSError):
            return {"found": False, "version": None, "path": None}
        return {"found": True, "version": None, "path": str(binary)}

    def _desktop(self, manifest):
        if sys.platform == "win32":
            record = (manifest or {}).get("windows_app")
            return {
                "supported": True,
                "found": bool(record),
                "guarded": bool(record),
                "path": record.get("executable") if record else None,
                "shortcut": record.get("path") if record else None,
            }
        if sys.platform == "darwin":
            record = (manifest or {}).get("mac_app")
            if not record:
                found = any(
                    path.is_dir()
                    for path in (
                        self.paths.home / "Applications/Claude.app",
                        Path("/Applications/Claude.app"),
                    )
                )
                return {
                    "supported": True,
                    "found": found,
                    "guarded": False,
                    "path": None,
                    "shortcut": None,
                }
            return {
                "supported": True,
                "found": True,
                "guarded": True,
                "path": record.get("path"),
                "shortcut": None,
            }
        entries = (manifest or {}).get("desktops") or []
        if not entries and not manifest:
            try:
                from ..platforms import backend

                discovered = backend("desktop_entries").discover(self.paths)
            except (OSError, ValueError, RuntimeError):
                discovered = []
            if discovered:
                return {
                    "supported": True,
                    "found": True,
                    "guarded": False,
                    "path": str(discovered[0].target),
                    "shortcut": None,
                }
        return {
            "supported": True,
            "found": bool(entries),
            "guarded": bool(entries),
            "path": entries[0]["target"] if entries else None,
            "shortcut": None,
        }

    def _last_check(self):
        try:
            raw = read(self.paths.manifest.parent / "last-check.json")
            data = json.loads(raw) if raw else None
        except (OSError, ValueError):
            data = None
        return data if isinstance(data, dict) else None

    def _save_last(self, record):
        try:
            atomic_write(self.paths.manifest.parent / "last-check.json", json_bytes(record))
        except OSError:
            pass

    def _clear_last(self):
        try:
            (self.paths.manifest.parent / "last-check.json").unlink(missing_ok=True)
        except OSError:
            pass

    def _log_check(self, verdict):
        try:
            logs.configure(self.paths)
            logging.getLogger("claude-geo-guard").info(
                json.dumps(
                    {
                        "event": "app_check",
                        "allowed": verdict.allowed,
                        "allowed_country": verdict.allowed_country,
                        "reason": verdict.reason,
                        "countries": verdict.countries,
                        "process_count": 0,
                    }
                )
            )
        except OSError:
            pass


def _version():
    from .. import __version__

    return __version__
