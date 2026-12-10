"""Opt-in Debian 13 deployment over authenticated SSH; no remote agent."""
import base64, hashlib, re, shlex, socket, time
from pathlib import Path
from .context_help import help_button, fingerprint_text
import paramiko
from PySide6.QtCore import QSettings, QThread, Signal, QSize, Qt, QPropertyAnimation, QEasingCurve, QPoint, QTimer
from PySide6.QtGui import QMovie, QIcon
from PySide6.QtWidgets import (QCheckBox,QDialog,QVBoxLayout,QHBoxLayout,QFormLayout,QLineEdit,QSpinBox,QLabel,QPushButton,QPlainTextEdit,QProgressBar,QMessageBox,QInputDialog,QGroupBox,QFrame,QScrollArea,QWidget,QApplication,QTableWidget,QTableWidgetItem,QAbstractItemView,QHeaderView)

_package_parent = Path(__file__).resolve().parent.parent
_dockerfile = _package_parent / 'docker-sftp-server' / 'Dockerfile'
if not _dockerfile.is_file():
    _dockerfile = _package_parent.parent / 'docker-sftp-server' / 'Dockerfile'
DOCKERFILE = _dockerfile.read_text(encoding='utf-8')

def fingerprint(key):
    return 'SHA256:' + base64.b64encode(hashlib.sha256(key.asbytes()).digest()).decode().rstrip('=')

