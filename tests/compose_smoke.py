"""End-to-end check against a fresh, isolated local Compose project."""
import base64
import os
from pathlib import Path
import secrets
import socket
import subprocess

import paramiko

ROOT = Path(__file__).resolve().parents[1]
HOST = '127.0.0.1'
USER = 'sftpuser'
REMOTE = '/home/sftpuser/uploads/it610-demo.txt'


def main():
    project = 'sftp-test-' + secrets.token_hex(8)
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        port = sock.getsockname()[1]
    password = secrets.token_urlsafe(24)
    content = secrets.token_bytes(2048)

    def compose(*args, data=None):
        return subprocess.run(
            ['docker', 'compose', '-f', 'compose.yaml', '-p', project, *args],
            cwd=ROOT, env=dict(os.environ, SFTP_PORT=str(port)),
            input=data, stdout=subprocess.PIPE, check=True, timeout=360,
        ).stdout

    def run(service, *args, data=None):
        return compose('exec', '-T', service, *args, data=data)

    def connect(key):
        # The host key comes directly from this test's container, never from the network.
        run('sftp', 'chpasswd', data=f'{USER}:{password}\n'.encode())
        client = paramiko.SSHClient()
        client.get_host_keys().add(f'[{HOST}]:{port}', key.get_name(), key)
        client.connect(HOST, port=port, username=USER, password=password,
                       allow_agent=False, look_for_keys=False, timeout=10,
                       auth_timeout=10, banner_timeout=10)
        return client

    compose('config', '--quiet')
    try:
        compose('up', '--build', '--detach', '--wait', '--wait-timeout', '90')
        key_bytes = base64.b64decode(run('sftp', 'cat', '/var/lib/sftp-keys/host.pub').split()[1])
        key = paramiko.Ed25519Key(data=key_bytes)
        with connect(key) as client, client.open_sftp() as files:
            if files.listdir('/') != ['home']:
                raise RuntimeError('Unexpected contents in the restricted SFTP root')
            with files.open(REMOTE, 'wb') as stream:
                stream.write(content)
            with files.open(REMOTE, 'rb') as stream:
                if stream.read() != content:
                    raise RuntimeError('SFTP download differs from upload')
        print('Verified host key, login, restricted root and upload/download')
        run('backup', 'sh', '-ec', 'test ! -w /uploads && test -w /backups')
        name = run('backup', 'snapshot').decode().strip()
        if run('backup', 'tar', '-xOzf', '/backups/' + name, './it610-demo.txt') != content:
            raise RuntimeError('Archive differs from upload')
        print('Verified recovery of the uploaded bytes from the separate archive volume')
        compose('down')
        compose('up', '--detach', '--wait', '--wait-timeout', '90')
        with connect(key) as client, client.open_sftp() as files, files.open(REMOTE, 'rb') as stream:
            if stream.read() != content:
                raise RuntimeError('Upload did not survive recreation')
        if run('backup', 'tar', '-xOzf', '/backups/' + name, './it610-demo.txt') != content:
            raise RuntimeError('Backup did not survive recreation')
        print('Verified host key, upload and archive after container recreation')
    finally:
        # Delete only the randomly named test project's volumes and local images.
        compose('down', '--volumes', '--rmi', 'local')


if __name__ == '__main__':
    main()
