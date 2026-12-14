"""Privacy-first diagnostic export; never copy raw logs or configuration."""
import sys
import platform
import json
from collections import Counter
from importlib.metadata import version, PackageNotFoundError
from pathlib import Path
from PySide6.QtCore import qVersion
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QCheckBox, QDialogButtonBox,
                               QFileDialog, QMessageBox, QPlainTextEdit, QPushButton)

from .version import APP_VERSION
SECTIONS = ('Application and operating system', 'Python and dependency versions',
            'Display resolution and scaling', 'SSH / SFTP connection status',
            'Docker connectivity status', 'Recent activity result counts')

def collect(owner, selected):
    report = {'report_format': 1, 'privacy': 'Raw logs, paths, hostnames, usernames and credentials excluded.'}
    if selected[0]:
        report['application'] = {'version': APP_VERSION, 'os': platform.system(), 'release': platform.release(), 'architecture': platform.machine()}
    if selected[1]:
        deps = {}
        for name in ('PySide6', 'paramiko', 'cryptography', 'pyte', 'psutil'):
            try: deps[name] = version(name)
            except PackageNotFoundError: deps[name] = 'metadata unavailable'
        report['runtime'] = {'python': platform.python_version(), 'qt': qVersion(), 'dependencies': deps, 'frozen': bool(getattr(sys, 'frozen', False))}
    if selected[2]:
        screen = owner.screen()
        report['display'] = {'window_width': owner.width(), 'window_height': owner.height()}
        if screen:
            report['display'].update(width=screen.size().width(), height=screen.size().height(), scale=screen.devicePixelRatio())
    if selected[3]:
        states = []
        for device in (owner, getattr(owner, 'secondary', None)):
            if device is None: continue
            try:
                transport = device.ssh.get_transport() if device.ssh else None
                states.append(bool(transport and transport.is_active()))
            except Exception: states.append(False)
        report['ssh'] = {'active_sessions': sum(states), 'session_slots': len(states)}
    if selected[4]:
        label = getattr(owner, 'docker_connection_label', None)
        status = label.text() if label else ''
        report['docker'] = {'status': 'connected' if status.startswith('Connected:') else 'failed' if status.startswith('Connection failed:') else 'not verified'}
    if selected[5]:
        counts = Counter()
        for _, _, result in getattr(owner, 'activity_events', [])[-200:]:
            counts['ok' if result == 'OK' else 'non_ok'] += 1
        report['activity'] = dict(counts)
    return json.dumps(report, indent=2, ensure_ascii=False)

def show_diagnostics(owner):
    dialog = QDialog(owner)
    dialog.setWindowTitle('SFTP Manager — System Diagnostics')
    dialog.resize(640, 550)
    layout = QVBoxLayout(dialog)
    from .app import icon
    banner = QFrame(); banner.setObjectName('diagnosticBanner')
    banner.setStyleSheet('QFrame#diagnosticBanner {background:#390080;border:2px outset #a78be0;} QLabel {color:white;background:transparent;border:none;}')
    row = QHBoxLayout(banner); row.setContentsMargins(10,8,10,8)
    image = QLabel(); image.setPixmap(icon('computer').pixmap(40,40)); row.addWidget(image)
    labels = QVBoxLayout(); title = QLabel('System Diagnostics'); title.setStyleSheet('font-size:18px;font-weight:bold;'); labels.addWidget(title)
    labels.addWidget(QLabel('Generate and export application diagnostic reports.')); row.addLayout(labels,1); layout.addWidget(banner)
    note = QLabel('Select information to export. Raw errors and logs are excluded to protect passwords, keys, tokens, paths and host details. Review the report before saving.'); note.setWordWrap(True); layout.addWidget(note)
    checks = []
    for section in SECTIONS:
        check = QCheckBox(section); check.setChecked(True); layout.addWidget(check); checks.append(check)
    preview = QPlainTextEdit(); preview.setReadOnly(True); layout.addWidget(preview, 1)
    def refresh(): preview.setPlainText(collect(owner, [c.isChecked() for c in checks]))
    for check in checks: check.toggled.connect(refresh)
    refresh()
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
    export = buttons.addButton('Export Report', QDialogButtonBox.ButtonRole.ActionRole)
    def save():
        path, _ = QFileDialog.getSaveFileName(dialog, 'Export Diagnostic Report', 'sftp-manager-diagnostics.json', 'JSON (*.json)')
        if not path: return
        try: Path(path).write_text(preview.toPlainText()+'\n', encoding='utf-8')
        except OSError: QMessageBox.warning(dialog, 'Export failed', 'Unable to write the selected file.'); return
        QMessageBox.information(dialog, 'Diagnostics', 'Report saved. Review it before sharing.')
    export.clicked.connect(save); buttons.rejected.connect(dialog.reject); layout.addWidget(buttons)
    dialog.exec()
