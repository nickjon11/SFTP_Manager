# IT610 demonstration and recovery

Start with the [README quick start](../README.md#run-the-file-server). Use the same repository directory and Docker context for each command. The examples below use the Compose project. The desktop deployment wizard creates a separate server.

## Check the two services

Run `docker compose ps`. Expect a healthy `sftp` service with a loopback mapping from port 2223 to port 22, and a running `backup` service without a published port. The host key comes from a dedicated volume. There is no shared default password.

| Location | Path to the same upload |
| --- | --- |
| SFTP client | `/home/sftpuser/uploads/it610-demo.txt` |
| Server container | `/srv/sftp/home/sftpuser/uploads/it610-demo.txt` |
| Backup container | `/uploads/it610-demo.txt` (read only) |
| Inside the archive | `./it610-demo.txt` |

The server restricts SFTP sessions to `/srv/sftp`. Only the backup container mounts the archive volume, so the SFTP account cannot overwrite a previous backup.

## Demonstrate the desktop client

1. Open [main.py](../main.py) and [the client source](../app_source/sftp_manager/app.py) to see how the PySide6 interface starts and Paramiko opens an SFTP session.
2. Start the desktop client. Choose **Connect to a Server** and enter `127.0.0.1`, `2223`, `sftpuser` and the password you created.
3. Check the fingerprint against `docker compose exec sftp ssh-keygen -lf /var/lib/sftp-keys/host.pub` before trusting the server.
4. Open **My Files → uploads**. If you already followed the README, download `it610-demo.txt` to a new directory and open it. To test a second upload, use **Upload** to select a different local file.
5. Wait for the transfer to finish. Run `docker compose exec sftp ls -la /srv/sftp/home/sftpuser/uploads` to see the same files inside the server.

## Recover a file and compare it

Use the sample upload from the README. These commands run in Bash on Linux, macOS or WSL with Docker access. They write to a new temporary folder and leave the live upload alone.

```bash
snapshot=$(docker compose exec -T backup snapshot)
recovery=$(mktemp -d)
docker compose exec -T backup tar -tzf "/backups/$snapshot"
docker compose exec -T backup tar -xOzf "/backups/$snapshot" ./it610-demo.txt > "$recovery/recovered.txt"
cmp README.md "$recovery/recovered.txt" && echo "Recovered file matches the original"
```

In Windows PowerShell, use these commands instead. The hash values should match.

```powershell
$snapshot = (docker compose exec -T backup snapshot).Trim()
$recovery = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ([guid]::NewGuid().ToString()))
docker compose cp "backup:/backups/$snapshot" "$($recovery.FullName)/backup.tar.gz"
tar -xzf "$($recovery.FullName)/backup.tar.gz" -C $recovery.FullName ./it610-demo.txt
Get-FileHash -Path .\README.md, "$($recovery.FullName)/it610-demo.txt"
```

To return the recovered file to the server, inspect it and upload it under a new name. Use a separate destination to avoid overwriting a newer file.

The worker takes a snapshot every hour while running. Each manual run also counts toward the 24-archive limit. If a file is changing or unreadable, check `docker compose logs backup` and repeat the snapshot after transfers finish.

## Verify persistence

Disconnect the client first. Run the following without the volume removal flag.

```sh
docker compose down
docker compose up -d --wait
docker compose exec sftp ssh-keygen -lf /var/lib/sftp-keys/host.pub
docker compose exec sftp ls -l /srv/sftp/home/sftpuser/uploads/it610-demo.txt
docker compose exec backup ls -1 /backups
docker compose exec sftp passwd sftpuser
```

The fingerprint, upload and archive should still be present. Password changes live in the container, so set the password again before reconnecting. Use `docker compose stop` and `docker compose start` to keep the current containers and their password.

## Using a Debian VM

My original lab used a Windows desktop and a Debian 13 guest in VirtualBox. The original standalone setup forwarded host port 2223 to guest port 2223 and then to container port 22. The Compose demo binds to the Docker host’s loopback interface. For this demo, use a tunnel when Docker runs inside the VM.

1. Start the Compose project on Debian. On Windows, make sure local port 2223 is free. Disable any previous VirtualBox forwarding rule occupying that port while using the tunnel.
2. If VirtualBox forwards Windows port 2222 to port 22 of the **Debian host**, run the following in Windows Terminal. Replace `your-admin` with your Debian account and verify the VM’s SSH fingerprint.

   ```sh
   ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:2223:127.0.0.1:2223 -p 2222 your-admin@127.0.0.1
   ```

3. Keep that terminal open. Connect the desktop client to `127.0.0.1:2223` as `sftpuser` and verify the **container** fingerprint separately. Close the tunnel with Ctrl+C after disconnecting.

For a console demonstration, use an authorized SSH account on the Debian VM or Raspberry Pi. Try `hostname`, `free -h` and `ls --color=always`. The SFTP-only account cannot open a shell.

## Troubleshooting

- **Port already in use** — Set `SFTP_PORT` to a free host port before starting Compose. For example, use `$env:SFTP_PORT = "2224"` in PowerShell or `export SFTP_PORT=2224` in Bash. Use that port in the client and keep the setting for later Compose commands.
- **Connection refused** — Check `docker compose ps`, `docker compose logs sftp` and the tunnel if applicable.
- **Permission denied** — Set the container password with `docker compose exec sftp passwd sftpuser` and upload inside `uploads`.
- **Changed fingerprint** — Stop and verify the server and port. An older standalone server may have used the same port. Investigate before changing a saved trust entry.
