#!/usr/bin/env bash
# Put the Linux app in a .deb package.
# Usage: build_deb.sh <Harmoni executable> <output .deb>
set -euo pipefail

here="$(cd "$(dirname "$0")/.." && pwd)"
version="$(cd "$here" && python3 -c 'import version; print(version.__version__)')"
root="$(mktemp -d)"
trap 'rm -rf "$root"' EXIT
chmod 755 "$root"

install -Dm755 "$1" "$root/opt/harmoni-enhanced/Harmoni"
# Tells the app to keep its data in the user's folder, see constants.py
install -Dm644 "$here/packaging/installed" "$root/opt/harmoni-enhanced/installed"
install -Dm644 "$here/LICENSE" "$root/usr/share/doc/harmoni-enhanced/copyright"
install -Dm644 "$here/gui/resources/icons/app/app_icon.png" "$root/usr/share/pixmaps/harmoni-enhanced.png"
install -d "$root/usr/bin" "$root/usr/share/applications" "$root/DEBIAN"

printf '#!/bin/sh\nexec /opt/harmoni-enhanced/Harmoni "$@"\n' > "$root/usr/bin/harmoni-enhanced"
chmod 755 "$root/usr/bin/harmoni-enhanced"

cat > "$root/usr/share/applications/harmoni-enhanced.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=HARMONI Enhanced
Comment=Download music from Spotify playlists and YouTube
Exec=harmoni-enhanced
Icon=harmoni-enhanced
Categories=AudioVideo;Audio;
Terminal=false
DESKTOP

cat > "$root/DEBIAN/control" <<CONTROL
Package: harmoni-enhanced
Version: $version
Architecture: amd64
Section: sound
Priority: optional
Maintainer: juliano-gouveia <42938517+juliano-gouveia@users.noreply.github.com>
Homepage: https://github.com/juliano-gouveia/harmoni-enhanced
Installed-Size: $(du -sk "$root" | cut -f1)
Depends: libc6 (>= 2.39), libegl1, libgl1, libglib2.0-0t64 | libglib2.0-0, libdbus-1-3, libfontconfig1, libnss3, libasound2t64 | libasound2, libxcb-cursor0, libxcb-icccm4, libxcb-keysyms1, libxcb-xinerama0, libxkbcommon-x11-0, libxkbfile1, libxcomposite1, libxdamage1, libxrandr2, libxtst6
Description: Download music from Spotify playlists and YouTube
 Desktop app that finds the songs of your playlists on YouTube and saves them
 as music files with cover art and full song details.
CONTROL

dpkg-deb --root-owner-group --build "$root" "$2"
