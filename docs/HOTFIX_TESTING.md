# Hotfix Testing

## Original: HOTFIX_1_TESTING.md

# v0.9.9.1 testing preview
Implemented file browser size formatting, numeric sorting, tooltips, confirmed recursive deletion, local backup history and device selection, legacy menu redirection, and Linux user/group administration preview. User mutations require noninteractive sudo and server authorization. Lock affects passwords, not SSH keys. Group addition only. Test on disposable VM. Backup still uses local destination and existing prompts; remote destinations, cancellation, cleanup, full wizard and byte progress remain pending. User queries and deletion are synchronous. No live GUI or server tests performed. File size formatting outside browser remains pending.


---

## Original: HOTFIX_2_TESTING.md

# v0.9.9.2 testing build
- Context menu now uses the QAbstractScrollArea custom context menu signal on the table itself. Test both panes, video/audio and deletion of disposable files.
- Sidebar reordered with shorter labels; internal page indices retained.
- Linux host monitor uses read-only procfs counters on the existing SSH session; no sudo. CPU and rates require two samples. Disk rates exclude loop, ram, md and dm devices to avoid common double counting; network sums non-loopback interfaces and may double count virtual links. Windows/macOS host adapters, OS detection, uptime and temperature are not implemented. A container SSH endpoint may expose container-visible rather than physical host counters. Refresh setting is in sidebar, not persisted.
- Transfer view mirrors existing local and relay queues, supports status filtering, selected active pause/cancel and view-only clear completed. No retry, persistent history, backup integration, per-job speed/ETA, device filters or sorting yet. Existing relay panel retained.
- Prior backup/user-management limitations remain. No GUI runtime test: PySide6 unavailable in build environment. No GitHub push.


---

## Original: HOTFIX_3_TESTING.md

# v0.9.9.3 testing build

Static compilation only; PySide6 unavailable in build environment.

- Test both backup targets and restore to new directories; verify exact endpoint in confirmation.
- Test selection persistence during refresh.
- Test toolbar at 1280 and 1400 logical pixels.
- Detach either file pane, drag across windows, dock and disconnect.
- Disconnect network and check device-specific notification.
- Test saved server secondary connection and host-key verification.
- Check five new Help screenshots.

Deferred: remote folder browser, skip inaccessible files, live backup progress, primary-device promotion and dedicated reconnect button.


---

## Original: V0.9.9.5_TESTING.md

# v0.9.9.5 — Diagnostics preview

Based on v0.9.9.4 Installer Preview. Help > Generate Diagnostic Report opens a selectable JSON preview and export. Raw logs and error text are deliberately excluded; only aggregate activity results and connection states are exported. No automatic upload.

GitHub Actions: copy the source to the repository root, including the hidden .github/workflows/build-installer.yml folder. Push to main or run Build Windows installer manually. Download the artifact from Actions. No local Inno Setup required. Existing platform workflows can remain separate; this new workflow is Windows only. Windows compilation and GUI testing remain pending.

Test diagnostics with no connection, one connection and two connections; deselect each section; inspect JSON for sensitive information; cancel export and test an unwritable destination. Test installer and uninstall in a VM.

Still pending: deployment conflict manager, backup/restore redesign, video advisory, persistent fingerprint help, macOS PKG builds, additional reliability and security validation. Existing preview features are retained, not newly runtime verified.


---

## Original: V0.9.9.6_TESTING.md

# v0.9.9.6 — Hotfix #6
Diagnostics banner and release history formatting; Windows installer CI retained. Pending GUI and installer testing. No antivirus engine available in build environment; source review is not malware certification. Existing pending deployment conflict, backup redesign, media advisory and macOS installer work is not implemented here.


---

## Original: V0.9.9.7_TESTING.md

# v0.9.9.7 — Hotfix #7

Installer packaging preview. Use the lowercase `sftp_manager` source as the authoritative package. On Windows, a stale uppercase `SFTP_Manager` directory in the repository can collide on a case-insensitive filesystem; remove or relocate that legacy directory before building. Disable the old `.github/workflows/build-windows.yml` workflow to avoid duplicate or stale builds. Keep historical binaries in releases rather than the source tree.

The new workflow builds Windows setup and portable ZIP, Intel and Apple Silicon macOS PKG, and Linux amd64 DEB. It tests startup before and after installation and writes SHA256SUMS. macOS packages are unsigned/not notarized. Minimum OS compatibility is not certified; test on target systems, especially Monterey and older Debian/Ubuntu. Linux uses Ubuntu 22.04 build runner and current dependencies; older OS compatibility may require dependency pins. No native installer has been executed in the source preparation environment.

Linux install: `sudo apt install ./SFTP_Manager_v0.9.9.7_Linux_amd64.deb`.

## v0.9.9.9 — Hotfix #9
macOS binary-only cryptography 46.0.3 mitigation; verify both architectures, inspect otool output, run packaged and installed smoke tests. Test external RDP/VNC launcher, invalid host, missing client, and offline use. Native CI and actual remote sessions pending.
