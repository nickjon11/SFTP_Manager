"""Local, explicitly initiated network diagnostics; no authentication or shell execution."""
import ipaddress, socket, subprocess, platform, time, re
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QGroupBox,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QLineEdit,QPushButton,QPlainTextEdit,QTableWidget,QTableWidgetItem,QHeaderView,QMessageBox,QSpinBox)

class NetworkJob(QThread):
    result=Signal(str,str,str,str)
    output=Signal(str)
    def __init__(self, action, target, ports, parent):
        super().__init__(parent); self.action=action; self.target=target; self.ports=ports
    def run(self):
        try:
            if self.action=='Scan':
                net=ipaddress.ip_network(self.target,strict=False)
                def probe(pair):
                    if self.isInterruptionRequested(): return
                    ip,port=pair; start=time.monotonic()
                    try:
                        with socket.create_connection((ip,port),timeout=.5) as s:
                            elapsed=(time.monotonic()-start)*1000; s.settimeout(.5)
                            try: banner=s.recv(256)
                            except OSError: banner=b''
                        status='SSH banner detected' if re.search(rb'(?:^|\n)SSH-(?:2\.0|1\.99)-',banner) else 'TCP reachable'
                        self.result.emit(ip,str(port),status,f'{elapsed:.1f} ms')
                    except OSError: pass
                with ThreadPoolExecutor(max_workers=24) as pool:
                    for _ in pool.map(probe,((str(ip),p) for ip in net.hosts() for p in self.ports)): pass
                self.output.emit('Scan cancelled.' if self.isInterruptionRequested() else 'Scan complete. Reachability is not identity verification.')
            elif self.action=='DNS Lookup':
                self.output.emit('\n'.join(sorted({a[4][0] for a in socket.getaddrinfo(self.target,None)})))
            elif self.action=='Port Test':
                start=time.monotonic()
                with socket.create_connection((self.target,self.ports[0]),timeout=3): pass
                self.output.emit(f'TCP reachable: {self.target}:{self.ports[0]} ({(time.monotonic()-start)*1000:.1f} ms)')
            else:
                win=platform.system()=='Windows'
                args=(['ping','-n' if win else '-c','4',self.target] if self.action=='Ping' else (['tracert','-d','-h','15',self.target] if win else ['traceroute','-n','-m','15','-w','1',self.target]))
                r=subprocess.run(args,capture_output=True,text=True,errors='replace',timeout=45,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)); self.output.emit((r.stdout+r.stderr).strip()+f'\nExit code: {r.returncode}')
        except Exception as e: self.output.emit(f'{self.action} failed: {e}')

class NetworkPanel(QGroupBox):
    def __init__(self, parent=None):
        super().__init__('Network Discovery and Diagnostics',parent); l=QVBoxLayout(self); self.job=None
        self.interfaces=QComboBox(); self.cidr=QLineEdit(); self.cidr.setPlaceholderText('Authorized IPv4 CIDR'); self.ports=QLineEdit('22, 2222, 2223')
        row=QHBoxLayout(); row.addWidget(self.interfaces,1); b=QPushButton('Refresh Interfaces'); b.clicked.connect(self.refresh); row.addWidget(b); l.addLayout(row)
        self.interfaces.currentIndexChanged.connect(lambda _:self.cidr.setText(self.interfaces.currentData() or ''))
        for label,w in [('Authorized IP range',self.cidr),('TCP ports (comma separated)',self.ports)]: l.addWidget(QLabel(label)); l.addWidget(w)
        row=QHBoxLayout(); self.scan=QPushButton('Scan Network'); self.scan.clicked.connect(self.start_scan); row.addWidget(self.scan); self.cancel=QPushButton('Cancel Scan'); self.cancel.setEnabled(False); self.cancel.clicked.connect(self.stop); row.addWidget(self.cancel); l.addLayout(row)
        self.table=QTableWidget(0,4); self.table.setHorizontalHeaderLabels(['IP Address','Port','Service','TCP latency']); self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); self.table.setMinimumHeight(150); self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers); l.addWidget(self.table)
        l.addWidget(QLabel('Diagnostic target (hostname or IP)')); self.target=QLineEdit(); self.target.setPlaceholderText('192.168.1.1'); l.addWidget(self.target); self.port=QSpinBox(); self.port.setRange(1,65535); self.port.setValue(22); self.port.setPrefix('Port: '); l.addWidget(self.port)
        row=QHBoxLayout(); self.buttons=[]
        for action in ('Ping','Traceroute','DNS Lookup','Port Test'):
            b=QPushButton(action); b.clicked.connect(lambda _,a=action:self.diagnose(a)); row.addWidget(b); self.buttons.append(b)
        l.addLayout(row); self.log=QPlainTextEdit(); self.log.setReadOnly(True); self.log.setMinimumHeight(100); l.addWidget(self.log); self.refresh()
    def refresh(self):
        import psutil
        self.interfaces.clear()
        for name,addrs in psutil.net_if_addrs().items():
            for a in addrs:
                if a.family==socket.AF_INET and a.netmask and not ipaddress.ip_address(a.address).is_loopback:
                    self.interfaces.addItem(f'{name} — {a.address}',str(ipaddress.ip_network(f'{a.address}/{a.netmask}',strict=False)))
    def start_scan(self):
        try:
            net=ipaddress.ip_network(self.cidr.text().strip(),strict=False); ports=sorted(set(int(p.strip()) for p in self.ports.text().split(',')))
            if net.version!=4 or net.num_addresses>4096 or not ports or len(ports)>8 or any(not 1<=p<=65535 for p in ports): raise ValueError('Use IPv4, at most 4096 addresses and 8 valid ports.')
        except ValueError as e: QMessageBox.warning(self,'Invalid scan',str(e)); return
        if QMessageBox.question(self,'Authorize scan',f'Scan {net} on ports {ports}? Only scan networks you are authorized to test.')!=QMessageBox.StandardButton.Yes:return
        self.table.setRowCount(0); self.start('Scan',str(net),ports)
    def diagnose(self,action):
        target=self.target.text().strip()
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.:-]{0,252}',target): QMessageBox.warning(self,'Invalid target','Enter a hostname or IP address.'); return
        self.start(action,target,[self.port.value()])
    def start(self,action,target,ports):
        if self.job and self.job.isRunning():return
        self.scan.setEnabled(False); self.cancel.setEnabled(action=='Scan')
        for b in self.buttons:b.setEnabled(False)
        self.log.setPlainText(f'{action} running…'); self.job=NetworkJob(action,target,ports,self); self.job.result.connect(self.add_result); self.job.output.connect(self.log.appendPlainText); self.job.finished.connect(self.done); self.job.start()
    def add_result(self,*values):
        row=self.table.rowCount(); self.table.insertRow(row)
        for col,v in enumerate(values):self.table.setItem(row,col,QTableWidgetItem(v))
    def stop(self):
        if self.job:self.job.requestInterruption()
    def done(self):
        self.scan.setEnabled(True); self.cancel.setEnabled(False)
        for b in self.buttons:b.setEnabled(True)
        self.job.deleteLater(); self.job=None
