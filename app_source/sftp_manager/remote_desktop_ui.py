"""Explicit external-client preview; no credentials or security bypass flags."""
import sys
import shutil
import subprocess
import ipaddress
import re
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QFormLayout, QComboBox,
    QLineEdit, QSpinBox, QLabel, QPushButton, QMessageBox)


def endpoint(host, port):
    host = host.strip()
    try:
        address = ipaddress.ip_address(host)
        host = f'[{address}]' if address.version == 6 else str(address)
    except ValueError:
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]{0,252}', host):
            raise ValueError('Enter a valid hostname or IP address.')
    return f'{host}:{port}'


def command(protocol, host, port):
    target = endpoint(host, port)
    if protocol == 'RDP':
        if sys.platform == 'win32':
            exe = shutil.which('mstsc.exe')
            if exe: return [exe, '/v:' + target]
        else:
            for name in ('xfreerdp3', 'xfreerdp', 'sdl-freerdp3', 'sdl-freerdp'):
                exe = shutil.which(name)
                if exe: return [exe, '/v:' + target]
    else:
        if sys.platform == 'darwin':
            return ['/usr/bin/open', 'vnc://' + target]
        for name in ('vncviewer', 'vncviewer.exe', 'xtigervncviewer'):
            exe = shutil.which(name)
            if exe: return [exe, target.rsplit(':', 1)[0] + '::' + str(port)]
    raise RuntimeError('Compatible client not found. Install FreeRDP or TigerVNC and make its executable available on PATH; Windows RDP uses mstsc.')


def show_remote_desktop(parent):
    existing = getattr(parent, '_remote_desktop_preview', None)
    if existing is not None:
        existing.show(); existing.raise_(); existing.activateWindow(); return
    dialog = QDialog(parent)
    parent._remote_desktop_preview = dialog
    dialog.setWindowTitle('Remote Desktop — External Client Preview')
    dialog.setWindowModality(Qt.WindowModality.NonModal)
    dialog.resize(520, 260)
    layout = QVBoxLayout(dialog)
    notice = QLabel('Experimental: launches a separate installed RDP or VNC client. Direct connections only; authentication, encryption, certificate checks and input permissions are managed by that client. Use a trusted network or VPN. No SSH tunnel or embedded viewer yet.')
    notice.setWordWrap(True); layout.addWidget(notice)
    form = QFormLayout(); layout.addLayout(form)
    protocol = QComboBox(); protocol.addItems(['RDP', 'VNC']); form.addRow('Protocol', protocol)
    host = QLineEdit(str(getattr(parent, 'connected_host', '') or '')); form.addRow('Host / IP', host)
    port = QSpinBox(); port.setRange(1,65535); port.setValue(3389); form.addRow('Port', port)
    protocol.currentTextChanged.connect(lambda value: port.setValue(3389 if value == 'RDP' else 5900))
    launch = QPushButton('Open external client'); layout.addWidget(launch)
    def connect():
        try:
            args = command(protocol.currentText(), host.text(), port.value())
            subprocess.Popen(args, shell=False)
        except (ValueError, RuntimeError, OSError) as exc:
            QMessageBox.warning(dialog, 'Remote Desktop', str(exc))
    launch.clicked.connect(connect)
    close = QPushButton('Close'); close.clicked.connect(dialog.hide); layout.addWidget(close)
    dialog.show()
