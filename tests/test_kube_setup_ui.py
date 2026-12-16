"""Optional offscreen Qt smoke test (runs when PySide6 is installed)."""
import os
import sys
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app_source'))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
try:
    from PySide6.QtWidgets import QApplication, QMessageBox, QDialog
    from PySide6.QtTest import QTest
    from PySide6.QtCore import Qt
    from sftp_manager.kube_setup import SetupDialog
    HAS_QT = True
except ImportError:
    HAS_QT = False

@unittest.skipUnless(HAS_QT, 'PySide6 unavailable')
class SetupUITests(unittest.TestCase):
    def test_nonmodal_worker_and_completion(self):
        app = QApplication.instance() or QApplication([])
        ssh = Mock()
        ssh.get_transport.return_value.is_active.return_value = True
        dialog = SetupDialog(ssh, 'Device 1 (192.168.0.2:2223)', None, 'Install Helm Only')
        completed = []
        dialog.completed.connect(lambda *args: completed.append(args))
        self.assertEqual(dialog.windowModality(), Qt.WindowModality.NonModal)
        def stage(ssh, stage, password, emit):
            emit('Mock remote output: ' + stage.label)
            time.sleep(.05)
        with patch('sftp_manager.kube_setup.QMessageBox.question', return_value=QMessageBox.StandardButton.Yes), \
             patch('sftp_manager.kube_setup.QInputDialog.getText', return_value=('test-only', True)), \
             patch('sftp_manager.kube_setup.run_stage', side_effect=stage):
            dialog.show()
            dialog.begin()
            self.assertTrue(dialog.busy())
            dialog.reject()
            self.assertFalse(dialog.isVisible())
            deadline = time.monotonic() + 5
            while dialog.busy() and time.monotonic() < deadline:
                QTest.qWait(20)
            if dialog.busy():
                dialog.job.wait(5000)
                app.processEvents()
            self.assertFalse(dialog.busy())
            self.assertTrue(dialog.success)
            self.assertEqual(dialog.bar.value(), dialog.bar.maximum())
            self.assertIn('Verify Helm', dialog.log.toPlainText())
            self.assertEqual(len(completed), 1)
            dialog.reject()
