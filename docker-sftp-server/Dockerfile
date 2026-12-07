FROM debian:13-slim
RUN apt-get update && apt-get install -y --no-install-recommends openssh-server && rm -rf /var/lib/apt/lists/* && useradd -m -s /usr/sbin/nologin sftpuser && mkdir -p /run/sshd /home/sftpuser/uploads && chown sftpuser:sftpuser /home/sftpuser/uploads && chmod 700 /home/sftpuser/uploads && rm -f /etc/ssh/ssh_host_*key*
RUN printf '\nPasswordAuthentication yes\nPermitRootLogin no\nAllowUsers sftpuser\nMatch User sftpuser\n    ForceCommand internal-sftp\n    DisableForwarding yes\n' >> /etc/ssh/sshd_config
EXPOSE 22
CMD ["/bin/sh", "-c", "ssh-keygen -A && exec /usr/sbin/sshd -D -e"]
