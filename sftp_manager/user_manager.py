"""Explicitly authorized Linux host account management, no password persistence."""
import shlex,re
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import *
class UserManager(QWidget):
    def __init__(self,main):
        super().__init__();self.main=main;self.device=None;self.admin=False;self.signature=None
        l=QVBoxLayout(self);title=QLabel('  User Management');title.setObjectName('sectionTitle');l.addWidget(title);self.note=QLabel('Not connected');l.addWidget(self.note)
        self.devices=QComboBox();l.addWidget(self.devices);self.devices.currentIndexChanged.connect(self.load)
        bar=QHBoxLayout();self.actions=[]
        for name in ('New User','Edit User','Remove User','Reset Password','Lock','Unlock','Manage Groups','Refresh'):
            b=QPushButton(name);bar.addWidget(b);b.clicked.connect(lambda _,n=name:self.action(n));self.actions.append(b)
        l.addLayout(bar);self.system=QCheckBox('Show system accounts');self.system.toggled.connect(self.load);l.addWidget(self.system)
        self.tabs=QTabWidget();l.addWidget(self.tabs,1);self.tables=[]
        for name,headers in [('Users',['Username','UID','GID','Full name','Home','Shell']),('Groups',['Group','GID','Members']),('Active Sessions',['Session']),('Activity',['Event'])]:
            t=QTableWidget(0,len(headers));t.setHorizontalHeaderLabels(headers);t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);t.horizontalHeader().setStretchLastSection(True);self.tabs.addTab(t,name);self.tables.append(t)
        self.status=QLabel('Read-only until privileges verified');l.addWidget(self.status);self.timer=QTimer(self);self.timer.timeout.connect(self.refresh_devices);self.timer.start(2000)
    def refresh_devices(self):
        ds=self.main.connected_devices();sig=tuple((id(d),d.connected_host,id(d.ssh)) for d in ds)
        if sig==self.signature:return
        self.signature=sig;old=self.device;self.devices.blockSignals(True);self.devices.clear()
        for d in ds:self.devices.addItem(d.device_display_name(),d)
        self.devices.setCurrentIndex(ds.index(old) if old in ds else 0);self.devices.blockSignals(False);self.load()
    def cmd(self,command,secret=None):
        a,b,c=self.device.ssh.exec_command(command,timeout=8)
        if secret is not None:a.write(secret);a.flush()
        a.channel.shutdown_write();out=b.read().decode(errors='replace');err=c.read().decode(errors='replace');rc=b.channel.recv_exit_status()
        if rc:raise RuntimeError(err.strip() or 'Command denied or failed')
        return out
    def fill(self,t,rows):
        t.setRowCount(len(rows))
        for i,row in enumerate(rows):
            for j,v in enumerate(row):t.setItem(i,j,QTableWidgetItem(str(v)))
    def load(self,*_):
        self.device=self.devices.currentData();self.admin=False
        for t in self.tables[:3]:t.setRowCount(0)
        try:
            if not self.device:raise RuntimeError('No connected device')
            if self.cmd('uname -s').strip()!='Linux':raise RuntimeError('Host account administration is supported on Linux only')
            users=[x.split(':') for x in self.cmd('getent passwd').splitlines()];self.fill(self.tables[0],[[u[0],u[2],u[3],u[4],u[5],u[6]] for u in users if len(u)==7 and (self.system.isChecked() or 1000<=int(u[2])<65534)])
            self.fill(self.tables[1],[[g[0],g[2],g[3]] for g in (x.split(':') for x in self.cmd('getent group').splitlines()) if len(g)==4]);self.fill(self.tables[2],[[x] for x in self.cmd('who').splitlines()]);self.admin=self.cmd('sudo -n id -u').strip()=='0';self.status.setText('Administrative access verified' if self.admin else 'Read only')
        except Exception as e:self.status.setText('Read only: '+str(e))
        for b in self.actions[:-1]:b.setEnabled(self.admin)
    def action(self,name):
        if name=='Refresh':return self.load()
        if not self.admin or not self.device:return
        t=self.tables[0];r=t.currentRow();user=t.item(r,0).text() if r>=0 else '';uid=int(t.item(r,1).text()) if r>=0 else 0
        if name=='New User':
            user,ok=QInputDialog.getText(self,name,'New username:');
            if not ok:return
        elif not user or uid<1000 or user==self.device.connected_user or user=='nobody':return QMessageBox.warning(self,name,'Select a non-system account other than the connected account.')
        if not re.fullmatch(r'[a-z_][a-z0-9_-]{0,31}',user):return
        q=shlex.quote(user);secret=None
        if name=='New User':cmd='useradd -m -- '+q
        elif name=='Remove User':cmd='userdel -- '+q
        elif name=='Lock':cmd='usermod -L -- '+q
        elif name=='Unlock':cmd='usermod -U -- '+q
        elif name=='Reset Password':
            pw,ok=QInputDialog.getText(self,name,'New password:',QLineEdit.EchoMode.Password)
            if not ok or not pw or any(c in pw for c in '\r\n:'):return
            cmd='chpasswd';secret=user+':'+pw+'\n'
        elif name=='Edit User':
            value,ok=QInputDialog.getText(self,name,'Full name:');
            if not ok or any(c in value for c in ':\r\n'):return
            cmd='usermod -c '+shlex.quote(value)+' -- '+q
        else:
            value,ok=QInputDialog.getText(self,name,'Group to add (existing group):');
            if not ok or not re.fullmatch(r'[a-z_][a-z0-9_-]*',value):return
            cmd='usermod -aG '+shlex.quote(value)+' -- '+q
        if QMessageBox.question(self,name,f'{self.device.connected_host}: {name} {user}? Group changes may grant root privileges. Password locking does not disable SSH keys.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        try:self.cmd('sudo -n '+cmd,secret);self.main.record_event(name+' '+user+' on '+self.device.connected_host);self.fill(self.tables[3],[[name+' '+user+' succeeded']]);self.load()
        except Exception as e:QMessageBox.warning(self,name,str(e))