class DeployWorker(QThread):
    log=Signal(str); progress=Signal(int); result=Signal(bool,str); discovered=Signal(str); record=Signal(dict)
    def __init__(self, cfg, mode, parent=None):
        super().__init__(parent); self.cfg=cfg; self.mode=mode
    def run(self):
        c=self.cfg; ssh=None; created=False; volume=False; success=False
        try:
            if self.mode=='key':
                with socket.create_connection((c['host'],c['port']),timeout=8) as sock:
                    t=paramiko.Transport(sock)
                    try:
                        t.start_client(timeout=8); self.discovered.emit(fingerprint(t.get_remote_server_key()))
                    finally:t.close()
                self.result.emit(True,'Host fingerprint retrieved.'); return
            ssh=paramiko.SSHClient(); ssh.load_system_host_keys()
            known=Path.home()/'.ssh'/'known_hosts'
            if known.exists(): ssh.load_host_keys(str(known))
            expected=c['fingerprint']
            class Pin(paramiko.MissingHostKeyPolicy):
                def missing_host_key(self,client,hostname,key):
                    if fingerprint(key)!=expected: raise paramiko.SSHException('Host fingerprint changed or does not match.')
            ssh.set_missing_host_key_policy(Pin())
            ssh.connect(c['host'],port=c['port'],username=c['user'],password=c['password'],look_for_keys=False,allow_agent=False,timeout=10,auth_timeout=10,banner_timeout=10)
            if fingerprint(ssh.get_transport().get_remote_server_key())!=expected: raise RuntimeError('Host fingerprint mismatch')
            def run(cmd, data='', privileged=False, allow_fail=False, quiet=False):
                if privileged and not root:
                    cmd='sudo -S -p "" -- '+cmd; data=c['sudo']+'\n'+data
                ch=ssh.get_transport().open_session(timeout=15); ch.exec_command(cmd)
                if data: ch.sendall(data.encode())
                ch.shutdown_write(); output=bytearray(); deadline=time.monotonic()+1800
                while True:
                    for ready,read in [(ch.recv_ready,ch.recv),(ch.recv_stderr_ready,ch.recv_stderr)]:
                        if ready():
                            b=read(32768); output.extend(b)
                            if len(output)>262144: del output[:-262144]
                            if not quiet: self.log.emit(b.decode(errors='replace').rstrip())
                    if ch.exit_status_ready() and not ch.recv_ready() and not ch.recv_stderr_ready(): break
                    if time.monotonic()>deadline: ch.close(); raise RuntimeError('Remote command timed out; inspect server before retrying.')
                    time.sleep(.05)
                code=ch.recv_exit_status(); ch.close()
                if code and not allow_fail: raise RuntimeError('Remote command failed (exit %s). See deployment log.'%code)
                return code,output.decode(errors='replace').strip()
            root=run('id -u',quiet=True)[1]=='0'
            self.log.emit('[1/3] SSH authenticated' if self.mode=='test' else '[1/7] SSH authenticated'); self.progress.emit(33 if self.mode=='test' else 14)
            osinfo=run('cat /etc/os-release',quiet=True)[1]
            info=dict(line.split('=',1) for line in osinfo.splitlines() if '=' in line)
            distro=info.get('ID','').strip('"'); version=info.get('VERSION_ID','').strip('"')
            if not ((distro=='debian' and version in ('11','12','13')) or (distro=='ubuntu' and re.fullmatch(r'\d+\.\d+',version) and tuple(map(int,version.split('.')))>=(22,4))): raise RuntimeError('Remote Docker deployment supports Debian 11–13 and Ubuntu 22.04+ only.')
            self.log.emit(('[2/3] ' if self.mode=='test' else '[2/7] ')+distro+' '+version+' detected'); self.progress.emit(67 if self.mode=='test' else 28)
            run('true',privileged=True,quiet=True); self.log.emit('[3/3] Administrative access verified' if self.mode=='test' else '[3/7] Administrative access verified'); self.progress.emit(100 if self.mode=='test' else 42)
            if self.mode=='test': self.result.emit(True,distro+' '+version+' and administrative access verified.'); return
            name=c['name']; vol=name+'-uploads'; image='sftp-manager-debian13:1.0.0'
            if run('command -v docker',quiet=True,allow_fail=True)[0]:
                run('apt-get update',privileged=True); run('env DEBIAN_FRONTEND=noninteractive apt-get install -y docker.io',privileged=True)
            run('systemctl enable --now docker',privileged=True); run('docker info',privileged=True,quiet=True)
            if not root and run('docker info',allow_fail=True,quiet=True)[0]:
                self.log.emit('Administrative SSH account cannot access Docker without sudo.')
                if c.get('grant_docker') and c['user']!='sftpuser':
                    run('usermod -aG docker '+shlex.quote(c['user']),privileged=True); self.log.emit('Docker group membership configured. Reconnect SSH to apply it.')
            self.log.emit('[4/7] Docker ready'); self.progress.emit(57)
            if run('docker compose version',privileged=True,allow_fail=True,quiet=True)[0] and run('docker-compose version',privileged=True,allow_fail=True,quiet=True)[0]:
                run('apt-get update',privileged=True); run('env DEBIAN_FRONTEND=noninteractive apt-get install -y docker-compose',privileged=True)
            self.log.emit('[5/7] Compose ready'); self.progress.emit(71)
            if not run('docker container inspect '+name,privileged=True,allow_fail=True,quiet=True)[0] or not run('docker volume inspect '+vol,privileged=True,allow_fail=True,quiet=True)[0]: raise RuntimeError('Container or volume already exists; choose a new name. Existing data was not changed.')
            run('docker build -t '+image+' -',DOCKERFILE,privileged=True)
            run('docker volume create '+vol,privileged=True); volume=True
            run(f'docker run -d --name {name} --restart unless-stopped -p {c["sftp_port"]}:22 -v {vol}:/home/sftpuser/uploads {image}',privileged=True); created=True
            run('docker exec -i '+name+' chpasswd','sftpuser:'+c['sftp_password']+'\n',privileged=True,quiet=True)
            self.log.emit('[6/7] SFTP container started'); self.progress.emit(85)
            keytext=run('docker exec '+name+' cat /etc/ssh/ssh_host_ed25519_key.pub',privileged=True,quiet=True)[1]
            key=paramiko.Ed25519Key(data=base64.b64decode(keytext.split()[1]))
            check=paramiko.SSHClient(); check.get_host_keys().add(f'[{c["host"]}]:{c["sftp_port"]}' if c['sftp_port']!=22 else c['host'],'ssh-ed25519',key)
            try:
                check.connect(c['host'],port=c['sftp_port'],username='sftpuser',password=c['sftp_password'],look_for_keys=False,allow_agent=False,timeout=10,auth_timeout=10,banner_timeout=10)
                with check.open_sftp() as s: s.listdir('uploads')
            finally:check.close()
            self.log.emit('[7/7] SFTP login and storage verified'); self.progress.emit(100); success=True
            self.record.emit(dict(host=c['host'],ssh_port=c['port'],ssh_user=c['user'],sftp_port=c['sftp_port'],user='sftpuser',os=distro+' '+version,container=name,volume=vol,image=image,host_fingerprint=expected,container_fingerprint=fingerprint(key),stages=list(STAGES),timestamp=time.strftime('%Y-%m-%dT%H:%M:%S%z')))
            self.result.emit(True,'Deployment complete. SFTP user: sftpuser. Container fingerprint: '+fingerprint(key))
        except Exception as exc:
            if ssh and not success:
                try:
                    if created: run('docker rm -f '+name,privileged=True,quiet=True)
                    if volume: run('docker volume rm '+vol,privileged=True,quiet=True)
                except Exception:self.log.emit('Automatic cleanup incomplete; inspect Docker manually.')
            from .trusted_hosts import mismatch_text
            self.result.emit(False,mismatch_text(exc))
        finally:
            if ssh:ssh.close()

