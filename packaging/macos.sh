#!/usr/bin/env bash
set -euo pipefail

version=$(python3 packaging/release_version.py)
arch=$(uname -m)

mkdir -p release

stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT

mkdir -p "$stage/root"

ditto "dist/SFTP Manager.app" \
      "$stage/root/SFTP Manager.app"

pkgbuild --analyze \
    --root "$stage/root" \
    "$stage/components.plist"

/usr/libexec/PlistBuddy \
    -c "Set :0:BundleIsRelocatable false" \
    "$stage/components.plist"

pkgbuild \
    --root "$stage/root" \
    --component-plist "$stage/components.plist" \
    --install-location /Applications \
    --identifier com.jonathanlachman.sftpmanager \
    --version "$version" \
    "release/SFTP_Manager_v${version}_macOS_${arch}.pkg"

echo "macOS package successfully generated."
