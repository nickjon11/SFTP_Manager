#!/usr/bin/env bash
set -euo pipefail
version=1.0.0
arch=$(uname -m)
mkdir -p release
pkgbuild --component 'dist/SFTP Manager.app' --install-location /Applications --identifier com.jonathanlachman.sftpmanager --version "1.0.0.2" "release/SFTP_Manager_v${version}_macOS_${arch}.pkg"
