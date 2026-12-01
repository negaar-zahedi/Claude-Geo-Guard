# Cross-platform desktop app

## Goal

An end user who uses Claude should be able to download one file, open a window, choose a country and press **Install protection** on Windows, macOS or Linux. The terminal installer stays available, but it is no longer the only path.

## Decisions

- **Local web UI, not a GUI toolkit.** Python's standard library serves a single-page app on `127.0.0.1` behind an unguessable path token. This keeps the zero-dependency rule, gives one interface on every platform, and makes Persian/RTL typography and responsive layout practical. A packaged build opens the system browser; the app bundle, Start Menu entry or `.desktop` file is the icon the user clicks.
- **The GUI may only call validated actions.** `app/service.py` mirrors the installer and config APIs; `app/server.py` only authenticates, decodes JSON and serializes. The server checks the `Host` header, requires `X-Guard-Token` on every POST, rejects unknown asset names, caps bodies and sends a restrictive CSP.
- **Windows is a per-user, no-admin install.** The Start Menu Claude shortcut is rewritten to a guarded launcher, the per-user PATH puts `claude.cmd` first, hooks are the same settings groups as other platforms, and a hidden `HKCU` Run entry starts the monitor at logon.
- **Packaging builds from one spec.** PyInstaller produces a self-contained onedir build. Inno Setup wraps it for Windows, `hdiutil` makes the DMG for macOS, and an AppImage plus `.deb` cover Linux. Icons are generated from the same shield artwork.

## Building

Push a tag matching `pyproject.toml` (for example `v0.14.0`), or run the **Release** workflow manually. The workflow builds:

1. `packaging/claude-geo-guard.spec` with PyInstaller on Windows, macOS (arm64 and Intel) and Linux.
2. `packaging/windows/installer.iss` with Inno Setup.
3. `packaging/macos/build_dmg.sh` with `hdiutil`.
4. `packaging/linux/build.sh` for an AppImage and a `.deb`.

The tag build publishes all four artifacts; a manual run leaves them on the workflow run. Bump `pyproject.toml` and `claude_geo_guard.__version__` together before tagging.

## What is verified

- The window and its API on macOS: install, live check, settings update, diagnostics, activity and uninstall against a fake Claude Code binary in a temporary home.
- Unit tests for token/Host/asset enforcement, config round-trips, log parsing, Windows route normalisation, process selection and generated launchers.
- The Linux and macOS test suites continue to run in CI.

## What is not verified yet

- A physical Windows machine: process suspension, TCP ownership queries and shortcut rewriting are written against documented APIs and are covered by fakes only.
- Real Claude Desktop hook execution and the bundled Code version on Windows.
- Notarized macOS distribution; the build is ad hoc signed.
- Visual review of every screen at every viewport. The screenshots used during development cover the overview, setup steps and settings on a narrow window.

## Sequence

1. `app/` service, server and bilingual assets. ✅
2. Portable storage, hosts and verdict cache. ✅
3. Windows adapters and installer branch. ✅ (fake-tested)
4. PyInstaller spec, icons, installers and release workflow. ✅
5. Verify on real Windows hardware, then mark the pause path non-experimental. ⏳
