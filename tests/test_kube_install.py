import sys
import unittest
from pathlib import Path
from collections import deque
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app_source'))
from sftp_manager.kube_install import stages_for, Stage, command_for, run_stage

class Channel:
    def __init__(self, output=(), error=(), code=0, running=False):
        self.output = deque(output)
        self.error = deque(error)
        self.code, self.running = code, running
        self.command, self.sent = None, b''
        self.closed = self.write_closed = False
    def settimeout(self, value): pass
    def exec_command(self, command): self.command = command
    def sendall(self, value): self.sent += value
    def shutdown_write(self): self.write_closed = True
    def recv_ready(self): return bool(self.output)
    def recv(self, n): return self.output.popleft()
    def recv_stderr_ready(self): return bool(self.error)
    def recv_stderr(self, n): return self.error.popleft()
    def exit_status_ready(self): return not self.running and not self.output and not self.error
    def recv_exit_status(self): return self.code
    def close(self): self.closed = True

def ssh_for(channel):
    ssh = Mock()
    ssh.get_transport.return_value.is_active.return_value = True
    ssh.get_transport.return_value.open_session.return_value = channel
    return ssh

class InstallerTests(unittest.TestCase):
    def test_modes(self):
        stages = stages_for('Install Helm Only')
        self.assertEqual([s.label for s in stages], ['Check Linux host', 'Authorize administrator', 'Install Helm', 'Verify Helm'])
        self.assertFalse(any('K3s' in s.label for s in stages))
        self.assertEqual(len(stages_for('Configure Existing Cluster')), 1)
        self.assertIn('Install Helm', [s.label for s in stages_for('Install Kubernetes', True)])
        self.assertNotIn('Install Helm', [s.label for s in stages_for('Install Kubernetes')])
    def test_direct_sudo(self):
        stage = stages_for('Install Helm Only')[2]
        self.assertEqual(command_for(stage, 'secret')[:5], ['sudo', '-S', '-p', '', '--'])
        self.assertNotIn('secret', str(command_for(stage, 'secret')))
        self.assertEqual(command_for(stage, None)[:3], ['sudo', '-n', '--'])
        self.assertNotIn('sudo -n', stage.script)
        self.assertIn('VERIFY_CHECKSUM=true', stage.script)
    def test_config_stays_private(self):
        stage = stages_for('Install Kubernetes')[3]
        cmd = command_for(stage, 'secret')
        self.assertEqual(cmd[-2:], ['cat', '/etc/rancher/k3s/k3s.yaml'])
        self.assertIn('ln "$f" "$HOME/.kube/config"', stage.script)
        self.assertIn('"$@" > "$f"', stage.script)
    def test_streaming_and_redaction(self):
        stage = Stage('Install', 'true', 5, 'root')
        c = Channel([b'Downloading\nsec', b'ret\nDone'], [b'Warning\n'])
        logs = []
        run_stage(ssh_for(c), stage, 'secret', logs.append, sleep=lambda _: None)
        self.assertIn('Downloading', logs)
        self.assertIn('[redacted]', logs)
        self.assertIn('Warning', logs)
        self.assertIn('Done', logs)
        self.assertNotIn('secret', str(logs))
        self.assertNotIn('secret', c.command)
        self.assertEqual(c.sent, b'secret\n')
        self.assertTrue(c.closed and c.write_closed)
    def test_auth_failure(self):
        c = Channel(error=[b'sudo: a password is required\n'], code=1)
        with self.assertRaisesRegex(RuntimeError, 'Administrator authorization failed'):
            run_stage(ssh_for(c), Stage('Authorize', 'true', 5, 'root'), None, lambda _: None)
        self.assertTrue(c.closed and c.write_closed)
        self.assertEqual(c.sent, b'')
    def test_timeout(self):
        c = Channel(running=True)
        times = iter([0, 100])
        with self.assertRaises(TimeoutError):
            run_stage(ssh_for(c), Stage('Install', 'true', 1), None, lambda _: None, clock=lambda: next(times))
        self.assertTrue(c.closed)
    def test_unprivileged_no_password(self):
        c = Channel([b'v3.19\n'])
        run_stage(ssh_for(c), Stage('Verify Helm', 'helm version --short', 10), 'secret', lambda _: None)
        self.assertEqual(c.sent, b'')
        self.assertNotIn('sudo', c.command)
    def test_remote_timeout(self):
        c = Channel(code=124)
        with self.assertRaises(TimeoutError):
            run_stage(ssh_for(c), Stage('Install', 'true', 1), None, lambda _: None)
        self.assertTrue(c.closed)
