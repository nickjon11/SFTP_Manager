import json, socket, uuid, re, shlex
from .context_help import help_button
from .help_center import show_help
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtCore import QThread, Signal, QTimer, Qt, QPoint, QLine
from PySide6.QtWidgets import (QAbstractItemView,QWidget,QVBoxLayout,QHBoxLayout,QTreeWidget,QTreeWidgetItem,QPushButton,QLabel,QDialog,QFormLayout,QLineEdit,QSpinBox,QDialogButtonBox,QMessageBox,QFileDialog,QCheckBox,QInputDialog,QSplitter,QTabWidget,QSizePolicy,QPlainTextEdit,QMenu,QGroupBox,QGridLayout,QHeaderView)

from PySide6.QtGui import QPainter, QPen, QColor

class GridTree(QTreeWidget):
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.fit_columns()
    def fit_columns(self):
        if getattr(self,'_fitting',False) or self.header().count()!=3:return
        self._fitting=True
        try:
            w=self.viewport().width(); mins=[110,95,85]
            sizes=[self.columnWidth(i) for i in range(3)]
            extra=max(0,w-sum(mins)); weights=[max(1,s-m) for s,m in zip(sizes,mins)]
            widths=[m+int(extra*v/sum(weights)) for m,v in zip(mins,weights)]
            widths[-1]+=max(0,w-sum(widths))
            for i,v in enumerate(widths):self.setColumnWidth(i,v)
        finally:self._fitting=False

    def paintEvent(self,event):
        super().paintEvent(event)
        painter=QPainter(self.viewport()); painter.setPen(QPen(QColor('#67517f' if getattr(self.window(),'dark',False) else '#9995a5'),1))
        header=self.header(); height=self.viewport().height(); width=self.viewport().width()
        for col in range(header.count()):
            x=header.sectionViewportPosition(col)+header.sectionSize(col)-1
            painter.drawLine(x,0,x,height)
        item=self.itemAt(QPoint(0,0)); bottom=0; step=22
        while item:
            rect=self.visualItemRect(item)
            if rect.top()>height:break
            bottom=rect.bottom(); step=max(18,rect.height()); painter.drawLine(0,bottom,width,bottom)
            item=self.itemBelow(item)
        for y in range(bottom+step,height,step):painter.drawLine(0,y,width,y)
        painter.end()

class Reachability(QThread):
    result=Signal(object)
    def __init__(self, profiles,parent):
        super().__init__(parent); self.profiles=profiles
    def run(self):
        def probe(p):
            try:
                with socket.create_connection((p['host'],(p['ssh_port'] if p.get('ssh_user') else p['sftp_port'])),timeout=1.5) as s:
                    s.settimeout(1.5); banner=s.recv(256)
                    return p['id'], banner.startswith(b'SSH-')
            except OSError:return p['id'],False
        with ThreadPoolExecutor(max_workers=8) as pool: self.result.emit(dict(pool.map(probe,self.profiles)))

