"""Manual verified directory snapshots; no overwrite, no symlink traversal."""
import hashlib, os, posixpath, stat, json, uuid
from pathlib import Path
from PySide6.QtCore import QThread,Signal,QTimer,QSettings,Qt
from PySide6.QtWidgets import *

def digest(f):
    h=hashlib.sha256()
    for block in iter(lambda:f.read(262144),b''):h.update(block)
    return h.hexdigest()

class Job(QThread):
    result=Signal(str)
    def __init__(self,ssh,remote,local,restore,parent):
        super().__init__(parent);self.ssh=ssh;self.remote=remote;self.local=Path(local);self.restore=restore
    def run(self):
        s=None; context='Opening remote SFTP session'
        try:
            s=self.ssh.open_sftp();s.get_channel().settimeout(30)
            if self.restore:
                manifest=json.loads((self.local/'manifest.json').read_text());data=self.local/'data'
                for rel,h in manifest['files'].items():
                    p=data/rel
                    if not p.resolve().is_relative_to(data.resolve()) or p.is_symlink():raise ValueError('Unsafe backup path')
                    with p.open('rb') as f:
                        if digest(f)!=h:raise ValueError('Checksum mismatch: '+rel)
                s.mkdir(self.remote)
                for rel in manifest['dirs']:
                    if rel.startswith('/') or '..' in rel.split('/') or '\\' in rel:raise ValueError('Unsafe directory')
                    s.mkdir(posixpath.join(self.remote,rel))
                for rel,h in manifest['files'].items():
                    target=posixpath.join(self.remote,rel)
                    with (data/rel).open('rb') as a,s.open(target,'wx') as b:
                        for block in iter(lambda:a.read(262144),b''):b.write(block)
                    with s.open(target,'rb') as f:
                        if digest(f)!=h:raise IOError('Restore verification failed: '+rel)
                self.result.emit('Restore verified: '+self.remote)
            else:
                context='Checking remote source '+self.remote
                if not stat.S_ISDIR(s.lstat(self.remote).st_mode):raise ValueError('Source must be a directory')
                s.listdir_attr(self.remote)
                context='Creating local destination '+str(self.local)
                self.local.mkdir();data=self.local/'data';data.mkdir();manifest={'files':{},'dirs':[],'source':self.remote}
                def walk(remote,rel):
                    nonlocal context
                    context='Listing remote directory '+remote
                    for e in s.listdir_attr(remote):
                        name=e.filename
                        if name in ('.','..') or '/' in name or '\\' in name:raise ValueError('Unsafe entry')
                        r=posixpath.join(rel,name);src=posixpath.join(remote,name);dst=data/r
                        context='Copying '+src+' to '+str(dst)
                        if stat.S_ISDIR(e.st_mode):dst.mkdir();manifest['dirs'].append(r);walk(src,r)
                        elif stat.S_ISREG(e.st_mode):
                            h=hashlib.sha256()
                            with s.open(src,'rb') as a,dst.open('xb') as b:
                                for block in iter(lambda:a.read(262144),b''):h.update(block);b.write(block)
                            with dst.open('rb') as f:
                                if digest(f)!=h.hexdigest():raise IOError('Verification failed: '+r)
                            manifest['files'][r]=h.hexdigest()
                        else:raise ValueError('Unsupported entry: '+src)
                if not stat.S_ISDIR(s.lstat(self.remote).st_mode):raise ValueError('Source must be a directory')
                walk(self.remote,'');(self.local/'manifest.json').write_text(json.dumps(manifest,indent=2));self.result.emit('Backup verified: '+str(self.local))
        except Exception as e:self.result.emit('FAILED — '+context+': '+str(e)+' (partial output may remain)')
        finally:
            if s:s.close()

