# Release notes v0.7.X

---

## v0.7.9.7

# SFTP Manager v0.7.9.7 — Interface cleanup

- Removed decorative leading symbols from the main, sidebar, remote console, and Transfer Queue headers.
- Removed the Interactive keys checkbox from the Remote Console. Clicking the terminal continues to focus the command input.
- Preserved SSH shell, terminal display, appearance themes, uptime, help, and file browsing.
- Full-screen programs such as htop, vim, and nano are not guaranteed to accept interactive keystrokes in this build; the separate input box remains the supported command-entry method.
- Windows EXE is built locally using build_windows.bat; GitHub Actions is deferred to v0.8.0.


---

## v0.7.9.6

# SFTP Manager v0.7.9.7 — Console launch fix

This patch fixes the PySide6 `AttributeError` when opening the experimental Remote Console in v0.7.9.5. `QPlainTextEdit.ExtraSelection()` has been replaced with `QTextEdit.ExtraSelection()`, the correct PySide6 API.

The existing SSH connection, interactive terminal experiment, appearance controls, Help window, and SFTP navigation remain unchanged.

Build on Windows with `build_windows.bat`, then test the Console, ordinary commands, `htop`, `nano`, and `vim`. Only Python syntax and package integrity were verified here; Windows runtime and interactive terminal behavior still need testing.


---

## v0.7.9.5

# SFTP Manager v0.7.9.7 — Remote Console refinement (test build)

Based on v0.7.9.4. Preserves SFTP browser history, transfers, Docker management and SSH login.

- Remote Console uses a VT-style terminal screen interpreter (pyte) for interactive output.
- Adds **Interactive keys** mode for htop, nano and vim. Standard command entry remains available.
- Clicking terminal output focuses the command field when Interactive keys is off.
- Sends SSH PTY resize notifications when the Console window is resized.
- Adds **IT610 Project - Jonathan Lachman** footer to Console Help.
- Preserves connection banner, uptime, icons, collapsible Appearance and themes.
- GitHub Actions is **not** part of this test build; it remains planned for v0.8.0.

This source has passed Python syntax compilation. The UI, interactive keys and terminal rendering must be verified on Windows against a live SSH server before release. ANSI color fidelity and some advanced terminal modes may remain limited.


---

## v0.7.9

# SFTP Manager v0.7.9.4 — Console appearance test build

- Added an Appearance toolbar above the remote SSH console.
- Combined classic Windows Command Prompt styling with the retro SFTP purple theme.
- Added four themes, font choice, font size, four text color presets, reset, ANSI SGR foreground colors, and saved preferences.
- Preserved existing remote SSH authentication and console command execution.
- Kept original toolbar sizing and transfer fixes from v0.7.7.

Limitations: ANSI cursor-positioning/full-screen terminal programs are not emulated. Blinking cursor is a preference only. Windows EXE must be built on Windows with `build_windows.bat`.
