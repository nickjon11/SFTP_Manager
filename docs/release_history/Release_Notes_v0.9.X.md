## v0.9.9.3 — Hotfix #3
Improved backup target selection, connection loss notifications, compact dual-device toolbar and detachable file browsers. Updated Help screenshots and saved-server connection options. Runtime validation pending.

## v0.9.9.2 — Hotfix #2

Updated context menu routing, simplified navigation, added Linux host monitoring and centralized transfer view. Runtime validation pending.

## v0.9.9.1 — Hotfix #1

Added numerical file size formatting, confirmed recursive deletion, centralized Linux user management preview and redesigned local Backup Manager with persistent history.

# Release notes v0.9.X

---

## v0.9.9 — Final Testing Phase
Adaptive columns, branding cleanup, explicit streaming, audio playlist and manual backup/restore preview. Runtime testing pending.

---

## v0.9.8.6

# v0.9.8.6 — Hotfix #6

Corrected Light Mode Server Manager alternating row colors and reserved purple highlighting for the selected row. Dark Mode styling and SSH security are unchanged.

Next: v0.9.9 final testing phase, followed by v1.0.0 after validation. No new features planned for the testing phase.


---

## v0.9.8.5

# v0.9.8.5 — Hotfix #5

Added recursive server-to-server folder transfers, responsive dual-device dashboards, scrollable Recent Activity tables and Excel-style Server Manager gridlines. Existing SSH trust protections remain unchanged.

Existing destination names and symbolic links are rejected. GUI and live SSH testing pending.


---

## v0.9.8.4

# v0.9.8.4 — Hotfix #4

Introduced Trusted Host Manager for managing and verifying previously trusted SSH host keys. Improved host key mismatch error messages while maintaining existing SSH security protections.


---

## v0.9.8.3

# v0.9.8.3 — Hotfix #3

Improved dual-device file management, transfer monitoring and Docker integration. Enhanced toolbar functionality, reorganized Settings and corrected Light Mode progress bar rendering.

Settings are saved automatically. Preferences import/export excludes saved hosts, credentials and cleanup records. Reset retains saved servers and pending cleanup records. Settings with no implemented backend are not exposed. Docker host selection is independent of the file browser. Server relay progress is mirrored into both device queues; the existing floating window is retained. Permissions opens a device-specific editor from each device panel. Recursive relay transfers and simultaneous independent Docker polling remain unsupported. GUI and live SSH testing pending.


---

## v0.9.8.2

# v0.9.8.2 — Hotfix #2

Fixed startup crash when Server Manager checks saved connection statuses before initialization completes.

GUI testing pending.


---

## v0.9.8.1

# v0.9.8.1 — Hotfix #1

Fixed dual-device interface rendering and connection status reporting. Improved toolbar controls, system monitoring and independent device management.

Source changes explicitly show pages reparented from hidden stacked widgets and constrain device banners. Console icons match; independent disconnect buttons and globes are provided. Secondary hostnames are retrieved when shell access permits.

Limitations: if Device 1 disconnects first, Device 2 stays connected in the dual layout; automatic promotion is not implemented. Reconnect Device 1 or disconnect Device 2 to return to the original layout. System monitor remains container-based. GUI and live SSH testing pending.


---

## v0.9.8

# v0.9.8 Development #1
Experimental two-device connections, independent consoles, split file browsing, stacked dashboard/users, and selected-file relay copy buttons. Single-click media playback and double-click download. This preview does not yet implement drag/drop, recursive copy, dual monitors, automatic promotion, or persistent relay cleanup. Disconnect targets the secondary first. GUI and live SSH testing pending.

Updated preview: drag/drop regular files in either direction, relay queue with pause/cancel, persistent destination temporary-file cleanup, and two monitor columns (container metrics only). Folder recursion, direct host-to-host mode, automatic primary promotion, and secondary Docker management remain pending. Live GUI/SSH tests not performed. Existing destination files are refused. Primary loss leaves the second pane connected rather than promoting it.


---

## v0.9.7.3

# v0.9.7.3 — Hotfix #2

Improved fullscreen media playback and controls.

GUI and codec behavior require live testing. Server-to-server transfer is not included.


---

## v0.9.7.2

# v0.9.7.2 — Hotfix #1

Fixed transfer progress visibility, error reporting and incomplete upload cleanup. Added experimental MKV streaming and improved file context menus.

Uploads use unique temporary files and verified size before rename. Existing files require server support for atomic POSIX replacement; otherwise replacement fails safely. Pending cleanup retries on the same authenticated endpoint and host key. MKV codec support depends on Qt Multimedia.


---

## v0.9.7.1

# v0.9.7.1 — Media Streaming Preview

Experimental MP4 streaming via authenticated SFTP and private loopback HTTP byte ranges. Added computer setup help. GUI and real remote playback remain untested.


---

## v0.9.7

# v0.9.7

Introduced Server Manager for centralized device management and expanded Docker management capabilities. Improved network discovery, connection monitoring, application usability and documentation.

