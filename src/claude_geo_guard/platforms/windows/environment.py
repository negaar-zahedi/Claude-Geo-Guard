"""Windows prerequisites and small PowerShell helpers."""

import json
import shutil
import subprocess
import sys


def powershell():
    for name in ("powershell.exe", "powershell", "pwsh.exe", "pwsh"):
        found = shutil.which(name)
        if found:
            return found
    return None


def preflight(*, skip_desktop, desktop_app):
    if skip_desktop and desktop_app:
        raise ValueError("--desktop-app conflicts with --skip-desktop")
    if sys.platform != "win32":
        raise ValueError("Windows adapters require Windows")
    if not shutil.which("curl"):
        raise ValueError("missing curl; Windows 10 version 1803 or later is required")
    if powershell() is None:
        raise ValueError("missing PowerShell; Windows 10 or later is required")
    if not skip_desktop and desktop_app and not str(desktop_app).lower().endswith((".exe", ".lnk")):
        raise ValueError("select Claude.exe or its Start Menu shortcut")


def literal(value):
    """A single-quoted PowerShell string; only literal data ever enters a script."""
    return "'" + str(value).replace("'", "''") + "'"


def run(script, timeout=20):
    executable = powershell()
    if executable is None:
        raise ValueError("PowerShell is unavailable")
    prefix = "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false);"
    return subprocess.run(
        [executable, "-NoProfile", "-NonInteractive", "-Command", prefix + script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=True,
        stdin=subprocess.DEVNULL,
    )


def run_json(script, timeout=20):
    output = run(script, timeout).stdout.lstrip("\ufeff").strip()
    return json.loads(output) if output else None


def broadcast_environment():
    """Ask Explorer to reload the user environment; a silent failure is harmless."""
    try:
        run(
            "Add-Type -Namespace Win32 -Name Native -MemberDefinition '"
            '[DllImport("user32.dll")] public static extern bool SendMessageTimeout('
            "System.IntPtr hWnd, uint msg, System.UIntPtr wParam, string lParam,"
            " uint flags, uint timeout, out System.UIntPtr result);';"
            "$r = [System.UIntPtr]::Zero;"
            "[Win32.Native]::SendMessageTimeout([System.IntPtr]0xffff, 0x1A,"
            "[System.UIntPtr]::Zero, 'Environment', 2, 2000, [ref]$r) > $null",
            timeout=10,
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
