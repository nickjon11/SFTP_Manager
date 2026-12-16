from PySide6.QtCore import QThread, Signal, Slot, Qt, QTimer
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QPushButton,QTableWidget,QTableWidgetItem,QPlainTextEdit,QHeaderView,QAbstractItemView,QTabBar,QFrame,QGridLayout,QToolButton,QMessageBox,QInputDialog)
from .kubernetes import arguments,execute,rows,RESOURCES,configured_args

class Query(QThread):
    result=Signal(object,str)
    def __init__(self,ssh,args,parent,counts_context=None):
        super().__init__(parent); self.ssh=ssh; self.args=args; self.counts_context=counts_context; self.counts={}
    def run(self):
        try:
            out=execute(configured_args(self.args,self.ssh),self.ssh)
            if self.counts_context:
                for name in ('Nodes','Pods','Deployments','Services'):
                    try:self.counts[name]=len(rows(execute(configured_args(arguments(name,self.counts_context),self.ssh),self.ssh)))
                    except Exception:self.counts[name]='—'
            self.result.emit(out,'')
        except Exception as e: self.result.emit(None,str(e))

class KubernetesPanel(QWidget):
    def __init__(self,m):
        super().__init__(); self.m=m; self.worker=None; self.items=[]; self.context=None; self.bound_ssh=None; self.bound_mode=None; self.compact=False; self.all_items=[]; self.counts={}; self.catalog=None; self._query_busy=False; self._after_query=None
        l=QVBoxLayout(self); title=QLabel('Kubernetes Manager');title.setObjectName('sectionTitle');l.addWidget(title)
        l.addWidget(QLabel('Read-only preview — existing kubectl configuration and permissions required.'))
        bar=QHBoxLayout();l.addLayout(bar);self.host=QComboBox();self.host.addItem('Local Kubernetes',0);bar.addWidget(self.host,1)
        self.test=QPushButton('Test Connection');bar.addWidget(self.test);self.test.clicked.connect(self.connect_cluster);self.apps=QPushButton('App Manager');bar.addWidget(self.apps);self.apps.clicked.connect(self.open_apps);self.setup=QPushButton("Setup…");bar.addWidget(self.setup);self.setup.clicked.connect(self.offer_setup)
        self.status=QLabel('Not checked');self.status.setWordWrap(True);l.addWidget(self.status)
        self.cards=QWidget();grid=QGridLayout(self.cards);grid.setContentsMargins(0,0,0,0);self.stats={}
        for i,name in enumerate(('Nodes','Pods','Deployments','Services')):
            card=QPushButton(name+'\n—');card.setCheckable(True);card.clicked.connect(lambda checked=False,n=name:self.resource.setCurrentIndex(list(RESOURCES).index(n)));grid.addWidget(card,0,i);self.stats[name]=card
        l.addWidget(self.cards);self.summary=QLabel();l.addWidget(self.summary)
        self.resource=QTabBar();self.resource.setExpanding(False);self.resource.setUsesScrollButtons(True)
        for name in RESOURCES:self.resource.addTab(name)
        self.resource.currentText=lambda:self.resource.tabText(self.resource.currentIndex())
        l.addWidget(self.resource)
        bar=QHBoxLayout();l.addLayout(bar);bar.addWidget(QLabel('Namespace:'));self.namespace=QComboBox();self.namespace.addItem('All namespaces');bar.addWidget(self.namespace,1);self.refresh=QPushButton('Refresh');bar.addWidget(self.refresh);self.refresh.clicked.connect(self.load)
        self.interval=QComboBox();self.interval.addItems(['Off','15 s','30 s','60 s']);bar.addWidget(self.interval);self.timer=QTimer(self);self.timer.timeout.connect(lambda:self.load() if self.isVisible() and self.context and not self.busy() else None);self.interval.currentIndexChanged.connect(lambda i:self.timer.start([0,15000,30000,60000][i]) if i else self.timer.stop())
        self.table=QTableWidget(0,4);self.table.setHorizontalHeaderLabels(['Name','Namespace','Status / Type','Details']);self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive);self.table.horizontalHeader().setStretchLastSection(True);l.addWidget(self.table,2)
        self.details=QToolButton();self.details.setText('Resource Details & Logs');self.details.setCheckable(True);self.details.setChecked(True);l.addWidget(self.details);self.detail_panel=QWidget();dl=QVBoxLayout(self.detail_panel);dl.setContentsMargins(0,0,0,0);l.addWidget(self.detail_panel,1);bar=QHBoxLayout();dl.addLayout(bar);self.containers=QComboBox();bar.addWidget(self.containers,1);self.logs=QPushButton('View Pod Logs');bar.addWidget(self.logs);self.logs.clicked.connect(self.load_logs)
        self.output=QPlainTextEdit();self.output.setReadOnly(True);self.output.setPlaceholderText('Pod logs and query errors');dl.addWidget(self.output,1);self.details.toggled.connect(self.detail_panel.setVisible)
        self.host.currentIndexChanged.connect(self.reset);self.resource.currentChanged.connect(self.resource_changed);self.table.itemSelectionChanged.connect(self.select_pod);self.namespace.currentTextChanged.connect(self.render)
        self.device_timer=QTimer(self);self.device_timer.timeout.connect(self.sync_devices);self.device_timer.start(1000);self.sync_devices()
        self.set_compact(m.preferences.value('kubernetes/layout',m.preferences.value('interface_density','Automatic'))=='Compact' or (m.preferences.value('kubernetes/layout',m.preferences.value('interface_density','Automatic'))=='Automatic' and m.screen().availableGeometry().width()<1400))
    def sync_devices(self):
        if self.busy():return
        root=self.m.primary or self.m
        choices=[('Local Kubernetes',0)]
        for i,target in enumerate((root,root.secondary),1):
            if target and target.ssh and target.ssh.get_transport() and target.ssh.get_transport().is_active():
                choices.append((f'Remote — Device {i} ({target.connected_host})',i))
        if choices==[(self.host.itemText(i),self.host.itemData(i)) for i in range(self.host.count())]:return
        old=self.host.currentData();self.host.blockSignals(True);self.host.clear()
        for label,i in choices:self.host.addItem(label,i)
        index=self.host.findData(old);self.host.setCurrentIndex(index if index>=0 else 0);self.host.blockSignals(False);self.reset()
        if old and index<0:self.status.setText('Selected device disconnected. Select a target and test again.')
    def showEvent(self,event):
        super().showEvent(event);self.sync_devices()
        if self.host.currentData()==0 and self.host.count()>1 and not self.context:self.host.setCurrentIndex(1)
        if self.host.currentData() and not self.context and not self.busy():self.connect_cluster()
    def active_installer(self, ssh=None):
        root=self.m.primary or self.m
        dialogs=getattr(root,'_kube_installers',{})
        return next((d for endpoint,d in dialogs.items() if d.busy() and (ssh is None or endpoint is ssh)),None)
    def offer_setup(self, mode=None, ssh_override=None, target_override=None):
        from .kube_setup import SetupDialog
        # QPushButton.clicked carries a bool, not a mode.
        if not isinstance(mode,str): mode=None
        root=self.m.primary or self.m
        try:
            ssh=ssh_override if ssh_override is not None else self.endpoint()
            if ssh_override is not None and not any(m and m.ssh is ssh for m in (root,root.secondary)):
                raise RuntimeError('The selected SSH session has disconnected.')
            if ssh is not None and (not ssh.get_transport() or not ssh.get_transport().is_active()):
                raise RuntimeError('The selected SSH session has disconnected.')
        except Exception as e:self.status.setText(str(e));return
        if ssh is None:
            self.status.setText('Connect to a remote Linux host to use Setup.');return
        dialogs=getattr(root,'_kube_installers',None)
        if dialogs is None:
            dialogs=root._kube_installers={}
        existing=dialogs.get(ssh)
        if existing:
            existing.showNormal();existing.raise_();existing.activateWindow();return existing
        if self.busy():
            self.status.setText('Wait for the current Kubernetes query.');return
        dialog=SetupDialog(ssh,target_override or self.host.currentText(),root,mode=mode)
        dialogs[ssh]=dialog
        def closed(*_):
            if dialogs.get(ssh) is dialog:dialogs.pop(ssh,None)
            dialog.deleteLater()
        def completed(ok,msg,operation):
            root.status.setText(('Kubernetes setup completed' if ok else 'Kubernetes setup stopped')+' — '+dialog.target)
            try: same=self.endpoint() is ssh
            except Exception: same=False
            if same:
                self.status.setText(('Setup completed' if ok else 'Setup stopped — see installer log'))
                if ok and operation!='Install Helm Only' and not self.busy():
                    self.connect_cluster()
            # Refresh any open catalog pinned to this exact SSH session.
            for manager in (root,root.secondary):
                panel=getattr(manager,'kubernetes_panel',None)
                catalog=getattr(panel,'catalog',None)
                if ok and catalog and catalog.bound_ssh is ssh:
                    catalog.refresh_helm_after_install()
        dialog.finished.connect(closed)
        dialog.completed.connect(completed)
        dialog.show()
        return dialog
    def open_apps(self):
        if self.busy():return
        if self.catalog:
            self.catalog.showNormal();self.catalog.raise_();self.catalog.activateWindow();return
        from .helm_ui import AppCatalog
        try: catalog=AppCatalog(self)
        except Exception as e:self.status.setText(str(e));return
        self.catalog=catalog
        def closed(*_):
            if self.catalog is catalog:self.catalog=None
            catalog.deleteLater()
        catalog.finished.connect(closed)
        catalog.show()
    def catalog_busy(self):
        return bool(self.catalog and self.catalog.busy())
    def set_compact(self,value):
        self.compact=value;self.cards.setVisible(True);self.summary.setVisible(False);self.table.verticalHeader().setDefaultSectionSize(23 if value else 32);self.details.setChecked(not value);self.update_stats()
    def update_stats(self):
        for name,label in self.stats.items():
            label.setText(name+('  ' if self.compact else '\n')+str(self.counts.get(name,'—')));label.setChecked(name==self.resource.currentText());label.setMinimumHeight(28 if self.compact else 48)
        self.summary.setText(' | '.join(f'{n}: {self.counts.get(n,"—")}' for n in self.stats))
    def resource_changed(self,*_):
        self.clear_rows();self.update_stats()
        if self.context and not self.busy():self.load()
    def render(self,*_):
        r=self.resource.currentText();ns=self.namespace.currentText();self.items=[o for o in self.all_items if ns=='All namespaces' or r in ('Nodes','Namespaces') or o.get('metadata',{}).get('namespace')==ns];self.table.setRowCount(len(self.items))
        headers={'Nodes':['Name','Role','Ready','Kubelet version'],'Pods':['Name','Namespace','Phase','Pod IP'],'Deployments':['Name','Namespace','Ready / desired','Available'],'Services':['Name','Namespace','Type','Cluster IP'],'Namespaces':['Name','Namespace','Phase','Details'],'Storage':['Name','Namespace','Phase','Capacity'],'Events':['Name','Namespace','Type','Reason']};self.table.setHorizontalHeaderLabels(headers.get(r,['Name','Namespace','Status','Details']))
        for i,obj in enumerate(self.items):
            meta=obj.get('metadata',{});s=obj.get('status',{});spec=obj.get('spec',{});ns=meta.get('namespace','—');phase=s.get('phase',spec.get('type','—'));detail=s.get('podIP',spec.get('clusterIP','—'))
            if r=='Nodes':
                phase=next((c.get('status','Unknown') for c in s.get('conditions',[]) if c.get('type')=='Ready'),'Unknown');phase={'True':'Ready','False':'Not ready'}.get(phase,phase);ns=', '.join(k.split('/')[-1] for k in meta.get('labels',{}) if k.startswith('node-role.kubernetes.io/')) or 'Worker';detail=s.get('nodeInfo',{}).get('kubeletVersion','—')
            elif r=='Deployments':phase=f"{s.get('readyReplicas',0)}/{spec.get('replicas',0)}";detail=s.get('availableReplicas',0)
            elif r=='Storage':detail=s.get('capacity',{}).get('storage','—')
            elif r=='Events':phase=obj.get('type','—');detail=obj.get('reason','—')
            for j,v in enumerate((meta.get('name',''),ns,phase,detail)):
                cell=QTableWidgetItem(str(v));cell.setToolTip(str(v));self.table.setItem(i,j,cell)

    def busy(self): return self._query_busy
    def endpoint(self):
        i=self.host.currentData(); root=self.m.primary or self.m; target=root if i==1 else root.secondary if i==2 else None
        if i and (not target or not target.ssh or not target.ssh.get_transport() or not target.ssh.get_transport().is_active()): raise RuntimeError('Connect to the selected SSH device first.')
        return target.ssh if i else None
    def clear_rows(self):
        self.all_items=[];self.items=[];self.table.setRowCount(0);self.containers.clear();self.output.clear()
    def reset(self):
        self.context=None;self.bound_mode=None;self.bound_ssh=None;self.counts.clear();self.update_stats();self.clear_rows();self.namespace.clear();self.namespace.addItem('All namespaces');self.status.setText('Not checked')
    def query(self,args,callback,counts=False):
        if self.busy():return
        try: ssh=self.endpoint()
        except Exception as e:self.status.setText(str(e));return
        self._query_target=(ssh,self.host.currentData(),self.resource.currentText())
        self._query_callback=callback
        self._after_query=None
        self._query_busy=True
        for w in (self.host,self.resource,self.test,self.refresh,self.logs,self.table,self.containers,self.namespace,self.cards,self.setup,self.apps):w.setEnabled(False)
        self.status.setText('Working…')
        if self.worker:self.worker.deleteLater()
        self.worker=Query(ssh,args,self,self.context if counts else None)
        self.worker.result.connect(self.query_result,Qt.ConnectionType.QueuedConnection)
        self.worker.finished.connect(self.query_finished,Qt.ConnectionType.QueuedConnection)
        self.worker.start()
    @Slot(object,str)
    def query_result(self,out,error):
        ssh,mode,resource=self._query_target
        try:
            if self.endpoint() is not ssh or self.host.currentData()!=mode or self.resource.currentText()!=resource:self.reset();return
            if error:
                missing='command not found' in error or 'kubectl: not found' in error or 'No such file or directory' in error and 'kubectl' in error
                self.status.setText('Kubernetes CLI unavailable on selected device.' if missing else 'Kubeconfig access denied — check private configuration.' if 'permission denied' in error.lower() else 'Query failed: '+error[:200])
                self.details.setChecked(True);self.output.setPlainText(error)
                if missing and ssh is not None:self._after_query=lambda:self.offer_setup_if_current(mode,ssh)
                return
            self.counts.update(self.worker.counts)
            self._query_callback(out)
        except Exception as e:self.status.setText(str(e))
    @Slot()
    def query_finished(self):
        self._query_busy=False
        for w in (self.host,self.resource,self.test,self.refresh,self.logs,self.table,self.containers,self.namespace,self.cards,self.setup,self.apps):w.setEnabled(True)
        next_step=self._after_query
        self._after_query=None
        if next_step:QTimer.singleShot(0,next_step)
    def offer_setup_if_current(self,mode,ssh):
        try:
            if self.host.currentData()==mode and self.endpoint() is ssh and not self.active_installer(ssh):
                self.offer_setup()
        except RuntimeError:
            pass
    def connect_cluster(self):
        if self.busy():return
        self.reset()
        def done(out):
            self.context=out.strip();self.bound_ssh=self.endpoint();self.bound_mode=self.host.currentData();self.status.setText('Context: '+self.context+' — checking API access');self._after_query=self.verify_api
        self.query(arguments('Contexts'),done)
    def verify_api(self):
        if not self.verified():return
        def done(out):
            self.status.setText('API reachable — '+self.context)
            self._after_query=self.load
        self.query(arguments('Version',self.context),done)
    def verified(self):
        try: valid=self.context and self.bound_mode==self.host.currentData() and self.bound_ssh is self.endpoint()
        except Exception: valid=False
        if not valid:self.reset();self.status.setText("Test Connection first (or reconnect).");return False
        return True
    def load(self):
        if not self.verified():return
        self.clear_rows();r=self.resource.currentText()
        def done(out):
            self.all_items=rows(out);self.counts[r]=len(self.all_items);self.update_stats()
            names={o.get('metadata',{}).get('namespace') for o in self.all_items}
            if r=='Namespaces':names.update(o.get('metadata',{}).get('name') for o in self.all_items)
            for name in sorted(n for n in names if n):
                if self.namespace.findText(name)<0:self.namespace.addItem(name)
            self.render();self.status.setText(f'API query succeeded — {len(self.all_items)} {r.lower()}')
        self.query(arguments(r,self.context),done,counts=True)
    def select_pod(self):
        self.containers.clear();i=self.table.currentRow()
        if self.resource.currentText()=='Pods' and 0<=i<len(self.items):self.containers.addItems([c['name'] for c in self.items[i].get('spec',{}).get('containers',[])])
    def load_logs(self):
        if not self.verified():return
        i=self.table.currentRow()
        if self.resource.currentText()!='Pods' or not 0<=i<len(self.items) or not self.containers.currentText():self.status.setText('Select a pod and container first');return
        meta=self.items[i]['metadata'];self.query(arguments('Logs',self.context,meta['name'],meta['namespace'],self.containers.currentText()),lambda out:(self.details.setChecked(True),self.output.setPlainText(out),self.status.setText('Pod logs loaded')))
