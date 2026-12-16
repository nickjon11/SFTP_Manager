import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app_source'))
from sftp_manager.startup import (needs_setup, finish_setup, adopt_settings,
                                 show_welcome, WELCOME, COMPLETED)
from sftp_manager.version import APP_VERSION


class Settings(dict):
    def contains(self, key):
        return key in self

    def value(self, key, default, type=None):
        return self.get(key, default)

    def setValue(self, key, value):
        self[key] = value

    def sync(self):
        pass


class StartupTests(unittest.TestCase):
    def test_fresh_account(self):
        p = Settings()
        self.assertTrue(needs_setup(p))
        self.assertTrue(show_welcome(p))
        self.assertFalse(p)
        finish_setup(p, skipped=False)
        adopt_settings(p)
        self.assertFalse(needs_setup(p))
        self.assertTrue(show_welcome(p))

    def test_cancel_leaves_wizard_pending(self):
        p = Settings(dark_mode=True)
        self.assertTrue(needs_setup(p))
        self.assertTrue(needs_setup(p))
        self.assertNotIn(COMPLETED, p)

    def test_skip_persists(self):
        p = Settings()
        finish_setup(p, skipped=True)
        self.assertFalse(needs_setup(p))
        self.assertTrue(show_welcome(p))

    def test_mistaken_completion(self):
        p = Settings({COMPLETED: True, 'server_profiles': '[{"port":2223}]'})
        self.assertTrue(needs_setup(p))
        finish_setup(p, skipped=True)
        self.assertFalse(needs_setup(p))

    def test_previous_wizard_and_opt_out(self):
        p = Settings({COMPLETED: True, 'onboarding/profile':'Everything', WELCOME:False})
        self.assertFalse(needs_setup(p))
        adopt_settings(p)
        self.assertFalse(show_welcome(p))

    def test_upgrade_preserves_existing_data(self):
        p = Settings(server_profiles='[{"port":2223}]', dark_mode=True,
                     deployment_records='[1]', pending_upload_cleanup='[2]',
                     help_favorites=['Getting Started'])
        original = dict(p)
        adopt_settings(p)
        self.assertEqual(p['startup/settings_version'], APP_VERSION)
        for key, value in original.items():
            self.assertEqual(p[key], value)
        snapshot = dict(p)
        adopt_settings(p)
        self.assertEqual(p, snapshot)


try:
    from PySide6.QtCore import QSettings
except ImportError:
    QSettings = None


@unittest.skipIf(QSettings is None, 'requires PySide6')
class RealSettingsTest(unittest.TestCase):
    def test_restart_with_real_settings(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / 'settings.ini')
            p = QSettings(path, QSettings.Format.IniFormat)
            p.setValue('server_profiles', '[{"port":2223}]')
            p.setValue(COMPLETED, True)
            self.assertTrue(needs_setup(p))
            finish_setup(p, skipped=True)
            adopt_settings(p)
            saved = QSettings(path, QSettings.Format.IniFormat)
            self.assertFalse(needs_setup(saved))
            self.assertTrue(show_welcome(saved))
            self.assertEqual(saved.value('server_profiles'), '[{"port":2223}]')
