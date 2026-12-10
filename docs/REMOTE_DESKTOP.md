# Remote desktop groundwork

Target: integrated RDP and VNC viewers on Windows x64, macOS Intel/ARM64 and Linux amd64 for v1.0.0. This release provides validated protocol profiles and a fail-closed backend interface only. No viewer, authentication, tunneling or remote connections are implemented. No new native dependencies are bundled.

Evaluate FreeRDP and LibVNCClient or alternatives, including licenses and redistribution obligations before bundling. Implement verified server identity, NLA for RDP, secure VNC authentication, optional verified SSH tunneling, per-device lifecycle, explicit keyboard/mouse and clipboard permissions, and no credential logging. Test direct and tunneled sessions, disconnects, scaling and multi-monitor behavior on all client targets. Default to view-only and clipboard disabled until explicitly enabled. Never silently fall back to insecure authentication. No automatic remote service deployment.

## v0.9.9.9 external-client preview
Server > Remote Desktop or toolbar opens a non-modal connection dialog. Windows RDP uses mstsc; Linux/macOS RDP requires FreeRDP on PATH; VNC uses TigerVNC on PATH or macOS Screen Sharing. No credentials are passed. Direct connection only; use trusted networks/VPN and verify identity in the external client. Embedded engines, SSH tunneling, view-only enforcement and clipboard controls remain pending. External clients are not bundled.
