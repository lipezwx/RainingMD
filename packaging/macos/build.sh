#!/usr/bin/env bash
# ---------------------------------------------------------------------------
#  Raining Md - macOS build
#    dist/Raining Md.app                               the app bundle
#    dist_installer/rainingmd-installer-macos-<arch>.dmg          drag-to-Applications disk image
#  Run on a Mac:  packaging/macos/build.sh
#  Builds for the Mac's own architecture (arm64 on Apple Silicon, x86_64 on Intel).
#  The app is ad-hoc signed. Without an Apple Developer ID it is not notarised,
#  so the first launch needs right-click > Open (see README).
# ---------------------------------------------------------------------------
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
PY="${PYTHON:-python3}"
ARCH="$(uname -m)"
VERSION="$(sed -n 's/^APP_VERSION = "\(.*\)"/\1/p' rainingmd/__init__.py)"
APP="dist/Raining Md.app"
ARCH_TAG="${ARCH/x86_64/x64}"
NAME="rainingmd-installer-macos-${ARCH_TAG}"

if [ -z "${SKIP_VENV:-}" ]; then
  [ -x .venv-build/bin/python ] || "$PY" -m venv .venv-build
  # shellcheck disable=SC1091
  . .venv-build/bin/activate
  python -m pip install -q --upgrade pip
  python -m pip install -q -r requirements-build.txt
fi

rm -rf build dist dist_installer
echo "=== 1/3  Building the app ==="
pyinstaller --noconfirm --clean --windowed --name "Raining Md" \
  --icon assets/icon.icns --add-data "assets:assets" \
  --osx-bundle-identifier com.rainingcompany.rainingmd \
  --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick --exclude-module PySide6.QtWebEngineCore \
  --exclude-module PySide6.Qt3DCore --exclude-module PySide6.QtMultimedia --exclude-module tkinter --exclude-module PySide6.QtNetwork \
  --exclude-module numpy --exclude-module PIL --exclude-module yaml --optimize 2 \
  main.py

python packaging/prune.py "$APP"

echo "=== 2/3  Info.plist and signature ==="
python packaging/macos/plist.py "$APP/Contents/Info.plist" "$VERSION"
codesign --force --deep --sign - "$APP"

echo "=== 3/3  Building ${NAME}.dmg ==="
mkdir -p dist_installer build/dmg
cp -R "$APP" build/dmg/
ln -s /Applications build/dmg/Applications
# hdiutil now and then fails with "Resource busy" while macOS is still indexing the new files: try again.
for try in 1 2 3 4 5; do
  hdiutil create -volname "Raining Md" -srcfolder build/dmg -ov -format UDZO "dist_installer/${NAME}.dmg" && break
  [ "$try" = 5 ] && { echo "hdiutil failed five times"; exit 1; }
  sleep $((try * 5))
done

echo
echo "Done:"
ls -lh dist_installer
