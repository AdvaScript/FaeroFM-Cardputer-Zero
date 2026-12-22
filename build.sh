#!/bin/sh
set -eu
cd "$(dirname "$0")"
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
app="$root/usr/lib/faerofm"
launcher="$root/usr/share/APPLaunch"
mkdir -p "$root/DEBIAN" "$app" "$launcher/applications" "$launcher/share/images"
install -m755 app.py "$app/"
export SOURCE_DATE_EPOCH=1797984000
install -m644 ui.py extras.py radio.py prefs.py strings.txt LICENSE LICENSING.md README.md "$app/"
cp -R assets "$app/"
chmod 644 "$app"/assets/*
install -m644 assets/icon.png "$launcher/share/images/faerofm-logo.png"
install -m644 faerofm.desktop "$launcher/applications/"
cat >"$root/DEBIAN/control" <<END
Package: faerofm
Version: 1.3.0
Architecture: arm64
Maintainer: AdvaScriptCC <119806597+AdvaScript@users.noreply.github.com>
Depends: python3 (>= 3.11), python3-pil (>= 10), python3-numpy, python3-evdev, curl, mpg123, pulseaudio-utils, ca-certificates, applaunch
Section: sound
Priority: optional
Description: Unofficial FaeroFM internet radio client for Cardputer Zero
END
chmod 755 "$root"
dpkg-deb --root-owner-group --build "$root" faerofm_1.3.0_arm64.deb
