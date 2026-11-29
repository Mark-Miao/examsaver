#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VERSION="${VERSION:-3.0.0}"
ARCH="${ARCH:-x86_64}"
APPDIR="$ROOT/build/AppDir"
TOOLS="$ROOT/build/tools"
RELEASE="$ROOT/release"

if [ ! -x "$ROOT/dist/Examsaver/Examsaver" ]; then
  echo "Missing dist/Examsaver/Examsaver; run PyInstaller first." >&2
  exit 1
fi

rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin" "$APPDIR/usr/share/applications" \
  "$APPDIR/usr/share/icons/hicolor/512x512/apps" "$RELEASE" "$TOOLS"

cp -a "$ROOT/dist/Examsaver/." "$APPDIR/usr/bin/"
cp "$ROOT/packaging/assets/examsaver.png" "$APPDIR/examsaver.png"
cp "$ROOT/packaging/assets/examsaver.png" "$APPDIR/.DirIcon"
cp "$ROOT/packaging/assets/examsaver.png" \
  "$APPDIR/usr/share/icons/hicolor/512x512/apps/examsaver.png"

cat > "$APPDIR/examsaver.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Examsaver
Comment=本地优先的 AI 学习助手
Exec=Examsaver
Icon=examsaver
Terminal=false
Categories=Education;Science;
StartupNotify=true
EOF

cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/bin/Examsaver" --desktop "$@"
EOF
chmod +x "$APPDIR/AppRun"

if [ ! -x "$TOOLS/appimagetool" ]; then
  curl -fsSL \
    "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-${ARCH}.AppImage" \
    -o "$TOOLS/appimagetool"
  chmod +x "$TOOLS/appimagetool"
fi

APPIMAGE_EXTRACT_AND_RUN=1 VERSION="$VERSION" ARCH="$ARCH" \
  "$TOOLS/appimagetool" --no-appstream "$APPDIR" \
  "$RELEASE/Examsaver-${VERSION}-linux-${ARCH}.AppImage"

tar -C "$ROOT/dist" -czf \
  "$RELEASE/Examsaver-${VERSION}-linux-${ARCH}-portable.tar.gz" Examsaver

echo "Built:"
echo "  $RELEASE/Examsaver-${VERSION}-linux-${ARCH}.AppImage"
echo "  $RELEASE/Examsaver-${VERSION}-linux-${ARCH}-portable.tar.gz"
