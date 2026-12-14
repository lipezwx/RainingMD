#!/usr/bin/env bash
# ---------------------------------------------------------------------------
#  Raining Md - Linux build
#    dist/RainingMd/                              the app (PyInstaller onedir)
#    dist_installer/rainingmd-installer-linux-<arch>.tar.gz  any distro: unpack, ./install.sh
#    dist_installer/rainingmd-installer-linux-<arch>.deb     Debian, Ubuntu, Mint, Pop!_OS...
#  Run from anywhere:  packaging/linux/build.sh
#  Needs Python 3.11+ with venv; dpkg-deb is optional (skips the .deb without it).
# ---------------------------------------------------------------------------
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
PY="${PYTHON:-python3}"
ARCH="$(uname -m)"
VERSION="$(sed -n 's/^APP_VERSION = "\(.*\)"/\1/p' rainingmd/__init__.py)"
ARCH_TAG="${ARCH/x86_64/x64}"; ARCH_TAG="${ARCH_TAG/aarch64/arm64}"
NAME="rainingmd-installer-linux-${ARCH_TAG}"

if [ -z "${SKIP_VENV:-}" ]; then
  [ -x .venv-build/bin/python ] || "$PY" -m venv .venv-build
  # shellcheck disable=SC1091
  . .venv-build/bin/activate
  python -m pip install -q --upgrade pip
  python -m pip install -q -r requirements-build.txt
fi

rm -rf build dist dist_installer
echo "=== 1/3  Building the app ==="
pyinstaller --noconfirm --clean --windowed --strip --name RainingMd \
  --icon assets/icon.png --add-data "assets:assets" \
  --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick --exclude-module PySide6.QtWebEngineCore \
  --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtMultimedia --exclude-module tkinter --exclude-module PySide6.QtNetwork \
  --exclude-module numpy --exclude-module PIL --exclude-module yaml --optimize 2 \
  main.py
python packaging/prune.py dist/RainingMd
mkdir -p dist_installer

echo "=== 2/3  Packing ${NAME}.tar.gz ==="
STAGE="build/${NAME}"
mkdir -p "$STAGE"
cp -r dist/RainingMd "$STAGE/RainingMd"
cp packaging/linux/install.sh packaging/linux/io.github.lipezwx.RainingMD.desktop "$STAGE/"
cp assets/icon.png "$STAGE/io.github.lipezwx.RainingMD.png"
chmod +x "$STAGE/install.sh"
tar -C build -czf "dist_installer/${NAME}.tar.gz" "$NAME"

if command -v dpkg-deb >/dev/null 2>&1; then
  echo "=== 3/3  Building ${NAME}.deb ==="
  case "$ARCH" in x86_64) DEBARCH=amd64 ;; aarch64) DEBARCH=arm64 ;; *) DEBARCH="$ARCH" ;; esac
  DEB="build/deb"
  mkdir -p "$DEB/DEBIAN" "$DEB/opt/raining-md" "$DEB/usr/bin" "$DEB/usr/share/metainfo" \
           "$DEB/usr/share/applications" "$DEB/usr/share/icons/hicolor/256x256/apps" "$DEB/usr/share/icons/hicolor/scalable/apps"
  cp -r dist/RainingMd/. "$DEB/opt/raining-md/"
  ln -s /opt/raining-md/RainingMd "$DEB/usr/bin/raining-md"
  sed 's#^Exec=.*#Exec=/opt/raining-md/RainingMd %F#' packaging/linux/io.github.lipezwx.RainingMD.desktop \
    > "$DEB/usr/share/applications/io.github.lipezwx.RainingMD.desktop"
  cp assets/icon.png "$DEB/usr/share/icons/hicolor/256x256/apps/io.github.lipezwx.RainingMD.png"
  cp assets/logo.svg "$DEB/usr/share/icons/hicolor/scalable/apps/io.github.lipezwx.RainingMD.svg"
  cp packaging/linux/io.github.lipezwx.RainingMD.metainfo.xml "$DEB/usr/share/metainfo/"
  SIZE="$(du -sk "$DEB/opt" | cut -f1)"
  cat > "$DEB/DEBIAN/control" <<EOF
Package: raining-md
Version: ${VERSION}
Section: editors
Priority: optional
Architecture: ${DEBARCH}
Installed-Size: ${SIZE}
Depends: libxcb-cursor0, libxkbcommon-x11-0, libegl1, libfontconfig1, libgl1
Maintainer: Raining Company <contact@rainingcompany.dev>
Homepage: https://github.com/lipezwx/RainingMD
Description: Calm Markdown editor with live preview
 One quiet column of text, live preview on demand, focus mode and
 export to HTML and PDF. Files stay on your computer.
EOF
  cat > "$DEB/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q /usr/share/icons/hicolor || true
exit 0
EOF
  cp "$DEB/DEBIAN/postinst" "$DEB/DEBIAN/postrm"
  chmod 755 "$DEB/DEBIAN/postinst" "$DEB/DEBIAN/postrm"
  dpkg-deb --root-owner-group --build "$DEB" "dist_installer/${NAME}.deb" >/dev/null
else
  echo "=== 3/3  dpkg-deb not found: skipping the .deb ==="
fi

echo
echo "Done:"
ls -lh dist_installer
