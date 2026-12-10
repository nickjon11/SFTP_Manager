#!/usr/bin/env bash
set -euo pipefail
version=0.9.9.7
arch=$(uname -m)
mkdir -p release
pkgbuild --component 'dist/SFTP Manager.app' --install-location /Applications --identifier com.jonathanlachman.sftpmanager --version "$version" "release/SFTP_Manager_v${version}_macOS_${arch}.pkg"
