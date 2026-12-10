# Release Readiness

## Original: FINAL_TESTING.md

# v0.9.9 final testing preview
Test adaptive columns, explicit media context menus, dual-device audio drag/drop, seeking, disconnects and manual local backup/restore on disposable data. Backup currently supports local destination only, rejects symlinks, restores into a new directory and verifies file hashes. It does not preserve all metadata, provide snapshots of live changing data, or implement scheduled/remote backups, cancellation or persistent history. Audio spectrum, shuffle/repeat, playlist reordering and metadata are not implemented. Runtime Qt tests pending. Supplied icon redistribution rights not verified. Retain v0.9.8.6 as fallback.


---

## Original: RC1_STATUS.md

# v0.9.3 RC preview
Based on the UI Update archive. Adds tabbed Help, persistent favorites, history, startup mode, log search, text export and timed refresh. Preserves prior console and deployment changes. This is an incomplete RC preview: Docker Hub authentication, backup/restore, privileged administration, historical record discovery, full log severity/date filtering, and comprehensive restructuring remain outstanding. No live GUI or server tests were performed in this environment. Client compatibility remains unverified.

## v1.0.0 RC1
Test sleep/wake, manual retry, timeout, disconnect during retry, dual-device isolation, experimental warning preference, and native installers. Integrated RDP remains pending; VNC is experimental. Keep school attribution until the planned post-December 24 transition.

## v1.0.0 distribution gate
RC1 user reported no additional bugs. Native installer builds and installed startup checks must pass on all four runners before publishing. Windows and Linux uninstall checks are required. macOS packages are unsigned/unnotarized unless separately signed. Older OS compatibility remains unverified. Integrated VNC is experimental; RDP uses external clients. School attribution retained for this release.
