# Release notes v0.8.X

---

## v0.8.2

# SFTP Manager v0.8.2

Release based on the approved v0.8.1.4 Docker Resolution Hotfix.

- Preserves the retro v0.8.1.4 appearance and SSH/SFTP functionality.
- Docker workspace is replaced with a Higher Resolution Required warning when too small and restored when resized.
- Includes network discovery, permissions editor, and remote console.
- No v0.8.1.5–v0.8.1.8 appearance changes.

Before publishing, validate the Windows, macOS, and Linux build artifacts and test startup on target machines.


---

## v0.8.1.4

# v0.8.1.4 Local Test

Fix Docker toolbar and Actions button grouping: buttons stay together on the left with 5 px gaps; Actions wrap before Inspect when narrow. Existing font sizes are preserved.


---

## v0.8.1.3

# SFTP Manager v0.8.1.3 — Local Test

- File Permissions dialog for selected remote files or directories.
- Owner / Group / Others Read, Write, Execute checkboxes and live octal preview.
- Shows remote UID and GID.
- Confirms changes, applies with SFTP chmod using the current authenticated account.
- Records success or failure in Activity log.
- Does not attempt privilege escalation or recursive permission changes.
- Retains v0.8.1.2 features and local Windows BAT launcher.
- GitHub integration deferred to v0.8.2.


---

## v0.8.0

# SFTP Manager v0.8.0

Based on v0.7.9.7. Adds GitHub Actions automated Windows builds and tagged releases. No intentional changes to SSH, transfers, or terminal behavior.
