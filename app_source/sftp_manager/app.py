"""Retro SFTP Manager: secure SFTP file browsing and transfers."""
from .media_types import AUDIO, VIDEO
from .version import APP_VERSION, BUILD_LABEL
from .shutdown import connected_devices, exit_prompt, exit_blocker, running
import sys
import os
import stat
import posixpath
import datetime
import time
import threading
import json
import uuid
import errno
import re
import shlex
import subprocess
import shutil
import socket
import ipaddress
from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import deque
from .terminal_view import TerminalView
from .dual import DeviceTable, RelayController
from .deploy import DeployDialog, fingerprint
from .help_center import show_help
from .records import show_records
from .trusted_hosts import connection_error, mismatch_text
import paramiko
from PySide6.QtWidgets import QDialog, QFormLayout, QDialogButtonBox, QFileDialog, QInputDialog
from pathlib import Path
from PySide6.QtCore import Qt, QSize, QEvent, QTimer, QDateTime, QThread, Signal, QSettings, QProcess
from PySide6.QtGui import QAction, QIcon, QMovie, QFont, QPainter, QColor, QPen, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
 QLabel, QPushButton, QFrame, QStackedWidget, QTableWidget, QTableWidgetItem,
 QHeaderView, QMessageBox, QLineEdit, QAbstractItemView, QCheckBox, QProgressBar, QComboBox, QTextBrowser, QPlainTextEdit, QTabWidget, QGroupBox, QSpinBox, QScrollArea, QSplitter, QGridLayout, QSizePolicy, QTextEdit, QToolButton, QLayout, QMenu, QBoxLayout)


HERE = Path(__file__).resolve().parent
ASSETS = HERE / 'assets'
PAGES = ['Dashboard', 'Servers', 'My Files', 'Transfers', 'Users', 'Activity', 'Docker', 'Backups', 'Settings', 'Kubernetes']
PAGE_ICONS = ['computer', 'server', 'folder', 'network', 'users', 'activity', 'docker_hub', 'backup', 'settings', 'kubernetes']

def icon(name):
    return QIcon(str(ASSETS / (name + '.png')))

class ConfirmHostKeyPolicy(paramiko.MissingHostKeyPolicy):
    def __init__(self, parent):self.parent=parent
    def missing_host_key(self,client,hostname,key):
        fp=fingerprint(key)
        box=QMessageBox(self.parent); box.setWindowTitle('Unknown server host key'); box.setText(
            f'First connection to {hostname}\nKey type: {key.get_name()}\nFingerprint: {fp}\n\nVerify this fingerprint with your server before trusting it.\nTrust and save this host key?')
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No); box.setDefaultButton(QMessageBox.StandardButton.No)
        help_button=box.addButton('?',QMessageBox.ButtonRole.HelpRole)
        from .context_help import fingerprint_text
        box.setDetailedText(fingerprint_text(key.get_name()))
        help_button.clicked.connect(lambda: QMessageBox.information(box,'Verify on the SSH server',fingerprint_text(key.get_name())))
        result=box.exec()
        if result!=QMessageBox.StandardButton.Yes:raise paramiko.SSHException('Host key not trusted')
        client.get_host_keys().add(hostname,key.get_name(),key)
        known=Path.home()/'.ssh'/'known_hosts'
        known.parent.mkdir(parents=True,exist_ok=True)
        known.touch(mode=0o600,exist_ok=True)
        client.save_host_keys(str(known))


class SSHDiscoveryWorker(QThread):
    """Bounded TCP reachability check for SSH services on the local IPv4 subnet."""
    found = Signal(str, str, int, str)
    completed = Signal(str)

    def __init__(self, port=22, parent=None, cidr=""):
        super().__init__(parent)
        self.port = port
        self.cidr = cidr.strip()
        self._cancelled = False

    def stop(self):
        self._cancelled = True

    def run(self):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.connect(('192.0.2.1', 80))  # UDP route lookup; no packet sent
                local_ip = sock.getsockname()[0]
            import psutil
            if self.cidr:
                network = ipaddress.ip_network(self.cidr, strict=False)
            else:
                matches = [a for entries in psutil.net_if_addrs().values() for a in entries if a.family == socket.AF_INET and a.address == local_ip and a.netmask]
                if not matches: raise ValueError('Cannot detect subnet; enter an authorized CIDR.')
                network = ipaddress.ip_network(local_ip + '/' + matches[0].netmask, strict=False)
            if network.version != 4 or network.num_addresses > 4096: raise ValueError('Use an IPv4 range of at most 4096 addresses.')
            addresses = [str(ip) for ip in network.hosts()]
            def probe(ip):
                if self._cancelled:
                    return None
                try:
                    with socket.create_connection((ip, self.port), timeout=0.4) as conn:
                        conn.settimeout(0.5)
                        try:
                            banner = conn.recv(128)
                        except (socket.timeout, OSError):
                            banner = b''
                        verified = bool(re.search(rb'(?:^|\n)SSH-(?:2\.0|1\.99)-[^\r\n]+', banner))
                    try:
                        name = socket.gethostbyaddr(ip)[0]
                    except (socket.herror, socket.gaierror, OSError):
                        name = 'Unknown'
                    return name, ip, self.port, "SSH banner verified" if verified else "Port reachable"
                except OSError:
                    return None
            with ThreadPoolExecutor(max_workers=24) as pool:
                futures = [pool.submit(probe, ip) for ip in addresses]
                for future in as_completed(futures):
                    if self._cancelled:
                        break
                    result = future.result()
                    if result:
                        self.found.emit(*result)
            self.completed.emit('Scan cancelled.' if self._cancelled else 'Scan complete.')
        except Exception as exc:
            self.completed.emit(f'Scan unavailable: {exc}')


class NetworkGraph(QWidget):
    """Win98-style graph of bytes/sec transferred by this application (not total NIC traffic)."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.samples = deque([0.0]*65, maxlen=65)
        self.setMinimumHeight(105)
        self.setToolTip('SFTP Manager transfer throughput only; not whole-system network traffic')

    def add_sample(self, value):
        self.samples.append(max(0.0, float(value)))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor('#030d03'))
        w, h = max(1,self.width()), max(1,self.height())
        painter.setPen(QPen(QColor('#176b1b'), 1))
        for x in range(0,w,16):painter.drawLine(x,0,x,h)
        for y in range(0,h,16):painter.drawLine(0,y,w,y)
        peak = max(1024*1024, max(self.samples,default=0)*1.15)
        points = list(self.samples)
        painter.setPen(QPen(QColor('#00ff4c'), 2))
        for i in range(1,len(points)):
            x0=int((i-1)* (w-1)/max(1,len(points)-1))
            x1=int(i*(w-1)/max(1,len(points)-1))
            y0=int((h-2)*(1-min(points[i-1]/peak,1)))
            y1=int((h-2)*(1-min(points[i]/peak,1)))
            painter.drawLine(x0,y0,x1,y1)
        painter.end()

class DockerSparkline(QWidget):
    """Small retro graph showing recent samples for one Docker metric."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.samples=deque(maxlen=45)
        self.setMinimumHeight(30)
    def add_value(self, value):
        self.samples.append(max(0.0,float(value)))
        self.update()
    def clear(self):
        self.samples.clear();self.last_total=None;self.update()
    def paintEvent(self,event):
        p=QPainter(self)
        p.fillRect(self.rect(),QColor('#0b1411'))
        w,h=self.width(),self.height()
        p.setPen(QPen(QColor('#21472c'),1))
        for x in range(0,w,16):p.drawLine(x,0,x,h)
        for y in range(0,h,16):p.drawLine(0,y,w,y)
        data=list(self.samples)
        if len(data)>1:
            scale=max(1.0,max(data)*1.2)
            p.setPen(QPen(QColor('#21ef76'),2))
            for i in range(1,len(data)):
                p.drawLine(int((i-1)*(w-1)/(len(data)-1)),int((h-2)*(1-data[i-1]/scale)),
                           int(i*(w-1)/(len(data)-1)),int((h-2)*(1-data[i]/scale)))
        p.end()

class TransferWorker(QThread):
    progress = Signal(object,object)
    completed = Signal(str)
    failed = Signal(str)
    def __init__(self, ssh, direction, source, target, parent=None):
        super().__init__(parent)
        self.ssh, self.direction, self.source, self.target = ssh, direction, source, target
        self.pause_event=threading.Event()
        self.cancel_event=threading.Event()
        self.created_new=False
        self.lost=False
        self.temp_path=posixpath.join(posixpath.dirname(target), ".sftp-manager-"+uuid.uuid4().hex+".part") if direction=="Upload" else None
        self.cleanup_pending=False
    def run(self):
        channel=None
        try:
            channel=self.ssh.open_sftp()
            def callback(current,total):
                while self.pause_event.is_set() and not self.cancel_event.is_set():
                    time.sleep(0.08)
                if self.cancel_event.is_set():
                    raise InterruptedError('Transfer cancelled')
                self.progress.emit(current,total)
            channel.get_channel().settimeout(60)
            if self.direction=='Upload':
                self.cleanup_pending=True
                with channel.open(self.temp_path,'wx') as remote, open(self.source,'rb') as local:
                    total=os.fstat(local.fileno()).st_size
                    current=0
                    while True:
                        callback(current,total)
                        data=local.read(256*1024)
                        if not data:break
                        remote.write(data); current+=len(data)
                if channel.stat(self.temp_path).st_size!=total:raise IOError('Remote size verification failed')
                callback(current,total)
                try:channel.stat(self.target)
                except IOError as exc:
                    if exc.errno!=errno.ENOENT:raise
                    channel.rename(self.temp_path,self.target)
                else:channel.posix_rename(self.temp_path,self.target)
                self.cleanup_pending=False
            else:
                self.created_new=not os.path.exists(self.target)
                channel.get(self.source,self.target,callback=callback)
                if self.cancel_event.is_set():raise InterruptedError('Transfer cancelled')
            self.completed.emit(self.target)
        except Exception as exc:
            transport=self.ssh.get_transport()
            lost=self.lost or not transport or not transport.is_active() or isinstance(exc,(EOFError,ConnectionError))
            if self.cleanup_pending and channel:
                try:channel.remove(self.temp_path); self.cleanup_pending=False
                except IOError as cleanup:
                    if cleanup.errno==errno.ENOENT:self.cleanup_pending=False
                except Exception:pass
            if self.direction=='Download' and self.created_new:
                try:os.remove(self.target)
                except OSError:pass
            self.failed.emit('Connection lost during transfer.' if lost else ('Cancelled' if self.cancel_event.is_set() else (str(exc).strip() or type(exc).__name__)))
        finally:
            if channel:
                try:channel.close()
                except Exception:pass

class LocalDockerWorker(QThread):
    """Run Docker commands using the local Docker CLI."""

    finished_command = Signal(str, str, str, int)

    def __init__(self, action, command, parent=None):
        super().__init__(parent)
        self.action = action
        self.command = command

    def run(self):
        if not shutil.which('docker'):
            self.finished_command.emit(
                self.action, '', 'Docker CLI not found. Install Docker Desktop and enable its CLI integration.', 127
            )
            return

        try:
            args = shlex.split(self.command, posix=True)
            if not args or args[0] != 'docker':
                self.finished_command.emit(self.action, '', 'Unsupported local command.', 2)
                return

            result = subprocess.run(
                args,
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace',
                timeout=30,
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
            )
            self.finished_command.emit(
                self.action,
                result.stdout[-150000:],
                result.stderr[-12000:],
                result.returncode,
            )
        except (OSError, subprocess.TimeoutExpired, ValueError) as exc:
            self.finished_command.emit(self.action, '', str(exc), 1)


class DockerCommandWorker(QThread):
    finished_command = Signal(str, str, str, int)
    def __init__(self, ssh, operation, command, parent=None):
        super().__init__(parent)
        self.ssh, self.operation, self.command = ssh, operation, command
    def run(self):
        try:
            _, stdout, stderr = self.ssh.exec_command(self.command, timeout=12)
            # Bounded reads: logs and inspect results must not exhaust desktop memory.
            out = stdout.read(262144).decode('utf-8', 'replace')
            err = stderr.read(16384).decode('utf-8', 'replace')
            code = stdout.channel.recv_exit_status()
            self.finished_command.emit(self.operation, out, err, code)
        except Exception as exc:
            self.finished_command.emit(self.operation, '', str(exc), -1)

GETTING_STARTED = """# Getting Started — Configuration

## 1. Prepare Debian 13
Install and enable OpenSSH (`sudo apt install openssh-server` and `sudo systemctl enable --now ssh`). Confirm your account can sign in over SSH.

## 2. Configure VirtualBox networking
For the existing NAT example, forward **Windows 127.0.0.1:2222** to **Debian guest port 22**. Do not expose SSH to the public internet without appropriate security controls.

## 3. Connect from SFTP Manager
Choose **File → Connect to Server**. Enter host `127.0.0.1`, port `2222`, username `virtual11`, and your Debian password. These are examples for the current VM; use your own details on other servers.

## 4. Verify the host key
Compare the SSH server fingerprint with a trusted value from Debian before accepting an unfamiliar host key. Never blindly approve an unexpected change.

## 5. Start transferring
Open **My Files**. Choose **Upload** to send a local file or select a remote file and choose **Download**. Confirm overwrites when prompted.

## Troubleshooting
- **Connection refused:** Verify the VM is running, SSH is active, and port forwarding is correct.
- **Authentication failed:** Verify username, password, and SSH server configuration.
- **Permission denied:** Use a directory owned by your SFTP account; avoid system paths.
- **Host key changed:** Investigate on Debian before trusting a replacement key.
- **Docker unavailable:** Docker may not be installed or the SSH user may lack permission. Do not grant unrestricted Docker access casually.
"""

USER_GUIDE = """# SFTP Manager — User Guide

## Connect and browse
Use **File → Connect to Server** to authenticate to a server. **My Files** lists the remote directory. Double-click folders to open them and use the up arrow to navigate to the parent folder. The search box filters entries in the current directory.

## Upload and download
**Upload** chooses a local file and sends it to the open remote folder. **Download** saves the selected remote file to your computer. Confirm overwrites before replacing files. SFTP encrypts the connection.

## Transfer queue
The Transfer Queue lists running, queued, completed, cancelled, and failed jobs. **Queue** selects a local file for later upload; queued transfers start when the active transfer finishes. **Pause / Resume** temporarily suspends the current transfer without discarding its in-memory session. **Cancel** stops the selected active or waiting transfer. A newly created partial file is removed when possible. Resume is not persistent across application restarts.

## File operations
**New Folder** creates a remote directory. **Edit → Rename** changes the selected item's name. **Edit → Delete** permanently deletes a file or empty folder after confirmation. **File Properties** displays size, ownership IDs, and Unix permissions. Recursive deletion and remote copy/paste are not implemented.

## Dashboard and Activity
The dashboard displays connection state, transfers, and disk capacity when Debian permits the required read-only query. **Activity** records actions performed by this application and can export a local log. It is not a system-wide SSH audit log.

## Docker
The Docker page lists running and stopped containers through the existing authenticated SSH connection. Select a container to inspect it, view its recent logs or a resource snapshot, or start/stop/restart it with confirmation. Docker access is root-equivalent on Debian; use this only with a trusted administrator account. No Docker TCP API is exposed.

## Settings and safe disconnect
Change the purple theme, overwrite confirmation, graph, globe animation, and local logging in **Settings**. Wait for transfers to complete or cancel them before disconnecting. SFTP Manager does not shut down Debian when disconnected.

## Important limitations
The application is an SFTP client, not a complete Linux administration console. Server-wide user management, automated backups, privileged log access, and quota management require separate server-side configuration.
"""

SHORTCUTS = """# Keyboard Shortcuts

The following built-in shortcuts are available in this version:

- **Ctrl+O** — Connect to server
- **Ctrl+U** — Upload file
- **Ctrl+D** — Download selected file
- **Ctrl+N** — New folder
- **F2** — Rename selected file
- **Delete** — Delete selected file
- **Ctrl+A** — Select all file rows
- **F5** — Refresh
- **F1** — User Guide
- **F11** — Fullscreen
"""

