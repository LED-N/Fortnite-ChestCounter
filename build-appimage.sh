#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [[ $(uname -s) != Linux || $(uname -m) != x86_64 ]]; then
    echo "Build the x86-64 AppImage on an x86-64 Linux machine." >&2
    exit 1
fi

appimagetool=${APPIMAGETOOL:-appimagetool}
mkdir -p dist
stage=$(mktemp -d "$PWD/dist/.appimage.XXXXXX")
trap 'rm -rf -- "$stage"' EXIT
appdir="$stage/ChestCounter.AppDir"
publish="$appdir/usr/lib/chestcounter"

dotnet publish src/ChestCounter/ChestCounter.csproj -c Release -r linux-x64 \
    --self-contained true -p:DebugType=none -o "$publish"
if [[ -n ${CHESTCOUNTER_WAYLAND_DIR:-} ]]; then
    cp -a -- "$CHESTCOUNTER_WAYLAND_DIR" "$publish/wayland"
fi

convert 'src/ChestCounter/Assets/ChestCounter.ico[6]' "$appdir/chestcounter.png"
ln -s chestcounter.png "$appdir/.DirIcon"
cat > "$appdir/chestcounter.desktop" <<'DESKTOP'
[Desktop Entry]
Type=Application
Name=Fortnite Chest Counter
Exec=ChestCounter
Icon=chestcounter
Categories=Game;
Terminal=false
DESKTOP

cat > "$appdir/AppRun" <<'LAUNCHER'
#!/bin/sh
exec "$(dirname -- "$0")/usr/lib/chestcounter/ChestCounter" "$@"
LAUNCHER
chmod +x "$appdir/AppRun"

ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$appimagetool" --no-appstream \
    "$appdir" "$stage/ChestCounter-x86_64.AppImage"
mv -f -- "$stage/ChestCounter-x86_64.AppImage" dist/ChestCounter-x86_64.AppImage
