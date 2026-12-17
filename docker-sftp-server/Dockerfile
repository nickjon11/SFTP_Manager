FROM debian:13-slim

# The desktop wizard sends this file alone to "docker build -".
# UID 1000 also lets the unprivileged backup service read the shared volume.
RUN apt-get update \
    && apt-get install -y --no-install-recommends openssh-server openssh-client \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -m -U -u 1000 -s /usr/sbin/nologin sftpuser \
    && mkdir -p /run/sshd \
    && install -d -m 0700 -o sftpuser -g sftpuser /home/sftpuser/uploads \
    && rm -f /etc/ssh/ssh_host_*key*

RUN printf '%s\n' \
    '' 'PasswordAuthentication yes' 'PermitRootLogin no' 'AllowUsers sftpuser' \
    'Match User sftpuser' '    ForceCommand internal-sftp' '    DisableForwarding yes' \
    >> /etc/ssh/sshd_config

EXPOSE 22
CMD ["/bin/sh", "-c", "ssh-keygen -A && exec /usr/sbin/sshd -D -e"]