class Manager(QMainWindow):
    def __init__(self, primary=None):
        super().__init__()
        self.primary=primary
        self.secondary=None
        self.dual_widgets=[]
        self.preferences = QSettings('IT610', 'SFTP Manager')
        self.dark = self.preferences.value('dark_mode', False, type=bool)
        self.confirm_overwrites = self.preferences.value('confirm_overwrites', True, type=bool)
        self.show_graph = self.preferences.value('show_graph', True, type=bool)
        self.animate_globe = self.preferences.value('animate_globe', True, type=bool)
        self.log_to_file = self.preferences.value('log_to_file', False, type=bool)
        self.activity_events=[]
        self.transfer_worker=None
        self.pending_transfers=[]
        self.transfer_paused=False
        self.transfer_start=0.0
        self.transfer_last_time=0.0
        self.transfer_last_bytes=0
        self.transfer_rate=0.0
        self.console_dialog = None
        self.console_channel = None
        self.storage_summary='N/A'
        self.storage_detail='Storage information unavailable'
        self.connected_host=''
        self.connected_user=''

        self.docker_worker = None
        self.docker_containers = []
        self.docker_stats_history = deque(maxlen=45)
        self.docker_poll = QTimer(self)
        self.docker_poll.timeout.connect(self.docker_poll_stats)
        self.docker_poll.setInterval(3000)
        self.ssh = None
        self.sftp = None
        self.remote_path = '/home'
        self.remote_back_history = []
        self.remote_forward_history = []
        self.remote_entries = []
        self.transfer_history = []
        self.connect_worker = None
        self.setWindowTitle(f'SFTP Manager v{BUILD_LABEL}')
        self.setWindowIcon(QIcon(str(ASSETS / 'app.ico')))
        self.resize(1440, 900)
        self.setMinimumSize(min(1280,self.screen().availableGeometry().width()), min(925,self.screen().availableGeometry().height()))
        self.make_ui()
        self.make_menus()
        self.apply_theme()
        self.change_page(2)
        self.record_event('Application started')

    def make_ui(self):
        center = QWidget()
        self.setCentralWidget(center)
        outer = QVBoxLayout(center)
        outer.setContentsMargins(5, 5, 5, 5)
        outer.setSpacing(5)
        self.banner = QLabel(f'  SFTP MANAGER v{BUILD_LABEL}')
        self.banner.setObjectName('banner')
        self.banner.setMinimumHeight(36)
        outer.addWidget(self.banner)
        toolbar = QFrame()
        toolbar.setObjectName('toolbar')
        tools = QHBoxLayout(toolbar)
        tools.setContentsMargins(6, 3, 6, 3)
        tools.setSpacing(6)
        self.top_tools = []
        for title, ico in [('Upload','upload'), ('Download','download'),
                           ('New Folder','folder'), ('Permissions','permissions'),
                           ('Search','search'), ('Users','users'), ('Console','console_prompt'), ('Remote Desktop','remote_desktop'), ('Settings','settings')]:
            self.top_tools.append(self.tool_button(tools, title, ico))
        tools.addStretch(1)
        self.console2_button=QToolButton(); self.console2_button.setText('Console 2'); self.console2_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon); self.console2_button.setObjectName('toolButton'); self.console2_button.setIcon(icon('console_prompt')); self.console2_button.setIconSize(QSize(38,38)); self.console2_button.setMinimumWidth(52); self.console2_button.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Preferred); self.console2_button.clicked.connect(lambda: self.secondary.open_console() if self.secondary and self.secondary.ssh else None); tools.insertWidget(7,self.console2_button); self.console2_button.hide()
        self.connect_button = self.tool_button(tools, 'Connect', 'connect')
        self.disconnect_button = self.tool_button(tools, 'Disconnect', 'disconnect')
        self.disconnect_button.setEnabled(False)
        self.top_tools.extend((self.connect_button, self.disconnect_button))
        self.globe_indicator = QFrame()
        self.globe_indicator.setObjectName('globeIndicator')
        self.globe_indicator.setFixedWidth(66)
        globe_layout = QVBoxLayout(self.globe_indicator)
        globe_layout.setContentsMargins(3, 4, 3, 3)
        globe_layout.setSpacing(1)
        globe = QLabel()
        globe.setAlignment(Qt.AlignmentFlag.AlignCenter)
        globe.setFixedHeight(43)
        self.globe_movie = QMovie(str(ASSETS / 'globe.gif'))
        self.globe_movie.setScaledSize(QSize(38, 38))
        globe.setMovie(self.globe_movie)
        self.globe_movie.start()
        self.globe_movie.setPaused(True)
        globe_layout.addWidget(globe)
        self.globe_label = QLabel('OFFLINE')
        self.globe_label.setObjectName('globeLabel')
        self.globe_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        globe_layout.addWidget(self.globe_label)
        tools.addWidget(self.globe_indicator)
        self.globe2_indicator=QFrame(); self.globe2_indicator.setObjectName('globeIndicator'); self.globe2_indicator.setFixedWidth(66)
        gl=QVBoxLayout(self.globe2_indicator); gl.setContentsMargins(3,4,3,3); gl.setSpacing(1)
        image=QLabel(); image.setAlignment(Qt.AlignmentFlag.AlignCenter); image.setFixedHeight(43)
        self.globe2_movie=QMovie(str(ASSETS/'globe.gif'),parent=self); self.globe2_movie.setScaledSize(QSize(38,38)); image.setMovie(self.globe2_movie); self.globe2_movie.start(); self.globe2_movie.setPaused(True); gl.addWidget(image)
        self.globe2_label=QLabel('OFFLINE'); self.globe2_label.setObjectName('globeLabel'); self.globe2_label.setAlignment(Qt.AlignmentFlag.AlignCenter); gl.addWidget(self.globe2_label)
        tools.addWidget(self.globe2_indicator); self.globe2_indicator.hide()
        self.connection_timer = QTimer(self)
        self.connection_timer.setSingleShot(True)
        self.connection_timer.timeout.connect(self.end_connection_attempt)
        self.active_monitor=QTimer(self); self.active_monitor.timeout.connect(self.monitor_connection); self.active_monitor.start(5000)
        self.main_toolbar=toolbar
        toolbar.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed)
        outer.addWidget(toolbar)
        middle = QHBoxLayout()
        middle.setSpacing(5)
        sidebar = QFrame()
        sidebar.setObjectName('sidebar')
        sidebar.setMinimumWidth(232)
        sl = QVBoxLayout(sidebar)
        sl.setContentsMargins(5, 5, 5, 5)
        sl.setSpacing(3)
        side_title = QLabel('  SFTP MANAGER')
        side_title.setObjectName('sectionTitle')
        side_title.setMinimumHeight(33)
        sl.addWidget(side_title)
        self.nav_buttons=[None]*len(PAGES)
        for idx in (0,2,5,4,1,3,7,6,9,8):
            name=PAGES[idx]
            btn=QPushButton('  '+name)
            btn.setIcon(icon(PAGE_ICONS[idx]))
            btn.setIconSize(QSize(30,30))
            btn.setObjectName('nav')
            btn.setCheckable(True)
            btn.setMinimumHeight(40)
            btn.clicked.connect(lambda checked=False,i=idx:self.change_page(i))
            sl.addWidget(btn)
            self.nav_buttons[idx]=btn
            if idx==4:btn.hide()
        sl.addStretch(1)
        refresh_frame=QFrame()
        refresh_frame.setObjectName('networkBox')
        refresh_layout=QVBoxLayout(refresh_frame)
        refresh_layout.setContentsMargins(5,5,5,5)
        refresh_layout.setSpacing(4)
        self.docker_interval=QComboBox()
        self.docker_interval.addItems(['Off','3 seconds','5 seconds','10 seconds'])
        self.docker_interval.setCurrentIndex(max(0,self.docker_interval.findText(self.preferences.value("docker_refresh","3 seconds"))))
        self.docker_interval.currentIndexChanged.connect(self.docker_monitor_interval)
        self.refresh_frame=refresh_frame;self.refresh_label=QLabel('Docker Auto-Refresh');refresh_layout.addWidget(self.refresh_label)
        self.kube_interval=QComboBox();self.kube_interval.addItems(['Off','15 s','30 s','60 s']);self.kube_interval.hide();refresh_layout.addWidget(self.kube_interval);self.kube_interval.currentIndexChanged.connect(lambda i:self.kubernetes_panel.interval.setCurrentIndex(i))
        refresh_layout.addWidget(self.docker_interval)
        refresh_button=QPushButton('Refresh Now')
        refresh_button.setMinimumHeight(38)
        refresh_button.clicked.connect(self.sidebar_refresh)
        refresh_layout.addWidget(refresh_button)
        sl.addWidget(refresh_frame)
        self.docker_metrics={}
        self.sidebar_monitor=QFrame()
        self.sidebar_monitor.setObjectName('networkBox')
        monitor_layout=QVBoxLayout(self.sidebar_monitor)
        monitor_layout.setContentsMargins(5,5,5,5)
        monitor_layout.setSpacing(3)
        monitor_heading=QLabel('System Monitor')
        monitor_heading.setObjectName('sectionTitle')
        monitor_heading.setWordWrap(True)
        monitor_layout.addWidget(monitor_heading)
        from .host_monitor import HostMonitor
        self.host_monitor=HostMonitor(self,monitor_layout)
        for key in ('CPU','Memory','Disk I/O','Network I/O'):
            metric_header=QFrame()
            metric_header.setObjectName('sectionTitle')
            metric_row=QHBoxLayout(metric_header)
            metric_row.setContentsMargins(6,2,6,2)
            metric_row.addWidget(QLabel(key))
            value=QLabel('—')
            value.setAlignment(Qt.AlignmentFlag.AlignRight)
            metric_row.addWidget(value,1)
            monitor_layout.addWidget(metric_header)
            graph=DockerSparkline()
            graph.setMinimumHeight(29)
            graph.setMaximumHeight(34)
            monitor_layout.addWidget(graph)
            bar=QProgressBar()
            bar.setRange(0,100)
            bar.setValue(0)
            bar.hide()
            self.docker_metrics[key]=(value,bar,graph)
        sl.addWidget(self.sidebar_monitor)
        self.network_box=QFrame()
        self.network_box.hide()
        self.net_title=QLabel('SFTP transfer')
        self.network_graph=NetworkGraph()
        self.network_timer=QTimer(self)
        self.network_timer.timeout.connect(self.network_tick)
        self.network_timer.start(1000)
        bottom=QLabel('  DEBIAN 13  •  SFTP\n  No server connection')
        self.server_note=bottom
        bottom.setObjectName('sideNote')
        bottom.setMinimumHeight(58)
        sl.addWidget(bottom)
        sidebar_scroll=QScrollArea()
        sidebar_scroll.setWidget(sidebar)
        sidebar_scroll.setWidgetResizable(True)
        sidebar_scroll.setFixedWidth(252)
        self.sidebar_scroll=sidebar_scroll
        sidebar_scroll.setFrameShape(QFrame.Shape.NoFrame)
        sidebar_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        sidebar_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        middle.addWidget(sidebar_scroll)
        self.pages=QStackedWidget()
        middle.addWidget(self.pages,1)
        outer.addLayout(middle,1)
        self.status=QLabel('Ready.  |  Not connected')
        self.status.setObjectName('status')
        self.status.setMinimumHeight(25)
        status_row = QHBoxLayout()
        status_row.setSpacing(4)
        status_row.addWidget(self.status, 1)
        self.clock = QLabel()
        self.clock.setObjectName('clock')
        self.clock.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.clock.setMinimumWidth(105)
        status_row.addWidget(self.clock)
        outer.addLayout(status_row)
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.update_clock)
        self.clock_timer.start(1000)
        self.update_clock()
        self.make_pages()

    def update_clock(self):
        self.clock.setText(QDateTime.currentDateTime().toString('h:mm AP'))
        self.clock.setToolTip(QDateTime.currentDateTime().toString('dddd, MMMM d, yyyy'))

    def tool_button(self,layout,title,ico):
        btn=QToolButton(); btn.setText(title); btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        btn.setObjectName('toolButton')
        btn.setIcon(icon(ico))
        btn.setIconSize(QSize(38,38))
        btn.setMinimumWidth(52)
        btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        btn.clicked.connect(lambda checked=False,n=title:self.toolbar_action(n))
        layout.addWidget(btn)
        return btn

    def toolbar_action(self,name):
        if name=='Connect':
            if self.dual_widgets and self.ssh: self.disconnect_demo()
            else: self.begin_connection_attempt()
        elif name=='Disconnect':
            if self.dual_widgets: self.disconnect_secondary()
            else: self.disconnect_demo()
        elif name=='Settings':self.change_page(8)
        elif name=='Users':self.change_page(4)
        elif name=='Console':self.open_console()
        elif name=='Remote Desktop':
            from .remote_desktop_ui import show_remote_desktop
            show_remote_desktop(self)
        elif name=='Search':
            self.change_page(2)
            self.search.setFocus()
        elif name=='Upload':self.choose_file_device('upload_file')
        elif name=='Download':self.download_selected_devices()
        elif name=='New Folder':self.choose_file_device('new_folder')
        elif name=='Permissions':self.permissions_devices()
        else:self.demo_action(name)

    def update_download_button(self):
        devices=self.connected_devices()
        self.top_tools[1].setEnabled(len(devices)<2 or any(m.file_table.selectionModel().selectedRows() for m in devices))

    def connection_summary(self):
        count=len(self.connected_devices())
        ssh_only=sum(1 for m in (self,self.secondary) if m and m.ssh and not m.sftp)
        return (f"{count} device(s) connected" if count else "") + (f" | {ssh_only} SSH only" if count and ssh_only else f"{ssh_only} SSH only" if ssh_only else "") or "Not connected"

    def connected_devices(self):
        return [m for m in (self,self.secondary) if m and m.sftp]

    def choose_file_device(self, action):
        devices=self.connected_devices()
        if len(devices)<2:
            return getattr(devices[0] if devices else self,action)()
        names=[f'Device {i+1} — {m.device_display_name()} ({m.connected_host})' for i,m in enumerate(devices)]
        name,ok=QInputDialog.getItem(self,'Select Device','Choose the destination device:',names,0,False)
        if ok and name in names:
            m=devices[names.index(name)]
            if m.sftp:getattr(m,action)()

    def download_selected_devices(self):
        devices=self.connected_devices()
        if len(devices)<2:return (devices[0] if devices else self).download_file()
        jobs=[]
        for m in devices:
            for idx in m.file_table.selectionModel().selectedRows():
                item=m.file_table.item(idx.row(),0)
                if not item:continue
                name=item.data(Qt.ItemDataRole.UserRole)
                if any(e.filename==name and stat.S_ISREG(e.st_mode) for e in m.remote_entries):jobs.append((m,m.ssh,m.remote_path,name))
        if not jobs:return
        reserved=set()
        for m,ssh,path,name in jobs:
            dest,_=QFileDialog.getSaveFileName(self,'Download from '+m.device_display_name(),name)
            if not dest:continue
            key=os.path.normcase(os.path.abspath(dest))
            if key in reserved or os.path.exists(dest):
                QMessageBox.warning(self,'Destination exists','Choose a different destination to avoid overwriting a file.');continue
            if m.ssh is not ssh:continue
            reserved.add(key);m.start_transfer('Download',posixpath.join(path,name),dest,name)

    def permissions_devices(self):
        devices=self.connected_devices()
        if len(devices)<2:return (devices[0] if devices else self).show_permissions()
        dialog=QDialog(self);dialog.setWindowTitle('File Permissions — Connected Devices');layout=QHBoxLayout(dialog)
        for m in devices:
            panel=QGroupBox(m.device_display_name());col=QVBoxLayout(panel);layout.addWidget(panel)
            name=m.selected_remote();col.addWidget(QLabel(name or 'Select a file or folder first.'))
            button=QPushButton('View / Edit Permissions');button.setEnabled(bool(name));button.clicked.connect(lambda checked=False,owner=m:owner.show_permissions());col.addWidget(button)
        dialog.exec()

    def open_console(self, container_id=None, container_name=None):
        transport = self.ssh.get_transport() if self.ssh else None
        if not transport or not transport.is_active():
            QMessageBox.information(self, 'Remote Console',
                'Connect to a server first. The remote SSH account must allow shell access.')
            return
        if self.console_dialog is not None and self.console_dialog.isVisible():
            if container_id or getattr(self.console_dialog, "container_id", None):
                QMessageBox.information(self,"Terminal","Close the existing console before opening another shell."); return
            self.console_dialog.raise_()
            self.console_dialog.activateWindow()
            return

        dialog = QDialog(self)
        dialog.setWindowTitle('SFTP Manager — '+('Console 2' if self.primary else 'Console 1' if self.secondary and self.secondary.ssh else 'Remote Console')+' — '+self.connected_host)
        if container_id:
            dialog.setWindowTitle('SFTP Manager — Docker Container Terminal — '+(container_name or container_id[:12]))
            dialog.setWindowIcon(icon('docker_hub'))
        dialog.resize(1180, 780)
        dialog.setMinimumSize(700, 460)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        dialog.container_id = container_id
        self.console_dialog = dialog
        layout = QVBoxLayout(dialog)
        layout.setSpacing(6)

        pref = self.preferences
        # Match the main application's beveled purple banner.
        status_banner = QFrame(dialog)
        status_banner.setObjectName('consoleBanner')
        status_banner.setStyleSheet(
            'QFrame#consoleBanner { background: #380083; '
            'border: 2px outset #a78be0; }'
            'QFrame#consoleBanner QLabel { color: white; border: none; '
            'background: transparent; }')
        top = QHBoxLayout(status_banner)
        top.setContentsMargins(8, 3, 8, 3)
        top.setSpacing(7)
        status = QLabel()
        status.setObjectName('consoleStatus')
        status.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        if container_id:
            logo=QLabel(); logo.setPixmap(icon('docker_hub').pixmap(QSize(32,32))); top.addWidget(logo)
        top.addWidget(status, 1)
        clock_icon = QLabel()
        clock_icon.setPixmap(icon('console_clock').pixmap(QSize(16, 16)))
        top.addWidget(clock_icon)
        uptime = QLabel('Uptime: 00:00:00')
        top.addWidget(uptime)
        help_button = QPushButton('Help')
        help_button.setIcon(icon('console_help'))
        help_button.setAutoDefault(False)
        help_button.setDefault(False)
        help_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        top.addWidget(help_button)
        layout.addWidget(status_banner)

        def show_console_help():
            show_help(self,'Docker Container Terminal' if container_id else 'SSH Console')
        help_button.clicked.connect(show_console_help)

        appearance_toggle = QToolButton()
        appearance_toggle.setText('Appearance')
        appearance_toggle.setArrowType(Qt.ArrowType.RightArrow)
        appearance_toggle.setCheckable(True)
        appearance_toggle.setChecked(False)
        appearance_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        layout.addWidget(appearance_toggle)
        appearance_panel = QWidget()
        appearance = QHBoxLayout(appearance_panel)
        appearance.setContentsMargins(5, 2, 5, 2)
        appearance.addWidget(QLabel('Theme:'))
        theme = QComboBox()
        theme.addItems(['Default (Purple/Black)', 'Classic Command Prompt',
                        'Green', 'Purple Terminal'])
        saved = str(pref.value('console/theme', 'Default (Purple/Black)'))
        saved = {'SFTP Classic (Purple / Black)': 'Default (Purple/Black)',
                 'Retro Green': 'Green'}.get(saved, saved)
        theme.setCurrentText(saved)
        appearance.addWidget(theme)
        blink = QCheckBox('Blinking cursor')
        blink.setChecked(str(pref.value('console/blink', 'true')).lower() == 'true')
        appearance.addWidget(blink)
        appearance.addStretch()
        wallpaper_panel=QWidget(); wp=QHBoxLayout(wallpaper_panel)
        wallpaper=QComboBox(); wallpaper.addItems(['None (Default)','Custom Wallpaper']); wallpaper.setCurrentText(str(pref.value('console/wallpaper','None (Default)')))
        custom=[str(pref.value('console/wallpaper_path',''))]; browse=QPushButton('Browse…'); opacity=QSpinBox(); opacity.setRange(0,50); opacity.setSuffix('%'); opacity.setValue(int(pref.value('console/wallpaper_opacity',25)))
        scaling=QComboBox(); scaling.addItems(['Fit','Fill','Stretch']); scaling.setCurrentText(str(pref.value('console/wallpaper_scaling','Fill')))
        animate=QCheckBox('Enable animation'); animate.setChecked(str(pref.value('console/wallpaper_animate','true')).lower()=='true'); reset=QPushButton('Restore defaults')
        for w in (QLabel('Wallpaper:'),wallpaper,browse,QLabel('Opacity:'),opacity,scaling,animate,reset):wp.addWidget(w)
        for b in (browse,reset):b.setAutoDefault(False)
        wallpaper_panel.hide()
        appearance_panel.setVisible(False)
        layout.addWidget(appearance_panel)
        layout.addWidget(wallpaper_panel)
        def toggle_appearance(expanded):
            appearance_panel.setVisible(expanded)
            wallpaper_panel.setVisible(expanded)
            appearance_toggle.setArrowType(
                Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow)
        appearance_toggle.toggled.connect(toggle_appearance)

        output = TerminalView()
        output.set_interactive(True)
        layout.addWidget(output, 1)
        row = QHBoxLayout()
        entry = QLineEdit()
        entry.setPlaceholderText('Remote command or terminal input...')
        secret = QCheckBox('Hide input')
        send = QPushButton('Send')
        interrupt = QPushButton('Ctrl+C')
        for button in (send, interrupt):
            button.setAutoDefault(False)
            button.setDefault(False)
        row.addWidget(entry, 1)
        row.addWidget(secret)
        row.addWidget(send)
        row.addWidget(interrupt)
        layout.addLayout(row)
        output.focus_command_requested.connect(entry.setFocus)
        keys = QHBoxLayout()
        for label, value in [('Esc','\x1b'),('Tab','\t'),('Shift+Tab','\x1b[Z'),('←','\x1b[D'),('↑','\x1b[A'),('↓','\x1b[B'),('→','\x1b[C'),('Space',' '),('Enter','\r')]:
            b=QPushButton(label); b.setAutoDefault(False); keys.addWidget(b)
            b.clicked.connect(lambda checked=False,v=value: output.input_requested.emit(v))
        layout.insertLayout(layout.count()-1,keys)

        palette = {
            'Default (Purple/Black)': ('#09070d', '#f2f2f2', '#49018c'),
            'Classic Command Prompt': ('#000000', '#eeeeee', '#292929'),
            'Green': ('#020b04', '#00ff54', '#164b22'),
            'Purple Terminal': ('#1b102b', '#dfc6ff', '#5b2794'),
        }
        cursor_timer = QTimer(dialog)
        cursor_timer.setInterval(550)
        cursor_state = [False]
        def blink_cursor():
            # The remote shell draws its own cursor; avoid inserting fake characters.
            cursor_state[0] = not cursor_state[0]
            output.set_cursor_visible(cursor_state[0])
        cursor_timer.timeout.connect(blink_cursor)

        def update_appearance():
            bg, fg, accent = palette[theme.currentText()]
            output.setStyleSheet(
                f'QPlainTextEdit {{ color: {fg}; '
                f'border: 3px ridge {accent}; padding: 5px; }}')
            output.wall_bg=bg
            apply_wallpaper()
            status.setText(
                f'  {"DOCKER CONTAINER TERMINAL — "+(container_name or container_id[:12]) if container_id else "Remote SSH Terminal"}: {self.connected_user}@{self.connected_host}'
                '    •    Connected (SSH)')
            # The connection bar keeps the same fixed purple style as
            # the main window, regardless of the selected terminal theme.
            status.setStyleSheet(
                'QLabel { background: transparent; color: white; '
                'border: none; font-weight: bold; }')
            pref.setValue('console/theme', theme.currentText())
            pref.setValue('console/blink', blink.isChecked())
            if blink.isChecked():
                cursor_timer.start()
            else:
                cursor_timer.stop()
                output.set_cursor_visible(True)
        def apply_wallpaper(*_):
            mode=wallpaper.currentText(); path=custom[0] if mode=='Custom Wallpaper' else ''
            output.set_wallpaper(path,opacity.value()/100,scaling.currentText(),animate.isChecked())
            for key,value in [('wallpaper',mode),('wallpaper_path',custom[0]),('wallpaper_opacity',opacity.value()),('wallpaper_scaling',scaling.currentText()),('wallpaper_animate',animate.isChecked())]:pref.setValue('console/'+key,value)
        def choose_wallpaper():
            path,_=QFileDialog.getOpenFileName(dialog,'Choose terminal wallpaper','','Images (*.gif *.png *.jpg *.jpeg)')
            if path:custom[0]=path; wallpaper.setCurrentText('Custom Wallpaper'); apply_wallpaper()
        def reset_wallpaper():
            wallpaper.setCurrentIndex(0); opacity.setValue(25); scaling.setCurrentText('Fill'); animate.setChecked(True)
        browse.clicked.connect(choose_wallpaper); reset.clicked.connect(reset_wallpaper)
        wallpaper.currentTextChanged.connect(apply_wallpaper); opacity.valueChanged.connect(apply_wallpaper); scaling.currentTextChanged.connect(apply_wallpaper); animate.toggled.connect(apply_wallpaper)
        theme.currentTextChanged.connect(update_appearance)
        blink.toggled.connect(update_appearance)
        update_appearance()
        secret.toggled.connect(lambda checked: entry.setEchoMode(
            QLineEdit.EchoMode.Password if checked else QLineEdit.EchoMode.Normal))

        started = time.monotonic()
        uptime_timer = QTimer(dialog)
        def update_uptime():
            seconds = int(time.monotonic() - started)
            uptime.setText(f'Uptime: {seconds // 3600:02d}:'
                           f'{seconds // 60 % 60:02d}:{seconds % 60:02d}')
        uptime_timer.timeout.connect(update_uptime)
        uptime_timer.start(1000)

        try:
            channel = transport.open_session(timeout=8)
            columns, rows = output.dimensions()
            channel.get_pty(term='xterm', width=columns, height=rows)
            if container_id:
                if not re.fullmatch(r"[a-f0-9]{12,64}", container_id): raise ValueError("Invalid container ID")
                channel.exec_command(f"docker exec -it {container_id} /bin/sh")
            else: channel.invoke_shell()
            self.console_channel = channel
            output.resize_screen(columns, rows)
        except Exception as exc:
            QMessageBox.warning(dialog, 'Remote Console',
                f'Unable to open a remote shell. The account may be SFTP-only.\n\n{exc}')
            uptime_timer.stop()
            dialog.close()
            self.console_dialog = None
            return

        # Debounce resize events so the remote shell receives actual PTY dimensions.
        from PySide6.QtCore import QObject, QEvent
        resize_timer = QTimer(dialog)
        resize_timer.setSingleShot(True)
        resize_timer.setInterval(150)
        def update_dimensions():
            if channel.closed:
                return
            columns, rows = output.dimensions()
            if (columns, rows) != (output.screen.columns, output.screen.lines):
                output.resize_screen(columns, rows)
                try:
                    channel.resize_pty(width=columns, height=rows)
                except (OSError, paramiko.SSHException):
                    pass
        resize_timer.timeout.connect(update_dimensions)
        class ViewportWatcher(QObject):
            def eventFilter(self, obj, event):
                if event.type() == QEvent.Type.Resize:
                    resize_timer.start()
                return False
        watcher = ViewportWatcher(dialog)
        output.viewport().installEventFilter(watcher)

        timer = QTimer(dialog)
        timer.setInterval(60)
        import codecs
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        prompt_tail = [""]
        sensitive = []
        def poll_output():
            try:
                if channel.recv_ready():
                    chunks = []
                    while channel.recv_ready():
                        chunks.append(channel.recv(65536))
                    text = decoder.decode(b''.join(chunks))
                    # Suppress the first response to hidden input, including remote echo.
                    if sensitive:
                        for value in sensitive:
                            text = text.replace(value, '[hidden]')
                        # Drop response chunk if it may contain a split password echo.
                        if '\n' not in text: return
                        text = text.split('\n', 1)[1]
                        sensitive.clear(); secret.setChecked(False)
                    prompt_tail[0] = (prompt_tail[0] + text)[-512:]
                    if re.search(r'(?i)(?:password|passphrase)[^\r\n]{0,150}:\s*$', prompt_tail[0]):
                        secret.setChecked(True); entry.setFocus()
                    output.feed(text)
                if (channel.closed or channel.exit_status_ready() or
                    not self.ssh or not self.ssh.get_transport() or
                    not self.ssh.get_transport().is_active()):
                    timer.stop()
                    uptime_timer.stop()
                    entry.setEnabled(False)
                    send.setEnabled(False)
                    interrupt.setEnabled(False)
            except (OSError, EOFError, paramiko.SSHException):
                timer.stop()
                uptime_timer.stop()
                entry.setEnabled(False)
                send.setEnabled(False)
                interrupt.setEnabled(False)

        def send_input(value):
            if channel.closed:
                return
            try:
                channel.sendall(value)
            except (OSError, paramiko.SSHException):
                pass

        def run_command():
            if channel.closed:
                return
            if secret.isChecked():
                sensitive.append(entry.text()) if entry.text() else None
                prompt_tail[0] = ''
            send_input(entry.text() + '\r')
            entry.clear()
            entry.setFocus()

        def send_interrupt():
            entry.clear(); prompt_tail[0] = ''; secret.setChecked(False)
            send_input('\x03')

        def cleanup(*_):
            output.set_wallpaper("",0,"Fit",False)
            timer.stop()
            cursor_timer.stop()
            uptime_timer.stop()
            resize_timer.stop()
            channel.close()
            if self.console_channel is channel:
                self.console_channel = None
            self.console_dialog = None

        def direct_input(value):
            if secret.isChecked():
                entry.setFocus()
                if value == '\r':run_command()
                elif value.isprintable():entry.insert(value)
                elif value == '\x7f':entry.backspace()
                elif value == '\x03':send_interrupt()
            else:send_input(value)
        output.input_requested.connect(direct_input)
        entry.returnPressed.connect(run_command)
        send.clicked.connect(run_command)
        interrupt.clicked.connect(send_interrupt)
        dialog.finished.connect(cleanup)
        timer.timeout.connect(poll_output)
        timer.start()
        dialog.show()
        resize_timer.start()
        entry.setFocus()

    def collect_device(self,client,host,port):
        _,out,_=client.exec_command("hostname; uname -srm; cat /etc/os-release; lscpu | grep -E 'Model name|^CPU'; free -h; lsblk -o NAME,SIZE,TYPE; lspci | grep -Ei 'VGA|3D|Display'; uptime; docker --version",timeout=8)
        info=out.read(24000).decode('utf-8','replace').strip()
        if not info:raise ValueError('No device information returned.')
        self.server_manager.cache_device(host,port,info)

    def connect_saved(self,p,mode):
        notification = mode == 'available'
        if notification:
            mode = 'sftp' if p.get('sftp_user') else 'ssh'
        kind='sftp' if mode=='sftp' else 'ssh'; host=p['host']; port=p[kind+'_port']; user=p[kind+'_user']
        if not user:
            QMessageBox.warning(self,'Connection configuration','Configure a username in the saved server profile first.'); return
        if not self.primary and self.secondary and self.secondary.ssh and self.secondary.connected_host==f'{host}:{port}' and self.secondary.connected_user==user and self.secondary.ssh.get_transport().is_active():
            if mode=='docker':
                self.change_page(6); self.docker_mode.setCurrentIndex(2); self.docker_action('refresh');return
            if mode=='sftp' and self.secondary.sftp:self.change_page(2);return
            return self.secondary.connect_saved(p,'available' if notification else mode)
        same=self.ssh and self.connected_host==f'{host}:{port}' and self.connected_user==user and self.ssh.get_transport() and self.ssh.get_transport().is_active()
        client=self.ssh if same else None
        temporary=mode=='info' and not same
        try:
            if not same:
                if self.primary and self.duplicate_endpoint(host,port):return
                if self.ssh and not temporary:
                    choice=QMessageBox(self); choice.setWindowTitle('Switch connection'); choice.setText('Choose how to connect to the saved server.'); replace=choice.addButton('Replace connection',QMessageBox.ButtonRole.AcceptRole); second=choice.addButton('Connect as second device',QMessageBox.ButtonRole.ActionRole); choice.addButton(QMessageBox.StandardButton.Cancel); second.setEnabled(mode=='sftp' and not self.primary and not (self.secondary and self.secondary.ssh) and self.preferences.value('secondary_enabled',True,type=bool)); choice.exec()
                    if choice.clickedButton() is second:
                        self.connect_secondary(p)
                        if notification and self.secondary and self.secondary.sftp and p.get('ssh_user') == user and p.get('ssh_port') == port:self.secondary.open_console()
                        return
                    if choice.clickedButton() is not replace:return
                    self.disconnect_demo()
                    if self.ssh:return
                password,ok=QInputDialog.getText(self,'Connect to '+p['name'],f'{user}@{host}:{port} — Password:',QLineEdit.EchoMode.Password)
                if not ok:return
                client=paramiko.SSHClient(); client.load_system_host_keys()
                try:client.load_host_keys(str(Path.home()/'.ssh'/'known_hosts'))
                except OSError:pass
                client.set_missing_host_key_policy(ConfirmHostKeyPolicy(self))
                client.connect(host,port=port,username=user,password=password,timeout=7,auth_timeout=7,banner_timeout=7,look_for_keys=False,allow_agent=False)
            if mode=='info':
                self.collect_device(client,host,port); return
            if (mode=='sftp' or notification) and (not same or not self.sftp):
                channel=None
                try:
                    channel=client.open_sftp(); path=channel.normalize('.')
                    self.sftp=channel; self.remote_path=path
                    self.remote_back_history.clear(); self.remote_forward_history.clear(); self.update_remote_navigation_buttons()
                except Exception as exc:
                    if channel:channel.close()
                    if mode=='sftp':raise
                    self.sftp=None; self.record_event('SFTP unavailable: '+str(exc),'ERROR')
            self.ssh=client; client.get_transport().set_keepalive(5); self.connected_host=f'{host}:{port}'; self.connected_user=user
            self.globe_label.setText('ONLINE' if self.sftp else 'SSH ONLY'); self.connect_button.setEnabled(self.primary is None); self.disconnect_button.setEnabled(True); self.server_note.setText(f'  {host}:{port}\n  Connected as {user}' + ('' if self.sftp else ' (SSH only)'))
            self.server_manager.register(host,port,user,mode,p)
            if mode!='sftp':
                try:self.collect_device(client,host,port)
                except Exception as exc:self.record_event('Device information unavailable: '+str(exc),'ERROR')
            if self.sftp and (mode=='sftp' or notification):
                self.cleanup_uploads(); self.refresh_remote(); self.change_page(2)
            elif mode=='ssh':
                self.filter_files(self.search.text()); self.open_console()
            elif mode=='docker':self.change_page(6); self.docker_mode.setCurrentIndex(1); self.docker_action('refresh')
            self.update_storage(); self.update_dashboard()
            if notification and mode=='sftp' and p.get('ssh_user')==user and p.get('ssh_port')==port:self.open_console()
            elif notification and mode=='sftp' and p.get('ssh_user'):
                self.record_event('Separate SSH endpoint: open SSH Console from the saved profile.')
        except Exception as exc:
            if client and not same and client is not self.ssh:client.close()
            connection_error(self,'Connection failed',exc,'\nCheck saved address, port and credentials. If the endpoint changed, use Network Discovery and verify its fingerprint before editing the profile.')
        finally:
            if temporary and client:client.close()

    def cleanup_identity(self):
        return [self.connected_host,self.connected_user,self.ssh.get_transport().get_remote_server_key().get_base64()]

    def cleanup_uploads(self):
        if not self.sftp:return
        identity=self.cleanup_identity()
        records=json.loads(self.preferences.value('pending_upload_cleanup','[]'))
        remaining=[]
        for record in records:
            if record['identity']!=identity:remaining.append(record); continue
            path=record['path']
            if not re.fullmatch(r'\.sftp-manager-[0-9a-f]{32}\.part',posixpath.basename(path)):continue
            try:
                if record.get('relay_tree'):
                    from .dual import remove_staging
                    remove_staging(self.sftp,path)
                else:self.sftp.remove(path)
            except IOError as exc:
                if exc.errno!=errno.ENOENT:remaining.append(record); continue
            except Exception:remaining.append(record); continue
            self.record_event('Incomplete upload cleaned: '+path)
        self.preferences.setValue('pending_upload_cleanup',json.dumps(remaining)); self.preferences.sync()

    def duplicate_endpoint(self,host,port):
        peer=self.primary or self.secondary
        if not peer or not peer.ssh:return False
        old,_,oldport=peer.connected_host.rpartition(':')
        if str(port)!=oldport:return False
        try:return bool(set(socket.gethostbyname_ex(host)[2]) & set(socket.gethostbyname_ex(old)[2]))
        except OSError:return host.casefold()==old.casefold()

    def schedule_media_click(self,index):
        self.media_click_timer.stop()
        if QApplication.keyboardModifiers() & (Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier):return
        name=self.selected_remote()
        if name and name.lower().endswith(('.mp4','.mkv')):
            self.pending_media=(self.remote_path,name)
            self.media_click_timer.start(QApplication.doubleClickInterval()+50)

    def play_pending_click(self):
        if self.sftp and self.pending_media==(self.remote_path,self.selected_remote()) and len(self.file_table.selectionModel().selectedRows())==1:self.stream_selected()

    def connect_secondary(self,profile=None):
        if self.secondary is None:
            self.secondary=Manager(primary=self)
            self.secondary.setParent(self,Qt.WindowType.Window)
            self.secondary.server_manager.profiles=self.server_manager.profiles
        other=self.secondary
        other.begin_connection_attempt(profile)
        if not other.sftp:return
        self.console2_button.show(); self.top_tools[6].setText('Console 1')
        self.connect_button.setText('Disconnect 1'); self.connect_button.setIcon(icon('disconnect')); self.connect_button.setEnabled(True)
        self.disconnect_button.setText('Disconnect 2'); self.globe2_indicator.show(); self.globe2_label.setText('ONLINE'); self.globe_label.setText('ONLINE')
        self.globe_indicator.setToolTip('Device 1: '+self.connected_host); self.globe2_indicator.setToolTip('Device 2: '+other.connected_host)
        try:
            _,out,_=other.ssh.exec_command('hostname',timeout=4); hostname=out.read(512).decode('utf-8','replace').strip()
            profile=next((p for p in self.server_manager.profiles if p['id']==other.server_manager.active_id),None)
            if profile and hostname and not profile.get('custom_name'): profile['name']=hostname; self.server_manager.save()
        except Exception: pass
        for idx in (0,2):
            first=self.pages.widget(idx); second=other.pages.widget(idx)
            self.pages.removeWidget(first); other.pages.removeWidget(second)
            placeholder=QWidget(); other.pages.insertWidget(idx,placeholder)
            wrapper=QWidget(); layout=QHBoxLayout(wrapper) if idx==2 else QVBoxLayout(wrapper)
            for manager,page in ((self,first),(other,second)):
                panel=QWidget(); v=QVBoxLayout(panel); label=QLabel(manager.device_display_name()); label.setObjectName('sectionTitle'); label.setFixedHeight(33); v.addWidget(label); v.addWidget(page,1); page.show(); layout.addWidget(panel,1)
                if idx==2:
                    detach=QPushButton('Open in window'); v.insertWidget(1,detach); detach.clicked.connect(lambda checked=False,p=panel,m=manager:self.detach_device(p,m))
            if idx==0:
                scroll=QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(wrapper); wrapper=scroll
            self.pages.insertWidget(idx,wrapper); self.dual_widgets.append((idx,first,second,wrapper,placeholder))
        self.change_page(2)
        self.server_note.setText('Device 1: '+self.connected_host+'\nDevice 2: '+other.connected_host)
        other.dual_root=self
        self.relay.panel.show()
        self.relay.attach_arrows()
        for m in (self,other):
            try:m.file_table.itemSelectionChanged.disconnect(self.update_download_button)
            except (RuntimeError,TypeError):pass
            m.file_table.itemSelectionChanged.connect(self.update_download_button)
        self.update_download_button()
        self.update_docker_hosts()
        parent=self.sidebar_monitor.parentWidget(); layout=parent.layout(); index=layout.indexOf(self.sidebar_monitor)
        layout.removeWidget(self.sidebar_monitor)
        self.monitor_pair=QWidget(); pair=QHBoxLayout(self.monitor_pair); pair.setContentsMargins(0,0,0,0)
        for manager in (self,other):
            panel=QWidget(); col=QVBoxLayout(panel); col.setContentsMargins(0,0,0,0); title=QLabel(manager.connected_host); title.setWordWrap(True); col.addWidget(title); col.addWidget(manager.sidebar_monitor); manager.sidebar_monitor.show(); pair.addWidget(panel,1)
        layout.insertWidget(index,self.monitor_pair); self.monitor_pair.show(); self.sidebar_scroll.setFixedWidth(310)
        self.update_dashboard();other.update_dashboard(); self.update_dual_layout()
        self.server_manager.render()

    def install_relay_controls(self):
        from .dual_transfer import install
        install(self,self.secondary)

    def detach_device(self,panel,manager):
        if getattr(self,'detached_device',None):return
        layout=panel.parentWidget().layout(); index=layout.indexOf(panel)
        placeholder=QWidget(); placeholder.setMaximumWidth(0); layout.insertWidget(index,placeholder); layout.removeWidget(panel)
        dialog=QDialog(self); dialog.setWindowTitle('SFTP Manager — '+manager.device_display_name()); dialog.resize(850,650); dialog.setWindowFlag(Qt.WindowType.Window,True)
        detach=next((b for b in panel.findChildren(QPushButton) if b.text()=='Open in window'),None)
        detach_buttons=[b for b in self.pages.widget(2).findChildren(QPushButton) if b.text()=='Open in window']
        if detach and detach not in detach_buttons:detach_buttons.append(detach)
        for b in detach_buttons:b.hide()
        v=QVBoxLayout(dialog); v.addWidget(panel); dock=QPushButton('Dock device'); v.addWidget(dock); dock.clicked.connect(dialog.close)
        self.detached_device=dialog
        def restore():
            for b in detach_buttons:b.show()
            v.removeWidget(panel); layout.removeWidget(placeholder); layout.insertWidget(index,panel,1); panel.show(); placeholder.deleteLater(); self.detached_device=None; dialog.deleteLater()
        dialog.finished.connect(restore); dialog.show()

    def restore_single(self):
        if not self.dual_widgets:return
        if getattr(self,"detached_device",None):self.detached_device.close()
        other=self.secondary
        for idx,first,second,wrapper,placeholder in self.dual_widgets:
            self.pages.removeWidget(wrapper); other.pages.removeWidget(placeholder)
            first.setParent(None); second.setParent(None)
            self.pages.insertWidget(idx,first); other.pages.insertWidget(idx,second)
            wrapper.deleteLater(); placeholder.deleteLater()
        if getattr(self,'monitor_pair',None):
            layout=self.monitor_pair.parentWidget().layout(); index=layout.indexOf(self.monitor_pair)
            self.sidebar_monitor.setParent(None); other.sidebar_monitor.setParent(None)
            layout.removeWidget(self.monitor_pair); layout.insertWidget(index,self.sidebar_monitor); self.monitor_pair.deleteLater(); self.monitor_pair=None
        self.relay.arrows=None;self.relay.arrow_timer.stop()
        self.dual_widgets.clear(); self.update_dual_layout(); self.update_download_button(); self.update_docker_hosts(); self.console2_button.hide(); self.top_tools[6].setText('Console'); self.connect_button.setEnabled(True)
        self.connect_button.setText('Connect'); self.connect_button.setIcon(icon('connect')); self.disconnect_button.setText('Disconnect'); self.disconnect_button.setEnabled(bool(self.ssh)); self.globe2_indicator.hide(); self.globe2_movie.setPaused(True); self.globe_indicator.setToolTip(''); self.relay.panel.hide(); self.sidebar_monitor.show(); self.sidebar_scroll.setFixedWidth(252); self.server_manager.render()
        self.server_note.setText('  '+self.connected_host+'\n  Connected as '+self.connected_user if self.ssh else 'No server connection')
        self.update_dashboard()
        self.change_page(2)

    def device_display_name(self):
        profile=next((p for p in self.server_manager.profiles if p['id']==self.server_manager.active_id),None)
        return (profile['name']+' — ' if profile and profile['name']!=self.connected_host.split(':')[0] else '')+self.connected_host

    def disconnect_secondary(self):
        if self.secondary and self.secondary.ssh:
            self.secondary.disconnect_demo()
            if not self.secondary.ssh:self.restore_single()

    def monitor_connection(self):
        if self.dual_widgets and self.secondary:
            self.globe2_label.setText('ONLINE' if self.secondary.ssh else 'OFFLINE')
            self.server_manager.render() if not self.secondary.ssh else None
            if self.ssh:
                self.connect_button.setText('Disconnect 1'); self.connect_button.setIcon(icon('disconnect'))
            for _,first,second,wrapper,_ in self.dual_widgets:
                for index,manager in enumerate((self,self.secondary)):
                    content=wrapper.widget() if isinstance(wrapper,QScrollArea) else wrapper
                    panel=content.layout().itemAt(index if index==0 or wrapper is not self.pages.widget(2) else 2).widget()
                    if not panel.layout():continue
                    header=panel.layout().itemAt(0).widget()
                    header.setText(manager.device_display_name() if manager.ssh else 'Device '+str(index+1)+' — Offline')
            active=bool(self.relay.worker and self.relay.worker.isRunning())
            self.globe2_movie.setPaused(not (self.animate_globe and (active or bool(self.secondary.transfer_worker and self.secondary.transfer_worker.isRunning()))))
        if self.secondary and self.dual_widgets and not self.secondary.ssh:self.restore_single()
        if not self.ssh:return
        t=self.ssh.get_transport()
        if not t or not t.is_active():self.disconnect_demo(lost=True)

    def begin_connection_attempt(self, profile=None, mode="sftp"):
        if profile:
            return self.connect_saved(profile,mode)
        if self.ssh:
            if not self.preferences.value('secondary_enabled',True,type=bool):return
            if self.primary or (self.secondary and self.secondary.ssh):
                QMessageBox.information(self,'Connected','Both connection slots are occupied.'); return
            if QMessageBox.question(self,'Connect Secondary Device',f'Currently connected to {self.connected_host}. Connect a second device?')==QMessageBox.StandardButton.Yes:
                self.connect_secondary()
            return
        dlg = QDialog(self)
        dlg.setWindowTitle('Connect to SFTP Server')
        dlg.resize(900, 420)
        outer = QVBoxLayout(dlg)
        columns = QHBoxLayout()
        outer.addLayout(columns, 1)

        left = QWidget(dlg)
        form = QFormLayout(left)
        profile = profile if isinstance(profile,dict) else None
        host = QLineEdit(profile['host'] if profile else self.preferences.value('host','127.0.0.1'))
        port = QLineEdit(str(profile['sftp_port' if mode=='sftp' else 'ssh_port']) if profile else self.preferences.value('port','22'))
        username = QLineEdit(profile['sftp_user' if mode=='sftp' else 'ssh_user'] if profile else self.preferences.value('username','virtual11'))
        password = QLineEdit()
        password.setEchoMode(QLineEdit.EchoMode.Password)
        for label, widget in [('Host / IP',host),('Port',port),('Username',username),('Password',password)]:
            form.addRow(label,widget)
        note = QLabel('VirtualBox NAT example: 127.0.0.1 : 2222\nThe server fingerprint must be approved on first connection.')
        note.setWordWrap(True)
        form.addRow(note)
        # Reuse the application's existing globe GIF as the discovery activity indicator.
        globe_footer = QHBoxLayout()
        discovery_globe = QLabel(left)
        discovery_globe.setFixedSize(48, 48)
        discovery_globe.setAlignment(Qt.AlignmentFlag.AlignCenter)
        discovery_movie = QMovie(str(ASSETS / 'globe.gif'), parent=dlg)
        discovery_movie.setScaledSize(QSize(40, 40))
        discovery_globe.setMovie(discovery_movie)
        discovery_movie.start()
        discovery_movie.setPaused(True)
        discovery_globe_text = QLabel('Ready to scan', left)
        discovery_globe_text.setWordWrap(True)
        globe_footer.addWidget(discovery_globe)
        globe_footer.addWidget(discovery_globe_text, 1)
        form.addRow(globe_footer)
        device_info=QLabel('Select a discovered device to view network information.'); device_info.setWordWrap(True); device_info.setTextFormat(Qt.TextFormat.PlainText)
        info_box=QGroupBox('Selected Device Information'); info_layout=QVBoxLayout(info_box); info_scroll=QScrollArea(); info_scroll.setWidgetResizable(True); info_scroll.setWidget(device_info); info_scroll.setMinimumHeight(100); info_scroll.setMaximumHeight(200); info_layout.addWidget(info_scroll); form.addRow(info_box)
        retrieve=QPushButton("Retrieve Device Information"); info_layout.addWidget(retrieve); columns.addWidget(left, 2)
        peer=self.primary or self.secondary
        if peer and peer.ssh:form.addRow(QLabel('Currently connected: '+peer.connected_host+' as '+peer.connected_user))

        right = QGroupBox('Network Discovery', dlg)
        discovery_layout = QVBoxLayout(right)
        discovery_layout.addWidget(QLabel('Find reachable SSH/SFTP servers on your local network.'))
        scan_row = QHBoxLayout()
        scan_button = QPushButton('Scan Network')
        refresh_button = QPushButton('Refresh')
        scan_port = QSpinBox()
        scan_port.setRange(1, 65535)
        scan_port.setValue(22)
        scan_port.setPrefix('Port: ')
        scan_row.addWidget(scan_button)
        scan_row.addWidget(refresh_button)
        scan_row.addWidget(scan_port)
        discovery_layout.addLayout(scan_row)
        scan_range = QLineEdit(); scan_range.setPlaceholderText("Authorized CIDR (blank = detected subnet)"); discovery_layout.addWidget(scan_range)
        results = QTableWidget(0, 4)
        results.setHorizontalHeaderLabels(['Device / Hostname', 'IP Address', 'Port', 'Status'])
        results.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        results.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        results.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        results.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        results.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        results.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        results.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        discovery_layout.addWidget(results, 1)
        discovery_footer = QHBoxLayout()
        scan_status = QLabel('Select Scan Network to search your detected local subnet.')
        scan_status.setWordWrap(True)
        use_selected = QPushButton('Use Selected')
        use_selected.setEnabled(False)
        discovery_footer.addWidget(scan_status, 1)
        discovery_footer.addWidget(use_selected)
        discovery_layout.addLayout(discovery_footer)
        columns.addWidget(right, 3)

        worker_holder = {'worker': None}
        def add_result(name, ip, ssh_port, status):
            if (self.primary or (self.secondary and self.secondary.ssh)) and self.duplicate_endpoint(ip,ssh_port):return
            row = results.rowCount()
            results.insertRow(row)
            for col, value in enumerate((name, ip, str(ssh_port), status)):
                results.setItem(row, col, QTableWidgetItem(value))
            scan_status.setText(f'{results.rowCount()} reachable SSH server(s) found.')

        def scan_done(message):
            scan_button.setEnabled(True)
            refresh_button.setEnabled(True)
            scan_status.setText(f'{message} {results.rowCount()} server(s) found.')
            discovery_movie.setPaused(True)
            discovery_globe_text.setText(f'{message}\n{results.rowCount()} server(s) found.')

        def start_scan():
            worker = worker_holder['worker']
            if worker is not None and worker.isRunning():
                return
            results.setRowCount(0)
            use_selected.setEnabled(False)
            scan_button.setEnabled(False)
            refresh_button.setEnabled(False)
            scan_status.setText('Scanning local network...')
            discovery_globe_text.setText('Scanning local network...\nSearching for SSH/SFTP servers...')
            discovery_movie.start()
            discovery_movie.setPaused(False)
            worker = SSHDiscoveryWorker(scan_port.value(), dlg, scan_range.text())
            worker_holder['worker'] = worker
            worker.found.connect(add_result)
            worker.completed.connect(scan_done)
            worker.start()

        def select_server():
            row = results.currentRow()
            if row < 0:
                return
            host.setText(results.item(row, 1).text())
            port.setText(results.item(row, 2).text())
            host.setFocus()

        def show_device():
            row=results.currentRow()
            if row<0 or not results.item(row,0):device_info.setText('Select a discovered device.');return
            device_info.setText('Hostname: '+results.item(row,0).text()+'\nIP: '+results.item(row,1).text()+'\nSSH port: '+results.item(row,2).text()+'\n'+results.item(row,3).text()+'\nHardware and OS require authenticated access.')
        def retrieve_info():
            row=results.currentRow()
            if row>=0:select_server()
            try:
                target=host.text().strip(); number=int(port.text()); user=username.text().strip()
                if not target or not user or not password.text():raise ValueError('Enter host, username and password first.')
                client=paramiko.SSHClient(); client.load_system_host_keys()
                try:client.load_host_keys(str(Path.home()/'.ssh'/'known_hosts'))
                except OSError:pass
                client.set_missing_host_key_policy(ConfirmHostKeyPolicy(dlg))
                try:
                    client.connect(target,port=number,username=user,password=password.text(),timeout=7,auth_timeout=7,banner_timeout=7,look_for_keys=False,allow_agent=False)
                    _,out,err=client.exec_command("hostname; uname -srm; cat /etc/os-release 2>/dev/null; lscpu 2>/dev/null | grep -E 'Model name|^CPU\\(s\\):'; free -h 2>/dev/null; lsblk -o NAME,SIZE,TYPE 2>/dev/null; lspci 2>/dev/null | grep -Ei 'VGA|3D|Display'; uptime; docker --version 2>/dev/null",timeout=10)
                    info=out.read(24000).decode('utf-8','replace').strip()
                    if not info:raise ValueError('No system information returned.')
                    self.server_manager.cache_device(target,number,info)
                    if row>=0:results.item(row,0).setText(info.splitlines()[0])
                    device_info.setText(info)
                    QMessageBox.information(dlg,'Verified device information',info[:6000])
                finally:client.close()
            except Exception as exc:connection_error(dlg,'Device information',exc)
        retrieve.clicked.connect(retrieve_info)
        results.itemSelectionChanged.connect(show_device)
        save_selected=QPushButton('Save to Server Manager'); discovery_footer.addWidget(save_selected)
        def save_discovered():
            row=results.currentRow()
            if row>=0 and results.item(row,0):self.server_manager.edit({'name':results.item(row,0).text(),'host':results.item(row,1).text(),'ssh_port':int(results.item(row,2).text()),'ssh_user':username.text().strip(),'device_info':device_info.text() if 'Hardware and OS require' not in device_info.text() else ''})
        save_selected.clicked.connect(save_discovered)
        scan_button.clicked.connect(start_scan)
        refresh_button.clicked.connect(start_scan)
        results.itemSelectionChanged.connect(lambda: use_selected.setEnabled(results.currentRow() >= 0))
        results.itemDoubleClicked.connect(lambda _item: select_server())
        use_selected.clicked.connect(select_server)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        def validate_and_accept():
            required = [('Host / IP', host), ('Port', port), ('Username', username), ('Password', password)]
            missing = [(name, field) for name, field in required if not field.text().strip()]
            if missing:
                QMessageBox.warning(dlg, 'Incomplete Connection Information',
                    'Please fill in all required connection fields before pressing OK.\n\n'
                    'Missing: ' + ', '.join(name for name, _ in missing) + '\n\n'
                    'If you do not wish to connect, select Cancel to close this window.')
                missing[0][1].setFocus()
                return
            try:
                value = int(port.text().strip())
                if not 1 <= value <= 65535:
                    raise ValueError()
            except ValueError:
                QMessageBox.warning(dlg, 'Invalid Port', 'Enter a port number between 1 and 65535.')
                port.setFocus()
                return
            if (self.primary or (self.secondary and self.secondary.ssh)) and self.duplicate_endpoint(host.text().strip(),value):
                QMessageBox.warning(dlg,'Already connected','Choose a different device.'); return
            dlg.accept()
        buttons.accepted.connect(validate_and_accept)
        buttons.rejected.connect(dlg.reject)
        outer.addWidget(buttons)

        def cleanup_discovery():
            discovery_movie.setPaused(True)
            worker = worker_holder['worker']
            if worker is not None and worker.isRunning():
                worker.stop()
                worker.wait(2500)
        dlg.finished.connect(lambda _code: cleanup_discovery())
        if mode=="info":QTimer.singleShot(0,password.setFocus)
        if dlg.exec()!=QDialog.DialogCode.Accepted:return
        if mode=="info":return
        try: number=int(port.text())
        except ValueError:
            QMessageBox.warning(self,'Invalid port','Enter a numeric port.');return
        self.globe_movie.setPaused(not self.animate_globe)
        self.globe_label.setText('CONNECTING')
        QApplication.processEvents()
        client=paramiko.SSHClient()
        client.load_system_host_keys()
        try:client.load_host_keys(str(Path.home()/'.ssh'/'known_hosts'))
        except OSError:pass
        client.set_missing_host_key_policy(ConfirmHostKeyPolicy(self))
        try:
            client.connect(hostname=host.text().strip(),port=number,username=username.text().strip(),
                           password=password.text(),timeout=7,auth_timeout=7,banner_timeout=7,
                           look_for_keys=False,allow_agent=False)
            self.sftp=client.open_sftp() if mode=="sftp" else None
            self.preferences.setValue('host',host.text().strip())
            self.preferences.setValue('port',str(number))
            self.preferences.setValue('username',username.text().strip())
            self.connected_host=f'{host.text().strip()}:{number}'
            self.connected_user=username.text().strip()
            self.ssh=client
            client.get_transport().set_keepalive(5)
            self.remote_path=self.sftp.normalize('.') if self.sftp else ''
            self.remote_back_history.clear()
            self.remote_forward_history.clear()
            self.update_remote_navigation_buttons()
            self.globe_label.setText('ONLINE')
            self.server_note.setText(f'  {host.text()}:{number}\n  Connected as {username.text()}')
            self.connect_button.setEnabled(self.primary is None)
            self.disconnect_button.setEnabled(True)
            if self.sftp:self.cleanup_uploads(); self.refresh_remote()
            self.update_storage()
            self.update_dashboard()
            self.record_event(f'Connected to {self.connected_host} as {self.connected_user}')
            self.server_manager.register(host.text().strip(),number,username.text().strip(),mode,profile)
            if mode!='sftp':
                try:self.collect_device(client,host.text().strip(),number)
                except Exception:pass
            self.change_page(2 if mode=='sftp' else 1)
            self.status.setText(f'Connected to {host.text()}:{number} via {mode.upper()}')
            if mode=='docker':
                self.change_page(6); self.docker_mode.setCurrentIndex(1); self.docker_action('refresh')
            elif mode=='ssh':self.open_console()
        except Exception as exc:
            client.close()
            self.ssh=None;self.sftp=None
            self.globe_label.setText('OFFLINE')
            self.record_event('Connection failed: '+mismatch_text(exc),'ERROR')
            connection_error(self,'Connection failed',exc)
        finally:self.globe_movie.setPaused(True)

    def end_connection_attempt(self):
        self.globe_movie.setPaused(True)

    def disconnect_demo(self,lost=False):
        root=self.primary or self
        installer=getattr(root,'_kube_installers',{}).get(self.ssh)
        if not lost and installer and installer.busy():
            QMessageBox.warning(self,'Installation active','Wait for Kubernetes / Helm setup to finish before disconnecting this device.')
            installer.showNormal();installer.raise_();return
        lost_name=self.device_display_name() if lost and self.ssh else ''
        if not lost and (self.primary or self).relay.worker and (self.primary or self).relay.worker.isRunning():
            QMessageBox.warning(self,'Transfer active','Wait for server transfer to finish or cancel it first.');return
        if lost:
            for item in self.pending_transfers:
                cell=self.queue.item(item[4],2)
                if cell:cell.setText('Cancelled — connection lost')
            self.pending_transfers.clear()
            if self.transfer_worker and self.transfer_worker.isRunning():
                self.transfer_worker.lost=True; self.transfer_worker.cancel_event.set(); self.transfer_worker.pause_event.clear()
        if not lost and self.transfer_worker and self.transfer_worker.isRunning():
            QMessageBox.warning(self,'Transfer active','Wait for the current transfer to finish before disconnecting.')
            return
        if self.console_dialog is not None:
            self.console_dialog.close()
        if getattr(self,"_media_player",None) is not None:
            self._media_player.close()
        was_connected=bool(self.ssh)
        self.server_manager.disconnected(lost)
        if self.sftp:
            try:self.sftp.close()
            except Exception as exc:self.record_event('SFTP channel close: '+str(exc),'ERROR')
            finally:self.sftp=None
        if self.ssh:
            try:self.ssh.close()
            except Exception as exc:
                self.record_event('SSH close failed: '+str(exc),'ERROR')
                transport=self.ssh.get_transport()
                if transport and transport.is_active():raise
            self.ssh=None
        self.globe_movie.setPaused(True)
        self.globe_label.setText('OFFLINE')
        self.server_note.setText('  DEBIAN 13  •  SFTP\n  No server connection')
        self.connect_button.setEnabled(True)
        if self.dual_widgets:
            self.connect_button.setText('Connect'); self.connect_button.setIcon(icon('connect'))
        self.disconnect_button.setEnabled(bool(self.secondary and self.secondary.ssh))
        self.remote_back_history.clear()
        self.remote_forward_history.clear()
        self.update_remote_navigation_buttons()
        self.location.setText('')
        self.filter_files(self.search.text())
        self.storage_summary='N/A'
        self.storage_detail='Storage information unavailable'
        if self.docker_mode.currentIndex()==1:
            self.docker_poll.stop(); self.docker_stats_history.clear()
            for val,bar,graph in self.docker_metrics.values():val.setText('—');bar.setValue(0);graph.clear()
        self.connected_user=''
        self.connected_host=''
        self.update_dashboard()
        if was_connected:self.record_event('Connection lost' if lost else 'Disconnected from SFTP server')
        self.status.setText('Disconnected  |  Connect to a server to access files')
        root=self.primary or self
        if root.dual_widgets:
            root.status.setText(root.connection_summary())
            root.server_note.setText(root.connection_summary())
        if lost_name:
            root=self.primary or self
            notice=QMessageBox(QMessageBox.Icon.Warning,'SFTP Manager — Connection Lost','Connection lost: '+lost_name+'\nCheck the network and reconnect using Connect or Servers.',QMessageBox.StandardButton.Ok,root)
            notice.setWindowModality(Qt.WindowModality.NonModal); notice.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose); notice.show(); root._connection_notice=notice

    def refresh_remote(self):
        if not self.sftp:
            self.filter_files(self.search.text());return
        try:
            entries=self.sftp.listdir_attr(self.remote_path)
            self.remote_entries=sorted(entries,key=lambda e:(not stat.S_ISDIR(e.st_mode),e.filename.lower()))
            self.location.setText(self.remote_path)
            self.filter_files(self.search.text())
            self.record_event('Opened '+self.remote_path)
        except Exception as exc:
            self.record_event('Folder error: '+str(exc),'ERROR')
            QMessageBox.warning(self,'Folder error',str(exc))

    def update_remote_navigation_buttons(self):
        self.remote_back_button.setEnabled(bool(self.sftp and self.remote_back_history))
        self.remote_forward_button.setEnabled(bool(self.sftp and self.remote_forward_history))

    def change_remote_directory(self, path, direction='new'):
        if not self.sftp:
            return False
        path = posixpath.normpath(path)
        if path == self.remote_path:
            return True
        previous = self.remote_path
        try:
            entries = self.sftp.listdir_attr(path)
        except Exception as exc:
            self.record_event('Folder error: ' + str(exc), 'ERROR')
            QMessageBox.warning(self, 'Folder error', str(exc))
            return False
        if direction == 'back':
            self.remote_back_history.pop()
            self.remote_forward_history.append(previous)
        elif direction == 'forward':
            self.remote_forward_history.pop()
            self.remote_back_history.append(previous)
        else:
            self.remote_back_history.append(previous)
            self.remote_forward_history.clear()
        self.remote_path = path
        self.remote_entries = sorted(entries, key=lambda e: (not stat.S_ISDIR(e.st_mode), e.filename.lower()))
        self.location.setText(path)
        self.filter_files(self.search.text())
        self.record_event('Opened ' + path)
        self.update_remote_navigation_buttons()
        return True

    def navigate_back(self):
        if self.sftp and self.remote_back_history:
            self.change_remote_directory(self.remote_back_history[-1], 'back')

    def navigate_forward(self):
        if self.sftp and self.remote_forward_history:
            self.change_remote_directory(self.remote_forward_history[-1], 'forward')

    def navigate_up(self):
        if not self.sftp:
            return
        self.change_remote_directory(posixpath.dirname(self.remote_path.rstrip('/')) or '/')

    def open_selected(self):
        if not self.sftp:
            self.demo_action('Open file');return
        row=self.file_table.currentRow()
        if row<0:return
        item=self.file_table.item(row,0)
        if not item:return
        name=item.data(Qt.ItemDataRole.UserRole)
        if not name:return
        entry=next((e for e in self.remote_entries if e.filename==name),None)
        if entry and stat.S_ISDIR(entry.st_mode):
            self.change_remote_directory(posixpath.join(self.remote_path,name))
        else:self.download_file()

    def stream_selected(self):
        name=self.selected_remote()
        entry=next((e for e in self.remote_entries if e.filename==name),None) if self.sftp else None
        if not entry or not stat.S_ISREG(entry.st_mode) or not name.lower().endswith((".mp4", ".mkv")) or not entry.st_size:return
        try:
            from .media_player import MediaPlayer
            if getattr(self,"_media_player",None) is not None:self._media_player.close()
            player=MediaPlayer(self,self.ssh,posixpath.join(self.remote_path,name),entry.st_size,self.connected_host)
            self._media_player=player
            player.destroyed.connect(lambda *_:setattr(self,"_media_player",None) if getattr(self,"_media_player",None) is player else None)
            player.show()
        except Exception as exc:QMessageBox.warning(self,"Media Player",str(exc))

    def file_context_menu(self,pos):
        item=self.file_table.itemAt(pos)
        if not item:return
        if not self.file_table.selectionModel().isRowSelected(item.row(),self.file_table.rootIndex()):
            self.file_table.setCurrentCell(item.row(),0)
            self.file_table.selectRow(item.row())
        else:
            from PySide6.QtCore import QItemSelectionModel
            self.file_table.selectionModel().setCurrentIndex(self.file_table.model().index(item.row(),0),QItemSelectionModel.SelectionFlag.NoUpdate)
        name=self.selected_remote()
        entry=next((e for e in self.remote_entries if e.filename==name),None)
        if not entry:return
        menu=QMenu(self)
        if stat.S_ISDIR(entry.st_mode):
            menu.addAction("Open Folder",self.open_selected)
            menu.addAction("Delete",self.delete_remote)
            menu.exec(self.file_table.viewport().mapToGlobal(pos)); return
        if name.lower().endswith((".mp4", ".mkv")):menu.addAction(icon("video"),"Stream Media Content",self.stream_selected)
        if name.lower().endswith(AUDIO):
            from .audio_player import open_audio
            menu.addAction(icon("mp3"),"Stream Media Content",lambda:open_audio(self,True))
            menu.addAction("Add to Audio Playlist",lambda:open_audio(self,False))
        menu.addAction("Delete",self.delete_remote)
        menu.addAction("Download",self.download_file)
        menu.exec(self.file_table.viewport().mapToGlobal(pos))

    def selected_remote(self):
        row=self.file_table.currentRow()
        if row<0:return None
        item=self.file_table.item(row,0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def add_transfer(self, filename, direction, status):
        row=self.queue.rowCount()
        self.queue.insertRow(row)
        for col,value in enumerate((filename,direction,status,'0%')):
            self.queue.setItem(row,col,QTableWidgetItem(value))
        self.transfer_count+=1
        self.update_dashboard()
        return row

    def start_transfer(self,direction,source,target,display_name,enqueue=False):
        if enqueue or (self.transfer_worker and self.transfer_worker.isRunning()):
            row=self.add_transfer(display_name,direction,'Queued')
            self.pending_transfers.append((direction,source,target,display_name,row))
            self.record_event(f'{direction} queued: {display_name}')
            return
        self._run_transfer(direction,source,target,display_name)

    def _run_transfer(self,direction,source,target,display_name,row=None):
        self.transfer_start=time.monotonic()
        self.transfer_last_time=self.transfer_start
        self.transfer_last_bytes=0
        self.transfer_rate=0.0
        if row is None:row=self.add_transfer(display_name,direction,'Running')
        else:self.queue.item(row,2).setText('Running')
        self.active_queue_row=row
        self.record_event(f'{direction} started: {display_name}')
        self.status.setText(f'{direction}ing {display_name}...')
        self.globe_movie.setPaused(not self.animate_globe)
        worker=TransferWorker(self.ssh,direction,source,target,self)
        self.transfer_worker=worker
        cleanup_record={'identity':self.cleanup_identity(),'path':worker.temp_path} if worker.temp_path else None
        if cleanup_record:
            records=json.loads(self.preferences.value('pending_upload_cleanup','[]')); records.append(cleanup_record)
            self.preferences.setValue('pending_upload_cleanup',json.dumps(records)); self.preferences.sync()
        def clear_cleanup():
            if cleanup_record and not worker.cleanup_pending:
                records=json.loads(self.preferences.value('pending_upload_cleanup','[]'))
                self.preferences.setValue('pending_upload_cleanup',json.dumps([r for r in records if r!=cleanup_record])); self.preferences.sync()
        dialog=QDialog(self); dialog.setWindowTitle('Active File Transfer'); dialog.setModal(False); dialog.resize(440,170)
        layout=QVBoxLayout(dialog); label=QLabel(f'{direction}: {display_name}'); label.setWordWrap(True); layout.addWidget(label)
        progress=QProgressBar(); layout.addWidget(progress); detail=QLabel('Preparing transfer...'); layout.addWidget(detail)
        buttons=QHBoxLayout(); layout.addLayout(buttons)
        pause=QPushButton('Pause / Resume'); pause.clicked.connect(self.pause_transfer); buttons.addWidget(pause)
        cancel=QPushButton('Cancel'); cancel.clicked.connect(lambda: (self.queue.selectRow(row),self.cancel_transfer())); buttons.addWidget(cancel)
        hide=QPushButton('Hide'); hide.clicked.connect(dialog.hide); buttons.addWidget(hide)
        dialog.show(); self.update_dashboard()
        def on_progress(current,total):
            now=time.monotonic()
            elapsed=max(now-self.transfer_last_time,0.001)
            if elapsed>=0.15 or current>=total:
                self.transfer_rate=max(0,(current-self.transfer_last_bytes)/elapsed)
                self.transfer_last_bytes=current
                self.transfer_last_time=now
            percent=min(100,max(0,int(100*current/total))) if total>0 else 0
            self.queue.item(row,3).setText(f'{percent}%')
            progress.setValue(percent); detail.setText(f'{percent}% | {self.transfer_rate/1024:.1f} KB/s')
            self.transfer_note.setText(detail.text())
            self.status.setText(f'{direction}: {display_name}  |  {percent}%  |  {self.transfer_rate/1024:.1f} KB/s')
        def on_complete(_):
            clear_cleanup(); dialog.close(); dialog.deleteLater()
            self.queue.item(row,2).setText('Complete')
            self.queue.item(row,3).setText('100%')
            self.record_event(f'{direction} completed: {display_name}')
            self.status.setText(f'{direction} completed: {display_name}')
            self.transfer_rate=0
            self.globe_movie.setPaused(True)
            self.pause_button.setText('Pause')
            self.update_dashboard()
            if direction=='Upload':self.refresh_remote()
            QTimer.singleShot(0,self._next_transfer)
        def on_failure(message):
            clear_cleanup(); dialog.close(); dialog.deleteLater()
            if worker.temp_path:message += '\nIncomplete upload cleanup pending until reconnection.' if worker.cleanup_pending else '\nNo incomplete temporary upload remains.'
            self.queue.item(row,2).setText('Cancelled' if message.startswith('Cancelled') else 'Failed')
            self.record_event(f'{direction} failed: {display_name} ({message})','ERROR')
            self.status.setText(f'{direction} failed: {display_name}')
            self.transfer_rate=0
            self.globe_movie.setPaused(True)
            self.pause_button.setText('Pause')
            self.update_dashboard()
            if not message.startswith('Cancelled'):QMessageBox.warning(self,f'{direction} failed',message)
            QTimer.singleShot(0,self._next_transfer)
        worker.progress.connect(on_progress)
        worker.completed.connect(on_complete)
        worker.failed.connect(on_failure)
        worker.finished.connect(self.update_dashboard)
        worker.start()

    def _next_transfer(self):
        if self.transfer_worker and self.transfer_worker.isRunning():
            QTimer.singleShot(150,self._next_transfer)
            return
        if self.pending_transfers and self.sftp:
            direction,source,target,name,row=self.pending_transfers.pop(0)
            self._run_transfer(direction,source,target,name,row)

    def pause_transfer(self):
        worker=self.transfer_worker
        if not worker or not worker.isRunning():
            QMessageBox.information(self,'Pause','No active transfer to pause.')
            return
        if worker.pause_event.is_set():
            worker.pause_event.clear()
            self.pause_button.setText('Pause')
            self.queue.item(self.active_queue_row,2).setText('Running')
            self.record_event('Transfer resumed')
        else:
            worker.pause_event.set()
            self.pause_button.setText('Resume')
            self.queue.item(self.active_queue_row,2).setText('Paused')
            self.record_event('Transfer paused')

    def cancel_transfer(self):
        row=self.queue.currentRow()
        optical=getattr(self,'optical_dialog',None)
        if optical and optical.worker and optical.worker.isRunning() and optical.row is not None and row==optical.row:
            optical.cancel_job(); return
        if row<0:
            QMessageBox.information(self,'Cancel','Select a transfer in the queue first.')
            return
        if self.transfer_worker and self.transfer_worker.isRunning() and row==self.active_queue_row:
            if QMessageBox.question(self,'Cancel transfer?','Cancel the active transfer? Partial files created by this transfer will be removed when possible.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
            self.transfer_worker.cancel_event.set()
            self.transfer_worker.pause_event.clear()
            self.pause_button.setText('Pause')
        else:
            matches=[item for item in self.pending_transfers if item[4]==row]
            if matches:
                self.pending_transfers=[item for item in self.pending_transfers if item[4]!=row]
                self.queue.item(row,2).setText('Cancelled')
                self.record_event('Queued transfer cancelled')

    def queue_upload(self):
        if not self.require_connection():return
        filename,_=QFileDialog.getOpenFileName(self,'Choose file to queue')
        if not filename:return
        target=posixpath.join(self.remote_path,Path(filename).name)
        if self.confirm_overwrite(target):self.start_transfer('Upload',filename,target,Path(filename).name,enqueue=True)

    def queue_download(self):
        if not self.require_connection():return
        name=self.selected_remote()
        if not name:return
        entry=next((e for e in self.remote_entries if e.filename==name),None)
        if entry and stat.S_ISDIR(entry.st_mode):return
        destination,_=QFileDialog.getSaveFileName(self,'Save queued download',name)
        if destination:
            if os.path.exists(destination) and self.confirm_overwrites:
                answer=QMessageBox.question(self,'Replace local file?',f'{destination} already exists. Overwrite?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
                if answer!=QMessageBox.StandardButton.Yes:return
            self.start_transfer('Download',posixpath.join(self.remote_path,name),destination,name,enqueue=True)

    def upload_file(self):
        if not self.require_connection():return
        filename,_=QFileDialog.getOpenFileName(self,'Choose file to upload')
        if not filename:return
        target=posixpath.join(self.remote_path,Path(filename).name)
        if not self.confirm_overwrite(target):return
        self.start_transfer('Upload',filename,target,Path(filename).name)

    def download_file(self):
        if not self.require_connection():return
        name=self.selected_remote()
        if not name:
            QMessageBox.information(self,'Select a file','Select a remote file first.');return
        entry=next((e for e in self.remote_entries if e.filename==name),None)
        if entry and stat.S_ISDIR(entry.st_mode):
            QMessageBox.information(self,'Folder selected','Select a file, not a folder.');return
        destination,_=QFileDialog.getSaveFileName(self,'Save downloaded file',name)
        if not destination:return
        if os.path.exists(destination) and self.confirm_overwrites:
            answer=QMessageBox.question(self,'Replace local file?',f'{destination} already exists. Overwrite?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
            if answer!=QMessageBox.StandardButton.Yes:return
        self.start_transfer('Download',posixpath.join(self.remote_path,name),destination,name)

    def new_folder(self):
        if not self.require_connection():return
        name,ok=QInputDialog.getText(self,'New Folder','Folder name:')
        if not ok or not name:return
        if name in ('.','..') or '/' in name or '\\' in name:
            QMessageBox.warning(self,'Invalid name','Enter a single folder name.');return
        try:
            self.sftp.mkdir(posixpath.join(self.remote_path,name))
            self.record_event('Created folder: '+posixpath.join(self.remote_path,name))
            self.refresh_remote()
        except Exception as exc:QMessageBox.warning(self,'Cannot create folder',str(exc))

    def show_permissions(self):
        if not self.require_connection():
            return
        name = self.selected_remote()
        if not name:
            QMessageBox.information(self, 'File Permissions', 'Select a remote file or folder first.')
            return
        path = posixpath.join(self.remote_path, name)
        try:
            entry = self.sftp.stat(path)
        except Exception as exc:
            QMessageBox.warning(self, 'Permissions unavailable', str(exc))
            return

        current = stat.S_IMODE(entry.st_mode)
        dialog = QDialog(self)
        dialog.setWindowTitle('File Permissions — ' + name)
        dialog.setMinimumWidth(410)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel('Remote path: ' + path))
        layout.addWidget(QLabel('Owner UID: {}    Group GID: {}'.format(
            getattr(entry, 'st_uid', 'Unknown'), getattr(entry, 'st_gid', 'Unknown'))))
        layout.addWidget(QLabel('Current Unix permissions: {:04o}'.format(current)))
        table = QGridLayout()
        table.setHorizontalSpacing(18)
        for col, label in enumerate(('Read', 'Write', 'Execute'), 1):
            table.addWidget(QLabel(label), 0, col)
        boxes = []
        for row, (role, shift) in enumerate((('Owner', 6), ('Group', 3), ('Others', 0)), 1):
            table.addWidget(QLabel(role), row, 0)
            for col, bit in enumerate((4, 2, 1), 1):
                cb = QCheckBox()
                cb.setChecked(bool((current >> shift) & bit))
                table.addWidget(cb, row, col)
                boxes.append((cb, shift, bit))
        layout.addLayout(table)
        mode_label = QLabel()
        layout.addWidget(mode_label)
        def selected_mode():
            # Preserve special mode bits (setuid, setgid, sticky).
            value = current & 0o7000
            for cb, shift, bit in boxes:
                if cb.isChecked():
                    value |= bit << shift
            return value
        def update_mode():
            value = selected_mode()
            mode_label.setText('New permissions: {:04o}    ({})'.format(
                value, stat.filemode((entry.st_mode & ~0o7777) | value)))
        for cb, _, _ in boxes:
            cb.toggled.connect(lambda checked=False: update_mode())
        update_mode()
        layout.addWidget(QLabel('Changes use your connected SSH account permissions.'))
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Apply | QDialogButtonBox.StandardButton.Cancel)
        layout.addWidget(buttons)
        buttons.rejected.connect(dialog.reject)
        def apply_changes():
            new_mode = selected_mode()
            if new_mode == current:
                dialog.accept()
                return
            if QMessageBox.question(
                dialog, 'Confirm permission change',
                'Change permissions for:\\n{}\\n\\n{:04o} → {:04o}?'.format(
                    path, current, new_mode),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No
            ) != QMessageBox.StandardButton.Yes:
                return
            try:
                self.sftp.chmod(path, new_mode)
                self.record_event('Permissions changed: {} {:04o} -> {:04o}'.format(
                    path, current, new_mode))
                self.refresh_remote()
                dialog.accept()
            except Exception as exc:
                self.record_event('Permission change failed: {} ({})'.format(path, exc))
                QMessageBox.warning(dialog, 'Permission change failed', str(exc))
        buttons.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(apply_changes)
        dialog.exec()

    def require_connection(self):
        if self.sftp:return True
        QMessageBox.information(self,'Not connected','Connect to an SFTP server first.')
        return False

    def confirm_overwrite(self,path):
        if not self.confirm_overwrites:return True
        try:self.sftp.stat(path)
        except IOError:return True
        return QMessageBox.question(self,'Replace remote file?',f'{path} already exists. Overwrite it?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes

    def page(self,title,description):
        w=QWidget()
        layout=QVBoxLayout(w)
        layout.setContentsMargins(7,7,7,7)
        layout.setSpacing(8)
        heading=QLabel('  '+title)
        heading.setObjectName('sectionTitle')
        heading.setMinimumHeight(33)
        layout.addWidget(heading)
        if description:
            caption=QLabel(description)
            caption.setObjectName('caption')
            layout.addWidget(caption)
        return w,layout

    def make_pages(self):
        dashboard,lay=self.page('Dashboard','Live connection and transfer information; storage requires read-only SSH command access')
        row=QHBoxLayout()
        self.dashboard_values={}; self.dashboard_cards=[]; self.dashboard_layout=lay; self.dashboard_heading=lay.itemAt(0).widget(); self.dashboard_caption=lay.itemAt(1).widget()
        for label,value in [('SERVER','OFFLINE'),('STORAGE','N/A'),('USERS','N/A'),('TRANSFERS','0 active')]:
            panel=QFrame();panel.setObjectName('card')
            l=QVBoxLayout(panel);l.addWidget(QLabel(label)); self.dashboard_cards.append(l); panel.setMinimumHeight(42)
            v=QLabel(value);v.setObjectName('bigValue');l.addWidget(v)
            row.addWidget(panel)
            self.dashboard_values[label]=v
        lay.addLayout(row)
        self.storage_label=QLabel('Disk capacity: unavailable until connected')
        lay.addWidget(self.storage_label)
        self.storage_bar=QProgressBar()
        self.storage_bar.setRange(0,100)
        self.storage_bar.setValue(0)
        self.storage_bar.setFormat('Storage usage unavailable')
        self.storage_row=QHBoxLayout(); self.storage_row.addWidget(self.storage_bar,1); lay.addLayout(self.storage_row)
        refresh_storage=QPushButton('Refresh Storage')
        refresh_storage.clicked.connect(self.update_storage)
        self.refresh_storage_button=refresh_storage; lay.addWidget(refresh_storage)
        lay.addWidget(QLabel('RECENT ACTIVITY'))
        self.recent_activity=QTableWidget(0,2); self.recent_activity.setHorizontalHeaderLabels(['Date & Time','Activity']); self.recent_activity.verticalHeader().hide(); self.recent_activity.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.recent_activity.setAlternatingRowColors(True); self.recent_activity.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.ResizeToContents); self.recent_activity.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch); self.recent_activity.setMinimumHeight(85); self.recent_activity.setWordWrap(True); self.recent_activity.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        lay.addWidget(self.recent_activity,1); self.pages.addWidget(dashboard)
        from .server_manager import ServerManager
        self.server_manager=ServerManager(self)
        self.pages.addWidget(self.server_manager)
        self.transfer_count=0

        files,lay=self.page('My Files','')
        lay.setSpacing(5)
        controls=QHBoxLayout()
        controls.addWidget(QLabel('Browse files on the connected server'))
        controls.addStretch(1)
        for label,handler in [('Upload',self.upload_file),('Download',self.download_file),('Pause',self.pause_transfer),('Queue',self.queue_upload),('Cancel',self.cancel_transfer)]:
            button=QPushButton(label)
            button.setObjectName('quickTransferButton')
            button.setFixedHeight(27)
            button.setMinimumWidth(0)
            button.setMaximumWidth(80)
            button.clicked.connect(handler)
            controls.addWidget(button)
            if label=='Pause':self.pause_button=button
        lay.addLayout(controls)
        path=QHBoxLayout()
        for sym, handler, tip in [
            ('◀', self.navigate_back, 'Back to previous folder'),
            ('▶', self.navigate_forward, 'Forward to next folder'),
            ('▲', self.navigate_up, 'Up one folder')]:
            b=QPushButton(sym)
            b.setFixedWidth(35)
            b.setToolTip(tip)
            b.clicked.connect(handler)
            path.addWidget(b)
            if sym=='◀':self.remote_back_button=b
            elif sym=='▶':self.remote_forward_button=b
        self.update_remote_navigation_buttons()
        drives=QPushButton(); drives.setFixedWidth(35); drives.setIcon(icon('drive')); drives.setIconSize(QSize(16,16)); drives.setToolTip('Drives'); drives.clicked.connect(lambda: __import__(__package__+'.drive_browser',fromlist=['show_drives']).show_drives(self,drives)); path.addWidget(drives)
        location=QLineEdit('');location.setPlaceholderText('Connect to a server to browse directories');location.setReadOnly(True)
        self.location=location
        path.addWidget(location,1)
        self.search=QLineEdit();self.search.setPlaceholderText('Search files...')
        self.search.setFixedWidth(210)
        self.search.textChanged.connect(self.filter_files)
        path.addWidget(self.search)
        lay.addLayout(path)
        self.file_icons_large = False
        self.file_table=DeviceTable(self)
        self.file_table.setIconSize(QSize(16, 16))
        self.file_table.verticalHeader().setDefaultSectionSize(28)
        self.file_table.setHorizontalHeaderLabels(['Name','Size','Type','Modified'])
        self.file_table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        self.file_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.file_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.file_table.setSortingEnabled(True)
        self.file_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.file_table.doubleClicked.connect(lambda _:self.open_selected())
        self.file_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.file_table.customContextMenuRequested.connect(self.file_context_menu)
        self.offline_notice=QLabel('No files, need a connection first to access')
        self.offline_notice.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.offline_notice.setObjectName('offlineNotice')
        lay.addWidget(self.offline_notice,1)
        lay.addWidget(self.file_table,1)
        queue_title=QLabel('  Transfer Queue')
        queue_title.setObjectName('sectionTitle')
        queue_title.setMinimumHeight(30)
        lay.addWidget(queue_title)
        self.queue=QTableWidget(0,4)
        self.queue.setHorizontalHeaderLabels(['File Name','Direction','Status','Progress'])
        self.queue.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.queue.setFixedHeight(125)
        self.queue.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.queue.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        lay.addWidget(self.queue)
        self.pages.addWidget(files)
        self.filter_files('')

        transfers,lay=self.page('Transfer Manager','Monitor uploads, downloads and server-to-server transfers.')
        self.relay=RelayController(self); lay.addWidget(self.relay.panel)
        from .transfer_manager import TransferView
        self.transfer_view=TransferView(self,lay)
        self.transfer_note=QLabel('No transfer is currently running.')
        lay.addWidget(self.transfer_note)
        self.pages.addWidget(transfers)
        from .user_manager import UserManager
        self.user_manager=UserManager(self);self.users_note=self.user_manager.note;self.pages.addWidget(self.user_manager)
        activity,lay=self.page('Activity','Live application activity. This is not the Debian system-wide SSH audit log.')
        self.activity_table=QTableWidget(0,3)
        self.activity_table.setHorizontalHeaderLabels(['Time','Event','Result'])
        self.activity_table.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch)
        self.activity_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        lay.addWidget(self.activity_table,1)
        controls=QHBoxLayout()
        clear=QPushButton('Clear View')
        clear.clicked.connect(self.clear_activity)
        export=QPushButton('Export Log...')
        export.clicked.connect(self.export_activity)
        controls.addWidget(clear);controls.addWidget(export);controls.addStretch()
        lay.addLayout(controls)
        self.pages.addWidget(activity)
        docker,lay=self.page('Docker Manager','Manage local Docker Desktop or a remote Docker Engine over SSH. Engine access is highly privileged.')
        modebar=QHBoxLayout()
        modebar.addWidget(QLabel('Docker connection:'))
        self.docker_mode=QComboBox()
        self.docker_mode.addItems(['Local Docker Desktop','Remote Docker (SSH)'])
        self.docker_mode.setMinimumWidth(150)
        self.docker_mode.currentIndexChanged.connect(self.docker_mode_changed)
        modebar.addWidget(self.docker_mode)
        self.docker_connect=QPushButton('Test connection')
        self.docker_connect.clicked.connect(self.docker_test_connection)
        modebar.addWidget(self.docker_connect)
        help_button=QPushButton('Help')
        help_button.setToolTip('Docker Quick Start / Help')
        help_button.setFixedWidth(58)
        help_button.clicked.connect(lambda:show_help(self,'Docker Management'))
        modebar.addWidget(help_button)
        deploy_button=QPushButton("Deploy Server")
        deploy_button.clicked.connect(self.open_deploy)
        modebar.addWidget(deploy_button)
        hub_button=QPushButton("Docker Hub"); hub_button.clicked.connect(self.open_hub); modebar.addWidget(hub_button)
        self.docker_connection_label=QLabel('Local Docker Desktop: not checked')
        self.docker_connection_label.setWordWrap(True)
        for b in (self.docker_connect,help_button,deploy_button,hub_button):b.setSizePolicy(QSizePolicy.Policy.Fixed,QSizePolicy.Policy.Fixed)
        self.docker_mode.setMaximumWidth(340); modebar.addStretch()
        lay.addLayout(modebar)
        lay.addWidget(self.docker_connection_label)
        self.docker_summary=QLabel('Docker Host Health: Not checked'); self.docker_summary.setObjectName('sectionTitle'); lay.addWidget(self.docker_summary)
        cards=QHBoxLayout(); self.docker_cards={}
        for name,index in [('Containers',0),('Images',3),('Volumes',2),('Networks',4)]:
            button=QPushButton(name+'\n—'); button.setMinimumHeight(48); button.clicked.connect(lambda _,i=index:self.docker_tabs.setCurrentIndex(i)); cards.addWidget(button); self.docker_cards[name]=button
        lay.addLayout(cards)
        intro=QHBoxLayout()
        guide=QLabel('1. Refresh   →   2. Select a container   →   3. Choose an action')
        guide.setWordWrap(True)
        intro.addWidget(guide,1)
        self.docker_search=QLineEdit()
        self.docker_search.setPlaceholderText('Search containers...')
        self.docker_search.setMinimumWidth(170)
        self.docker_search.textChanged.connect(self.docker_filter_rows)
        intro.addWidget(self.docker_search)
        lay.addLayout(intro)
        # Compact, responsive toolbar: keep original text size and wrap when narrow.
        toolbar=QWidget()
        self.docker_toolbar_layout=QVBoxLayout(toolbar)
        self.docker_toolbar_layout.setContentsMargins(2,2,2,2)
        self.docker_toolbar_layout.setSpacing(5)
        self.docker_toolbar_buttons=[]
        for label,action in [('Refresh','refresh'),('Start','start'),('Stop','stop'),('Restart','restart'),('Terminal','terminal'),('Inspect','inspect'),('Stats','stats'),('Create Container','create'),('Docker Compose','compose'),('Remove','remove')]:
            button=QPushButton(label)
            button.setMinimumSize(0,0)
            button.setSizePolicy(QSizePolicy.Policy.Fixed,QSizePolicy.Policy.Fixed)
            button.setStyleSheet('padding: 3px 7px; min-height: 0px; min-width: 0px;')
            button.setToolTip({
                'refresh':'Reload containers', 'start':'Start selected container',
                'stop':'Stop selected container', 'restart':'Restart selected container',
                'terminal':'Open a shell inside the selected remote container', 'inspect':'Inspect container configuration',
                'stats':'Show container usage', 'create':'Create a new container',
                'compose':'Manage Compose services', 'remove':'Remove selected container'
            }.get(action,''))
            button.clicked.connect(lambda checked=False,a=action:self.docker_action(a))
            if action in ('stop','restart','remove'):
                button.setToolTip('Changes the selected container; confirmation required')
            self.docker_toolbar_buttons.append(button)
        lay.addWidget(toolbar)
        self.docker_toolbar_widget=toolbar

        self.docker_table=QTableWidget(0,6)
        self.docker_table.setHorizontalHeaderLabels(['Name','Image','State','Status','Ports','Created'])
        self.docker_table.setToolTip('Select a row for actions. Double-click a row to see its logs.')
        self.docker_table.cellDoubleClicked.connect(lambda row,col:self.docker_action('logs'))
        for col in (0,1,2,4,5):
            self.docker_table.horizontalHeader().setSectionResizeMode(col,QHeaderView.ResizeMode.Interactive)
        self.docker_table.horizontalHeader().setSectionResizeMode(3,QHeaderView.ResizeMode.Stretch)
        for col,width in enumerate((150,170,100,270,135,165)):
            self.docker_table.setColumnWidth(col,width)
        self.docker_table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.docker_table.setAlternatingRowColors(True)
        self.docker_table.verticalHeader().setDefaultSectionSize(35)
        self.docker_table.setMinimumHeight(160)
        self.docker_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.docker_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.docker_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.docker_table.itemSelectionChanged.connect(self.docker_selection_changed)
        from .docker_tables import fit, menu
        fit(self.docker_table)

        self.docker_tabs=QTabWidget()
        self.docker_details=QPlainTextEdit()
        self.docker_details.setReadOnly(True)
        self.docker_details.setPlainText('Select a container to view its details.')
        management=QWidget()
        mg=QHBoxLayout(management)
        mg.setContentsMargins(8,8,8,8)
        mg.setSpacing(8)
        details_box=QGroupBox('Container Details')
        db=QVBoxLayout(details_box)
        db.addWidget(self.docker_details)
        mg.addWidget(details_box,4)
        action_panel=QGroupBox('Actions')
        self.docker_action_grid=QVBoxLayout(action_panel)
        self.docker_action_grid.setContentsMargins(6,8,6,6)
        self.docker_action_grid.setSpacing(5)
        self.docker_action_buttons=[]
        for label,action in [('Start','start'),('Stop','stop'),('Restart','restart'),('Terminal','terminal'),('Inspect','inspect'),('Stats','stats'),('Remove Container','remove')]:
            btn=QPushButton(label)
            btn.setMinimumSize(0,0)
            btn.setSizePolicy(QSizePolicy.Policy.Fixed,QSizePolicy.Policy.Fixed)
            btn.setStyleSheet('padding: 3px 7px; min-height: 0px; min-width: 0px;')
            btn.clicked.connect(lambda checked=False,a=action:self.docker_action(a))
            self.docker_action_buttons.append(btn)
        self.docker_action_panel=action_panel
        QTimer.singleShot(0,self._layout_compact_buttons)
        mg.addWidget(action_panel,3)
        quick_box=QGroupBox('Quick Commands')
        ql=QVBoxLayout(quick_box)
        self.docker_quick=QPlainTextEdit()
        self.docker_quick.setReadOnly(True)
        self.docker_quick.setPlaceholderText('Select a container for Docker command examples')
        ql.addWidget(self.docker_quick)
        mg.addWidget(quick_box,3)
        self.docker_tabs.addTab(management,'Container Management')
        compose=QWidget()
        cl=QVBoxLayout(compose)
        compose_help=QLabel('Project directory: ~/sftp-server • Existing compose.yaml or docker-compose.yml required')
        compose_help.setWordWrap(True)
        cl.addWidget(compose_help)
        compose_actions=QHBoxLayout()
        for label,action in [('Check Config','compose_check'),('Deploy / Up','compose_up'),('Stop / Down','compose_down'),('List Services','compose_ps')]:
            btn=QPushButton(label)
            btn.clicked.connect(lambda checked=False,a=action:self.docker_action(a))
            compose_actions.addWidget(btn)
        compose_actions.addStretch()
        cl.addLayout(compose_actions)
        cl.addWidget(QLabel('Compose operates only in ~/sftp-server; Down does not remove volumes.'))
        cl.addStretch()
        self.docker_tabs.addTab(compose,'Docker Compose')
        self.resource_tables={}
        self.resource_columns={'volumes':('Name','Driver','Scope','Mountpoint'),'images':('Repository','Tag','ID','CreatedAt','Size'),'networks':('Name','Driver','Scope','ID')}
        for title,action in [('Volumes','volumes'),('Images','images'),('Networks','networks'),('Compose Projects','compose_list')]:
            panel=QWidget(); pl=QVBoxLayout(panel); bar=QHBoxLayout(); pl.addLayout(bar)
            button=QPushButton('Refresh '+title); button.clicked.connect(lambda _,a=action:self.docker_action(a)); bar.addWidget(button)
            if action in self.resource_columns:
                table=QTableWidget(0,len(self.resource_columns[action])); table.setHorizontalHeaderLabels(self.resource_columns[action]); table.setAlternatingRowColors(True); table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection); table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive); table.horizontalHeader().setStretchLastSection(True); pl.addWidget(table); self.resource_tables[action]=table; fit(table)
                if action=="images":menu(table,lambda:self.resource_operation("images","rm"))
                for label,op in [('Inspect','inspect'),('Remove','rm')]+([('Create','create')] if action!='images' else []):
                    btn=QPushButton(label); bar.addWidget(btn); btn.clicked.connect(lambda _,a=action,o=op:self.resource_operation(a,o))
            else:pl.addWidget(QLabel('Results appear in Docker command output below.'))
            self.docker_tabs.addTab(panel,title)
        self.docker_tabs.currentChanged.connect(lambda i: self.docker_action({2:'volumes',3:'images',4:'networks'}.get(i)) if i in (2,3,4) else None)
        hub_panel=QWidget(); hl=QVBoxLayout(hub_panel); hb=QPushButton('Open Docker Hub browser'); hb.clicked.connect(self.open_hub); hl.addWidget(hb); hl.addStretch(); self.docker_tabs.addTab(hub_panel,'Docker Hub')

        self.docker_output=QPlainTextEdit()
        self.docker_output.setReadOnly(True)
        self.docker_output.setPlaceholderText('Docker command output and errors')
        self.docker_output.setMinimumHeight(55)
        self.docker_output.setMaximumHeight(300)

        middle=QSplitter(Qt.Orientation.Vertical)
        container_split=QSplitter(Qt.Orientation.Horizontal)
        container_split.addWidget(self.docker_table)
        logs_panel=QWidget(); logs_layout=QVBoxLayout(logs_panel)
        logbar=QHBoxLayout(); logbar.addWidget(QLabel('Container Logs'),1)
        self.docker_logs_live=QCheckBox('Auto refresh'); self.docker_logs_live.setChecked(True); logbar.addWidget(self.docker_logs_live)
        logrefresh=QPushButton('Refresh'); logrefresh.clicked.connect(self.refresh_container_logs); logbar.addWidget(logrefresh)
        logs_layout.addLayout(logbar)
        self.docker_logs=QPlainTextEdit(); self.docker_logs.setReadOnly(True); self.docker_logs.setPlaceholderText('Select a container to view logs'); logs_layout.addWidget(self.docker_logs)
        self.docker_log_worker=None; self.docker_log_key=None
        self.docker_log_timer=QTimer(self); self.docker_log_timer.setInterval(5000); self.docker_log_timer.timeout.connect(lambda:self.refresh_container_logs() if self.docker_logs_live.isChecked() and self.pages.currentWidget() is self.docker_scroll else None); self.docker_log_timer.start()
        container_split.addWidget(logs_panel); container_split.setSizes([700,450]); middle.addWidget(container_split)
        middle.addWidget(self.docker_tabs)
        details_panel=QWidget(); details_layout=QVBoxLayout(details_panel); details_layout.addWidget(QLabel('Docker Command Output')); details_layout.addWidget(self.docker_output)
        middle.addWidget(details_panel); middle.setSizes([300,240,120]); self.docker_splitter=middle; lay.addWidget(middle,1)

        self.docker_monitor_label=QLabel('Select a running container for live statistics in the sidebar.')
        self.docker_monitor_label.setWordWrap(True)
        lay.addWidget(self.docker_monitor_label)
        self.docker_note=QLabel('Connect to Debian, then click Refresh.')
        lay.addWidget(self.docker_note)
        scroll=QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(docker); self.pages.addWidget(scroll)
        self.docker_scroll=scroll
        self.docker_page = docker
        self.docker_resolution_warning = QFrame(docker)
        self.docker_resolution_warning.setObjectName('dockerResolutionWarning')
        self.docker_resolution_warning.setStyleSheet("""
            QFrame#dockerResolutionWarning { background: #171225; border: 1px solid #74639a; }
            QFrame#dockerResolutionWarning QLabel { color: #f3eaff; background: transparent; }
        """)
        warning_layout = QVBoxLayout(self.docker_resolution_warning)
        warning_layout.setContentsMargins(30, 30, 30, 30)
        warning_layout.addStretch(1)
        warning_title = QLabel('Higher Resolution Required')
        warning_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        warning_title.setStyleSheet('font-size: 21px; font-weight: bold; color: white;')
        warning_layout.addWidget(warning_title)
        warning_text = QLabel(
            'The Docker interface needs more available screen space to display correctly.\n\n'
            'Enlarge or maximize this window, reduce display scaling, or use a higher-resolution display.\n'
            'Recommended display resolution: 1280 x 1024 or higher.')
        warning_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        warning_text.setWordWrap(True)
        warning_layout.addWidget(warning_text)
        warning_layout.addStretch(1)
        self.docker_resolution_warning.hide()
        docker.installEventFilter(self)
        QTimer.singleShot(0, self._update_docker_resolution)
        from .backup_manager import BackupManager
        self.backup_manager=BackupManager(self);self.pages.addWidget(self.backup_manager)
        settings,lay=self.page('Settings','Configure application preferences')
        settings.setObjectName('settingsPage')
        from .preferences_ui import build_settings
        build_settings(self,lay)
        self.pages.addWidget(settings)
        from .kubernetes_ui import KubernetesPanel
        self.kubernetes_panel=KubernetesPanel(self);self.pages.addWidget(self.kubernetes_panel);self.kubernetes_panel.interval.currentIndexChanged.connect(self.kube_interval.setCurrentIndex)

    def record_event(self,message,result='OK'):
        timestamp=datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        self.activity_events.append((timestamp,message,result))
        if hasattr(self,'activity_table'):
            row=self.activity_table.rowCount()
            self.activity_table.insertRow(row)
            for col,value in enumerate((timestamp,message,result)):
                self.activity_table.setItem(row,col,QTableWidgetItem(value))
            self.activity_table.scrollToBottom()
        if hasattr(self,'recent_activity'):
            table=self.recent_activity; scroll=table.verticalScrollBar(); at_end=scroll.value()>=scroll.maximum(); row=table.rowCount(); table.insertRow(row)
            for col,value in enumerate((timestamp,message)):table.setItem(row,col,QTableWidgetItem(value))
            if at_end:table.scrollToBottom()
        if self.log_to_file:
            try:
                path=Path.home()/'.sftp_manager'/'activity.log'
                path.parent.mkdir(parents=True,exist_ok=True)
                with path.open('a',encoding='utf-8') as f:f.write(f'{timestamp} [{result}] {message}\n')
            except OSError:pass

    def clear_activity(self):
        self.activity_events.clear()
        self.activity_table.setRowCount(0)
        self.recent_activity.setRowCount(0)

    def export_activity(self):
        path,_=QFileDialog.getSaveFileName(self,'Export activity log','sftp_activity.txt','Text Files (*.txt)')
        if not path:return
        try:
            with open(path,'w',encoding='utf-8') as f:
                for t,m,r in self.activity_events:f.write(f'{t} [{r}] {m}\n')
        except OSError as exc:QMessageBox.warning(self,'Export failed',str(exc))

    def network_tick(self):
        self.network_graph.add_sample(self.transfer_rate)
        self.net_title.setText(f'Network   •   {self.transfer_rate/1024:.1f} KB/s')

    def update_dashboard(self):
        if not hasattr(self,'dashboard_values'):return
        self.dashboard_values['SERVER'].setText('ONLINE' if self.sftp else 'SSH ONLY' if self.ssh else 'OFFLINE')
        self.dashboard_values['STORAGE'].setText(self.storage_summary if self.sftp else 'N/A')
        self.dashboard_values['USERS'].setText(self.connected_user if self.sftp else 'N/A')
        active=int(bool(self.transfer_worker and self.transfer_worker.isRunning()))
        self.dashboard_values['TRANSFERS'].setText(f'{active} active')
        self.storage_label.setText(self.storage_detail if self.sftp else 'Disk capacity: unavailable until connected')
        self.users_note.setText(f'Connected as: {self.connected_user}' if self.sftp else 'Not connected')
        self.transfer_note.setText('Transfer in progress' if active else f'{self.transfer_count} transfers initiated this session')

    def update_storage(self):
        if not self.ssh:
            self.storage_summary='N/A'
            self.storage_detail='Storage information unavailable'
            self.storage_bar.setValue(0)
            self.storage_bar.setFormat('Storage usage unavailable')
            self.update_dashboard()
            return
        try:
            # Read-only disk usage query. This is filesystem capacity, not a user quota.
            _,stdout,stderr=self.ssh.exec_command('df -Pk -- "$HOME"',timeout=6)
            lines=stdout.read(8192).decode('utf-8','replace').splitlines()
            if len(lines)<2:raise ValueError('df returned no filesystem data')
            fields=lines[-1].split()
            total,used,available=(int(fields[i])*1024 for i in (1,2,3))
            pct=min(100,round(used/total*100)) if total else 0
            self.storage_summary=f'{used/1024**3:.1f} GB'
            self.storage_detail=f'Filesystem: {used/1024**3:.1f} GB used / {total/1024**3:.1f} GB total • {available/1024**3:.1f} GB available (not a user quota)'
            self.storage_bar.setValue(pct)
            self.storage_bar.setFormat(f'{pct}% used')
        except Exception as exc:
            self.storage_summary='N/A'
            self.storage_detail='Storage unavailable: '+str(exc)
            self.storage_bar.setValue(0)
            self.storage_bar.setFormat('Storage usage unavailable')
        self.update_dashboard()

    def set_confirm_overwrites(self,value):
        self.confirm_overwrites=bool(value)
        self.preferences.setValue('confirm_overwrites',self.confirm_overwrites)

    def set_show_graph(self,value):
        self.show_graph=bool(value)
        self.network_box.setVisible(self.show_graph)
        self.preferences.setValue('show_graph',self.show_graph)

    def set_animate_globe(self,value):
        self.animate_globe=bool(value)
        self.preferences.setValue('animate_globe',self.animate_globe)
        if not value:self.globe_movie.setPaused(True)

    def set_log_to_file(self,value):
        self.log_to_file=bool(value)
        self.preferences.setValue('log_to_file',self.log_to_file)

    def reset_preferences(self):
        from .preferences_ui import reset_settings
        reset_settings(self)
        return

    def make_menus(self):
        specs={
         'File':['Connect to Server…','Disconnect','-', 'Upload Files…','Download Files…','New Folder','-','Exit'],
         'Edit':['Cut','Copy','Paste','Rename','Delete','-','Select All','File Properties'],
         'View':['Refresh','-','Large Icons','Small Icons','List View','Details View','-','Toggle Dark / Light Mode','Fullscreen'],
         'Server':['Deploy New Server…','Remote Desktop','-','Docker','Kubernetes','Server Status','Connection Settings','Network Management','-','Transfer Activity','-','Backup Manager','Server Logs'],
         'Users':['User Management','File Permissions'],
         'Help':['Welcome Screen','Run Setup Wizard','Getting Started','User Guide','Keyboard Shortcuts','Generate Diagnostic Report','-','About SFTP Manager']}
        for name,entries in specs.items():
            menu=self.menuBar().addMenu(name)
            if name=='View':
                self.view_menu=menu
                menu.aboutToShow.connect(self.rebuild_view_menu)
            for label in entries:
                if label=='-':menu.addSeparator();continue
                action=QAction(label,self)
                shortcuts={'Connect to Server…':'Ctrl+O','Upload Files…':'Ctrl+U','Download Files…':'Ctrl+D','New Folder':'Ctrl+N','Rename':'F2','Delete':'Delete','Select All':'Ctrl+A','Refresh':'F5','User Guide':'F1','Fullscreen':'F11'}
                if label in shortcuts:action.setShortcut(shortcuts[label])
                if label=='Large Icons':action.setIcon(icon('large_icons'))
                elif label=='Small Icons':action.setIcon(icon('small_icons'))
                action.triggered.connect(lambda checked=False,n=label:self.menu_action(n))
                menu.addAction(action)

    def rebuild_view_menu(self):
        menu=self.view_menu; menu.clear()
        menu.addAction('Refresh',lambda:self.menu_action('Refresh')).setShortcut('F5');menu.addSeparator()
        dual=bool(self.secondary and self.secondary.ssh)
        for label in ('Large Icons','Small Icons','List View','Details View'):
            ico=icon('large_icons' if label=='Large Icons' else 'small_icons') if label in ('Large Icons','Small Icons') else QIcon()
            if dual:
                sub=menu.addMenu(ico,label)
                for i,device in enumerate((self,self.secondary),1):
                    a=sub.addAction('Device '+str(i));a.setCheckable(True);a.setChecked((('Small Icons' if device.kubernetes_panel.compact else 'Large Icons') if device.pages.currentIndex()==9 else getattr(device,'file_view_mode','Details View'))==label)
                    a.triggered.connect(lambda checked=False,d=device,n=label:d.apply_file_view(n))
            else:
                a=menu.addAction(ico,label);a.setCheckable(True);a.setChecked((('Small Icons' if self.kubernetes_panel.compact else 'Large Icons') if self.pages.currentIndex()==9 else getattr(self,'file_view_mode','Details View'))==label);a.triggered.connect(lambda checked=False,n=label:self.apply_file_view(n))
        menu.addSeparator()
        for label in ('Toggle Dark / Light Mode','Fullscreen'):
            a=menu.addAction(label,lambda checked=False,n=label:self.menu_action(n))
            if label=='Fullscreen':a.setShortcut('F11')

    def apply_file_view(self,mode):
        if mode in ('Large Icons','Small Icons'):
            self.preferences.setValue('kubernetes/layout', 'Compact' if mode=='Small Icons' else 'Standard')
            self.kubernetes_panel.set_compact(mode=='Small Icons')
            if self.pages.currentIndex()==9:return
        self.file_view_mode=mode
        self.set_file_icon_size(mode=='Large Icons')
        for col in range(1,self.file_table.columnCount()):self.file_table.setColumnHidden(col,mode=='List View')

    def menu_action(self,name):
        if name=='Connect to Server…':self.begin_connection_attempt()
        elif name=='Disconnect':self.disconnect_demo()
        elif name=='Exit':self.close()
        elif name=='Toggle Dark / Light Mode':self.set_dark(not self.dark)
        elif name=='Fullscreen':self.showNormal() if self.isFullScreen() else self.showFullScreen()
        elif name=='Refresh':self.refresh_remote()
        elif name=='Large Icons':self.apply_file_view(name)
        elif name=='Small Icons':self.apply_file_view(name)
        elif name=='Upload Files…':self.choose_file_device('upload_file')
        elif name=='Download Files…':self.download_selected_devices()
        elif name=='New Folder':self.choose_file_device('new_folder')
        elif name=='File Permissions':self.permissions_devices()
        elif name=='Select All':self.file_table.selectAll()
        elif name=='File Properties':self.file_properties()
        elif name=='Rename':self.rename_remote()
        elif name=='Delete':self.delete_remote()
        elif name in ('Cut','Copy','Paste'):self.clipboard_action(name)
        elif name in ('List View','Details View'):self.set_file_icon_size(False)

        elif name=='Deploy New Server…':self.open_deploy()
        elif name=='Remote Desktop':self.toolbar_action(name)
        elif name=='Connection Settings':self.begin_connection_attempt()
        elif name=='Network Management':
            self.change_page(8);self.settings_navigation.setCurrentRow(2)
        elif name=='Welcome Screen':
            from .onboarding import welcome
            welcome(self)
        elif name=='Run Setup Wizard':
            from .onboarding import rerun
            rerun(self)
        elif name=='Getting Started':show_help(self,'Getting Started')
        elif name=='User Guide':show_help(self,'Getting Started')
        elif name=='Keyboard Shortcuts':show_help(self,'Keyboard Shortcuts')
        elif name=='Server Status':self.change_page(0);self.update_storage()
        elif name=='Server Logs':
            self.change_page(8);self.settings_navigation.setCurrentRow(self.admin_settings_row);self.admin_panel.choice.setCurrentText("SSH logs")
        elif name=='Backup Manager':self.change_page(7)
        elif name=='Docker':self.change_page(6)
        elif name=='Kubernetes':self.change_page(9)
        elif name=='User Management':self.change_page(4)
        elif name=='Transfer Activity':self.change_page(3)
        elif name=='Generate Diagnostic Report':
            from .diagnostics import show_diagnostics
            show_diagnostics(self)
        elif name=='About SFTP Manager':QMessageBox.about(self,'About SFTP Manager',f'Secure File Transfer Protocol (SFTP) Manager\nSFTP Manager v{APP_VERSION}\nBuild {APP_VERSION}\nIT610 Project - Jonathan Lachman - 2026.')
        else:self.demo_action(name)

    def open_deploy(self):
        if self.docker_mode.currentIndex()==2 and self.secondary:return self.secondary.open_deploy()
        from .windows import open_window
        try:
            open_window(self, 'deploy', lambda: DeployDialog(self))
        except Exception as exc:
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, 'Deployment window error',
                                 f'Unable to open Deploy New Server: {type(exc).__name__}: {exc}')

    def open_hub(self):
        from .windows import open_window
        from .hub import HubDialog
        open_window(self, 'hub', lambda: HubDialog(self))

    def help_dialog(self,title,body):
        dialog=QDialog(self)
        dialog.setWindowTitle(title+' — SFTP Manager')
        dialog.resize(485 if title=='Keyboard Shortcuts' else 700, 380 if title=='Keyboard Shortcuts' else 520)
        layout=QVBoxLayout(dialog)
        browser=QTextBrowser()
        browser.setMarkdown(body)
        layout.addWidget(browser)
        close=QPushButton('Close')
        if title=='Keyboard Shortcuts':
            close.setFixedWidth(100)
            close.setFixedHeight(29)
        close.clicked.connect(dialog.accept)
        layout.addWidget(close)
        dialog.exec()

    def sidebar_refresh(self):
        if self.pages.currentIndex()==9:
            self.kubernetes_panel.load();return
        if self.pages.currentIndex()==6:
            self.docker_action('refresh')
        self.docker_poll_stats()

    def docker_filter_rows(self, query):
        needle=query.strip().casefold()
        for row in range(self.docker_table.rowCount()):
            match=not needle or any(
                needle in (self.docker_table.item(row,col).text().casefold()
                           if self.docker_table.item(row,col) else '')
                for col in (0,1,2,3)
            )
            self.docker_table.setRowHidden(row,not match)

    def docker_host(self):
        return self.secondary if self.docker_mode.currentIndex()==2 else self

    def update_docker_hosts(self):
        if not hasattr(self,'docker_mode'):return
        self.docker_mode.blockSignals(True)
        self.docker_mode.clear();self.docker_mode.addItem('Local Docker Desktop')
        self.docker_mode.addItem('Remote Docker (SSH) Device 1' if self.dual_widgets else 'Remote Docker (SSH)')
        if self.dual_widgets:self.docker_mode.addItem('Remote Docker (SSH) Device 2')
        self.docker_mode.setCurrentIndex(1 if self.ssh else 0);self.docker_mode.blockSignals(False);self.docker_mode_changed()

    def docker_mode_changed(self):
        self.docker_poll.stop();self.docker_containers=[]
        self.docker_summary.setText('Docker Host Health: Not checked')
        for name,b in self.docker_cards.items():b.setText(name+'\n—')
        self.docker_table.setRowCount(0);self.docker_selection_changed();self.docker_output.clear()
        for table in self.resource_tables.values():table.setRowCount(0)
        self.docker_connection_label.setText(self.docker_mode.currentText()+' — click Test connection')
        QTimer.singleShot(0,lambda:self.docker_action('refresh'))

    def docker_test_connection(self):
        self.docker_action('refresh')

    def docker_status(self):
        self.docker_action('refresh')

    def docker_selected(self):
        row=self.docker_table.currentRow()
        if row<0:return None
        item=self.docker_table.item(row,0)
        if item is None:return None
        cid=item.data(Qt.ItemDataRole.UserRole)
        return next((c for c in self.docker_containers if c.get('ID')==cid),None)

    def docker_selection_changed(self):
        c=self.docker_selected()
        if c:
            self.docker_details.setPlainText('\n'.join(f'{k}: {c.get(k, "")}' for k in ('Names','ID','Image','State','Status','Ports','Command','CreatedAt')))
            name=shlex.quote(str(c.get('Names','')))
            self.docker_quick.setPlainText('\n'.join('docker '+action+' '+name for action in ('start','stop','restart','logs','inspect','stats','rm')))
        else:
            self.docker_details.setPlainText('Select a container to view its details.')
            self.docker_quick.clear()
        host=self.docker_host() or self
        host.docker_stats_history.clear()
        if c and c.get("State")=="running":
            host.host_monitor.mode.setCurrentIndex(1)
            host.host_monitor.note.setText("Container: "+str(c.get("Names","")))
        if host.host_monitor.mode.currentIndex():
            for val,bar,graph in host.docker_metrics.values():val.setText('—');bar.setValue(0);graph.clear();graph.last_total=None
        self.docker_monitor_interval()
        if hasattr(self,"docker_logs"):self.refresh_container_logs()

    def docker_monitor_interval(self):
        self.docker_poll.stop()
        c=self.docker_selected()
        if c and c.get('State')=='running' and (self.docker_mode.currentIndex()==0 or (self.docker_host() and self.docker_host().ssh)) and self.docker_interval.currentIndex()>0:
            self.docker_poll.setInterval({1:3000,2:5000,3:10000}[self.docker_interval.currentIndex()])
            self.docker_poll.start()
            self.docker_poll_stats()

    def docker_poll_stats(self):
        c=self.docker_selected()
        if c and c.get('State')=='running' and (self.docker_host() or self).host_monitor.mode.currentIndex()==1:
            self.docker_action('stats_live')

    def docker_create_dialog(self):
        dlg=QDialog(self);dlg.setWindowTitle('Create Docker Container');dlg.resize(425,240)
        form=QFormLayout(dlg)
        name=QLineEdit('my-container');image=QLineEdit('alpine:latest')
        command=QLineEdit('sleep 3600')
        form.addRow('Container name:',name);form.addRow('Image:',image);form.addRow('Command (optional):',command)
        form.addRow(QLabel('No privileged mode, host networking, or host mounts.'))
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dlg.accept);buttons.rejected.connect(dlg.reject);form.addRow(buttons)
        if dlg.exec()!=QDialog.DialogCode.Accepted:return None
        n=name.text().strip();img=image.text().strip();cmd=command.text().strip()
        if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}',n) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_./:@-]{0,180}',img):
            QMessageBox.warning(self,'Invalid container','Check the container name and image reference.');return None
        if len(cmd)>256 or any(x in cmd for x in ('\n','\r')):
            QMessageBox.warning(self,'Invalid command','Command too long or contains line breaks.');return None
        args=['docker','run','-d','--name',n,'--restart','no',img]+(shlex.split(cmd) if cmd else [])
        return ' '.join(shlex.quote(x) for x in args)

    def _layout_compact_buttons(self):
        """Group buttons at the left; wrap before Inspect at narrower widths."""
        if not hasattr(self, 'docker_action_buttons'):
            return

        def arrange(layout, buttons, available, split_at_inspect=False):
            # Remove old row widgets and return buttons to the layout's parent.
            while layout.count():
                item = layout.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    for button in buttons:
                        if button.parent() is widget:
                            button.setParent(layout.parentWidget())
                    widget.deleteLater()

            widths = [button.sizeHint().width() for button in buttons]
            gap = 5
            full = sum(widths) + gap * (len(buttons) - 1)
            groups = [buttons[:4], buttons[4:]] if split_at_inspect and available < full + 12 else [buttons]
            for group in groups:
                row_buttons = []
                used = 0
                for button in group:
                    width = button.sizeHint().width()
                    if row_buttons and used + gap + width > available:
                        add_row(row_buttons)
                        row_buttons = []
                        used = 0
                    used += (gap if row_buttons else 0) + width
                    row_buttons.append(button)
                if row_buttons:
                    add_row(row_buttons)

            def_unused = None  # Keep the surrounding layout height stable.
            layout.addStretch(1)

        def add_row(buttons):
            # Each row gets one stretch AFTER its last button, never between buttons.
            parent = buttons[0].parentWidget()
            row_widget = QWidget()
            row_layout = QHBoxLayout(row_widget)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(5)
            for button in buttons:
                row_layout.addWidget(button)
                button.show()
            row_layout.addStretch(1)
            active_layout.addWidget(row_widget)

        for active_layout, buttons, available, split in (
            (self.docker_action_grid, self.docker_action_buttons,
             max(100, self.docker_action_panel.contentsRect().width()-16), True),
            (self.docker_toolbar_layout, self.docker_toolbar_buttons,
             max(100, self.docker_toolbar_widget.contentsRect().width()-8), False),
        ):
            arrange(active_layout, buttons, available, split)

    def _refresh_docker_layout(self):
        if not hasattr(self, "docker_page") or self.pages.currentWidget() is not self.docker_scroll:
            return
        self.docker_page.layout().activate()
        self._layout_compact_buttons()
        self.docker_page.layout().activate()
        self._update_docker_resolution()
        self.docker_page.update()

    def _update_docker_resolution(self):
        if not hasattr(self, 'docker_resolution_warning'):
            return
        page = self.docker_page
        warning = self.docker_resolution_warning
        warning.setGeometry(page.rect())
        too_small = False
        warning.setVisible(too_small and self.pages.currentWidget() is page)
        if warning.isVisible():
            warning.raise_()

    def eventFilter(self, watched, event):
        if (hasattr(self, 'docker_page') and watched is self.docker_page
                and event.type() in (QEvent.Type.Resize, QEvent.Type.Show)):
            QTimer.singleShot(0, self._refresh_docker_layout)
        return super().eventFilter(watched, event)

    def update_dual_layout(self):
        if self.primary or not hasattr(self,'dashboard_cards'):return
        dual=bool(self.dual_widgets)
        for button in self.top_tools+[self.console2_button]:
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon if self.width()<(1500 if dual else 1280) else Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            button.setIconSize(QSize(28,28) if self.width()<(1500 if dual else 1280) else QSize(38,38))
            button.setFixedHeight(72 if self.width()<(1500 if dual else 1280) else 76)
            button.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed)
        screen=self.screen().availableGeometry()
        self.setMinimumSize(min(1400,screen.width()),min(760,screen.height())) if dual else self.setMinimumSize(min(1280,screen.width()),min(925,screen.height()))
        density=self.preferences.value('interface_density','Automatic')
        compact=density=='Compact' or (density=='Automatic' and (self.width()<(1920 if dual else 1280) or self.height()<(1080 if dual else 900)))
        for manager in (self,self.secondary):
            if not manager:continue
            if getattr(manager,'dashboard_compact',None)==compact:continue
            manager.dashboard_compact=compact
            lay=manager.dashboard_layout; lay.setSpacing(3 if compact else 8)
            manager.dashboard_heading.setVisible(not compact); manager.dashboard_caption.setVisible(not compact)
            for card in manager.dashboard_cards:
                card.setDirection(QBoxLayout.Direction.LeftToRight if compact else QBoxLayout.Direction.TopToBottom)
                card.setContentsMargins(5,2,5,2) if compact else card.setContentsMargins(9,9,9,9)
            button=manager.refresh_storage_button; lay.removeWidget(button); manager.storage_row.removeWidget(button)
            if compact:manager.storage_row.addWidget(button); button.setText('Refresh'); button.setFixedWidth(85)
            else:button.setMinimumWidth(0); button.setMaximumWidth(16777215); button.setText('Refresh Storage'); lay.insertWidget(lay.indexOf(manager.recent_activity)-1,button)
        
    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self,"dashboard_cards"):QTimer.singleShot(0,self.update_dual_layout)
        if hasattr(self, 'docker_action_buttons'):
            QTimer.singleShot(0,self._layout_compact_buttons)
        if hasattr(self, 'docker_resolution_warning'):
            QTimer.singleShot(0, self._update_docker_resolution)

    def refresh_container_logs(self):
        c=self.docker_selected(); mode=self.docker_mode.currentIndex(); host=self.docker_host(); ssh=host.ssh if host else None
        cid=(c or {}).get('ID',''); key=(mode,id(ssh),cid)
        if key!=self.docker_log_key:
            self.docker_log_key=key; self.docker_logs.clear()
        if not re.fullmatch(r'[a-f0-9]{12,64}',cid) or (mode!=0 and not ssh):return
        if self.docker_log_worker is not None and self.docker_log_worker.isRunning():return
        command='docker logs --tail 120 --timestamps '+shlex.quote(cid)
        worker=LocalDockerWorker('logs',command,self) if mode==0 else DockerCommandWorker(ssh,'logs',command,self)
        self.docker_log_worker=worker
        def result(action,out,err,code):
            current=self.docker_host(); current_ssh=current.ssh if current else None
            if key!=(self.docker_mode.currentIndex(),id(current_ssh),(self.docker_selected() or {}).get('ID','')):return
            text='\n'.join(x.strip() for x in (out,err) if x.strip())
            self.docker_logs.setPlainText(('Log retrieval failed: ' if code else '')+(text or '(No container logs available)'))
            self.docker_logs.verticalScrollBar().setValue(self.docker_logs.verticalScrollBar().maximum())
        worker.finished_command.connect(result); worker.start()

    def resource_operation(self,kind,op):
        table=self.resource_tables[kind]; noun={'images':'image','volumes':'volume','networks':'network'}[kind]
        if kind=='images' and op=='rm':
            from .docker_tables import image_ref
            from .hub import HubDialog,Job
            selected=image_ref(table)
            if not selected:return
            ref,ident=selected; mode=self.docker_mode.currentIndex(); host=self.docker_host(); ssh=host.ssh if host else None
            if mode and (not ssh or not ssh.get_transport() or not ssh.get_transport().is_active()):return
            if getattr(self,'_image_removal_job',None) and self._image_removal_job.isRunning():return
            target=str(ssh.get_transport().getpeername()) if mode else 'local Docker engine'
            if QMessageBox.question(self,'Remove Image',f'Remove {ref} from {target}?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
            def run(args):
                if mode:
                    _,out,err=ssh.exec_command('docker '+shlex.join(args),timeout=30); data=out.read().decode(); error=err.read().decode(); code=out.channel.recv_exit_status()
                else:
                    p=subprocess.run(['docker']+args,capture_output=True,text=True,timeout=60); data,error,code=p.stdout,p.stderr,p.returncode
                if code:raise RuntimeError(error or data)
                return data
            def work():
                if run(['image','inspect','--format','{{.Id}}',ref]).strip()!=ident:raise RuntimeError('Image changed; refresh first')
                if run(['ps','-aq','--filter','ancestor='+ident]).strip():raise RuntimeError('Image is used by a container')
                return run(['image','rm',ref])
            def done(value,error):
                self.record_event('Docker image removal: '+(error or ref))
                if self.docker_mode.currentIndex()==mode and (not mode or (self.docker_host() and self.docker_host().ssh is ssh)):
                    self.docker_output.setPlainText(error or value); self.docker_note.setText('Removal failed' if error else 'Image removed'); QTimer.singleShot(300,lambda:self.docker_action('images'))
            self._image_removal_job=Job(work,self); self._image_removal_job.result.connect(done); self._image_removal_job.start(); return
        if op=='create':
            name,ok=QInputDialog.getText(self,'Create '+noun,'Name:')
            if not ok:return
        else:
            row=table.currentRow()
            if row<0:return
            name=table.item(row,2 if kind=='images' else 0).text()
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:-]*',name):return
        if op in ('rm','create') and QMessageBox.question(self,'Confirm Docker operation',f'{op} {noun} {name} on {self.docker_mode.currentText()}?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self._resource_command=f'docker {noun} {op} '+shlex.quote(name)
        self.docker_action('resource:'+kind)

    def docker_action(self, action):
        if action=="logs":self.refresh_container_logs();return
        mode=self.docker_mode.currentIndex()
        host=self.docker_host(); ssh=host.ssh if host else None
        if mode!=0 and (not ssh or not ssh.get_transport() or not ssh.get_transport().is_active()):
            self.docker_note.setText('Connect to your remote SSH server first.');return
        if action=='terminal':
            c=self.docker_selected()
            if not c or c.get('State')!='running':
                self.docker_note.setText('Select a running container first.');return
            if mode==0:
                QMessageBox.information(self,'Container Terminal','Local engine terminal is not supported in this release.');return
            host.open_console(c.get('ID',''),c.get('Names'));return
        if self.docker_worker is not None and self.docker_worker.isRunning():
            if action not in ('stats_live','refresh'):self.docker_note.setText('Docker operation already running; please wait.')
            return
        if action=='inventory':command="docker info --format '{{json .}}'"
        elif action=='refresh':command="docker ps -a --no-trunc --format '{{json .}}'"
        elif action=='create':
            command=self.docker_create_dialog()
            if not command:return
        elif action in ('volumes','images','networks','compose_list'):command={'volumes':"docker volume ls --format '{{json .}}'",'images':"docker image ls --no-trunc --format '{{json .}}'",'networks':"docker network ls --no-trunc --format '{{json .}}'",'compose_list':'docker compose ls'}[action]
        elif action.startswith('resource:'):
            command=self._resource_command
        elif action.startswith('compose_') or action=='compose':
            if action=='compose':self.docker_tabs.setCurrentIndex(1);return
            commands={'compose_check':'config -q','compose_up':'up -d','compose_down':'down','compose_ps':'ps'}
            if action not in commands:return
            if action in ('compose_up','compose_down'):
                answer=QMessageBox.question(self,'Confirm Docker Compose',f'Run docker compose {commands[action]} in ~/sftp-server?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
                if answer!=QMessageBox.StandardButton.Yes:return
            if mode==0:
                self.docker_note.setText('Local Compose management is not available yet. Use Docker Desktop or Remote SSH.')
                return
            command='cd "$HOME/sftp-server" && docker compose '+commands[action]
        else:
            c=self.docker_selected()
            if not c:
                if action!='stats_live':self.docker_note.setText('Select a container first.')
                return
            cid=c.get('ID','')
            if not re.fullmatch(r'[a-f0-9]{12,64}',cid):
                self.docker_note.setText('Invalid container identifier.');return
            q=shlex.quote(cid)
            if action in ('start','stop','restart','remove'):
                answer=QMessageBox.question(self,'Confirm Docker '+action,
                    f'{action.capitalize()} {c.get("Names",cid)}?'+('\nThis permanently removes the container (not its named volumes).' if action=='remove' else ''),
                    QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
                if answer!=QMessageBox.StandardButton.Yes:return
                command=f'docker container {"rm" if action=="remove" else action} {q}'
            elif action=='logs':command=f'docker logs --tail 120 --timestamps {q}'
            elif action=='inspect':command=f'docker container inspect --format "{{{{json .}}}}" {q}'
            elif action in ('stats','stats_live'):command=f'docker stats --no-stream --format "{{{{json .}}}}" {q}'
            else:return
        if action!='stats_live':self.docker_note.setText('Working: '+action+'...')
        self.docker_worker=(LocalDockerWorker(action,command,self) if mode==0
                            else DockerCommandWorker(ssh,action,command,self))
        worker=self.docker_worker
        selected_id=(self.docker_selected() or {}).get("ID")
        worker.finished_command.connect(lambda a,o,e,c: self.docker_result(a,o,e,c) if self.docker_mode.currentIndex()==mode and (mode==0 or (self.docker_host() and self.docker_host().ssh is ssh)) and (a not in ("stats","stats_live","logs","inspect") or (self.docker_selected() or {}).get("ID")==selected_id) else None)
        worker.finished.connect(lambda: QTimer.singleShot(0,lambda:self.docker_action("refresh")) if self.docker_mode.currentIndex()!=mode else None)
        self.docker_worker.start()

    def docker_result(self,action,out,err,code):
        if code!=0:
            msg=(err or out or 'Docker command failed').strip()
            if action!='stats_live':
                if action=='refresh':
                    self.docker_connection_label.setText('Connection failed: '+msg[:130]); self.docker_summary.setText('Docker Host Health: Connection failed')
                self._docker_last_error = True
                if 'permission denied' in msg.lower() and 'docker.sock' in msg.lower():
                    from .context_help import docker_permission_text
                    self.docker_output.setPlainText(docker_permission_text(self.connected_user if self.docker_mode.currentIndex()==1 else '')+'\n\nTechnical details:\n'+msg)
                else:self.docker_output.setPlainText(msg)
                self.docker_note.setText(f'{action} failed (exit {code})')
                self.record_event('Docker '+action+' failed: '+msg[:180],'ERROR')
            return
        if action=='inventory':
            try:
                d=json.loads(out); self.docker_cards['Images'].setText('Images\n'+str(d.get('Images','—'))); self.docker_summary.setText('Docker Host Health: Engine reachable | Docker '+str(d.get('ServerVersion','Unknown')))
            except ValueError:pass
            QTimer.singleShot(150,lambda:self.docker_action('volumes'))
            return
        if action in self.resource_tables:
            try: rows=[json.loads(line) for line in out.splitlines() if line.strip()]
            except ValueError:self.docker_note.setText('Invalid resource response');return
            table=self.resource_tables[action]; table.setSortingEnabled(False); table.setRowCount(len(rows))
            for r,data in enumerate(rows):
                for c,key in enumerate(self.resource_columns[action]):
                    item=QTableWidgetItem(str(data.get(key,'—'))); item.setToolTip(item.text()); table.setItem(r,c,item)
            from .docker_tables import fit
            fit(table); table.setSortingEnabled(True); self.docker_cards[action.title()].setText(action.title()+'\n'+str(len(rows)))
            self.docker_note.setText(action.title()+' refreshed')
            if action=='volumes':QTimer.singleShot(200,lambda:self.docker_action('networks'))
            return
        if action.startswith('resource:'):
            self.docker_output.setPlainText(out.strip() or 'Completed'); self.docker_note.setText('Resource operation completed'); QTimer.singleShot(200,lambda:self.docker_action(action.split(':')[1]));return
        if action=='refresh':
            if getattr(self,'_docker_last_error',False):
                self.docker_output.clear(); self._docker_last_error=False
            try:containers=[json.loads(line) for line in out.splitlines() if line.strip()]
            except ValueError as exc:
                self.docker_output.setPlainText('Invalid Docker response: '+str(exc));return
            previous=self.docker_selected()
            old_id=previous.get('ID') if previous else None
            self.docker_containers=containers
            self.docker_summary.setText("Docker Host Health: Engine reachable")
            self.docker_cards["Containers"].setText(f"Containers: {len(containers)}\n{sum(c.get('State')=='running' for c in containers)} running")
            QTimer.singleShot(150,lambda:self.docker_action("inventory"))
            self.docker_table.blockSignals(True)
            self.docker_table.setRowCount(len(containers))
            selected_row=None
            for row,c in enumerate(containers):
                for col,key in enumerate(('Names','Image','State','Status','Ports','CreatedAt')):
                    item=QTableWidgetItem(str(c.get(key,'')))
                    if col==0:item.setData(Qt.ItemDataRole.UserRole,str(c.get('ID','')))
                    self.docker_table.setItem(row,col,item)
                if c.get('ID')==old_id:selected_row=row
            if selected_row is not None:self.docker_table.selectRow(selected_row)
            from .docker_tables import fit
            fit(self.docker_table)
            self.docker_table.blockSignals(False)
            self.docker_filter_rows(self.docker_search.text())
            if old_id != (self.docker_selected() or {}).get('ID'):
                self.docker_selection_changed()
            elif selected_row is not None:
                self.docker_details.setPlainText('\n'.join(f'{k}: {containers[selected_row].get(k, "")}' for k in ('Names','ID','Image','State','Status','Ports','Command','CreatedAt')))
            self.docker_note.setText(f'{len(containers)} container(s), including stopped containers')
            self.docker_connection_label.setText('Connected: '+self.docker_mode.currentText())
            if not containers:self.docker_output.setPlainText('No containers found. Docker is available, but none have been created.')
        elif action in ('stats','stats_live'):
            host=self.docker_host() or self
            try:
                d=json.loads(out.strip().splitlines()[-1])
                cpu=float(str(d.get('CPUPerc','0')).replace('%',''))
                mem=str(d.get('MemUsage','—'));net=str(d.get('NetIO','—'));disk=str(d.get('BlockIO','—'))
                used=str(d.get('MemPerc','0')).replace('%','')
                values={'CPU':(f'{cpu:.1f}%',cpu),'Memory':(mem,float(used)),'Network I/O':(net,0),'Disk I/O':(disk,0)}
                for key,(label,pct) in values.items():
                    if not host.host_monitor.mode.currentIndex():continue
                    val,bar,graph=host.docker_metrics[key];val.setText(label);bar.setValue(max(0,min(100,int(pct))))
                    if key in ('Network I/O','Disk I/O'):
                        # Plot received/read total as a per-poll delta, never claim whole-system network traffic.
                        token=label.split('/')[0].strip()
                        match=re.match(r'([\d.]+)\s*([kMGT]?B)',token)
                        scale={'B':1,'kB':1e3,'MB':1e6,'GB':1e9,'TB':1e12}
                        total=float(match.group(1))*scale.get(match.group(2),1) if match else 0
                        previous=getattr(graph,'last_total',None)
                        graph.add_value(max(0,total-previous) if previous is not None else 0)
                        graph.last_total=total
                    else:graph.add_value(pct)
                host.docker_monitor_label.setText('Live snapshot • '+str(d.get('Name','container'))+' • '+datetime.datetime.now().strftime('%H:%M:%S'))
                host.docker_stats_history.append(d)
            except (ValueError,IndexError,TypeError) as exc:
                if action!='stats_live':self.docker_output.setPlainText('Could not parse stats: '+str(exc))
        else:
            if action=='inspect':
                try:
                    data=json.loads(out)
                    if isinstance(data.get('Config'),dict) and 'Env' in data['Config']:data['Config']['Env']=['<masked>']
                    out=json.dumps(data,indent=2)
                except ValueError:pass
            self.docker_output.setPlainText(out.strip() or '(No output)')
            self.docker_note.setText(action.replace('_',' ').capitalize()+' completed')
            if action in ('start','stop','restart','remove','create','compose_up','compose_down'):
                QTimer.singleShot(350,self.docker_status)
        if action!='stats_live':self.record_event('Docker '+action+' completed')

    def file_properties(self):
        if not self.require_connection():return
        name=self.selected_remote()
        if not name:return
        try:
            entry=self.sftp.stat(posixpath.join(self.remote_path,name))
            QMessageBox.information(self,'File Properties',f'Name: {name}\nSize: {entry.st_size:,} bytes\nPermissions: {stat.S_IMODE(entry.st_mode):04o}\nOwner UID: {entry.st_uid}\nGroup GID: {entry.st_gid}')
        except Exception as exc:QMessageBox.warning(self,'Properties unavailable',str(exc))

    def rename_remote(self):
        if not self.require_connection():return
        name=self.selected_remote()
        if not name:return
        new,ok=QInputDialog.getText(self,'Rename','New name:',text=name)
        if not ok or not new or new==name:return
        if new in ('.','..') or '/' in new or '\\' in new:
            QMessageBox.warning(self,'Invalid name','Enter a file or folder name only.');return
        source=posixpath.join(self.remote_path,name)
        target=posixpath.join(self.remote_path,new)
        try:
            try:self.sftp.stat(target)
            except IOError:pass
            else:
                QMessageBox.warning(self,'Already exists','Destination already exists.');return
            self.sftp.rename(source,target)
            self.record_event(f'Renamed {name} to {new}')
            self.refresh_remote()
        except Exception as exc:QMessageBox.warning(self,'Rename failed',str(exc))

    def delete_remote(self):
        if not self.require_connection():return
        names=[self.file_table.item(i.row(),0).data(Qt.ItemDataRole.UserRole) for i in self.file_table.selectionModel().selectedRows()]
        if not names:return
        if any(not n or n in ('.','..') or '/' in n or '\\' in n for n in names):return
        paths=[posixpath.join(self.remote_path,n) for n in names]
        if QMessageBox.question(self,'Confirm permanent deletion',self.connected_host+'\nDelete recursively?\n'+'\n'.join(paths),QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        def remove(path):
            if stat.S_ISDIR(self.sftp.lstat(path).st_mode):
                for e in self.sftp.listdir_attr(path):
                    if e.filename in ('.','..') or '/' in e.filename or '\\' in e.filename:raise ValueError('Unsafe entry')
                    remove(posixpath.join(path,e.filename))
                self.sftp.rmdir(path)
            else:self.sftp.remove(path)
        try:
            for path in paths:remove(path);self.record_event('Deleted '+path)
        except Exception as exc:
            self.record_event('Deletion failed or partially completed: '+str(exc),'Failed');QMessageBox.warning(self,'Delete failed',str(exc))
        finally:self.refresh_remote()

    def clipboard_action(self,name):
        QMessageBox.information(self,name,'Remote clipboard operations are not implemented yet. Use Rename for a single-item move in the current directory.')

    def set_file_icon_size(self, large):
        self.file_icons_large = bool(large)
        self.file_table.setIconSize(QSize(32, 32) if large else QSize(16, 16))
        self.file_table.verticalHeader().setDefaultSectionSize(42 if large else 28)
        self.status.setText(('Large' if large else 'Small') + ' file icons')
        self.change_page(2)

    def change_page(self,index):
        self.pages.setCurrentIndex(index)
        self.refresh_label.setText("Kubernetes Auto-Refresh" if index==9 else "Docker Auto-Refresh");self.kube_interval.setVisible(index==9);self.docker_interval.setVisible(index!=9)
        if index in (4,7):
            page=self.pages.widget(index)
            if hasattr(page,"refresh_devices"):page.refresh_devices()
        QTimer.singleShot(0, self._refresh_docker_layout)
        if hasattr(self, 'docker_resolution_warning'):
            QTimer.singleShot(0, self._update_docker_resolution)
        for i,b in enumerate(self.nav_buttons):b.setChecked(i==index)
        self.status.setText(f'{PAGES[index]}  |  ' + self.connection_summary())

    def filter_files(self,query):
        if self.sftp:
            entries=[e for e in self.remote_entries if query.casefold() in e.filename.casefold()]
            rows=[]
            for e in entries:
                folder=stat.S_ISDIR(e.st_mode)
                size=-1 if folder else e.st_size
                modified=datetime.datetime.fromtimestamp(e.st_mtime).strftime('%Y-%m-%d %H:%M')
                rows.append((e.filename,size,'Folder' if folder else 'File',modified))
        else:
            rows=[]
        self.offline_notice.setText('SSH connected — SFTP unavailable or not opened' if self.ssh else 'No files, need a connection first to access')
        self.offline_notice.setVisible(not bool(self.sftp))
        self.file_table.setVisible(bool(self.sftp))
        self.file_table.setSortingEnabled(False)
        self.file_table.setRowCount(len(rows))
        for row,values in enumerate(rows):
            for col,value in enumerate(values):
                from .file_sizes import SizeItem
                cell=SizeItem(value) if col==1 else QTableWidgetItem(str(value))
                if col==0:
                    cell.setIcon(icon('folder' if values[2]=='Folder' else 'mp3' if values[0].lower().endswith(AUDIO) else 'video' if values[0].lower().endswith(VIDEO) else 'file_small'))
                    cell.setData(Qt.ItemDataRole.UserRole,values[0])
                self.file_table.setItem(row,col,cell)
        self.file_table.setSortingEnabled(True)
        if hasattr(self,'status'):self.status.setText(f'{len(rows)} items  |  '+('SFTP connected' if self.sftp else 'SSH only — SFTP unavailable' if self.ssh else 'Not connected'))

    def set_dark(self,value):
        self.dark=bool(value)
        if self.secondary and self.secondary.dark!=self.dark:self.secondary.set_dark(value)
        self.theme_check.blockSignals(True)
        self.theme_check.setChecked(self.dark)
        self.theme_check.blockSignals(False)
        self.preferences.setValue('dark_mode',self.dark)
        self.apply_theme()
        if hasattr(self,'relay'):self.relay.update_style()

    def apply_theme(self):
        if self.dark:
            bg='#171225';surface='#272039';text='#f3eaff';border='#74639a';panel='#201930';hover='#493071';select='#50229a';entry='#120e1e'
        else:
            bg='#c4c4ce';surface='#e1e1e7';text='#171322';border='#777482';panel='#d5d5df';hover='#d1baf1';select='#5a12a1';entry='#ffffff'
        self.setStyleSheet("""
        QMainWindow, QWidget {background:%s;color:%s;font-family:"MS Shell Dlg 2", "Segoe UI";font-size:12px;}
        QMenuBar {background:%s;border:1px solid %s;padding:3px;}
        QMenuBar::item:selected {background:%s;}
        QMenu {background:%s;color:%s;border:2px outset %s;}
        QMenu::item:selected {background:%s;color:white;}
        QFrame#globeIndicator {background:%s;border:2px inset %s;}
        QLabel#globeLabel {font-size:9px;font-weight:bold;}
        QFrame#sidebar,QFrame#toolbar,QFrame#card {background:%s;border:2px outset %s;}
        QLabel#banner,QLabel#sectionTitle {background:#380083;color:white;font-weight:bold;border:2px outset #a78be0;padding:4px;}
        QLabel#banner {font-size:15px;}
        QLabel#status,QLabel#clock,QLabel#sideNote,QLabel#event {background:%s;border:2px inset %s;padding:5px;}
        QLabel#caption {color:%s;}
        QLabel#bigValue {font-size:21px;font-weight:bold;color:%s;}
        QPushButton,QToolButton {background:%s;color:%s;border:2px outset %s;padding:5px;text-align:center;min-height:25px;}
        QPushButton:hover,QToolButton:hover {background:%s;}
        QPushButton:pressed,QToolButton:pressed {border:2px inset %s;}
        QPushButton#nav {text-align:left;padding:5px;}
        QPushButton#nav:checked {background:%s;color:white;border:2px inset #c8a5ff;}
        QToolButton#toolButton {min-height:70px; padding:2px;}
        QPushButton#quickTransferButton {padding:2px 6px;min-height:0px;font-size:11px;}
        QLabel#offlineNotice {font-size:14px;color:%s;border:2px inset %s;background:%s;}
        QLineEdit,QTableWidget {background:%s;color:%s;border:2px inset %s;selection-background-color:#6330ae;selection-color:white;}
        QHeaderView::section {background:%s;color:%s;border:2px outset %s;padding:4px;}
        QCheckBox {padding:8px;}
        """ % (bg,text,surface,border,hover,surface,text,border,select,panel,border,panel,border,entry,border,text,'#c7a3ff' if self.dark else '#380083',surface,text,border,hover,border,select,entry,text,border,surface,text,border,text,border,entry))

        settings_bg = bg
        self.setStyleSheet(self.styleSheet() + f"""
        QWidget#settingsPage, QWidget#settingsPage QWidget#settingsContent,
        QWidget#settingsPage QScrollArea, QWidget#settingsPage QLabel {{background-color:{settings_bg};}}
        QWidget#settingsPage QLabel#banner, QWidget#settingsPage QLabel#sectionTitle {{background:#380083;color:white;border:2px outset #a78be0;padding:4px;}}
        QListWidget#settingsNavigation {{background:{settings_bg};border:0;outline:0;}}
        QListWidget#settingsNavigation::item {{background:{surface};color:{text};border:2px outset {border};padding:4px;min-height:24px;}}
        QListWidget#settingsNavigation::item:hover {{background:{hover};}}
        QListWidget#settingsNavigation::item:selected {{background:#6330ae;color:white;border:2px inset #c8a5ff;}}
        """)

        # Light mode: use a softer blue for Docker's alternating rows.
        # Dark mode retains the original navy-blue appearance.
        alternate_row_color = '#001b60' if self.dark else '#7398d0'
        self.setStyleSheet(self.styleSheet() + f'''
        QTableWidget {{alternate-background-color: {alternate_row_color};}}
        ''')

        header_bg = '#302641' if self.dark else '#d8d6df'
        header_fg = '#f5edff' if self.dark else '#171322'
        card_bg = bg
        self.setStyleSheet(self.styleSheet() + f'''
        QTableWidget QHeaderView::section, QTreeWidget QHeaderView::section {{
            background-color: {header_bg}; color: {header_fg};
            border: 1px solid {border}; padding: 4px;
        }}
        QTreeWidget {{background-color: {card_bg}; color: {header_fg}; selection-background-color: #6330ae; selection-color: white;}}
        QFrame#card {{background-color: {card_bg}; border: 2px outset {border};}}
        QFrame#card QLabel {{background-color: {card_bg};}}
        ''')

        # These non-modal dialogs inherit the manager stylesheet, including
        # changes made while they are open. Keep logs and progress readable in
        # both palettes rather than relying on the native desktop theme.
        self.setStyleSheet(self.styleSheet() + f'''
        QDialog#kubeSetup, QDialog#kubeCatalog {{background:{bg};color:{text};}}
        QDialog#kubeSetup QPlainTextEdit, QDialog#kubeCatalog QPlainTextEdit {{
            background:{entry};color:{text};border:2px inset {border};
            selection-background-color:#6330ae;selection-color:white;
        }}
        QDialog#kubeSetup QComboBox, QDialog#kubeCatalog QComboBox {{
            background:{surface};color:{text};border:2px outset {border};padding:4px;
        }}
        QDialog#kubeCatalog QTabWidget::pane {{background:{panel};border:2px inset {border};}}
        QDialog#kubeCatalog QTabBar::tab {{background:{surface};color:{text};border:1px solid {border};padding:6px;}}
        QDialog#kubeCatalog QTabBar::tab:selected {{background:{select};color:white;}}
        QDialog#kubeSetup QComboBox QAbstractItemView, QDialog#kubeCatalog QComboBox QAbstractItemView {{
            background:{entry};color:{text};selection-background-color:#6330ae;selection-color:white;
        }}
        QDialog#kubeSetup QProgressBar {{
            background:{entry};color:{text};border:2px inset {border};text-align:center;
        }}
        QDialog#kubeSetup QProgressBar::chunk {{background:{'#8061ba' if self.dark else '#bca1e4'};}}
        QDialog#kubeSetup QPushButton:disabled, QDialog#kubeCatalog QPushButton:disabled {{
            color:{'#a697bc' if self.dark else '#777482'};border:2px outset {border};
        }}
        ''')

        if not self.dark:
            self.setStyleSheet(self.styleSheet() + """
            QTreeWidget#savedServerGrid { alternate-background-color: #CCE8FF; }
            QTreeWidget#savedServerGrid::item:selected { background-color: #6330ae; color: white; }
            QTreeWidget#savedServerGrid::item:selected:!active { background-color: #6330ae; color: white; }
            """)

    def closeEvent(self,event):
        if getattr(self,'_exit_complete',False):
            event.accept();return
        if getattr(self,'_exit_prompt_open',False):
            event.ignore();return
        managers=(self,self.secondary)
        blocker=exit_blocker(managers)
        if blocker:
            event.ignore();QMessageBox.warning(self,*blocker);return
        devices=connected_devices(self)
        prompt=exit_prompt(devices)
        if prompt:
            title,body,button_text=prompt
            authorized={id(m):m.ssh for m in devices}
            self._exit_prompt_open=True
            try:
                box=QMessageBox(self)
                box.setWindowTitle(title)
                box.setIcon(QMessageBox.Icon.Question)
                box.setTextFormat(Qt.TextFormat.PlainText)
                box.setText(body)
                action=box.addButton(button_text.replace("&","&&"),QMessageBox.ButtonRole.AcceptRole)
                cancel=box.addButton(QMessageBox.StandardButton.Cancel)
                box.setDefaultButton(cancel);box.setEscapeButton(cancel)
                box.exec()
                confirmed=box.clickedButton() is action
            finally:
                self._exit_prompt_open=False
            if not confirmed:
                event.ignore();return
            # A connection or job can change while the confirmation is open.
            if any(id(m) not in authorized or authorized[id(m)] is not m.ssh for m in connected_devices(self)):
                event.ignore();QMessageBox.information(self,'Connections changed','The connected devices changed. Close again to confirm the new selection.');return
            blocker=exit_blocker(managers)
            if blocker:
                event.ignore();QMessageBox.warning(self,*blocker);return
        else:
            authorized={}
        # Stop automatic polling only after confirmation (or if there are no
        # live devices). Let in-flight host samples finish without another
        # prompt or a second press of the window close button.
        stopped=[]
        for m in managers:
            if not m:continue
            for timer in (m.host_monitor.timer,m.active_monitor,m.server_manager.timer,
                          m.docker_poll,m.docker_log_timer,m.kubernetes_panel.timer,
                          m.kubernetes_panel.device_timer):
                if timer.isActive():timer.stop();stopped.append(timer)
        if any(m and running(m.host_monitor.worker) for m in managers):
            event.ignore()
            self._exit_prompt_open=True
            self.status.setText('Finishing the current host monitor sample before exiting…')
            self.setEnabled(False)
            def finish_when_idle():
                if any(m and running(m.host_monitor.worker) for m in managers):
                    QTimer.singleShot(150,finish_when_idle);return
                self.setEnabled(True);self._exit_prompt_open=False
                blocker=exit_blocker(managers)
                if blocker or any(id(m) not in authorized or authorized[id(m)] is not m.ssh for m in connected_devices(self)):
                    for timer in stopped:timer.start()
                    QMessageBox.warning(self,*(blocker or ('Connections changed','Close again to confirm the new selection.')));return
                if self._disconnect_for_exit(managers):
                    self._exit_complete=True;self.close()
                else:
                    for timer in stopped:timer.start()
            QTimer.singleShot(150,finish_when_idle)
            return
        if self._disconnect_for_exit(managers):
            self._exit_complete=True
            event.accept()
        else:
            for timer in stopped:timer.start()
            event.ignore()

    def _disconnect_for_exit(self,managers):
        # Dock only after the administrator has confirmed; Cancel leaves the
        # layout and both connections untouched. Do not restore_single here:
        # it starts new background Docker work during shutdown.
        if getattr(self,'detached_device',None):self.detached_device.close()
        try:
            for m in reversed(managers):
                if m and (m.ssh or m.sftp):
                    m.disconnect_demo()
                    if m.ssh or m.sftp:
                        if self.dual_widgets and self.secondary and not self.secondary.ssh:self.restore_single()
                        return False
            for m in managers:
                if not m:continue
                panel=getattr(m,'kubernetes_panel',None)
                if panel and panel.catalog:panel.catalog.close()
                for dialog in list(getattr(m,'_kube_installers',{}).values()):dialog.close()
                for window in list(getattr(m,'_utility_windows',{}).values()):window.close()
            return True
        except Exception as exc:
            if self.dual_widgets and self.secondary and not self.secondary.ssh:self.restore_single()
            QMessageBox.warning(self,'Unable to disconnect','SFTP Manager remains open. '+str(exc))
            return False

    def demo_action(self,name):
        QMessageBox.information(self,'Feature not available',f'{name} is not implemented in v0.9.0.')

def main():
    if sys.platform == 'win32':
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('SFTPManager.Desktop')
        except (AttributeError, OSError):
            pass
    app=QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(ASSETS / 'app.ico')))
    app.setApplicationName('SFTP Manager')
    app.setStyle('Fusion')
    from .onboarding import preferences, Setup, apply_workspace, welcome
    from .startup import needs_setup, show_welcome, adopt_settings
    pref=preferences()
    first=needs_setup(pref) or '--setup-wizard' in sys.argv
    if first:
        if not Setup(pref).exec():return
    adopt_settings(pref)
    if pref.status() != QSettings.Status.NoError:
        QMessageBox.warning(None,'Preferences unavailable','Saved preferences could not be synchronized. Check your account permissions.')
    window=Manager()
    apply_workspace(window)
    window.change_page({'Dashboard':0,'Server Manager':1,'My Files':2}.get(window.preferences.value('startup_page','Dashboard'),0))
    mode=window.preferences.value('startup_mode','Maximized')
    if mode=='Fullscreen':window.showFullScreen()
    elif mode=='Normal':window.show()
    else:window.showMaximized()
    QTimer.singleShot(0, window._refresh_docker_layout)
    QTimer.singleShot(150, window._refresh_docker_layout)
    if not first and show_welcome(pref):QTimer.singleShot(0,lambda:welcome(window))
    sys.exit(app.exec())
