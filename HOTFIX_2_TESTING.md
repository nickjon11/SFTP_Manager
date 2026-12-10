# v0.9.9.2 testing build
- Context menu now uses the QAbstractScrollArea custom context menu signal on the table itself. Test both panes, video/audio and deletion of disposable files.
- Sidebar reordered with shorter labels; internal page indices retained.
- Linux host monitor uses read-only procfs counters on the existing SSH session; no sudo. CPU and rates require two samples. Disk rates exclude loop, ram, md and dm devices to avoid common double counting; network sums non-loopback interfaces and may double count virtual links. Windows/macOS host adapters, OS detection, uptime and temperature are not implemented. A container SSH endpoint may expose container-visible rather than physical host counters. Refresh setting is in sidebar, not persisted.
- Transfer view mirrors existing local and relay queues, supports status filtering, selected active pause/cancel and view-only clear completed. No retry, persistent history, backup integration, per-job speed/ETA, device filters or sorting yet. Existing relay panel retained.
- Prior backup/user-management limitations remain. No GUI runtime test: PySide6 unavailable in build environment. No GitHub push.
