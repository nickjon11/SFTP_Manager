#!/usr/bin/env bash
set -euo pipefail
version=$(python3 packaging/release_version.py)
root=$(mktemp -d)
trap 'rm -rf "$root"' EXIT
mkdir -p "$root/DEBIAN" "$root/opt/sftp-manager" "$root/usr/bin" "$root/usr/share/applications" release
cp -a 'dist/SFTP Manager/.' "$root/opt/sftp-manager/"
cat > "$root/DEBIAN/control" <<EOF
Package: sftp-manager
Version: $version
Architecture: amd64
Maintainer: Jonathan Lachman
Depends: libc6, libgl1, libegl1, libxkbcommon-x11-0, libxcb-cursor0, libxcb-xinerama0, libxcb-icccm4, libxcb-keysyms1, libxcb-render-util0, libxcb-shape0, libxcb-randr0, libdbus-1-3, libfontconfig1
Description: Secure file transfer and remote administration desktop client
EOF
cat > "$root/usr/bin/sftp-manager" <<'EOF'
#!/bin/sh
exec '/opt/sftp-manager/SFTP Manager' "$@"
EOF
chmod 755 "$root/usr/bin/sftp-manager"
cat > "$root/usr/share/applications/sftp-manager.desktop" <<'EOF'
[Desktop Entry]
Name=SFTP Manager
Exec=sftp-manager
Icon=/opt/sftp-manager/_internal/sftp_manager/assets/app.ico
Type=Application
Categories=Network;FileTransfer;
Terminal=false
EOF
dpkg-deb --root-owner-group --build "$root" "release/SFTP_Manager_v${version}_Linux_amd64.deb"
