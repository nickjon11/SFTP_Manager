"""Read-only administration over the existing authenticated SSH connection."""
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QComboBox,QPlainTextEdit,QPushButton,QLabel,QLineEdit,QFileDialog,QMessageBox
from PySide6.QtCore import QThread,Signal,QTimer,QSignalBlocker
COMMANDS={'Overview':'hostname; cat /etc/os-release; uptime','System':'uname -a; free -h','Services':'systemctl list-units --type=service --no-pager','Network':'ip addr; ip route; ss -lnt','Storage':'df -h; lsblk','Security':'id; last -n 20','SSH configuration':'cat /etc/ssh/sshd_config','System updates':'apt list --upgradable 2>/dev/null','SSH logs':'journalctl -u ssh -n 200 --no-pager','Docker logs':'journalctl -u docker -n 200 --no-pager','System journal':'journalctl -n 200 --no-pager','Kernel logs':'journalctl -k -n 200 --no-pager'}
class Reader(QThread):
    result=Signal(str)
    def __init__(self,ssh,command,parent):
        super().__init__(parent); self.ssh=ssh; self.command=command
    def run(self):
        try:
            _,out,err=self.ssh.exec_command(self.command,timeout=10)
            self.result.emit((out.read(262144)+err.read(65536)).decode(errors='replace'))
        except Exception as e:self.result.emit(str(e))
class AdminPanel(QWidget):
    def __init__(self, manager):
        super().__init__(); self.manager=manager; self.worker=None; self.raw=''; self.pending=False; self.signature=None
        layout=QVBoxLayout(self); layout.setContentsMargins(0,0,0,0)
        layout.addWidget(QLabel('Administrative host')); self.host=QComboBox(); layout.addWidget(self.host)
        self.choice=QComboBox(); self.choice.addItems(list(COMMANDS)); layout.addWidget(self.choice)
        self.search=QLineEdit(); self.search.setPlaceholderText('Filter displayed lines'); layout.addWidget(self.search)
        self.interval=QComboBox(); self.interval.addItems(['Off','5','10','30']); layout.addWidget(QLabel('Auto-refresh (seconds)')); layout.addWidget(self.interval)
        self.view=QPlainTextEdit(); self.view.setReadOnly(True); self.view.setMinimumHeight(180); layout.addWidget(self.view,1)
        buttons=QHBoxLayout(); self.export=QPushButton('Export TXT'); self.refresh=QPushButton('Refresh'); buttons.addWidget(self.export); buttons.addWidget(self.refresh); buttons.addStretch(); layout.addLayout(buttons)
        self.timer=QTimer(self); self.timer.timeout.connect(self.run)
        self.watch=QTimer(self); self.watch.setInterval(1000); self.watch.timeout.connect(self.sync_hosts)
        self.host.currentIndexChanged.connect(self.changed); self.choice.currentTextChanged.connect(self.changed); self.search.textChanged.connect(self.filter_view); self.interval.currentTextChanged.connect(self.cadence); self.refresh.clicked.connect(self.run); self.export.clicked.connect(self.save)
        self.view.setPlainText('Connect to the administrative SSH host first.'); self.export.setEnabled(False)
    def devices(self):
        root=self.manager.primary or self.manager
        return [(i,m) for i,m in enumerate((root,root.secondary),1) if m and m.ssh and m.ssh.get_transport() and m.ssh.get_transport().is_active()]
    def sync_hosts(self):
        devices=self.devices(); signature=tuple((i,id(m.ssh),m.connected_host) for i,m in devices)
        if signature==self.signature:return
        self.signature=signature; old=self.host.currentData()
        with QSignalBlocker(self.host):
            self.host.clear()
            for i,m in devices:self.host.addItem(f'Device {i} — {m.connected_host}',i)
            if not devices:self.host.addItem('No connected SSH host',None)
            index=self.host.findData(old)
            if index>=0:self.host.setCurrentIndex(index)
        self.changed()
    def target(self):
        return next((m.ssh for i,m in self.devices() if i==self.host.currentData()),None)
    def changed(self,*args):
        self.raw=''; self.export.setEnabled(False); self.view.setPlainText('Loading…' if self.target() else 'Connect to the administrative SSH host first.'); self.run()
    def run(self):
        if not self.isVisible():return
        ssh=self.target()
        if not ssh:return
        if self.busy():self.pending=True;return
        self.pending=False; command=self.choice.currentText(); self.refresh.setEnabled(False)
        worker=Reader(ssh,COMMANDS[command],self); self.worker=worker
        def receive(value):
            if self.target() is ssh and self.choice.currentText()==command:
                self.raw=value; self.filter_view(); self.export.setEnabled(True)
        def finished():
            self.worker=None; worker.deleteLater(); self.refresh.setEnabled(True)
            if self.pending:self.pending=False;self.run()
        worker.result.connect(receive); worker.finished.connect(finished); worker.start()
    def busy(self):return bool(self.worker and self.worker.isRunning())
    def filter_view(self):self.view.setPlainText('\n'.join(line for line in self.raw.splitlines() if self.search.text().casefold() in line.casefold()))
    def cadence(self,*args):
        self.timer.stop()
        if self.isVisible() and self.interval.currentText()!='Off':self.timer.start(int(self.interval.currentText())*1000)
    def showEvent(self,event):
        super().showEvent(event); self.signature=None; self.sync_hosts(); self.watch.start(); self.cadence()
    def hideEvent(self,event):
        self.timer.stop(); self.watch.stop(); super().hideEvent(event)
    def save(self):
        path,_=QFileDialog.getSaveFileName(self,'Export displayed information','server-logs.txt','Text (*.txt)')
        if path:
            try:
                with open(path,'w',encoding='utf-8') as f:f.write(self.view.toPlainText())
            except OSError as e:QMessageBox.warning(self,'Export failed',str(e))
