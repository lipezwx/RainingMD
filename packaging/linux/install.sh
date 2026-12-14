#!/usr/bin/env sh
# Raining Md for Linux: per-user install, no root needed. Works on any distro.
#   ./install.sh              install (or update) for the current user
#   ./install.sh --default    ...and make it the default app for .md files
#   ./install.sh --uninstall  remove it again
set -eu
HERE="$(cd "$(dirname "$0")" && pwd)"
DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
APPDIR="$DATA/raining-md"
BIN="$HOME/.local/bin"
ID="io.github.lipezwx.RainingMD"
DESKTOP="$DATA/applications/$ID.desktop"
ICON="$DATA/icons/hicolor/256x256/apps/$ID.png"
# Names used before 1.2.1, removed on update and uninstall
OLD_DESKTOP="$DATA/applications/raining-md.desktop"
OLD_ICON="$DATA/icons/hicolor/256x256/apps/raining-md.png"

refresh() {
  command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q "$DATA/applications" || true
  command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -t "$DATA/icons/hicolor" || true
}

if [ "${1:-}" = "--uninstall" ]; then
  rm -rf "$APPDIR" "$DESKTOP" "$ICON" "$OLD_DESKTOP" "$OLD_ICON" "$BIN/raining-md"
  refresh
  echo "Raining Md was removed. Your documents were not touched."
  exit 0
fi

echo "Installing Raining Md to $APPDIR"
rm -rf "$APPDIR" "$OLD_DESKTOP" "$OLD_ICON"
mkdir -p "$APPDIR" "$BIN" "$(dirname "$DESKTOP")" "$(dirname "$ICON")"
cp -r "$HERE/RainingMd/." "$APPDIR/"
cp "$HERE/$ID.png" "$ICON"
cp "$HERE/install.sh" "$APPDIR/uninstall.sh"
ln -sf "$APPDIR/RainingMd" "$BIN/raining-md"
sed "s#^Exec=.*#Exec=\"$APPDIR/RainingMd\" %F#" "$HERE/$ID.desktop" > "$DESKTOP"
refresh

if [ "${1:-}" = "--default" ] && command -v xdg-mime >/dev/null 2>&1; then
  xdg-mime default "$ID.desktop" text/markdown text/x-markdown
  echo "Raining Md now opens .md files by default."
fi

echo "Done. Find Raining Md in your app menu, or run: raining-md"
case ":$PATH:" in *":$BIN:"*) ;; *) echo "(Add $BIN to your PATH to use the raining-md command.)" ;; esac
echo "To remove it later: $APPDIR/uninstall.sh --uninstall"
