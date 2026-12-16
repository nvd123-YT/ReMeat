#!/bin/sh
# Build a relocatable Linux tarball and a real AppImage (not raw SquashFS).
set -eu
cd "$(dirname "$0")/.."
. ./game.config
SRC="dist/linux/$OUT_NAME"
PKG="dist/package-linux"
rm -rf "$PKG"
mkdir -p "$PKG"
for required in "$SRC/$OUT_NAME" "$SRC/${OUT_NAME}_code.so" "$SRC/$OUT_NAME.ini"; do
  [ -f "$required" ] || { echo "Required build output missing: $required" >&2; exit 1; }
done
cp "$SRC/$OUT_NAME" "$SRC/${OUT_NAME}_code.so" "$SRC/$OUT_NAME.ini" "$PKG/"
mkdir -p "$PKG/${OUT_NAME}_data/mods" "$PKG/${OUT_NAME}_data/states"
[ ! -d "$SRC/${OUT_NAME}_data/exefs" ] || cp -R "$SRC/${OUT_NAME}_data/exefs" "$PKG/${OUT_NAME}_data/"
for data in control.nacp icon_AmericanEnglish.dat; do
  [ ! -f "$SRC/${OUT_NAME}_data/$data" ] || cp "$SRC/${OUT_NAME}_data/$data" "$PKG/${OUT_NAME}_data/"
done
cp recomplauncher.json "$PKG/"
cp scripts/FIRST-RUN.txt "$PKG/"
mkdir -p "$PKG/tools"
cp scripts/setup.py "$PKG/tools/"
cc -O2 -Wall -Wextra scripts/setup-launcher.c -o "$PKG/tools/setup-launcher"
if [ -x tools/hactool.linux ]; then cp tools/hactool.linux "$PKG/tools/hactool";
elif [ -x tools/hactool ] && [ "$(head -c 4 tools/hactool 2>/dev/null | od -An -tx1 | tr -d ' \n')" = "7f454c46" ]; then cp tools/hactool "$PKG/tools/"; fi
if [ -x tools/zstd.linux ]; then cp tools/zstd.linux "$PKG/tools/zstd";
elif [ -x tools/zstd ] && [ "$(head -c 4 tools/zstd 2>/dev/null | od -An -tx1 | tr -d ' \n')" = "7f454c46" ]; then cp tools/zstd "$PKG/tools/"; fi
command -v patchelf >/dev/null 2>&1 || { echo "patchelf is required to make the Linux bundle relocatable" >&2; exit 1; }
python3 scripts/bundle_linux_deps.py "$PKG"
tar -czf "dist/$LAUNCHER_NAME-linux.tar.gz" -C "$PKG" .
echo "packaged: dist/$LAUNCHER_NAME-linux.tar.gz"

APPIMAGETOOL="${APPIMAGETOOL:-appimagetool}"
command -v "$APPIMAGETOOL" >/dev/null 2>&1 || { echo "appimagetool is required; refusing to label raw SquashFS as .AppImage" >&2; exit 1; }
APPDIR=$(mktemp -d)
trap 'rm -rf "$APPDIR"' EXIT
cp -R "$PKG/." "$APPDIR/"
cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/APP_EXECUTABLE" "$@"
EOF
sed -i "s/APP_EXECUTABLE/$OUT_NAME/" "$APPDIR/AppRun"
chmod +x "$APPDIR/AppRun" "$APPDIR/$OUT_NAME"
cat > "$APPDIR/$OUT_NAME.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=$GAME_NAME
Exec=$OUT_NAME
Icon=$OUT_NAME
Categories=Game;
Terminal=false
EOF
# appimagetool needs a valid icon file. Use a minimal portable SVG if no
# converted game icon is available; keep the icon and desktop names aligned.
cat > "$APPDIR/$OUT_NAME.svg" <<'EOF'
<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128"><rect width="128" height="128" rx="24" fill="#222"/><path d="M28 92V36h18l18 27 18-27h18v56H82V65L64 91 46 65v27z" fill="#fff"/></svg>
EOF
command -v rsvg-convert >/dev/null 2>&1 || { echo "rsvg-convert is required to create the PNG AppImage icon" >&2; exit 1; }
rsvg-convert -w 128 -h 128 "$APPDIR/$OUT_NAME.svg" -o "$APPDIR/$OUT_NAME.png"
cp "$APPDIR/$OUT_NAME.png" "$APPDIR/.DirIcon"
chmod -R a+rX "$APPDIR"
chmod a+rx "$APPDIR"
ARCH=x86_64 "$APPIMAGETOOL" "$APPDIR" "dist/$LAUNCHER_NAME.AppImage"
chmod +x "dist/$LAUNCHER_NAME.AppImage"
file "dist/$LAUNCHER_NAME.AppImage" | grep -qi 'AppImage\|ELF' || { echo "AppImage output failed file-type check" >&2; exit 1; }
echo "packaged: dist/$LAUNCHER_NAME.AppImage"
