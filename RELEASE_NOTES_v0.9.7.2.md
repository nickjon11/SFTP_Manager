# v0.9.7.2 — Hotfix #1

Fixed transfer progress visibility, error reporting and incomplete upload cleanup. Added experimental MKV streaming and improved file context menus.

Uploads use unique temporary files and verified size before rename. Existing files require server support for atomic POSIX replacement; otherwise replacement fails safely. Pending cleanup retries on the same authenticated endpoint and host key. MKV codec support depends on Qt Multimedia.