class BackupManager(QWidget):
    def __init__(self,main):
        super().__init__();self.main=main;self.job=None;self.signature=None;self.settings=QSettings('SFTP Manager','Backup History');self.history=json.loads(self.settings.value('records','[]'));l=QVBoxLayout(self)
        title=QLabel('  Backup Manager');title.setObjectName('sectionTitle');l.addWidget(title);l.addWidget(QLabel('Create, verify and restore directory backups.'))
        bar=QHBoxLayout();l.addLayout(bar)
        for name,action in [('New Backup',lambda:self.start(False)),('Restore Backup',lambda:self.start(True)),('Verify Backup',self.verify),('Refresh',self.refresh_devices)]:
            b=QPushButton(name);b.clicked.connect(action);bar.addWidget(b)
        self.summary=QLabel();l.addWidget(self.summary);header=QLabel('  Connected Devices');header.setObjectName('sectionTitle');l.addWidget(header)
        self.devices=QListWidget();self.devices.setMaximumHeight(100);self.devices.setStyleSheet("QListWidget::item:selected {background:#59309b;color:white;} QListWidget::item {padding:5px;}");l.addWidget(self.devices);self.ds=[];self.selected=QLabel();l.addWidget(self.selected);self.devices.currentRowChanged.connect(self.selection_changed)
        header=QLabel('  Backup History');header.setObjectName('sectionTitle');l.addWidget(header)
        self.table=QTableWidget(0,4);self.table.setHorizontalHeaderLabels(['Time','Device','Location','Result']);self.table.horizontalHeader().setStretchLastSection(True);self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);l.addWidget(self.table,1)
        self.progress=QProgressBar();self.progress.setRange(0,1);self.progress.setValue(0);l.addWidget(self.progress);self.log=QPlainTextEdit();self.log.setReadOnly(True);self.log.setMaximumHeight(120);l.addWidget(self.log)
        self.timer=QTimer(self);self.timer.timeout.connect(self.refresh_devices);self.timer.start(1000);self.render()
    def render(self):
        self.summary.setText(f'TOTAL OPERATIONS: {len(self.history)}    |    VERIFIED: {sum("verified" in r[3] for r in self.history)}')
        self.table.setRowCount(len(self.history))
        for i,row in enumerate(reversed(self.history)):
            for j,v in enumerate(row):self.table.setItem(i,j,QTableWidgetItem(v))
    def refresh_devices(self):
        ds=self.main.connected_devices();sig=tuple((id(d),d.connected_host,id(d.ssh)) for d in ds)
        if sig==self.signature:return
        old=self.ds[self.devices.currentRow()] if 0<=self.devices.currentRow()<len(self.ds) else None;self.signature=sig;self.ds=ds;self.devices.blockSignals(True);self.devices.clear()
        for d in ds:self.devices.addItem(d.device_display_name()+' — ONLINE')
        if ds:self.devices.setCurrentRow(ds.index(old) if old in ds else (0 if len(ds)==1 else -1))
        self.devices.blockSignals(False);self.selection_changed(self.devices.currentRow())
    def selection_changed(self,i):
        self.selected.setText("Selected device: "+self.ds[i].device_display_name() if 0<=i<len(self.ds) else "No device selected")
    def verify(self):
        local=QFileDialog.getExistingDirectory(self,'Select local backup folder')
        if not local:return
        try:
            root=Path(local)/'data';m=json.loads((Path(local)/'manifest.json').read_text())
            for rel,h in m['files'].items():
                p=root/rel
                if not p.resolve().is_relative_to(root.resolve()) or p.is_symlink():raise ValueError('Unsafe path')
                with p.open('rb') as f:
                    if digest(f)!=h:raise ValueError('Checksum mismatch: '+rel)
            self.log.appendPlainText('Backup verified: '+local)
        except Exception as e:QMessageBox.warning(self,'Verification failed',str(e))
    def start(self,restore):
        if self.job and self.job.isRunning():return
        i=self.devices.currentRow(); chosen=self.ds[i] if 0<=i<len(self.ds) else None; self.refresh_devices(); i=next((n for n,d in enumerate(self.ds) if d is chosen),-1) if chosen else (0 if len(self.ds)==1 else -1)
        if i<0:return QMessageBox.information(self,'Backup','Connect a server first.')
        d=self.ds[i];ssh=d.ssh;endpoint=d.connected_host;remote,ok=QInputDialog.getText(self,'Backup','New remote restore directory' if restore else 'Remote source directory',text='' if restore else d.remote_path)
        if not ok or not remote:return
        local=QFileDialog.getExistingDirectory(self,'Select backup folder' if restore else 'Select local backup parent')
        if not local:return
        if not restore:local=str(Path(local)/('SFTP-backup-'+uuid.uuid4().hex[:12]))
        if QMessageBox.question(self,'Confirm backup operation',f'Device: {endpoint}\nRemote: {remote}\nLocal: {local}')!=QMessageBox.StandardButton.Yes:return
        if d.ssh is not ssh or not ssh.get_transport() or not ssh.get_transport().is_active():return QMessageBox.warning(self,'Connection changed','Select the device again.')
        self.job=Job(ssh,remote,local,restore,self);self.progress.setRange(0,0);self.log.appendPlainText('Working: '+remote)
        def done(result):
            import datetime
            self.progress.setRange(0,1);self.progress.setValue(int(not result.startswith('FAILED')));self.log.appendPlainText(result);self.history.append([datetime.datetime.now().isoformat(timespec='seconds'),endpoint,local,result]);self.settings.setValue('records',json.dumps(self.history));self.render();self.main.record_event(result)
        self.job.result.connect(done);self.job.start()