class ServerManager(QWidget):
    def __init__(self, main):
        super().__init__(); self.main=main; self.worker=None; self.states={}; self.toasts=[]; self.active_id=None; self.failed_checks=0; self.last_checked="Not checked"; self.filter_state=None; self.groups=main.preferences.value("server_groups",[],type=list)
        try:self.profiles=json.loads(main.preferences.value('server_profiles','[]'))
        except (ValueError,TypeError):self.profiles=[]
        l=QVBoxLayout(self); title=QLabel('  Server Manager'); title.setObjectName('sectionTitle'); l.addWidget(title)
        l.addWidget(QLabel('Saved SSH and SFTP connections • passwords are never saved.'))
        summary=QHBoxLayout(); l.addLayout(summary); self.cards={}
        for name in ('Saved Servers','Reachable','Unavailable','Connected','Last Checked','Auto-Save'):
            b=QPushButton(name); b.setMinimumHeight(48); summary.addWidget(b); self.cards[name]=b
            b.clicked.connect(lambda _,n=name:self.set_filter(n))
        bar=QHBoxLayout(); l.addLayout(bar)
        for name,fn in [('Add Server',self.edit),('New Group',self.new_group),('Edit',lambda:self.edit(self.selected())),('Remove',self.remove),('Import',self.import_profiles),('Export',self.export_profiles),('Refresh',self.refresh),('Help',lambda:show_help(self.main,'Server Manager'))]:
            b=QPushButton(name); b.clicked.connect(lambda _,f=fn:f()); b.setSizePolicy(QSizePolicy.Policy.Fixed,QSizePolicy.Policy.Fixed); bar.addWidget(b)
        bar.addStretch(); self.search=QLineEdit(); self.search.setPlaceholderText('Search servers (name, host or group)'); bar.addWidget(self.search); self.search.textChanged.connect(self.render)
        
        split=QSplitter(); l.addWidget(split,1)
        self.tree=GridTree(); self.tree.setObjectName("savedServerGrid"); self.tree.setHeaderLabels(['Saved servers / groups','IP Address','Status']); self.tree.setColumnWidth(0,210); self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu); self.tree.customContextMenuRequested.connect(self.context_menu); split.addWidget(self.tree)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection); self.tree.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); self.tree.setAlternatingRowColors(True); self.tree.setSortingEnabled(True); self.tree.sortItems(0,Qt.SortOrder.AscendingOrder)
        self.tree.header().setSectionResizeMode(QHeaderView.ResizeMode.Interactive); self.tree.header().setStretchLastSection(False); self.tree.setMinimumWidth(310); self.tree.header().setMinimumSectionSize(85)
        for col,default in enumerate((210,110,110)):self.tree.setColumnWidth(col,int(main.preferences.value('server_column_'+str(col),default)))
        self.tree.header().sectionResized.connect(lambda col,old,new:main.preferences.setValue('server_column_'+str(col),new))
        self.tree.header().sectionResized.connect(lambda *_:self.tree.fit_columns()); right=QWidget(); rl=QVBoxLayout(right); split.addWidget(right); split.setSizes([300,650])
        self.details=QLabel('Select a saved server.'); self.details.setWordWrap(True); self.details.setTextFormat(Qt.TextFormat.PlainText); rl.addWidget(self.details)
        actions=QHBoxLayout(); rl.addLayout(actions)
        for name,mode in [('Connect SFTP','sftp'),('SSH Console','ssh'),('Manage Docker','docker'),('Device Information','info')]:
            b=QPushButton(name); b.clicked.connect(lambda _,m=mode:self.connect(m)); actions.addWidget(b)
        actions.addStretch()
        self.tabs=QTabWidget(); self.fields={}; rl.addWidget(self.tabs,1)
        for name in ['Overview','Connection','Hardware','Services','History','Notes']:
            w=QPlainTextEdit(); w.setReadOnly(name!='Notes'); self.fields[name]=w
            if name in ('Notes','Services'):
                panel=QWidget(); layout=QVBoxLayout(panel); buttons=QHBoxLayout(); layout.addLayout(buttons)
                controls= [('Save Notes',self.save_notes),('Revert',self.revert_notes)] if name=='Notes' else [('Refresh',self.refresh_services),('Add Custom Service',self.add_service),('Remove Custom Service',self.remove_service),('View Logs',self.service_logs),('Help',lambda:show_help(self.main,'Services'))]
                for label,fn in controls:
                    b=QPushButton(label); b.clicked.connect(fn); buttons.addWidget(b)
                buttons.addStretch(); layout.addWidget(w); self.tabs.addTab(panel,name)
            else:self.tabs.addTab(w,name)
        self.note_drafts={}; self.note_id=None; self.fields['Notes'].textChanged.connect(self.track_notes)
        self.autosave=QCheckBox('Automatically save successfully connected servers'); self.autosave.setChecked(main.preferences.value('server_autosave',True,type=bool)); self.autosave.toggled.connect(self.toggle_autosave); l.addWidget(self.autosave)
        self.notify=QCheckBox('Notify when saved servers become reachable'); self.notify.setChecked(main.preferences.value('server_notifications',True,type=bool)); self.notify.toggled.connect(lambda v:main.preferences.setValue('server_notifications',v)); l.addWidget(self.notify)
        self.timer=QTimer(self); self.timer.timeout.connect(self.refresh); self.timer.start(int(main.preferences.value("reachability_interval","30"))*1000)
        self.tree.itemSelectionChanged.connect(self.describe); self.tree.itemDoubleClicked.connect(lambda *_:self.connect('sftp')); self.render(); QTimer.singleShot(1000,self.refresh)
    def selected(self):
        item=self.tree.currentItem(); key=item.data(0,Qt.ItemDataRole.UserRole) if item else None
        return next((p for p in self.profiles if p['id']==key),None)
    def save(self):self.main.preferences.setValue('server_profiles',json.dumps(self.profiles)); self.render()
    def render(self,*_):
        old=self.selected(); self.tree.clear(); self.update_cards(); groups={g:QTreeWidgetItem(self.tree,[g]) for g in self.groups}
        for p in self.profiles:
            if self.search.text().casefold() not in ' '.join(str(p.get(k,'')) for k in ('name','host','group')).casefold():continue
            if self.filter_state and self.status_of(p)!=self.filter_state and not (self.filter_state=='Reachable' and self.status_of(p)=='Connected'):continue
            g=p['group']; parent=groups.get(g)
            if parent is None:parent=QTreeWidgetItem(self.tree,[g]); groups[g]=parent
            state=self.states.get(p['id']); item=QTreeWidgetItem(parent,[p['name'],p['host'],self.status_of(p)]); item.setData(0,Qt.ItemDataRole.UserRole,p['id']); parent.setExpanded(True); item.setForeground(2,QColor({'Connected':'#268b48','Reachable':'#a78020','Unavailable':'#b94c4c'}.get(self.status_of(p),'#888888')))
            if old and old['id']==p['id']:self.tree.setCurrentItem(item)
        if not self.profiles:self.tree.addTopLevelItem(QTreeWidgetItem(['No saved servers — connect or add one']))
        self.describe()
    def new_group(self):
        name,ok=QInputDialog.getText(self,'New Group','Group name:')
        if ok and name.strip() and name.strip() not in self.groups:
            self.groups.append(name.strip()); self.main.preferences.setValue('server_groups',self.groups); self.render()
    def describe(self):
        p=self.selected()
        self.details.setText(f"{p['name']} — {p['host']}\nSSH: {p['ssh_user']} / {p['ssh_port']}    SFTP: {p['sftp_user']} / {p['sftp_port']}" if p else 'Connect to a server to automatically register it, or use Add Server / Import.')
        self.note_id=None
        for w in self.fields.values():w.clear()
        self.fields['Notes'].setReadOnly(not bool(p))
        if p:
            info=p.get('device_info','Not retrieved. Authenticate using Device Information.')
            self.fields['Overview'].setPlainText('Last Updated: '+p.get('info_updated','Unknown' if p.get('device_info') else 'Never')+'\nSSH: '+self.ssh_status(p)+'\n'+('Cached information\n' if self.states.get(p['id']) is False else '')+self.details.text()+'\nStatus: '+self.status_of(p)+'\nLast connected: '+p.get('last_connected','Never')+'\n\n'+str(info))
            self.fields['Hardware'].setPlainText(str(info))
            self.fields['Connection'].setPlainText(self.details.text())
            self.fields['Services'].setPlainText('Last Updated: '+p.get('services_updated','Never')+'\nSSH: '+self.ssh_status(p)+'\n\n'+p.get('services_info','Select Refresh to retrieve service status through SSH.'))
            self.fields['Notes'].setPlainText(self.note_drafts.get(p['id'],p['notes'])); self.note_id=p['id']; self.fields['History'].setPlainText('\n'.join(p.get('history',[])))
    def track_notes(self):
        if self.note_id:self.note_drafts[self.note_id]=self.fields['Notes'].toPlainText()
    def save_notes(self):
        p=self.selected()
        if p:
            p['notes']=self.fields['Notes'].toPlainText(); self.note_drafts.pop(p['id'],None); self.save()
    def revert_notes(self):
        p=self.selected()
        if p:self.note_drafts.pop(p['id'],None); self.describe()
    def service_client(self,p):
        client=self.main.ssh
        if client and self.main.connected_host==f"{p['host']}:{p['ssh_port']}" and self.main.connected_user==p['ssh_user'] and client.get_transport() and client.get_transport().is_active():return client
        QMessageBox.information(self,'Services','Open SSH Console for this device first using its administrative account, then return here.'); return None
    def add_service(self):
        p=self.selected()
        if not p:return
        name,ok=QInputDialog.getText(self,'Custom service','Systemd unit name (example: myapp.service):')
        if not ok:return
        name=name.strip()
        if not name.endswith('.service'):name+='.service'
        if not re.fullmatch(r'[A-Za-z0-9_@.:-]+\.service',name) or name.startswith('-'):
            QMessageBox.warning(self,'Custom service','Invalid service name.'); return
        items=p.setdefault('custom_services',[])
        if name not in items:items.append(name); self.save()
    def remove_service(self):
        p=self.selected()
        if not p or not p.get('custom_services'):return
        name,ok=QInputDialog.getItem(self,'Remove custom service','Service:',p['custom_services'],0,False)
        if ok:p['custom_services'].remove(name); self.save()
    def refresh_services(self):
        p=self.selected()
        if not p:return
        client=self.service_client(p)
        if not client:return
        try:
            _,out,err=client.exec_command('systemctl list-unit-files --type=service --no-legend --no-pager; systemctl list-units --type=service --all --no-legend --no-pager',timeout=10)
            raw=out.read(250000).decode('utf8','replace')
            if out.channel.recv_exit_status()!=0:raise RuntimeError(err.read(4000).decode('utf8','replace'))
            groups={'Firewall':r'^(ufw|firewalld|nftables|iptables)(?:[.@-]|$)','Web Servers':r'^(apache2|httpd|nginx|caddy|lighttpd)(?:[.@-]|$)','Database Servers':r'^(postgresql|mysql|mysqld|mariadb|mongod|mongodb|redis)(?:[.@-]|$)'}
            units={}; states={}
            for line in raw.splitlines():
                parts=line.lstrip('● ').split()
                if len(parts)>=2 and parts[0].endswith('.service'):
                    units[parts[0]]=True
                    if len(parts)>=4 and parts[1] in ('loaded','not-found','masked','error'):states[parts[0]]=parts[2]+' / '+parts[3]
            lines=[]
            for group,pattern in groups.items():
                lines.append(group); found=[u for u in sorted(units) if re.match(pattern,u)]; lines.extend([u+' — '+states.get(u,'Not active / unknown') for u in found] or ['No matching service units detected.']); lines.append('')
            lines.append('Custom Services'); lines.extend([u+' — '+states.get(u,'Not active / unknown') for u in p.get('custom_services',[])] or ['No custom services configured.'])
            lines.append('\nFirewall unit status does not verify effective firewall rules. Docker containers are managed separately.')
            p['services_info']='\n'.join(lines); p['services_updated']=datetime.now().isoformat(sep=' ',timespec='seconds'); self.save()
        except Exception as exc:QMessageBox.warning(self,'Services',str(exc))
    def service_logs(self):
        p=self.selected()
        if not p:return
        client=self.service_client(p)
        if not client:return
        name,ok=QInputDialog.getText(self,'Service logs','Systemd service unit:')
        if not ok or not re.fullmatch(r'[A-Za-z0-9_@.:-]+\.service',name) or name.startswith('-'):return
        try:
            _,out,err=client.exec_command('journalctl --no-pager -n 100 -u '+shlex.quote(name),timeout=10)
            text=out.read(64000).decode('utf8','replace'); errors=err.read(4000).decode('utf8','replace'); d=QDialog(self); d.setWindowTitle(name+' — Logs'); d.resize(650,420); layout=QVBoxLayout(d); w=QPlainTextEdit(text+'\n'+errors); w.setReadOnly(True); layout.addWidget(w); d.exec()
        except Exception as exc:QMessageBox.warning(self,'Service logs',str(exc))
    def ssh_status(self,p):
        state=self.states.get(p['id']); return 'Reachable' if state is True else 'Unreachable' if state is False else 'Unknown'
    def cache_device(self,host,port,info):
        for p in self.profiles:
            if p['host']==host and p['ssh_port']==port:
                p['device_info']=info; p['info_updated']=datetime.now().isoformat(sep=' ',timespec='seconds')
                if not p.get('custom_name') and p['name']==p['host'] and info.splitlines():p['name']=info.splitlines()[0]
        self.save()
    def edit(self,p=None):
        p=p or {}; d=QDialog(self); d.setWindowTitle('Server connection profile'); d.setMinimumSize(360,340); d.resize(360,350); f=QFormLayout(d); fields={}
        for key,label,default in [('name','Name',''),('group','Group','Home Lab'),('host','Host / IP',''),('ssh_user','SSH administrator',''),('sftp_user','SFTP username',''),('ssh_port','SSH port',22),('sftp_port','SFTP port',2223),('notes','Notes','')]:
            if key.endswith('_port'):w=QSpinBox(); w.setRange(1,65535); w.setValue(p.get(key,default))
            else:w=QLineEdit(str(p.get(key,default)))
            fields[key]=w; row=QHBoxLayout(); row.addWidget(w); row.addWidget(help_button(d, {'name':'Custom display name; independent of hostname.','ssh_user':'Account authorized for shell commands and Docker administration.','ssh_port':'Host SSH service port, normally 22.','sftp_user':'Account for file transfers.','sftp_port':'File transfer endpoint; Docker may publish port 2223.'}.get(key,label))); f.addRow(label,row)
        b=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel); f.addRow(b); b.accepted.connect(d.accept); b.rejected.connect(d.reject)
        if not d.exec():return
        v={k:w.value() if isinstance(w,QSpinBox) else w.text().strip() for k,w in fields.items()}
        if not v['host'] or not v['name']:QMessageBox.warning(self,'Profile','Name and host are required.');return
        v.update({k:p[k] for k in ('custom_services','services_info','services_updated') if k in p}); v['custom_name']=p.get('custom_name',False) or v['name']!=p.get('name',v['host']); v['info_updated']=p.get('info_updated','Unknown' if p.get('device_info') else 'Never'); v['history']=p.get('history',[]); v['last_connected']=p.get('last_connected','Never'); v['device_info']=p.get('device_info',''); v['group']=v['group'] or 'Ungrouped'; v['id']=p.get('id',uuid.uuid4().hex); self.profiles=[x for x in self.profiles if x['id']!=v['id']]+[v]; self.states.pop(v['id'],None); self.save(); self.refresh()
    def remove(self):
        p=self.selected()
        if p and QMessageBox.question(self,'Remove profile','Remove saved profile only?')==QMessageBox.StandardButton.Yes:self.profiles.remove(p); self.save()
    def export_profiles(self):
        chosen=self.selected(); items=self.profiles
        if chosen:
            answer=QMessageBox.question(self,'Export profiles','Export only the selected server? Choose No for all servers.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No|QMessageBox.StandardButton.Cancel)
            if answer==QMessageBox.StandardButton.Cancel:return
            if answer==QMessageBox.StandardButton.Yes:items=[chosen]
        path,_=QFileDialog.getSaveFileName(self,'Export profiles','servers.json','JSON (*.json)')
        if path:
            try:
                with open(path,'w',encoding='utf8') as f:json.dump(items,f,indent=2)
            except OSError as e:QMessageBox.warning(self,'Export',str(e))
    def import_profiles(self):
        path,_=QFileDialog.getOpenFileName(self,'Import profiles','','JSON (*.json)')
        if not path:return
        try:
            with open(path,encoding='utf8') as f:items=json.load(f)
            clean=[]
            for p in items:
                v={k:str(p[k]) for k in ('name','group','host','ssh_user','sftp_user','notes')}; v.update({k:int(p[k]) for k in ('ssh_port','sftp_port')}); assert v['host'] and v['name'] and all(1<=v[k]<=65535 for k in ('ssh_port','sftp_port')); v['id']=uuid.uuid4().hex; v['device_info']=str(p.get('device_info','')); v['last_connected']=str(p.get('last_connected','Never')); v.update({k:p[k] for k in ('custom_services','services_info','services_updated') if k in p}); v['custom_name']=bool(p.get('custom_name',True)); v['info_updated']=str(p.get('info_updated','Unknown')); v['history']=[str(x) for x in p.get('history',[])][:100]; v['custom_services']=[x for x in p.get('custom_services',[]) if isinstance(x,str) and re.fullmatch(r'[A-Za-z0-9_@.:-]+\.service',x) and not x.startswith('-')]; v['services_info']=str(p.get('services_info','')); v['services_updated']=str(p.get('services_updated','Never')); clean.append(v)
            self.profiles.extend(clean); self.save(); self.refresh()
        except Exception as e:QMessageBox.warning(self,'Import failed',str(e))
    def connect(self,mode):
        p=self.selected()
        if not p:
            QMessageBox.information(self,'Server Manager — Device Selection','No device selected. Please select an individual device from the saved servers list before continuing. A server group cannot establish a connection or retrieve device information.'); return
        kind='sftp' if mode=='sftp' else 'ssh'
        if not p.get(kind+'_user'):
            if kind=='ssh' and p.get('sftp_user') and QMessageBox.question(self,'Reuse account',f"Use {p['sftp_user']} for administrative SSH on port {p['sftp_port']}? Only choose Yes if this account permits shell access.")==QMessageBox.StandardButton.Yes:
                p['ssh_user']=p['sftp_user']; p['ssh_port']=p['sftp_port']; self.save(); self.main.begin_connection_attempt(p,mode); return
            if QMessageBox.question(self,'Connection configuration',f'The {kind.upper()} username is missing. Choose Yes to configure the account and port in Edit Profile. SSH is used for console, device information and Docker; SFTP is used for files.')==QMessageBox.StandardButton.Yes:self.edit(p)
            return
        self.main.begin_connection_attempt(p,mode)
    def refresh(self):
        if self.worker and self.worker.isRunning():return
        if not self.profiles:return
        self.worker=Reachability(list(self.profiles),self); self.worker.result.connect(self.receive); self.worker.start()
    def receive(self,states):
        for p in self.profiles:
            k=p['id']
            if states.get(k) and self.states.get(k) is not True and self.notify.isChecked():self.toast(p)
        if self.active_id and states.get(self.active_id) is False:
            p=next((x for x in self.profiles if x['id']==self.active_id),None)
            if p and self.main.connected_host==f"{p['host']}:{p['ssh_port'] if p.get('ssh_user') else p['sftp_port']}":
                self.failed_checks+=1
                if self.failed_checks>=3:self.main.disconnect_demo(lost=True)
        else:self.failed_checks=0
        self.last_checked=datetime.now().strftime("%H:%M:%S"); self.states.update(states); self.render()
    def toast(self,p,lost=False):
        label=QLabel((f"Connection Lost: {p['name']}\n{p['host']}" if lost else f"Saved server available\n{p['name']} ({p['host']})\nSSH service reachable"),self.main); label.setTextFormat(Qt.TextFormat.PlainText); label.setStyleSheet('background:#302341;color:white;border:2px solid #a78be0;padding:12px;'); label.adjustSize(); label.move(max(0,self.main.width()-label.width()-18),max(0,self.main.height()-label.height()-45-len(self.toasts)*90)); label.show(); label.raise_(); self.toasts.append(label)
        def dismiss():
            if label in self.toasts:self.toasts.remove(label)
            label.deleteLater()
        if not lost:
            label.setCursor(Qt.CursorShape.PointingHandCursor); label.setToolTip('Click to connect using saved address and port')
            def connect_toast(event):
                if event.button()==Qt.MouseButton.LeftButton:
                    dismiss(); self.main.begin_connection_attempt(p,'available')
            label.mousePressEvent=connect_toast
        QTimer.singleShot(10000,lambda:dismiss() if label in self.toasts else None)

    def status_of(self,p):
        for manager in (self.main,getattr(self.main,'secondary',None)):
            if manager is None: continue
            server_manager = self if manager is self.main else getattr(manager, 'server_manager', None)
            ssh = getattr(manager, 'ssh', None)
            transport = ssh.get_transport() if ssh else None
            if p['id'] == getattr(server_manager, 'active_id', None) and transport and transport.is_active():
                return 'Connected'
        state=self.states.get(p['id']); return 'Reachable' if state is True else 'Unavailable' if state is False else 'Unknown'
    def update_cards(self):
        statuses=[self.status_of(p) for p in self.profiles]
        values={'Saved Servers':len(statuses),'Reachable':statuses.count('Reachable')+statuses.count('Connected'),'Unavailable':statuses.count('Unavailable'),'Connected':statuses.count('Connected'),'Last Checked':self.last_checked,'Auto-Save':'Enabled' if self.autosave.isChecked() else 'Disabled'}
        for k,v in values.items():self.cards[k].setText(f'{k}\n{v}')
    def set_filter(self,name):
        if name=='Auto-Save':self.autosave.toggle(); return
        if name=='Last Checked':self.refresh(); return
        self.filter_state=None if name=='Saved Servers' or self.filter_state==name else name; self.render()
    def toggle_autosave(self,value):
        self.main.preferences.setValue('server_autosave',value); self.update_cards()
    def register(self,host,port,user,mode,profile=None):
        kind='sftp' if mode=='sftp' else 'ssh'
        p=next((x for x in self.profiles if x['host'].casefold()==host.casefold() and x.get(kind+'_port')==port and x.get(kind+'_user')==user),None)
        if not p and profile and profile.get('host','').casefold()==host.casefold():p=next((x for x in self.profiles if x['id']==profile['id']),None)
        if not p:
            if not self.autosave.isChecked():return
            p=dict(id=uuid.uuid4().hex,name=host,host=host,group='Ungrouped Servers',ssh_port=22,sftp_port=22,ssh_user='',sftp_user='',notes='',device_info=''); self.profiles.append(p)
        p[kind+'_port']=port; p[kind+'_user']=user; self.active_id=p['id']; self.failed_checks=0; self.states[p['id']]=True; p['last_connected']=datetime.now().isoformat(sep=' ',timespec='seconds'); self.log(p,mode.upper()+' connected'); self.save()
    def log(self,p,event):
        p['history']=([datetime.now().isoformat(sep=' ',timespec='seconds')+' — '+event]+p.get('history',[]))[:100]
    def disconnected(self,lost=False):
        p=next((x for x in self.profiles if x['id']==self.active_id),None); self.active_id=None
        if p:
            self.log(p,'Connection lost' if lost else 'Disconnected')
            if lost:self.states[p['id']]=False; self.toast(p,True)
            self.save()
    def context_menu(self,pos):
        item=self.tree.itemAt(pos)
        if not item:return
        self.tree.setCurrentItem(item)
        if not self.selected():return
        menu=QMenu(self)
        for label,fn in [('Connect SFTP',lambda:self.connect('sftp')),('SSH Console',lambda:self.connect('ssh')),('Manage Docker',lambda:self.connect('docker')),('Device Information',lambda:self.connect('info')),('Rename',lambda:self.edit(self.selected())),('Edit',lambda:self.edit(self.selected())),('Export',self.export_profiles),('Remove',self.remove)]:menu.addAction(label,fn)
        menu.exec(self.tree.viewport().mapToGlobal(pos))
