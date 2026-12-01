"""Frozen entry point: the CLI for terminals, the window inside a macOS bundle."""

import sys
from pathlib import Path

if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from claude_geo_guard.cli import main  # noqa: E402


def run():
    args = sys.argv[1:]
    if (
        not args
        and sys.platform == "darwin"
        and ".app/Contents/MacOS/" in sys.executable.replace("\\", "/")
    ):
        # Double-clicking the bundle opens the window instead of printing help.
        args = ["app"]
    return main(args)


if __name__ == "__main__":
    raise SystemExit(run())
