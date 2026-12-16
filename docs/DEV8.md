# v1.0.5 Dev 8 — installer and shutdown testing

Development source build, based on Dev 7. Not a final release.

## Changes
- Kubernetes Setup and Kubernetes App Manager are non-modal. Use Hide to continue using the manager while an installation runs. Setup is tied to the verified SSH session and a duplicate setup for the same session raises the existing window.
- Explicit sudo authorization is supplied via SSH channel stdin; no passwords in command arguments, no passwordless sudo configuration or sudoers modifications. Privileged stages run directly under sudo with deadlines rather than assuming a cached sudo session.
- Live stdout/stderr, elapsed time, indeterminate activity while a stage is running, actual completed-step percentage, per-step verification and failure messages. Helm installation is independent of Kubernetes.
- Light and dark themes inherit the manager palette, including open installer and catalog windows.
- Exit confirmation lists only active devices. No devices: no disconnect prompt. One: Disconnect & Exit. Two: Disconnect All & Exit. Cancel preserves connections. Active transfers, backup/restore, installers and other protected operations must finish before exiting. Remote services are not shut down.

## Debian 13 manual test
1. From extracted source, run `bash run_linux.sh` or use a virtual environment and `python main.py`.
2. Connect via verified SSH to the test machine. In Kubernetes → App Manager, choose Install Helm. On Debian with password-requiring sudo, enter the remote account's sudo password. Use a host with curl and CA certificates installed. No need to change sudoers.
3. Confirm live output, moving activity bar, elapsed time and passed stages. While work is in progress, Hide and open the SSH console or Settings. Reopen Setup; it should return to the same installer. Try Disconnect / Exit: the active install should be protected.
4. After completion verify `helm version --short` in the SSH console. Check Helm should show the version in App Manager. If installation fails or times out, inspect the log and remote machine before retrying. A remote process may have left partial changes.
5. Switch between light and dark mode while the catalog and Setup are open; check entry text, buttons, logs, progress and banner.
6. Close Manager with no sessions, with one SFTP session, with one SSH-only session, and with both devices connected. Test Cancel before confirming. Test with Device 1 disconnected but Device 2 still connected, and with a detached device. Confirm no server is shut down and no second close click is needed.
7. Verify blocking with an active backup/transfer/installation. End the operation, then close again.

## Validation
Python syntax compilation and unit tests using simulated SSH channels and session state passed. Live Qt rendering and actual remote installation require testing on a machine with PySide6 and a Debian SSH host.
