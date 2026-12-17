# SFTP Manager v1.0.5.2 — Docker Compose and backups

- Run the IT610 lab from a fresh clone with two services, an OpenSSH SFTP server and an isolated backup worker.
- Connect locally on port 2223, set your own password and verify the server fingerprint. Named volumes preserve uploads, host identity and archives across container recreation.
- Back up uploaded files hourly or on demand with `docker compose exec backup snapshot`. The service retains the newest 24 successful archives.
- Follow the updated [desktop and VM walkthrough](../DEMO_GUIDE.md) to verify transfers and recover a sample file.
- Run the new automated transfer and persistence check locally or through the Linux build job.

The desktop deployment wizard continues to deploy a single SFTP server. Existing installations and uploads are left in place. The Compose demo uses its own volumes and requires a free local port. Its account password must be set again when the server container is recreated.
