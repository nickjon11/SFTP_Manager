# SFTP Manager v1.0.5.2

**IT610 · Jonathan Lachman · NJIT · 2026**

I built SFTP Manager to transfer files between my desktop and a Linux server running in Docker. I started with an OpenSSH container on a Debian 13 virtual machine, then added a desktop client for file transfers, server administration and container management.

## Run the file server

Use a terminal with Git, Docker running Linux containers and Docker Compose v2 with `--wait` support. You can try the server with the OpenSSH `sftp` client alone. The desktop application is optional for this walkthrough.

```sh
git clone https://github.com/nickjon11/SFTP_Manager.git
cd SFTP_Manager
docker compose config --quiet
docker compose up --build -d --wait
docker compose ps
docker compose exec sftp passwd sftpuser
docker compose exec sftp ssh-keygen -lf /var/lib/sftp-keys/host.pub
```

Choose a new lab password at the prompt. Keep the printed SHA256 fingerprint handy. The server listens on **127.0.0.1 port 2223** on the Docker host. With Docker Desktop, run the client on that same computer. For the original Windows and Debian VM setup, see [the VM instructions](docs/DEMO_GUIDE.md#using-a-debian-vm).

### Verify a transfer

Run this from the repository folder. Compare the SSH fingerprint with the one printed above before accepting it, then enter the password you set.

```sh
sftp -P 2223 sftpuser@127.0.0.1
```

At the `sftp>` prompt, use the README as a sample file.

```text
cd uploads
put README.md it610-demo.txt
ls -l it610-demo.txt
bye
```

In your original terminal, check the first line of the upload and create a backup.

```sh
docker compose exec sftp head -n 1 /srv/sftp/home/sftpuser/uploads/it610-demo.txt
docker compose exec backup snapshot
docker compose exec backup ls -1 /backups
```

Expect `# SFTP Manager v1.0.5.2` and a timestamped archive name. The [demo guide](docs/DEMO_GUIDE.md) shows how to recover the file, compare its contents and verify persistence after recreating the containers.

To stop both services, run `docker compose down`. The named volumes retain the uploads, archives and server identity. Set the account password again after recreating the server container. **Adding `-v` deletes the lab volumes, including the backups.**

## Run the desktop client

Use Python 3.13 with virtual environment support and a graphical desktop. The launchers create a local virtual environment and install [the dependencies](requirements.txt).

| Platform | From the repository folder |
| --- | --- |
| Windows PowerShell | `.\run_windows.bat` |
| Linux or macOS | `sh run_linux.sh` |

Choose **Connect to a Server** and use SFTP with host `127.0.0.1`, port `2223` and user `sftpuser`. Verify the fingerprint and open **My Files → uploads**. The lab account is restricted to SFTP. Use a separate authorized host SSH account for the console, Docker and Kubernetes tools.

## How the application works

[Docker Compose](compose.yaml) starts two services. The desktop client connects over SSH using Paramiko.

| Component | Role |
| --- | --- |
| [SFTP server](docker-sftp-server/Dockerfile) | Builds OpenSSH on Debian 13. In Compose, the account sees a restricted filesystem and can write to its uploads directory. |
| [Backup service](docker-backup/backup.sh) | Reads the uploads volume without write access and keeps the newest 24 successful archives in a separate volume. It runs hourly or on demand and has no network access. |
| [Desktop application](app_source/sftp_manager/app.py) | Provides file browsing, uploads, downloads, dual-device transfers and administration tools. |
| [Remote deployment wizard](app_source/sftp_manager/deploy.py) | Builds the same server Dockerfile over SSH and deploys a single container with its own uploads volume. The two-service lab runs separately through Compose. |

The backup volume lives on the same Docker host. For important data, keep an independent copy elsewhere. Finish transfers before taking a backup that needs to capture a consistent set of files.

## Documentation

- [Demonstration and recovery](docs/DEMO_GUIDE.md) covers the desktop and command-line paths.
- [Desktop guide](docs/PROJECT_GUIDE.md) covers connections, settings and administration.
- [Build and test guide](docs/BUILD_GUIDE.md) covers automated checks and native packages.
- [Release notes](docs/release_history/RELEASE_NOTES_v1.0.5.2.md) describe this update. [Earlier release notes](docs/release_history/) document the project's development.

## Design and testing

The ideas behind SFTP Manager and the design of its features, interface and workflows are my own. I used [OpenAI’s ChatGPT](https://chatgpt.com/) to help me write and troubleshoot code and deploy the project in my lab. I conducted all hands-on testing myself across multiple devices.
