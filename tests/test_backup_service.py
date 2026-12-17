"""Exercise the archive worker with disposable folders, even without Docker."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest

WORKER = Path(__file__).resolve().parents[1] / 'docker-backup' / 'backup.sh'


@unittest.skipUnless(sys.platform.startswith('linux') and shutil.which('flock'),
                     'the backup image uses Linux utilities')
class BackupServiceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.uploads = self.root / 'user uploads'
        self.archives = self.root / 'saved archives'
        self.uploads.mkdir()
        self.archives.mkdir()

    def snapshot(self, *, check=True):
        return subprocess.run(
            ['sh', str(WORKER), 'once'], check=check, timeout=15,
            env=dict(os.environ, UPLOADS_DIR=str(self.uploads), BACKUPS_DIR=str(self.archives)),
            capture_output=True, text=True,
        )

    def test_round_trip_and_symlink(self):
        content = bytes(range(256))
        (self.uploads / 'sample file').write_bytes(content)
        (self.root / 'outside').write_text('outside')
        (self.uploads / 'link').symlink_to('../outside')
        archive = self.archives / self.snapshot().stdout.strip()
        self.assertEqual(archive.stat().st_mode & 0o777, 0o600)
        (self.uploads / 'sample file').write_bytes(b'changed')
        with tarfile.open(archive, 'r:gz') as saved:
            self.assertTrue(saved.getmember('./link').issym())
            with saved.extractfile('./sample file') as stream:
                self.assertEqual(stream.read(), content)

    def test_missing_source_leaves_previous_copy(self):
        previous = self.archives / self.snapshot().stdout.strip()
        self.uploads.rmdir()
        self.assertNotEqual(self.snapshot(check=False).returncode, 0)
        self.assertEqual(list(self.archives.glob('*.tar.gz')), [previous])
        self.assertFalse(list(self.archives.glob('.partial.*')))

    def test_retention_only_after_success(self):
        for hour in range(24):
            (self.archives / f'uploads-20260101T{hour:02}0000000000000Z.tar.gz').touch()
        (self.archives / 'separate.tar.gz').touch()
        newest = self.archives / self.snapshot().stdout.strip()
        self.assertTrue(newest.exists())
        self.assertTrue((self.archives / 'separate.tar.gz').exists())
        self.assertEqual(len(list(self.archives.glob('uploads-*.tar.gz'))), 24)
        self.assertFalse(list(self.archives.glob('uploads-20260101T00*')))
