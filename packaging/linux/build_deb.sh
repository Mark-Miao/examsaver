#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VERSION="${VERSION:-0.5.0}"
ARCH="${ARCH:-amd64}"
BUILD="$ROOT/build/deb"
RELEASE="$ROOT/release"

if [ ! -x "$ROOT/dist/Examsaver/Examsaver" ]; then
  echo "Missing dist/Examsaver/Examsaver; run PyInstaller first." >&2
  exit 1
fi

rm -rf "$BUILD"
mkdir -p "$BUILD/DEBIAN" "$BUILD/opt/examsaver" \
  "$BUILD/usr/bin" "$BUILD/usr/share/applications" \
  "$BUILD/usr/share/icons/hicolor/512x512/apps" \
  "$BUILD/usr/share/doc/examsaver" "$RELEASE"

cp -a "$ROOT/dist/Examsaver/." "$BUILD/opt/examsaver/"
cp "$ROOT/packaging/assets/examsaver.png" \
  "$BUILD/usr/share/icons/hicolor/512x512/apps/examsaver.png"
cp "$ROOT/LICENSE" "$BUILD/usr/share/doc/examsaver/copyright"

cat > "$BUILD/usr/bin/examsaver" <<'EOF'
#!/bin/sh
exec /opt/examsaver/Examsaver --desktop "$@"
EOF
chmod +x "$BUILD/usr/bin/examsaver"

cat > "$BUILD/usr/share/applications/examsaver.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Examsaver
Comment=本地优先的 AI 学习助手
Exec=examsaver --desktop
Icon=examsaver
Terminal=false
Categories=Education;Science;
StartupNotify=true
EOF

INSTALLED_SIZE=$(du -sk "$BUILD/opt/examsaver" | awk '{print $1}')
cat > "$BUILD/DEBIAN/control" <<EOF
Package: examsaver
Version: ${VERSION}
Section: education
Priority: optional
Architecture: ${ARCH}
Installed-Size: ${INSTALLED_SIZE}
Maintainer: Examsaver Maintainers <noreply@examsaver.local>
Description: Local-first AI study assistant
 Examsaver keeps conversations, image cache, quizzes, and review
 records on the local machine and uses an OpenAI-compatible API
 configured by the user.
EOF

CONTROL_TGZ="$ROOT/build/control.tar.gz"
DATA_TGZ="$ROOT/build/data.tar.gz"
DEBIAN_BINARY="$ROOT/build/debian-binary"
tar -C "$BUILD/DEBIAN" -czf "$CONTROL_TGZ" .
tar -C "$BUILD" -czf "$DATA_TGZ" --exclude=DEBIAN .
printf '2.0\n' > "$DEBIAN_BINARY"
rm -f "$RELEASE/Examsaver-${VERSION}-linux-${ARCH}.deb"

(
  cd "$ROOT/build"
  ar rcs "$RELEASE/Examsaver-${VERSION}-linux-${ARCH}.deb" \
    debian-binary control.tar.gz data.tar.gz
)

echo "Built:"
echo "  $RELEASE/Examsaver-${VERSION}-linux-${ARCH}.deb"
