# SFTP Manager v0.9.9.3 — Hotfix #3

A retro-style desktop client for secure file transfers, remote Linux administration and Docker management. Built with Python, PySide6 and Paramiko for the IT610 project.

## Features

- SSH/SFTP file browsing, uploads, downloads and transfer activity.
- Server Manager with saved profiles, groups, custom names, availability monitoring, connection history, editable notes and profile import/export.
- Network Discovery with authenticated device information and cached specifications.
- Docker management for local and remote engines, public Docker Hub browsing and image pulls.
- Remote SSH console with custom wallpapers, Light and Dark themes and integrated Help.
- Read-only Linux systemd service monitoring for firewall, web, database and custom services.

## Compatibility

| Platform | Previous testing |
|---|---|
| Windows 10 / 11 | Verified by project administrator |
| macOS 15, 26, 27 | Verified by project administrator |
| Other macOS 12+ | Pending |
| Debian 13 | Previously tested |
| Debian 11–12 / Ubuntu 22.04+ | Pending |

These are historical results, not validation of this source release. Compatible Python and PySide6 packages are required. Remote automatic provisioning targets Debian/Ubuntu; Debian 13 was demonstrated.

## Installation

This package contains source code, not compiled installers. Python 3.13 is recommended where supported.

**Windows:** run `run_windows.bat`, or use PowerShell:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

**macOS / Linux:** run `sh run_linux.sh` with compatible Python installed. Linux may require Qt system libraries and Python venv support.

To compile on Windows, run `build_windows.bat`; keep the entire output folder together.

## Getting started

Open Connect, enter the server address, port and credentials, and independently verify its SSH fingerprint. Successful connections can be saved automatically in Server Manager. Edit a profile to configure separate administrative SSH and SFTP endpoints. A typical Docker lab uses host SSH port 22 and container SFTP port 2223. Select an individual saved device to connect directly. If its endpoint changes, rediscover it and verify its identity before updating the profile.

![Connection window](../app_source/sftp_manager/assets/connect_dark.png)

For service monitoring, establish an administrative SSH connection to the selected Linux host, open Services and select Refresh. Notes are stored locally; select Save Notes to persist changes.

## Documentation and security

Open Help for instructions, troubleshooting and release history. See [DEMO.md](DEMO_GUIDE.md) for the lab demonstration and [release notes](release_history/Release_Notes_v0.9.X.md) for scope. Passwords and private keys are not exported with server profiles; notes and cached information may contain sensitive details. Docker access is highly privileged. Restrict discovery to authorized networks and never accept unexpected host keys without investigation.

## Known limitations

Service monitoring is read-only, requires systemd and an existing authorized SSH session, and does not verify effective firewall rules. Automatic endpoint rediscovery, simultaneous independent active connections, Docker Hub login/push and full terminal emulation remain pending. This source release requires live cross-platform testing.

## About

IT610 Project — Jonathan Lachman — 2026.

## Experimental MP4 streaming (v0.9.7.1)
Connect to SFTP and double-click an MP4 or MKV in My Files, or right-click and choose Stream in Media Player. Download remains available. Playback requires Qt Multimedia and compatible codecs. No permanent video file is written by the bridge. See Help for computer setup guidance.

## v0.9.8.3 preferences and dual-device controls

Settings now uses General, Connections, Transfers, Appearance, Media Player, Docker, Security and Logging tabs. Changes save automatically; import/export contains preferences only. With two connected devices, Upload and New Folder ask for a destination, Download uses selected files from either browser, and Permissions opens the corresponding device editor. Select the remote Docker device from the Docker connection dropdown. Relay progress appears in both queues and the floating window; arrows indicate direction. Light Mode uses a light blue relay progress bar.

## Trusted Host Manager
Settings → Security → Trusted Host Manager manages the shared ~/.ssh/known_hosts file. Independently verify a changed server fingerprint before removing its old key. Removal affects other OpenSSH clients; reconnect and approve the verified fingerprint. No automatic replacement.


### Hotfix #5
Drag folders between connected devices to copy recursively. Existing destination names are rejected; symbolic links are not supported. Dual-device windows use a compact dashboard below 1920 × 1080 logical pixels and a target minimum of 1400 × 760, limited by available screen space. Recent Activity is scrollable and Server Manager uses gridlines.
