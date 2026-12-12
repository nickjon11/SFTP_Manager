"""Explicit external-client preview; no credentials or security bypass flags."""
import sys
import shutil
import subprocess
import ipaddress
import re
from PySide6.QtCore import Qt, QThread, Signal, QTimer
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QFormLayout, QComboBox,
    QLineEdit, QSpinBox, QLabel, QPushButton, QMessageBox, QHBoxLayout,
    QFrame, QCheckBox, QInputDialog, QGroupBox, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView)
from .desktop_discovery import network_for, discover, ssh_host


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


class DiscoveryWorker(QThread):
    found = Signal(str, int)
    result = Signal(str)
    def __init__(self, net, ports, parent):
        super().__init__(parent); self.net = net; self.ports = ports
    def run(self):
        try:
            discover(self.net, self.ports, self.isInterruptionRequested, self.found.emit)
            self.result.emit('Scan cancelled.' if self.isInterruptionRequested() else 'Scan complete.')
        except Exception as exc:
            self.result.emit(str(exc))


def show_remote_desktop(parent):
    existing = getattr(parent, '_remote_desktop_preview', None)
    if existing is not None:
        existing.refresh_devices(); existing.show(); existing.raise_(); existing.activateWindow(); return
    if QMessageBox.warning(parent,'Remote Desktop — Work in Progress','Remote Desktop is experimental and still under development. Some functionality may be incomplete or unstable. Continue?',QMessageBox.StandardButton.Ok|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Ok: return
    dialog = QDialog(parent)
    parent._remote_desktop_preview = dialog
    dialog.setWindowTitle('SFTP Manager — Remote Desktop Connection')
    dialog.setWindowModality(Qt.WindowModality.NonModal)
    dialog.setFixedSize(850, 530)
    layout = QVBoxLayout(dialog)
    from .app import icon
    dialog.setWindowIcon(icon('remote_desktop'))
    banner = QFrame(); banner.setStyleSheet('QFrame#remoteBanner {background:#390080;border:2px outset #a78be0;} QLabel {color:white;background:transparent;border:none;}'); banner.setObjectName('remoteBanner')
    row = QHBoxLayout(banner); image = QLabel(); image.setPixmap(icon('remote_desktop').pixmap(36,36)); row.addWidget(image); labels = QVBoxLayout(); labels.addWidget(QLabel('<b>REMOTE DESKTOP CONNECTION</b>')); labels.addWidget(QLabel('Connect to remote graphical desktops')); row.addLayout(labels,1); layout.addWidget(banner)
    notice = QLabel('Experimental integrated VNC or external RDP/VNC. Integrated VNC supports verified SSH tunneling. External clients manage their own security.')
    notice.setWordWrap(True); layout.addWidget(notice)
    columns = QHBoxLayout(); layout.addLayout(columns, 1)
    left = QGroupBox('Connection settings'); columns.addWidget(left, 1); form = QFormLayout(left)
    protocol = QComboBox(); protocol.addItems(['RDP', 'VNC']); form.addRow('Protocol', protocol)
    host = QLineEdit(ssh_host(getattr(parent, 'connected_host', ''))); form.addRow('Host / IP', host)
    port = QSpinBox(); port.setRange(1,65535); port.setValue(3389); form.addRow('Port', port)
    protocol.currentTextChanged.connect(lambda value: port.setValue(3389 if value == 'RDP' else 5900))
    devices = QComboBox(); form.addRow('Connected device', devices)
    live = []
    def refresh_devices():
        current = devices.currentData()
        updated = []
        for m in (parent, getattr(parent, 'secondary', None)):
            client = getattr(m, 'ssh', None)
            t = client.get_transport() if client else None
            if t and t.is_active() and t.is_authenticated(): updated.append((m,t))
        if updated == live and devices.count(): return
        live[:] = updated
        devices.blockSignals(True); devices.clear()
        for m,t in live: devices.addItem(m.device_display_name(), id(t))
        if len(live)>1: devices.addItem('Both connected devices', 'both')
        devices.addItem('Manual / network discovery', 'manual')
        idx=devices.findData(current); devices.setCurrentIndex(idx if idx>=0 else 0)
        devices.blockSignals(False); select_device()
    def select_device():
        selected=devices.currentData()
        matches=[(m,t) for m,t in live if id(t)==selected or selected=='both']
        host.setReadOnly(bool(matches))
        if matches:
            m,t=matches[0]; host.setText(ssh_host(m.connected_host)); protocol.setCurrentText(preferred(m)); port.setValue(5900 if protocol.currentText()=='VNC' else 3389); secure.setChecked(True)
    def preferred(m):
        name=m.device_display_name().lower()
        profiles=getattr(m.server_manager,'profiles',[])
        info=' '.join(str(p.get('device_info','')) for p in profiles if p.get('host')==ssh_host(m.connected_host)).lower()
        return 'RDP' if 'windows' in name+' '+info else 'VNC'
    devices.currentIndexChanged.connect(select_device)
    info = QLabel('Authentication and display options open in the external client.'); info.setWordWrap(True); form.addRow(info)
    viewer_mode = QComboBox(); viewer_mode.addItems(['Integrated VNC (experimental)', 'External client']); form.addRow('Viewer', viewer_mode)
    secure=QCheckBox('Encrypt VNC over SSH'); secure.setChecked(True); form.addRow(secure)
    launch = QPushButton('Connect'); form.addRow(launch)
    def connect():
        try:
            if not parent.preferences.value('remote_desktop/hide_warning',False,type=bool):
                warning=QMessageBox(dialog); warning.setWindowTitle('Remote Desktop Preview'); warning.setIcon(QMessageBox.Icon.Warning); warning.setText('Remote Desktop is experimental. Sessions may experience delayed input, reduced frame rates and slow screen updates. Ethernet is recommended.'); warning.setStandardButtons(QMessageBox.StandardButton.Ok|QMessageBox.StandardButton.Cancel); warning.setDefaultButton(QMessageBox.StandardButton.Cancel); warning.button(QMessageBox.StandardButton.Ok).setText('Continue'); check=QCheckBox('Do not show this message again'); warning.setCheckBox(check)
                if warning.exec()!=QMessageBox.StandardButton.Ok: return
                if check.isChecked():
                    parent.preferences.setValue('remote_desktop/hide_warning',True)
                    control=getattr(parent,'setting_controls',{}).get('remote_desktop/hide_warning')
                    if control: control[0].setChecked(True)

            if port.value() == 22: raise ValueError('Port 22 is normally SSH. Select the remote desktop service port.')
            if viewer_mode.currentIndex() == 0:
                if protocol.currentText() != 'VNC' and devices.currentData()!='both': raise ValueError('Integrated RDP is not available yet. Choose External client.')
                endpoint(host.text(), port.value())
                if not secure.isChecked() and QMessageBox.question(dialog,'Unencrypted VNC','Use only on a trusted network or VPN. Standard VNC password authentication is weak and desktop traffic is unencrypted. Continue?') != QMessageBox.StandardButton.Yes: return
                ssh=None
                chosen=devices.currentData()
                targets=[(m,t) for m,t in live if id(t)==chosen or chosen=='both']
                if targets and secure.isChecked():
                    from .vnc_viewer import Viewer
                    for m,t in targets:
                        if not t.is_active() or not t.is_authenticated(): raise ValueError('SSH session expired. Reconnect first.')
                        address=ssh_host(m.connected_host)
                        if chosen=='both' and preferred(m)=='RDP':
                            QMessageBox.warning(dialog,'Remote Desktop',f'{address}: integrated RDP not available; select external RDP separately.'); continue
                        password,ok=QInputDialog.getText(dialog,'VNC authentication',f'Enter VNC password for {address}',QLineEdit.EchoMode.Password)
                        if not ok: continue
                        if not password or len(password)>8 or any(ord(c)>255 for c in password): raise ValueError('Enter 1–8 Latin-1 characters.')
                        viewer=Viewer(parent,address,5900 if chosen=='both' else port.value(),password,transport=t); viewer.show()
                    return
                if chosen=='both': raise ValueError('Both devices requires integrated encrypted VNC.')
                if secure.isChecked():
                    user,ok=QInputDialog.getText(dialog,'SSH authentication','SSH username (host must already be trusted)')
                    if not ok or not user.strip(): return
                    sp,ok=QInputDialog.getInt(dialog,'SSH tunnel','SSH port',22,1,65535)
                    if not ok: return
                    secret,ok=QInputDialog.getText(dialog,'SSH authentication','SSH password (blank for SSH key or agent)',QLineEdit.EchoMode.Password)
                    if not ok: return
                    ssh=(user.strip(),sp,secret)
                password, ok = QInputDialog.getText(dialog,'VNC authentication',f'Enter remote VNC password for {host.text()} (1–8 characters)',QLineEdit.EchoMode.Password)
                if not ok: return
                if not password or len(password)>8 or any(ord(c)>255 for c in password): raise ValueError('Enter a valid VNC password of 1–8 Latin-1 characters.')
                from .vnc_viewer import Viewer
                viewer = Viewer(parent,host.text().strip(),port.value(),password,ssh); viewer.show(); return
            if devices.currentData()=='both': raise ValueError('Select one device for external client.')
            subprocess.Popen(command(protocol.currentText(), host.text(), port.value()), shell=False)
        except (ValueError, RuntimeError, OSError) as exc:
            QMessageBox.warning(dialog, 'Remote Desktop', str(exc))
    launch.clicked.connect(connect)
    right = QGroupBox('Network discovery'); columns.addWidget(right, 2); scan_layout = QVBoxLayout(right)
    cidr = QLineEdit(); cidr.setPlaceholderText('Authorized IPv4 CIDR (blank = local subnet)'); scan_layout.addWidget(cidr)
    mode = QComboBox(); mode.addItems(['RDP + VNC defaults', 'Selected connection port']); scan_layout.addWidget(mode)
    buttons = QHBoxLayout(); scan_layout.addLayout(buttons)
    scan = QPushButton('Scan network'); cancel = QPushButton('Cancel scan'); cancel.setEnabled(False); buttons.addWidget(scan); buttons.addWidget(cancel)
    table = QTableWidget(0,3); table.setHorizontalHeaderLabels(['IP address','Port','Result']); table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); scan_layout.addWidget(table)
    status = QLabel('Open ports are candidates, not verified desktop services.'); status.setWordWrap(True); scan_layout.addWidget(status)
    selected = QPushButton('Use selected'); scan_layout.addWidget(selected)
    worker = None
    def add(ip, p):
        row = table.rowCount(); table.insertRow(row)
        for col, value in enumerate((ip, str(p), 'TCP reachable')): table.setItem(row,col,QTableWidgetItem(value))
    def start():
        nonlocal worker
        if worker is not None and worker.isRunning(): return
        try: net = network_for(cidr.text())
        except Exception as exc: QMessageBox.warning(dialog,'Discovery',str(exc)); return
        if QMessageBox.question(dialog,'Authorized network',f'Scan {net}? Only scan networks you are authorized to assess.') != QMessageBox.StandardButton.Yes: return
        ports = [3389,5900] if mode.currentIndex()==0 else [port.value()]
        table.setRowCount(0); scan.setEnabled(False); cancel.setEnabled(True); status.setText(f'Scanning {net}…')
        worker = DiscoveryWorker(net,ports,dialog); worker.found.connect(add); worker.result.connect(status.setText)
        worker.finished.connect(lambda: (scan.setEnabled(True),cancel.setEnabled(False))); worker.start()
    def stop():
        if worker is not None: worker.requestInterruption()
    def choose():
        row = table.currentRow()
        if row < 0: return
        devices.setCurrentIndex(devices.findData('manual'))
        p = int(table.item(row,1).text()); host.setText(table.item(row,0).text())
        if p in (3389,5900): protocol.setCurrentText('RDP' if p==3389 else 'VNC')
        port.setValue(p)
    scan.clicked.connect(start); cancel.clicked.connect(stop); selected.clicked.connect(choose); table.cellDoubleClicked.connect(lambda *_: choose())
    close = QPushButton('Close'); close.clicked.connect(dialog.hide); layout.addWidget(close)
    dialog.finished.connect(lambda *_: stop())
    dialog.refresh_devices=refresh_devices
    timer=QTimer(dialog); timer.timeout.connect(refresh_devices); timer.start(1000)
    refresh_devices(); dialog.show()
