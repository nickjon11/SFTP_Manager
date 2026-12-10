# Remote desktop groundwork

Target: integrated RDP and VNC viewers on Windows x64, macOS Intel/ARM64 and Linux amd64 for v1.0.0. This release provides validated protocol profiles and a fail-closed backend interface only. No viewer, authentication, tunneling or remote connections are implemented. No new native dependencies are bundled.

Evaluate FreeRDP and LibVNCClient or alternatives, including licenses and redistribution obligations before bundling. Implement verified server identity, NLA for RDP, secure VNC authentication, optional verified SSH tunneling, per-device lifecycle, explicit keyboard/mouse and clipboard permissions, and no credential logging. Test direct and tunneled sessions, disconnects, scaling and multi-monitor behavior on all client targets. Default to view-only and clipboard disabled until explicitly enabled. Never silently fall back to insecure authentication. No automatic remote service deployment.

## v0.9.9.9 external-client preview
Server > Remote Desktop or toolbar opens a non-modal connection dialog. Windows RDP uses mstsc; Linux/macOS RDP requires FreeRDP on PATH; VNC uses TigerVNC on PATH or macOS Screen Sharing. No credentials are passed. Direct connection only; use trusted networks/VPN and verify identity in the external client. Embedded engines, SSH tunneling, view-only enforcement and clipboard controls remain pending. External clients are not bundled.

## v0.9.10 — Preview II
Two-panel connection and network discovery window. SSH endpoints supply host only; RDP defaults to 3389 and VNC to 5900. Authorized IPv4 CIDR scans are capped at 1024 addresses, with cancellation and TCP reachability results only. External clients still handle authentication and display. No embedded viewer or SSH tunnel.

## v0.9.11 experimental viewer
Integrated VNC supports RFB raw framebuffer and standard VNC password authentication only, on trusted networks or VPNs. No encryption, clipboard, SSH tunnel or Apple-specific authentication. Enable legacy VNC password in macOS Screen Sharing if available. RDP remains external. GUI and live protocol tests are pending. Supplied icon redistribution rights are unverified.

## v0.9.12 — Secure Remote Desktop Preview
Integrated VNC defaults to SSH forwarding to the same host's loopback VNC service. SSH host must already be verified in known_hosts (connect using the main SSH/SFTP workflow first). Unknown or changed keys fail closed; no automatic direct fallback. Separate SSH and VNC credentials; direct VNC remains explicitly opt-in. Viewer includes a retro icon, access mode selector and improved input handling. RDP remains external. Live GUI, tunnel and installer testing pending.

## v0.9.13
Active authenticated SSH transports are reused for integrated VNC. Each viewer owns only its forwarding channel. Device selection refreshes automatically. Protocol suggestions use cached device information; VNC service availability is checked when opening the channel. Integrated RDP remains unavailable.

## v1.0.0 RC1 recovery
After an established integrated VNC session fails, recovery retries every five seconds when enabled, with manual Retry Now and a 120-second deadline. A reused SSH session must be restored in Manager if it has died; recovery accepts only the original host, username and host key. No unencrypted fallback. Credentials are retained in viewer memory for retries and cleared on close, not persisted. Raw rendering remains experimental. RDP remains external. Settings > General can restore the experimental warning.
