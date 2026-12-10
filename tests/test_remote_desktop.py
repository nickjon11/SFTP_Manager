import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app_source'))
from sftp_manager.remote_desktop import DesktopProfile, DesktopProtocol, create_backend, BackendUnavailable
class ProfileTests(unittest.TestCase):
    def test_defaults(self):
        for protocol, port in [(DesktopProtocol.RDP,3389),(DesktopProtocol.VNC,5900)]:
            p=DesktopProfile('localhost',protocol)
            self.assertEqual(p.effective_port,port)
            self.assertTrue(p.ssh_tunnel and p.view_only)
            self.assertFalse(p.clipboard)
    def test_invalid(self):
        for port in (0,65536,True):
            with self.assertRaises(ValueError): DesktopProfile('localhost',DesktopProtocol.RDP,port)
        with self.assertRaises(ValueError): DesktopProfile('',DesktopProtocol.VNC)
    def test_unavailable(self):
        for protocol in DesktopProtocol:
            with self.assertRaises(BackendUnavailable): create_backend(protocol)
