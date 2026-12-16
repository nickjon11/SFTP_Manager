from PySide6.QtCore import QThread, Signal, Slot, Qt, QTimer
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QLineEdit,QTabWidget,QWidget,QTableWidget,QTableWidgetItem,QPlainTextEdit,QComboBox,QHeaderView,QAbstractItemView,QInputDialog,QMessageBox,QSplitter)
from .helm_catalog import search,detail,helm_args
from .kubernetes import execute,configured_args
import json,re
from urllib.parse import urlsplit

class Job(QThread):
    result=Signal(object,str)
    def __init__(self,fn,parent):super().__init__(parent);self.fn=fn
    def run(self):
        try:self.result.emit(self.fn(),'')
        except Exception as e:self.result.emit(None,str(e))

class AppCatalog(QDialog):
    def __init__(self,panel):
        super().__init__(panel);self.panel=panel;self.job=None;self.packages=[];self.selected=None
        self.bound_ssh=panel.endpoint();self.bound_mode=panel.host.currentData();self.bound_target=panel.host.currentText();self._done=None;self._refresh_pending=False
        self.setObjectName('kubeCatalog');self.setWindowFlag(Qt.WindowType.Window,True);self.setWindowModality(Qt.WindowModality.NonModal);self.setModal(False)
        self.setWindowTitle('Kubernetes App Manager');self.resize(850,540)
        l=QVBoxLayout(self);title=QLabel('Kubernetes App Manager');title.setObjectName('sectionTitle');l.addWidget(title)
        self.target=QLabel(panel.host.currentText()+' | '+(panel.context or 'No verified context'));l.addWidget(self.target)
        self.status=QLabel('Search public Helm charts. No cluster changes during browsing.');self.status.setWordWrap(True);l.addWidget(self.status)
        self.tabs=QTabWidget();l.addWidget(self.tabs,1)
        page=QWidget();self.tabs.addTab(page,'App Catalog');v=QVBoxLayout(page);bar=QHBoxLayout();v.addLayout(bar);self.term=QLineEdit('nginx');bar.addWidget(self.term,1);self.button(bar,'Search',self.search);self.term.returnPressed.connect(self.search)
        split=QSplitter();v.addWidget(split,1);self.catalog=self.table(['Application','Repository','Version']);split.addWidget(self.catalog);self.catalog.itemSelectionChanged.connect(self.select);self.catalog.cellDoubleClicked.connect(lambda *_:self.details())
        right=QWidget();split.addWidget(right);r=QVBoxLayout(right);self.info=QPlainTextEdit();self.info.setReadOnly(True);r.addWidget(self.info,1);self.versions=QComboBox();r.addWidget(self.versions);self.button(r,'Chart Details',self.details);self.button(r,'Preview Installation',self.preview);split.setStretchFactor(0,3);split.setStretchFactor(1,2)
        page=QWidget();self.tabs.addTab(page,'Installed Apps');v=QVBoxLayout(page);self.releases=self.table(['Release','Namespace','Chart','Status','Revision']);v.addWidget(self.releases);self.button(v,'Refresh Releases',self.list_releases)
        page=QWidget();self.tabs.addTab(page,'Repositories');v=QVBoxLayout(page);self.repos=self.table(['Name','URL']);v.addWidget(self.repos);bar=QHBoxLayout();v.addLayout(bar);self.button(bar,'Refresh',self.list_repos);self.button(bar,'Add Repository',self.add_repo);self.button(bar,'Update Repositories',lambda:self.command(['repo','update'],lambda x:self.status.setText(x.strip())));self.button(bar,'Remove Repository',self.remove_repo)
        bar=QHBoxLayout();l.addLayout(bar);self.button(bar,'Check Helm',lambda:self.command(['version','--short'],lambda x:self.status.setText(x.strip())));self.button(bar,'Install Helm…',self.install_helm);bar.addStretch();self.button(bar,'Close',self.reject)
    def busy(self):
        return bool(self.job and self.job.isRunning())
    def endpoint(self):
        if self.bound_ssh is not None:
            root=self.panel.m.primary or self.panel.m
            if not any(m and m.ssh is self.bound_ssh for m in (root,root.secondary)):
                raise RuntimeError('The App Manager target disconnected. Close and reopen App Manager.')
            transport=self.bound_ssh.get_transport()
            if not transport or not transport.is_active():
                raise RuntimeError('The App Manager target disconnected. Close and reopen App Manager.')
        return self.bound_ssh
    def install_helm(self):
        if self.busy():return
        try:ssh=self.endpoint()
        except Exception as e:self.status.setText(str(e));return
        if ssh is None:self.status.setText("Standalone installer currently supports remote Linux hosts only.");return
        self.panel.offer_setup("Install Helm Only",ssh_override=ssh,target_override=self.bound_target)
    def refresh_helm_after_install(self):
        if self.busy():self._refresh_pending=True;return
        self.command(["version","--short"],lambda x:self.status.setText('Helm verified — '+x.strip()))
    def button(self,layout,text,fn):
        b=QPushButton(text);layout.addWidget(b);b.clicked.connect(fn);return b
    def table(self,headers):
        t=QTableWidget(0,len(headers));t.setHorizontalHeaderLabels(headers);t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection);t.horizontalHeader().setStretchLastSection(True);return t
    def fill(self,t,rows):
        t.setRowCount(0)
        for row in rows:
            i=t.rowCount();t.insertRow(i)
            for j,x in enumerate(row):t.setItem(i,j,QTableWidgetItem(str(x)))
        t.resizeColumnsToContents()
    def run_job(self,fn,done):
        if self.busy():return
        self.tabs.setEnabled(False);self.status.setText('Working…')
        if self.job:self.job.deleteLater()
        self._done=done
        self.job=Job(fn,self)
        self.job.result.connect(self.handle_result,Qt.ConnectionType.QueuedConnection)
        self.job.finished.connect(self.job_finished,Qt.ConnectionType.QueuedConnection)
        self.job.start()
    @Slot(object,str)
    def handle_result(self,value,error):
        self.status.setText(('Helm is not installed or unavailable on this device.' if 'helm' in error and ('not found' in error or 'No such file' in error) else 'Error: '+error[:500]) if error else 'Ready')
        if not error:
            try:self._done(value)
            except Exception as e:self.status.setText(str(e))
    @Slot()
    def job_finished(self):
        self.tabs.setEnabled(True)
        if self._refresh_pending:
            self._refresh_pending=False
            QTimer.singleShot(0,self.refresh_helm_after_install)
    def reject(self):
        if self.job and self.job.isRunning():self.status.setText('Wait for the current request to finish.');return
        super().reject()
    def closeEvent(self,event):
        if self.job and self.job.isRunning():event.ignore();return
        super().closeEvent(event)
    def search(self):
        term=self.term.text().strip()
        if not term:return
        def done(p):
            self.packages=p;self.selected=None;self.info.clear();self.versions.clear();self.fill(self.catalog,[(x.get('name',''),x.get('repository',{}).get('name',''),x.get('version','')) for x in p])
        self.run_job(lambda:search(term),done)
    def select(self):
        i=self.catalog.currentRow();self.selected=self.packages[i] if 0<=i<len(self.packages) else None;self.versions.clear()
        if self.selected:
            p=self.selected;self.info.setPlainText(p.get('description') or p.get('name',''));self.versions.addItem(p.get('version',''))
    def details(self):
        p=self.selected
        if not p:return
        def done(d):
            self.selected={**p,**d};self.info.setPlainText('\n'.join([str(d.get('name','')),str(d.get('description') or ''),str(d.get('repository',{}).get('url','')),str(d.get('home_url') or '')]));self.versions.clear();self.versions.addItems(list(dict.fromkeys([str(d.get('version') or p.get('version',''))]+[str(x['version']) for x in d.get('available_versions',[]) if isinstance(x,dict) and x.get('version')])))
        self.run_job(lambda:detail(p),done)
    def command(self,args,done,cluster=False):
        try:
            ssh=self.endpoint()
            if cluster and (self.panel.host.currentData()!=self.bound_mode or self.panel.endpoint() is not ssh):
                raise RuntimeError('Select the App Manager target in Kubernetes and test its connection before accessing cluster releases.')
            cmd=helm_args(self.panel.context,*args) if cluster and self.panel.verified() else ['helm',*args] if not cluster else None
            if cmd is None:raise ValueError('Test Connection first')
            if ssh is not None and self.panel.active_installer(ssh):raise RuntimeError('Wait for setup to finish before running Helm commands.')
        except Exception as e:self.status.setText(str(e));return
        self.run_job(lambda:execute(configured_args(cmd,ssh) if cluster else cmd,ssh),done)
    def list_releases(self):self.command(['list','-A','-o','json'],lambda x:self.fill(self.releases,[(r.get('name'),r.get('namespace'),r.get('chart'),r.get('status'),r.get('revision')) for r in json.loads(x)]),True)
    def list_repos(self):self.command(['repo','list','-o','json'],lambda x:self.fill(self.repos,[(r['name'],r['url']) for r in json.loads(x)]))
    def add_repo(self):
        name,ok=QInputDialog.getText(self,'Add repository','Repository name:')
        if not ok or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*',name):return
        url,ok=QInputDialog.getText(self,'Add repository','HTTPS repository URL:')
        if not ok or urlsplit(url).scheme!='https' or not urlsplit(url).hostname:return
        self.command(['repo','add',name,url],lambda x:self.status.setText(x.strip()))
    def remove_repo(self):
        i=self.repos.currentRow()
        if i<0:return
        name=self.repos.item(i,0).text()
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*',name):return
        if QMessageBox.question(self,'Remove repository','Remove '+name+' from Helm configuration?')==QMessageBox.StandardButton.Yes:self.command(['repo','remove',name],lambda x:self.status.setText(x.strip()))
    def preview(self):
        p=self.selected
        if not p:return
        url=p.get('repository',{}).get('url','');name=p.get('name','');version=self.versions.currentText()
        if urlsplit(url).scheme!='https' or not urlsplit(url).hostname or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*',name) or not version or version.startswith('-'):
            self.status.setText('Preview requires an HTTPS Helm repository and chart version.');return
        release,ok=QInputDialog.getText(self,'Preview installation','Release name:',text='test-app')
        if not ok or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,52}',release):return
        namespace,ok=QInputDialog.getText(self,'Preview installation','Namespace:',text='default')
        if not ok or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}',namespace):return
        def done(out):
            d=QDialog(self);d.setWindowTitle('Rendered resources — preview only');d.resize(700,500);l=QVBoxLayout(d);t=QPlainTextEdit(out);t.setReadOnly(True);l.addWidget(t);self.button(l,'Close',d.accept);d.exec()
        self.command(['template',release,name,'--repo',url,'--version='+version,'--namespace='+namespace],done)