Final source changes: larger connection profile and Help windows, selection guidance, editable notes, read-only Linux service monitoring, updated Help screenshots and cleaned README.

Known limitations: automatic endpoint rediscovery is manual; service monitoring requires an existing administrative SSH session and systemd; live cross-platform validation is pending.


---

## v0.9.6.3

# v0.9.6.3 — Hotfix #3
Fixed an issue preventing the Deploy New Server window from opening.


---

## v0.9.6.2

# v0.9.6.2 — Hotfix #2
Fixed Docker Hub repository selection and improved image browsing. Enhanced the SSH Console.


---

## v0.9.6.1

# v0.9.6.1 — Hotfix #1
Fixed bugs affecting Docker Hub search functionality, initial loading, and window layout.


---

## v0.9.6

# v0.9.6 Development Preview
Improved interactive SSH terminal controls and fingerprint guidance. Enhanced Docker Hub browsing and Docker permission handling.

Source validation only; GUI and remote integration require testing. Docker Hub remains public-only. Repository descriptions use publisher metadata; full descriptions are displayed as plain text. Terminal ANSI screen addressing remains supported, but full ANSI color rendering is not implemented. Deployment Docker group changes require explicit approval and persist even if deployment subsequently fails. Reconnect after changing groups.


---

## v0.9.5

# v0.9.5 Cross-platform testing preview
Improved independent window management and context-sensitive Help. Added public Docker Hub image discovery and pulling.

Docker Hub preview: public search and first-page tags, manual tag entry, local/SSH pulls, final output. No account login, push, private repository browser, live progress or cancellation yet. Remote engine needs administrative SSH access and Docker permission. Utility windows are non-modal where implemented; security confirmations remain modal. Platform runtime tests pending. Use compatible Python and PySide6 packages (particularly on Monterey and Raspberry Pi). No bundled binaries.


---

## v0.9.4

# v0.9.4

Improved documentation on the help.


---

## v0.9.3

# v0.9.3 — incremental test build
- Single Dockerfile, image sftp-manager-debian13:1.0.0; existing containers unchanged.
- Single Windows launcher: run_windows.bat.
- IPv4 subnet detection using psutil, custom CIDR up to 4096 addresses, SSH banner status.
- All saved deployment records with host and container endpoints; JSON export.
- Read-only administration and server journal viewer using current SSH permissions.
- Automatic masking for common console password prompts; manual Hide input remains necessary for unknown prompts. Remote echo suppression is experimental, not a security guarantee.
- Startup remains maximized; F11 toggles fullscreen.

Not included: full Help redesign, Docker Hub, backup/restore, privileged administration, discovery of old deployment records, configurable startup. Runtime tests pending.


---

## v0.9.2

# v0.9.2 beta
- Deployment-only Scan and Help, animated checklist, success notification, verified fingerprint copy/populate.
- Local deployment metadata and JSON export for connected endpoint; stage summaries rather than raw logs.
- Searchable offline help; CRT references omitted from Appearance.
- SHA256 trust prompt and missing known_hosts initialization.
- Experimental Debian 11–13 / Ubuntu 22.04+ Docker target detection. Windows/macOS remote provisioning and native deployment remain unimplemented. Client compatibility not newly tested.
- Python syntax checked; Qt runtime and remote deployment not tested in build environment.


---

## v0.9.1

# v0.9.1 Beta
- Maximized startup, retaining native window controls.
- Explicitly show reparented Docker toolbar buttons; refresh layout on page show and startup. Existing resolution threshold retained.
- Rename deployment result handler to avoid overriding QDialog.done.
- Restyle deployment dialog with grouped sections, purple header, activity console and scrollable configuration.
- Add Deploy Server shortcut in Docker workspace; Server menu remains available.
- Debian deployment backend unchanged. Syntax checked; GUI and remote deployment not runtime tested.


---

## v0.9.0

# v0.9.0 beta — Debian 13 deployment
Run the manager on your desktop, not the target VM. Select SSH server and standard system utilities during Debian installation; ensure a sudo-capable account, internet and reachable ports 22 and 2223. For NAT forward both ports. Snapshot the VM first.
Open Server > Deploy New Server. Enter SSH credentials, retrieve fingerprint and independently compare with the VM's SSH host key (e.g. `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` if that is the offered key). Paste verified SHA256 fingerprint. Test connection. Enter a separate strong SFTP password and deploy. After success use File > Connect to Server with port 2223 and user sftpuser; compare container fingerprint shown in log. Use uploads folder. For Docker administration connect to host SSH port 22; existing Docker UI may require separately authorized Docker access.
Uses Debian repository docker.io and docker-compose packages, builds a Debian-based SFTP image and named volume. No Docker group changes or firewall changes. Failed deployment attempts remove only newly created container/volume; installed packages and image remain. No cancellation mid-operation, automatic profile saving, storage quota, or integrated discovery in this beta. Source syntax checked only; GUI and actual VM deployment not tested.
