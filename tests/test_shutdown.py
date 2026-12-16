import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app_source'))
from sftp_manager.shutdown import connected_devices, exit_prompt, exit_blocker

def device(name='192.168.0.2:2223', connected=True, ssh_only=False, stale=False):
    ssh = Mock() if connected else None
    if ssh:
        ssh.get_transport.return_value.is_active.return_value = not stale
    d = SimpleNamespace(ssh=ssh, sftp=object() if connected and not ssh_only else None,
                        connected_host=name, secondary=None, pending_transfers=[])
    d.device_display_name = lambda: name
    return d

class ShutdownTests(unittest.TestCase):
    def test_no_prompt(self):
        m = device(connected=False)
        m.secondary = device(connected=False)
        self.assertIsNone(exit_prompt(connected_devices(m)))
    def test_ssh_only_counts(self):
        m = device(ssh_only=True)
        self.assertEqual(exit_prompt(connected_devices(m))[2], 'Disconnect & Exit')
    def test_stale_connection_not_counted(self):
        self.assertEqual(connected_devices(device(stale=True)), [])
    def test_secondary_only(self):
        m = device(connected=False)
        m.secondary = device('192.168.0.3:2222')
        self.assertEqual(connected_devices(m), [m.secondary])
        self.assertIn('192.168.0.3:2222', exit_prompt(connected_devices(m))[1])
    def test_both(self):
        m = device(); m.secondary = device('192.168.0.3:22')
        title, body, button = exit_prompt(connected_devices(m))
        self.assertEqual(button, 'Disconnect All & Exit')
        self.assertIn(m.connected_host, body)
        self.assertIn(m.secondary.connected_host, body)
    def test_secondary_active_transfer_blocks_before_either_disconnect(self):
        m = device(); m.secondary = device('second')
        m.secondary.transfer_worker = Mock()
        m.secondary.transfer_worker.isRunning.return_value = True
        self.assertEqual(exit_blocker((m, m.secondary))[0], 'Transfer active')
    def test_installation_blocks_exit_even_if_dialog_hidden(self):
        m = device()
        installer = Mock()
        installer.busy.return_value = True
        m._kube_installers = {m.ssh: installer}
        self.assertEqual(exit_blocker((m, None))[0], 'Installation active')
    def test_no_blocker(self):
        self.assertIsNone(exit_blocker((device(), None)))