class DeployDialog(QDialog):
    def __init__(self,parent):
        super().__init__(parent); self.setWindowTitle('SFTP Manager — Deploy New Server'); self.resize(760,680); self.worker=None
        layout=QVBoxLayout(self); layout.setSpacing(10)
        header=QFrame(); header.setObjectName('deployHeader'); header.setStyleSheet('QFrame#deployHeader {background:#380083;border:2px outset #a78be0;} QFrame#deployHeader QLabel {background:transparent;color:white;}')
        h=QHBoxLayout(header); icon=QLabel(); icon.setPixmap(QIcon(str(Path(__file__).parent/'assets'/'server.png')).pixmap(40,40)); h.addWidget(icon)
        titles=QVBoxLayout(); title=QLabel('Deploy New Server'); title.setStyleSheet('font-size:19px;font-weight:bold;'); titles.addWidget(title); titles.addWidget(QLabel('Debian / Ubuntu  |  SSH → Docker → SFTP')); h.addLayout(titles,1)
        scan=QPushButton('Scan'); scan.clicked.connect(self.scan); h.addWidget(scan)
        header_help_button=QPushButton('Help'); header_help_button.clicked.connect(self.help); h.addWidget(header_help_button); layout.addWidget(header)
        self.observed=None; self.observed_endpoint=None; self.checklist=None; self.mode=None
        scroll=QScrollArea(); scroll.setWidgetResizable(True); body=QWidget(); content=QVBoxLayout(body); content.setContentsMargins(4,4,4,4); scroll.setWidget(body); layout.addWidget(scroll,3)
        self.fields={}
        def section(title):
            group=QGroupBox(title); group.setStyleSheet('QGroupBox {font-weight:bold;border:1px solid #8972b5;margin-top:12px;padding:12px 8px 5px;} QGroupBox::title {subcontrol-origin:margin;left:8px;padding:0 4px;} QLineEdit {font-weight:normal;}'); content.addWidget(group); form=QFormLayout(group); form.setSpacing(7); return form
        def field(form,key,label,default='',placeholder=''):
            w=QLineEdit(default); w.setPlaceholderText(placeholder); self.fields[key]=w
            if key=='fingerprint':
                row=QHBoxLayout(); row.addWidget(w,1); row.addWidget(help_button(self,fingerprint_text())); form.addRow(label,row)
            else:form.addRow(label,w)
            if key in ('password','sudo','sftp_password'):w.setEchoMode(QLineEdit.EchoMode.Password)
        form=section('1. SSH connection')
        field(form,'host','Host / IP',placeholder='192.168.1.105'); field(form,'user','SSH username'); field(form,'password','SSH password'); field(form,'sudo','sudo password',placeholder='Blank = SSH password')
        self.port=QSpinBox(); self.port.setRange(1,65535); self.port.setValue(22); form.addRow('SSH port',self.port)
        form=section('2. Verify server identity'); field(form,'fingerprint','Verified SHA256 fingerprint',placeholder='SHA256:…')
        note=QLabel('Retrieve the fingerprint, compare it with the server console, then paste the verified value.'); note.setWordWrap(True); form.addRow(note)
        form=section('3. Docker / SFTP configuration'); field(form,'name','Container name','sftp-server'); field(form,'sftp_password','New SFTP password (sftpuser)',placeholder='At least 12 characters')
        self.sftp_port=QSpinBox(); self.sftp_port.setRange(1024,65535); self.sftp_port.setValue(2223); form.addRow('SFTP published port',self.sftp_port)
        note=QLabel('Docker and Compose are installed if missing. A persistent volume is created; existing containers are not overwritten.'); note.setWordWrap(True); form.addRow(note)
        row=QHBoxLayout(); layout.addLayout(row); self.buttons=[]
        for title,mode in [('Retrieve fingerprint','key'),('Test connection','test'),('Deploy server','deploy')]:
            b=QPushButton(title); b.clicked.connect(lambda checked=False,m=mode:self.start(m)); row.addWidget(b); self.buttons.append(b)
            if mode=='deploy': b.setStyleSheet('QPushButton {background:#50229a;color:white;font-weight:bold;border:2px outset #a78be0;} QPushButton:hover {background:#6330ae;} QPushButton:disabled {background:#74639a;color:#ddd;}')
        self.globe=QLabel(); self.movie=QMovie(str(Path(__file__).parent/'assets'/'globe.gif'),parent=self); self.movie.setScaledSize(QSize(38,38)); self.globe.setMovie(self.movie); row.addWidget(self.globe)
        self.stage=QLabel('Deployment activity — Ready'); self.stage.setObjectName('sectionTitle'); layout.addWidget(self.stage)
        self.bar=QProgressBar(); self.bar.setRange(0,100); self.bar.setValue(0); self.bar.setStyleSheet('QProgressBar {border:1px solid #8972b5;text-align:center;} QProgressBar::chunk {background:#7950bd;}'); layout.addWidget(self.bar)
        self.logs=QPlainTextEdit(); self.logs.setReadOnly(True); self.logs.setMaximumBlockCount(3000); self.logs.setPlaceholderText('Connection and deployment output will appear here.'); self.logs.setStyleSheet('background:#0b0910;color:#e4f4e4;border:1px solid #8972b5;font-family:monospace;'); layout.addWidget(self.logs,2)
        footer=QHBoxLayout(); self.copy_button=QPushButton("Copy SHA256 Fingerprint"); self.copy_button.setEnabled(False); self.copy_button.clicked.connect(self.copy_fingerprint); footer.addWidget(self.copy_button); footer.addStretch(); self.close_button=QPushButton('Close'); self.close_button.clicked.connect(self.reject); footer.addWidget(self.close_button); layout.addLayout(footer)
        QTimer.singleShot(0,self.compatibility_advisory)
    def compatibility_advisory(self):
        prefs=QSettings('IT610','SFTP Manager')
        if prefs.value('hide_deployment_advisory',False,type=bool):return
        box=QMessageBox(self); box.setWindowTitle('Deployment Compatibility'); box.setIcon(QMessageBox.Icon.Information)
        box.setText('Automated deployment currently requires a supported Debian or Ubuntu host. Windows and macOS deployment targets are not supported. Linux containers only.')
        check=QCheckBox('Do not show this message again'); box.setCheckBox(check); box.setStandardButtons(QMessageBox.StandardButton.Ok)
        box.finished.connect(lambda _:prefs.setValue('hide_deployment_advisory',check.isChecked()))
        self.advisory=box; box.show()
    def start(self,mode):
        c={k:w.text() for k,w in self.fields.items()}; c.update(port=self.port.value(),sftp_port=self.sftp_port.value()); c['host']=c['host'].strip(); c['sudo']=c['sudo'] or c['password']; c['fingerprint']=c['fingerprint'].strip()
        if re.fullmatch(r'[A-Za-z0-9+/]{43}',c['fingerprint']): c['fingerprint']='SHA256:'+c['fingerprint']
        if not c['host'] or (mode!='key' and (not c['user'] or not c['fingerprint'].startswith('SHA256:'))): QMessageBox.warning(self,'Missing information','Enter host, username and independently verified fingerprint.'); return
        if mode=='deploy':
            if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,48}',c['name']) or len(c['sftp_password'])<12 or any(x in c['sftp_password'] for x in '\r\n\x00:') or c['port']==c['sftp_port']:
                QMessageBox.warning(self,'Invalid configuration','Use a valid container name, distinct ports and a password of at least 12 characters without colon or newline.'); return
            if QMessageBox.question(self,'Authorize deployment','Install packages and start Docker on '+c['host']+'? The SFTP port will be published on the server network interfaces.')!=QMessageBox.StandardButton.Yes:return
        if mode=='deploy' and c['user'] not in ('root','sftpuser'):
            c['grant_docker']=QMessageBox.question(self,'Optional Docker access','If the administrative account lacks Docker access, add it to the docker group? This grants effectively root-level privileges. Only approve for trusted administrators.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes
        if any('\n' in c[k] or '\r' in c[k] for k in ('sudo','password')):return
        self.mode=mode
        if mode=='deploy':
            if self.checklist: self.checklist.close()
            self.checklist=Checklist(self); self.checklist.slide_out()
        if mode=='key': self.observed=None; self.copy_button.setEnabled(False)
        self.stage.setText("Deployment activity — Working…"); self.bar.setValue(0); self.logs.clear(); self.movie.start()
        for b in self.buttons:b.setEnabled(False)
        self.close_button.setEnabled(False); self.worker=DeployWorker(c,mode,self); self.worker.log.connect(self.logs.appendPlainText); self.worker.progress.connect(self.update_progress); self.worker.discovered.connect(self.observe); self.worker.record.connect(self.save_record); self.worker.result.connect(self.on_deployment_result); self.worker.finished.connect(self.unbusy); self.worker.start()
    def on_deployment_result(self,ok,msg):
        self.stage.setText(("Connection test — " if self.mode=='test' else "Deployment activity — ") + ("Completed" if ok else "Failed"))
        self.logs.appendPlainText(('SUCCESS: ' if ok else 'ERROR: ')+msg)
        if self.mode=='deploy' and self.checklist:
            self.checklist.update_stage(7 if ok else round(self.bar.value()*7/100), failed=not ok)
        self.success_message=msg if ok and self.mode=='deploy' else None
    def unbusy(self):
        self.movie.stop(); self.close_button.setEnabled(True)
        for b in self.buttons:b.setEnabled(True)
        if getattr(self,'success_message',None):
            self.success_message=None
            QMessageBox.information(self,'Deployment complete','Server deployed and verified. Close this deployment window and use Connect in SFTP Manager with the published SFTP port, sftpuser and your new password.')
    def busy(self):
        return bool(self.worker and self.worker.isRunning())
    def help(self):
        from .help_center import show_help
        show_help(self,'Deploy New Server')
    def scan(self):
        if self.worker and self.worker.isRunning(): return
        dlg=ScanDialog(self,self.port.value())
        if getattr(self,'scan_dialog',None) and self.scan_dialog.isVisible():self.scan_dialog.raise_(); return
        self.scan_dialog=dlg
        def selected():
            host,port=dlg.selected; self.fields['host'].setText(host); self.port.setValue(port); self.fields['fingerprint'].clear()
        dlg.accepted.connect(selected); dlg.setModal(False); dlg.show()
    def observe(self,fp):
        self.observed=fp; self.observed_endpoint=(self.worker.cfg['host'],self.worker.cfg['port']); self.copy_button.setEnabled(True)
        self.logs.appendPlainText('Observed fingerprint: '+fp+'\nCompare independently before using Copy SHA256 Fingerprint.')
    def copy_fingerprint(self):
        if self.observed_endpoint!=(self.fields['host'].text().strip(),self.port.value()):
            QMessageBox.warning(self,'Host changed','Retrieve the fingerprint again.'); return
        if QMessageBox.question(self,'Verify fingerprint','Have you independently verified this fingerprint against the server console?')==QMessageBox.StandardButton.Yes:
            QApplication.clipboard().setText(self.observed); self.fields['fingerprint'].setText(self.observed)
    def update_progress(self,value):
        self.bar.setValue(value)
        if self.mode=='deploy' and self.checklist:self.checklist.update_stage(round(value*7/100))
    def save_record(self,record):
        from .records import store
        try:store(record)
        except Exception as exc:self.logs.appendPlainText('Warning: deployment record could not be saved: '+str(exc))
    def reject(self):
        if self.worker and self.worker.isRunning():return
        if self.checklist:self.checklist.slide_in()
        super().reject()
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning():event.ignore()
        else:super().closeEvent(event)


STAGES=('SSH authentication','Operating system detection','Administrative access','Install / verify Docker','Install / verify Compose','Build and start SFTP container','Verify SFTP login and storage')

class Checklist(QDialog):
    def __init__(self,parent):
        super().__init__(parent,Qt.WindowType.Tool); self.setWindowTitle('Live Deployment Activity'); self.resize(310,330); self.labels=[]
        layout=QVBoxLayout(self); title=QLabel('Deployment Checklist'); title.setObjectName('sectionTitle'); layout.addWidget(title)
        for stage in STAGES:
            label=QLabel(stage); layout.addWidget(label); self.labels.append(label)
        self.count=QLabel(); layout.addWidget(self.count); self.update_stage(0)
    def update_stage(self,n,failed=False):
        for i,label in enumerate(self.labels):
            color,mark=('#65c987','✓') if i<n else (('#ef7777','✗') if failed else ('#eac76b','◉')) if i==n else ('#a99cb8','□')
            label.setText(mark+'  '+STAGES[i]); label.setStyleSheet('color:'+color)
        self.count.setText(f'{n} of 7 stages completed')
    def slide_out(self):
        p=self.parent(); area=p.screen().availableGeometry(); end=QPoint(min(p.frameGeometry().right()+1,area.right()-self.width()),max(area.top(),min(p.y(),area.bottom()-self.height()))); end.setX(max(area.left(),end.x())); self.move(end-QPoint(120,0)); self.show(); self.animate(end)
    def animate(self,end):
        self.animation=QPropertyAnimation(self,b'pos',self); self.animation.setDuration(450); self.animation.setStartValue(self.pos()); self.animation.setEndValue(end); self.animation.setEasingCurve(QEasingCurve.Type.OutCubic); self.animation.start()
    def slide_in(self):
        self.animate(self.pos()-QPoint(120,0)); self.animation.finished.connect(self.hide)

class ScanDialog(QDialog):
    def __init__(self,parent,port):
        super().__init__(parent); self.setWindowTitle('Scan for SSH hosts'); self.resize(600,420); self.worker=None; self.selected=None
        layout=QVBoxLayout(self); layout.addWidget(QLabel('Scan only authorized local networks (IPv4).')); self.port=QSpinBox(); self.port.setRange(1,65535); self.port.setValue(port); layout.addWidget(self.port)
        self.range=QLineEdit(); self.range.setPlaceholderText("Authorized CIDR (blank = detected subnet)"); layout.addWidget(self.range)
        self.scan_button=QPushButton('Scan Network'); self.scan_button.clicked.connect(self.start); layout.addWidget(self.scan_button)
        self.table=QTableWidget(0,4); self.table.setHorizontalHeaderLabels(['Device name','IP address','SSH port','Status']); self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch); layout.addWidget(self.table)
        self.status=QLabel('Ready'); layout.addWidget(self.status); use=QPushButton('Use Selected'); use.clicked.connect(self.choose); layout.addWidget(use); cancel=QPushButton('Cancel scan / Close'); cancel.clicked.connect(self.reject); layout.addWidget(cancel)
    def start(self):
        from .app import SSHDiscoveryWorker
        if self.worker and self.worker.isRunning():return
        self.table.setRowCount(0); self.scan_button.setEnabled(False); self.status.setText('Scanning…'); self.worker=SSHDiscoveryWorker(self.port.value(),self,self.range.text()); self.worker.found.connect(self.add); self.worker.completed.connect(self.status.setText); self.worker.finished.connect(lambda:self.scan_button.setEnabled(True)); self.worker.start()
    def add(self,*values):
        row=self.table.rowCount(); self.table.insertRow(row)
        for i,v in enumerate(values):self.table.setItem(row,i,QTableWidgetItem(str(v)))
    def choose(self):
        row=self.table.currentRow()
        if row<0:return
        self.selected=(self.table.item(row,1).text(),int(self.table.item(row,2).text())); self.finish_scan(); self.accept()
    def finish_scan(self):
        if self.worker and self.worker.isRunning():self.worker.stop(); self.worker.wait()
    def reject(self):
        self.finish_scan(); super().reject()
