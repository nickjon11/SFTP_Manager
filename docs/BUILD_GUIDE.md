# Build and test SFTP Manager

Run commands from the root of the clone. [main.py](../main.py) starts the desktop application from [app_source/sftp_manager](../app_source/sftp_manager/). The [version module](../app_source/sftp_manager/version.py) supplies the desktop label and all native package versions.

## Check the source

Use a Python 3.13 virtual environment with the packages in [requirements.txt](../requirements.txt) installed. The launchers in the [README](../README.md#run-the-desktop-client) create this environment for you. Activate it with `.\.venv\Scripts\Activate.ps1` in PowerShell or `. .venv/bin/activate` in Bash.

```sh
python packaging/release_version.py
python -m unittest discover -s tests -v
```

For v1.0.5.2, the first command prints `1.0.5.2`. The unit suite can run without a Docker daemon. GUI tests require PySide6, and the archive worker tests use Linux utilities.

## Check the full Compose deployment

On a machine with a running local Docker engine, Docker Compose v2, Linux containers and Paramiko installed, run the following from the same environment.

```sh
python tests/compose_smoke.py
```

This builds a separate, randomly named test project with its own port, volumes and temporary password. It verifies the server key, signs in over SFTP, transfers a binary file, recovers the same bytes from a backup and repeats the checks after recreating the containers. The script removes its own test containers, volumes and local images when it finishes. The [manual demonstration](DEMO_GUIDE.md) uses a separate project.

## Build desktop packages

[GitHub Actions](../.github/workflows/build-installer.yml) runs from pushes to main and manual dispatches. The Linux job also runs the live Compose check. Native builds use [PyInstaller](../packaging/build.py) to bundle the client, assets and standalone server Dockerfile. The Compose lab runs from the repository.

| Platform | Local build | Output |
| --- | --- | --- |
| Windows x64 | `.\build_windows.bat`, or `.\build_installer.bat` with Inno Setup 6 | Application folder under `dist` or Setup executable under `release` |
| macOS Intel or Apple Silicon | `python packaging/build.py` then `bash packaging/macos.sh` on the target architecture | PKG under `release` |
| Linux amd64 | `python packaging/build.py` then `bash packaging/linux.sh` on a Debian-based build host with `dpkg-deb` | DEB under `release` |

Check the version inside each package and verify its SHA256 checksum against the file included with that CI artifact. Check installed startup on the target operating system before publishing. Code signing and macOS notarization require separate credentials and procedures.

Earlier development and testing notes are historical records. They describe the version named in each file.
