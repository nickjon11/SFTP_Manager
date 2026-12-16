"""Build from the canonical lowercase source directory on each native runner."""
import sys, subprocess
from release_version import VERSION
from pathlib import Path
root = Path(__file__).resolve().parents[1]
assert (root/'app_source/sftp_manager/app.py').is_file()
args = [sys.executable, '-m', 'PyInstaller', '--clean', '--noconfirm', '--onedir', '--noupx', '--name', 'SFTP Manager', '--paths', str(root / "app_source"), '--collect-submodules', 'sftp_manager', '--add-data', 'app_source/sftp_manager/assets:sftp_manager/assets', '--add-data', 'docker-sftp-server:docker-sftp-server']
if sys.platform == 'win32':
    (root / 'installer' / 'version.iss').write_text(f'#define AppVersion "{VERSION}"\n', encoding='ascii')
    args += ['--windowed', '--icon', 'app_source/sftp_manager/assets/app.ico']
elif sys.platform == 'darwin':
    args += ['--windowed', '--icon', 'app_source/sftp_manager/assets/app.icns', '--osx-bundle-identifier', 'com.jonathanlachman.sftpmanager']
subprocess.run(args + ['main.py'], cwd=root, check=True)
