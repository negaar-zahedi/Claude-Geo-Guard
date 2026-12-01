#!/bin/sh
# Sign the bundle ad hoc and wrap it in a drag-to-Applications DMG.
set -eu

ROOT=$(cd -- "$(dirname -- "$0")/../.." && pwd)
VERSION=${VERSION:-$(sed -n 's/^version = "\(.*\)"/\1/p' "$ROOT/pyproject.toml" | head -1)}
ARCH=${ARCH:-$(uname -m)}
APP="$ROOT/dist/Claude Guard.app"
OUT="$ROOT/dist-packages"
STAGING="$ROOT/build/dmg"

[ -d "$APP" ] || {
    echo "missing $APP; run pyinstaller first" >&2
    exit 1
}

mkdir -p "$OUT"
rm -rf "$STAGING"
mkdir -p "$STAGING"
cp -R "$APP" "$STAGING/"
ln -s /Applications "$STAGING/Applications"

codesign --force --deep --sign - "$STAGING/Claude Guard.app"

hdiutil create \
    -volname "Claude Guard" \
    -srcfolder "$STAGING" \
    -ov -format UDZO \
    "$OUT/Claude-Guard-$VERSION-$ARCH.dmg"

echo "Built: $OUT/Claude-Guard-$VERSION-$ARCH.dmg"
echo "This build is ad hoc signed, not notarized: right-click Open the first time."
