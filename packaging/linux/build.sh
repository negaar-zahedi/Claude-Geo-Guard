#!/bin/sh
# Build an AppImage and a .deb from an existing PyInstaller onedir build.
set -eu

ROOT=$(cd -- "$(dirname -- "$0")/../.." && pwd)
VERSION=${VERSION:-$(sed -n 's/^version = "\(.*\)"/\1/p' "$ROOT/pyproject.toml" | head -1)}
ARCH=${ARCH:-x86_64}
DIST="$ROOT/dist/ClaudeGuard"
OUT="$ROOT/dist-packages"
APP="$ROOT/build/ClaudeGuard.AppDir"
DEB="$ROOT/build/deb"

[ -d "$DIST" ] || {
    echo "missing $DIST; run pyinstaller first" >&2
    exit 1
}

rm -rf "$APP" "$DEB"
mkdir -p "$OUT" "$APP/usr/lib/claude-guard" "$APP/usr/bin" \
    "$APP/usr/share/applications" "$APP/usr/share/icons/hicolor/256x256/apps"

cp -R "$DIST/." "$APP/usr/lib/claude-guard/"
cp "$ROOT/packaging/assets/icon-256.png" \
    "$APP/usr/share/icons/hicolor/256x256/apps/claude-guard.png"
cp "$ROOT/packaging/linux/claude-guard.desktop" "$APP/usr/share/applications/"
cp "$ROOT/packaging/linux/claude-guard.desktop" "$APP/claude-guard.desktop"
cp "$ROOT/packaging/assets/icon-256.png" "$APP/claude-guard.png"

cat >"$APP/AppRun" <<'EOF'
#!/bin/sh
HERE=$(dirname "$(readlink -f "$0")")
exec "$HERE/usr/lib/claude-guard/ClaudeGuard" app "$@"
EOF
chmod 755 "$APP/AppRun"

cat >"$APP/usr/bin/claude-guard" <<'EOF'
#!/bin/sh
exec /usr/lib/claude-guard/ClaudeGuard app "$@"
EOF
cat >"$APP/usr/bin/claude-geo-guard" <<'EOF'
#!/bin/sh
exec /usr/lib/claude-guard/ClaudeGuard "$@"
EOF
chmod 755 "$APP/usr/bin/claude-guard" "$APP/usr/bin/claude-geo-guard"

if [ -z "${APPIMAGETOOL:-}" ]; then
    TOOL="$ROOT/build/appimagetool-$ARCH.AppImage"
    if [ ! -f "$TOOL" ]; then
        curl -fsSL -o "$TOOL" \
            "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$ARCH.AppImage" ||
            curl -fsSL -o "$TOOL" \
                "https://github.com/AppImage/AppImageKit/releases/download/continuous/appimagetool-$ARCH.AppImage"
    fi
    chmod +x "$TOOL"
    APPIMAGETOOL=$TOOL
fi

export ARCH
"$APPIMAGETOOL" --appimage-extract-and-run "$APP" \
    "$OUT/Claude-Guard-$VERSION-$ARCH.AppImage"

# .deb: same payload, a conventional system location and a menu entry.
mkdir -p "$DEB/DEBIAN" "$DEB/opt/claude-guard" "$DEB/usr/bin" \
    "$DEB/usr/share/applications" "$DEB/usr/share/icons/hicolor/256x256/apps"
cp -R "$DIST/." "$DEB/opt/claude-guard/"
cp "$ROOT/packaging/linux/claude-guard.desktop" "$DEB/usr/share/applications/"
cp "$ROOT/packaging/assets/icon-256.png" "$DEB/usr/share/icons/hicolor/256x256/apps/claude-guard.png"
cat >"$DEB/usr/bin/claude-guard" <<'EOF'
#!/bin/sh
exec /opt/claude-guard/ClaudeGuard app "$@"
EOF
cat >"$DEB/usr/bin/claude-geo-guard" <<'EOF'
#!/bin/sh
exec /opt/claude-guard/ClaudeGuard "$@"
EOF
chmod 755 "$DEB/usr/bin/claude-guard" "$DEB/usr/bin/claude-geo-guard"
cat >"$DEB/DEBIAN/control" <<EOF
Package: claude-guard
Version: $VERSION
Section: utils
Priority: optional
Architecture: amd64
Depends: curl
Maintainer: Claude Guard <noreply@example.invalid>
Description: Best-effort country checks for Claude
 Blocks guarded Claude launches when the public connection leaves the allowed
 country and keeps a small background monitor while Claude is open.
EOF
dpkg-deb --build --root-owner-group "$DEB" \
    "$OUT/claude-guard_${VERSION}_amd64.deb"

echo "Built:"
ls -lh "$OUT"
