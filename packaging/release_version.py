"""Read the application version without importing any GUI dependencies."""
from pathlib import Path
import re
from runpy import run_path

ROOT = Path(__file__).resolve().parents[1]
VERSION = run_path(str(ROOT / 'app_source/sftp_manager/version.py'))['APP_VERSION']
if not re.fullmatch(r'[0-9]+(?:\.[0-9]+){2,3}', VERSION):
    raise ValueError('Invalid numeric application version')

if __name__ == '__main__':
    print(VERSION)
