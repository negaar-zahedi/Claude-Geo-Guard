# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build for the three desktop platforms.

Platform adapters are imported through importlib, so each build lists its own
modules explicitly. The HTML/CSS/JS window is bundled as package data.
"""

import re
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent  # noqa: F821 - SPECPATH is provided by PyInstaller
VERSION = re.search(
    r'^version = "(.*)"$', (ROOT / "pyproject.toml").read_text(), re.MULTILINE
).group(1)
MODULES = {
    "darwin": ["macos", "application", "dialogs", "environment", "networking", "processes", "service"],
    "linux": [
        "linux",
        "containment",
        "desktop_entries",
        "dialogs",
        "environment",
        "networking",
        "processes",
        "systemd",
    ],
    "win32": [
        "windows",
        "application",
        "containment",
        "dialogs",
        "environment",
        "networking",
        "path_env",
        "processes",
        "service",
    ],
}[sys.platform]

hidden = [
    f"claude_geo_guard.platforms.{name}"
    for name in MODULES
    if name not in {"macos", "linux", "windows"}
]
hidden += [
    "claude_geo_guard.app.server",
    "claude_geo_guard.app.service",
    "claude_geo_guard.app.desktop",
    "claude_geo_guard.logs",
]

icon = ROOT / "packaging" / "assets" / ("icon.icns" if sys.platform == "darwin" else "icon.ico")
if sys.platform.startswith("linux"):
    icon = ROOT / "packaging" / "assets" / "icon.png"

a = Analysis(  # noqa: F821 - injected by PyInstaller
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=[
        (str(ROOT / "src" / "claude_geo_guard" / "app" / "assets"), "claude_geo_guard/app/assets"),
    ],
    hiddenimports=hidden,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "unittest", "pydoc", "doctest"],
    noarchive=False,
)

pyz = PYZ(a.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ClaudeGuard",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=True,
    icon=str(icon) if icon.exists() else None,
)

coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="ClaudeGuard",
)

if sys.platform == "darwin":
    app = BUNDLE(  # noqa: F821
        coll,
        name="Claude Guard.app",
        icon=str(icon) if icon.exists() else None,
        bundle_identifier="local.claude-geo-guard.app",
        info_plist={
            "CFBundleDisplayName": "Claude Guard",
            "CFBundleName": "Claude Guard",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "LSMinimumSystemVersion": "11.0",
            "NSHighResolutionCapable": True,
            "LSUIElement": False,
        },
    )
