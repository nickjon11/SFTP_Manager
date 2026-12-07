# v0.9.3 — incremental test build
- Single Dockerfile, image sftp-manager-debian13:1.0.0; existing containers unchanged.
- Single Windows launcher: run_windows.bat.
- IPv4 subnet detection using psutil, custom CIDR up to 4096 addresses, SSH banner status.
- All saved deployment records with host and container endpoints; JSON export.
- Read-only administration and server journal viewer using current SSH permissions.
- Automatic masking for common console password prompts; manual Hide input remains necessary for unknown prompts. Remote echo suppression is experimental, not a security guarantee.
- Startup remains maximized; F11 toggles fullscreen.

Not included: full Help redesign, Docker Hub, backup/restore, privileged administration, discovery of old deployment records, configurable startup. Runtime tests pending.
