import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app_source'))
from sftp_manager.desktop_discovery import network_for, ssh_host
class DiscoveryTests(unittest.TestCase):
    def test_host(self):
        self.assertEqual(ssh_host('192.168.1.226:22'),'192.168.1.226')
        self.assertEqual(ssh_host('2001:db8::1:22'),'2001:db8::1')
    def test_range(self):
        self.assertEqual(str(network_for('192.168.1.42/24')),'192.168.1.0/24')
        for value in ('10.0.0.0/8','::/64'):
            with self.assertRaises(ValueError): network_for(value)
