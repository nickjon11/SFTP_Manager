# v1.0.1 — First Bug Fix Update

- Reset audio playlists on disconnect; expanded audio format recognition and media icons.
- Drive selector and SSH console paste support.
- Remote Desktop experimental warning and heading consistency.
- Linux remote audio CD track listing, WAV/FLAC/MP3 import, progress, SHA256 verification and cached playback with animated disc indicator.
- Corrected optical dialog completion handler to avoid overriding Qt dialog closure.

Optical extraction requires cdparanoia and device access on the Linux source; FFmpeg is required for compressed formats. Playback uses temporary disk files, not direct CD streaming. Remote cancellation is best effort. Native Windows/macOS optical extraction and album metadata are not included. Codec availability varies by platform. Remote Desktop remains experimental. Artwork redistribution rights require review before public distribution. Preview 5 closure fix and native installer tests require runtime verification.
