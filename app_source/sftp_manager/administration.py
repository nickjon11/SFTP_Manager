"""Read-only administration over the existing authenticated SSH connection."""
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QComboBox,QPlainTextEdit,QPushButton,QLabel,QLineEdit,QFileDialog,QMessageBox
from PySide6.QtCore import QThread,Signal,QTimer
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
def show_admin(parent,logs=False):
    if getattr(parent,"_admin_window",None) and (parent._admin_window.isVisible() or parent._admin_window.busy()):
        parent._admin_window.show(); parent._admin_window.raise_(); return
    dlg=QDialog(parent); parent._admin_window=dlg; dlg.setWindowTitle('Administration Settings'); dlg.resize(760,550); layout=QVBoxLayout(dlg)
    layout.addWidget(QLabel('Read-only host administration — permissions are enforced by the server.'))
    choice=QComboBox(); choice.addItems(list(COMMANDS)); choice.setCurrentText('SSH logs' if logs else 'Overview'); layout.addWidget(choice)
    search=QLineEdit(); search.setPlaceholderText('Filter displayed lines'); layout.addWidget(search)
    interval=QComboBox(); interval.addItems(['Off','5','10','30']); layout.addWidget(QLabel('Auto-refresh (seconds)')); layout.addWidget(interval)
    raw=['']; view=QPlainTextEdit(); view.setReadOnly(True); layout.addWidget(view)
    buttons=QHBoxLayout()
    refresh=QPushButton('Refresh'); close=QPushButton('Close')
    for button in (refresh,close):
        button.setFixedSize(100,32)
    export=QPushButton("Export TXT"); buttons.addWidget(export); buttons.addWidget(refresh); buttons.addStretch(1); buttons.addWidget(close)
    layout.addLayout(buttons); close.clicked.connect(dlg.accept)
    def run():
        if not parent.ssh: view.setPlainText('Connect to the administrative SSH host first.'); return
        if getattr(dlg,'worker',None) and dlg.worker.isRunning():return
        refresh.setEnabled(False); dlg.worker=Reader(parent.ssh,COMMANDS[choice.currentText()],dlg); dlg.worker.result.connect(receive); dlg.worker.finished.connect(lambda:refresh.setEnabled(True)); dlg.worker.start()
    def filter_view():view.setPlainText('\n'.join(line for line in raw[0].splitlines() if search.text().casefold() in line.casefold()))
    def receive(value):raw[0]=value; filter_view()
    def save():
        path,_=QFileDialog.getSaveFileName(dlg,'Export displayed logs','server-logs.txt','Text (*.txt)')
        if path:
            try:
                with open(path,'w',encoding='utf-8') as f:f.write(view.toPlainText())
            except OSError as e:QMessageBox.warning(dlg,'Export failed',str(e))
    timer=QTimer(dlg); timer.timeout.connect(run)
    def cadence(value):
        timer.stop()
        if value!='Off':timer.start(int(value)*1000)
    interval.currentTextChanged.connect(cadence); search.textChanged.connect(filter_view); export.clicked.connect(save); choice.currentTextChanged.connect(run)
    refresh.clicked.connect(run); run()
    dlg.busy=lambda:bool(getattr(dlg,'worker',None) and dlg.worker.isRunning())
    dlg.finished.connect(lambda _:timer.stop())
    from .windows import open_window
    # Keep the reader alive until completion even if the viewer is hidden.
    dlg.setModal(False); dlg.show()
