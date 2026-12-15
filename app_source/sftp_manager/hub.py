"""Public registry browser; Docker operations execute on the selected engine."""
import json,re,shlex,subprocess,time
from .version import APP_VERSION
from urllib.request import urlopen,Request
from urllib.parse import urlencode,quote
from PySide6.QtCore import QThread,Signal,QTimer,QSize
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,QPushButton,QComboBox,QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView,QPlainTextEdit,QMessageBox,QWidget,QTextBrowser,QSizePolicy,QProgressBar
from PySide6.QtCore import Qt,QSettings
from PySide6.QtWidgets import QTabWidget
from .docker_tables import fit,menu,image_ref
from PySide6.QtGui import QPixmap,QIcon,QMovie
from pathlib import Path
from html import escape
from .context_help import help_button,BANNER,docker_permission_text
class Job(QThread):
    result=Signal(object,str)
    def __init__(self,fn,parent):super().__init__(parent); self.fn=fn
    def run(self):
        try:self.result.emit(self.fn(),'')
        except Exception as e:self.result.emit(None,str(e))
def api(path,params):
    with urlopen(Request('https://hub.docker.com/v2/'+path+'?'+urlencode(params),headers={'User-Agent':'SFTP-Manager/'+APP_VERSION}),timeout=20) as r:
        return json.loads(r.read(2000000))
class HubDialog(QDialog):
    def __init__(self,parent):
        super().__init__(parent); self.owner=parent; self.job=None; self.setWindowTitle('SFTP Manager — Docker Hub'); self.resize(1050,680)
        l=QVBoxLayout(self); h=QHBoxLayout(); l.addLayout(h); title=QLabel('Docker Hub — Public Image Registry'); title.setStyleSheet(BANNER); logo=QLabel(); logo.setPixmap(QPixmap(str(Path(__file__).parent/'assets'/'docker_hub.png')).scaled(40,40,Qt.AspectRatioMode.KeepAspectRatio)); h.addWidget(logo); h.addWidget(title,1); help=QPushButton('Help'); h.addWidget(help); help.clicked.connect(self.help)
        self.target=QComboBox(); self.target.addItems([parent.docker_mode.itemText(i) for i in range(parent.docker_mode.count())]); self.target.setCurrentIndex(parent.docker_mode.currentIndex()); h=QHBoxLayout(); l.addLayout(h); h.addWidget(self.target,1); h.addWidget(help_button(self,"Select the engine that will download the image. Remote Docker requires an administrative SSH connection with Docker access."))
        self.tabs=QTabWidget(); l.addWidget(self.tabs,10); search_page=QWidget(); self.tabs.addTab(search_page,"Search Docker Hub"); search_layout=QVBoxLayout(search_page)
        h=QHBoxLayout(); search_layout.addLayout(h); self.query=QLineEdit(); self.query.setPlaceholderText('Search public images'); self.query.setText('docker'); h.addWidget(self.query,1); search=QPushButton('Search'); h.addWidget(search); search.clicked.connect(self.search); self.query.returnPressed.connect(self.search); h.addWidget(help_button(self,"Search public Docker Hub repositories by name. Results are limited to the first page."))
        body=QHBoxLayout(); search_layout.addLayout(body,10); self.items=QTableWidget(0,4); self.items.setHorizontalHeaderLabels(["Repository","Description","Stars","Publisher"]); self.items.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); self.items.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection); self.items.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.items.setAlternatingRowColors(True); self.items.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch); self.items.setColumnWidth(0,190); self.items.setColumnWidth(2,65); self.items.setColumnWidth(3,100); body.addWidget(self.items,3); self.details=QTextBrowser(); self.details.setOpenExternalLinks(False); self.details.setOpenLinks(False); self.details.anchorClicked.connect(self.open_detail_link); self.details.setMinimumWidth(270); self.details.setHtml("<h3>Repository information</h3>Select a repository to view information and tags."); body.addWidget(self.details,2); self.items.itemSelectionChanged.connect(self.selection_changed); self.items.itemDoubleClicked.connect(lambda _:self.pull()); self.names=[]; self.metadata={}; self.repo_data={}; self.repo_tags={}; self.pending_info=None
        h=QHBoxLayout(); search_layout.addLayout(h); tags=QPushButton('View Tags'); tags.clicked.connect(self.tags); h.addWidget(tags); self.tag=QComboBox(); self.tag.setEditable(True); self.tag.addItem('latest'); h.addWidget(self.tag,1); pull=QPushButton('Pull Image'); pull.clicked.connect(self.pull); h.addWidget(pull); h.addWidget(help_button(self,"View Tags lists available versions. Pull Image downloads the selected tag to the selected engine; it does not start a container."))
        page=QWidget(); self.tabs.addTab(page,'Downloaded Images'); layout=QVBoxLayout(page)
        self.downloads=QTableWidget(0,7); self.downloads.setHorizontalHeaderLabels(['Repository','Tag','ID','Size','Downloaded','Last used','Created']); self.downloads.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); self.downloads.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection); self.downloads.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.downloads.setAlternatingRowColors(True); layout.addWidget(self.downloads); fit(self.downloads)
        bar=QHBoxLayout(); layout.addLayout(bar)
        for label,fn in [('Refresh',self.refresh_downloads),('Update Image',self.update_download),('Remove Image',self.remove_download)]:
            b=QPushButton(label); b.clicked.connect(fn); bar.addWidget(b)
        menu(self.downloads,self.remove_download); self.tabs.currentChanged.connect(lambda i:self.refresh_downloads() if i==1 else None); self.target.currentIndexChanged.connect(self.target_changed)
        self.log=QPlainTextEdit(); self.log.setReadOnly(True); self.log.setMaximumHeight(140); self.log.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed); self.activity=QPushButton('Show activity'); self.activity.setCheckable(True); self.activity.toggled.connect(self.toggle_activity); activity_row=QHBoxLayout(); activity_row.addWidget(self.activity,1); clear=QPushButton("Clear"); clear.clicked.connect(self.log.clear); activity_row.addWidget(clear); l.addLayout(activity_row); l.addWidget(self.log,0); self.log.hide(); self.status=QLabel('Ready — public images only'); l.addWidget(self.status); close=QPushButton('Close'); close.clicked.connect(self.reject); footer=QHBoxLayout(); footer.addStretch(); footer.addWidget(close); l.addLayout(footer)
        self.progress_widget=QWidget(); progress_layout=QHBoxLayout(self.progress_widget); self.animation=QLabel(); self.movie=QMovie(str(Path(__file__).parent/'assets'/'docker_download.gif'),parent=self); self.movie.setScaledSize(QSize(80,74)); self.animation.setMovie(self.movie); progress_layout.addWidget(self.animation); self.progress=QProgressBar(); self.progress.setRange(0,0); self.progress.setFormat('Downloading image layers…'); progress_layout.addWidget(self.progress,1); l.insertWidget(l.count()-1,self.progress_widget); self.progress_widget.hide()
        for button in self.findChildren(QPushButton):
            button.setAutoDefault(False); button.setDefault(False)
        self.query.setFocus(); self.query.selectAll(); QTimer.singleShot(0,self.search)
    def toggle_activity(self,expanded):
        self.log.setVisible(expanded); self.activity.setText('Hide activity' if expanded else 'Show activity')
    def help(self):
        from .help_center import show_help
        show_help(self.owner,'Docker Hub')
    def busy(self):return self.job is not None and self.job.isRunning()
    def reject(self):
        if not self.busy():super().reject()
    def closeEvent(self,event):
        if self.busy():event.ignore()
        else:super().closeEvent(event)
    def start(self,fn,done):
        if self.busy():return
        self.status.setText('Working…'); self.target.setEnabled(False); self.job=Job(fn,self)
        def result(value,error):
            self.movie.stop(); self.progress_widget.hide(); self.target.setEnabled(True); self.status.setText('Failed' if error else 'Ready')
            if error:
                self.activity.setChecked(True); self.log.appendPlainText(error)
                if 'permission denied' in error.lower() and 'docker.sock' in error.lower():self.log.appendPlainText(docker_permission_text(getattr(self.owner,'connected_user','') if self.target.currentIndex()==1 else ''))
            else:done(value)
        self.job.result.connect(result); self.job.finished.connect(self.next_info); self.job.start()
    def clear_tags(self,*_):self.tag.clear(); self.tag.addItem('latest')
    def search(self):
        q=self.query.text().strip()
        if not q or self.busy():return
        def done(data):
            self.items.setSortingEnabled(False); self.items.setRowCount(0); self.names=[]; self.metadata.clear(); self.repo_data.clear(); self.repo_tags.clear(); self.pending_info=None; self.details.setHtml('<h3>Repository information</h3>Select a repository to view information and tags.')
            for r in data.get('results',[]):
                name=r.get('repo_name') or r.get('name')
                if name:
                    self.names.append(name); self.metadata[name]=r
                    row=self.items.rowCount(); self.items.insertRow(row)
                    publisher='Official' if r.get('is_official') else 'Verified' if r.get('is_verified') else '—'
                    for col,value in enumerate((name,r.get('short_description') or 'No description supplied',r.get('star_count'),publisher)):
                        item=QTableWidgetItem(str(value) if value is not None else '—'); item.setToolTip(item.text())
                        if col==0:item.setIcon(QIcon(str(Path(__file__).parent/'assets'/'docker_hub.png')))
                        if col==2 and isinstance(value,int):item.setData(Qt.ItemDataRole.DisplayRole,value)
                        self.items.setItem(row,col,item)
            self.items.setSortingEnabled(True); fit(self.items)
            self.status.setText(f'{len(self.names)} results (first page)'); self.log.appendPlainText(time.strftime("[%H:%M:%S] ")+f"Search completed: {len(self.names)} results for {q}")
        self.start(lambda:api('search/repositories/',{'query':q,'page_size':25}),done)
    def selection_changed(self,*_):
        self.clear_tags()
        name=self.selected()
        if name:
            self.log.appendPlainText(time.strftime('[%H:%M:%S] ')+'Selected repository: '+name)
            self.info(name)
    def next_info(self):
        if self.pending_info:
            name=self.pending_info; self.pending_info=None
            if self.selected()==name:self.info(name)
    def info(self,name):
        if self.selected()!=name:return
        repo=name if '/' in name else 'library/'+name
        url='https://hub.docker.com/r/'+quote(repo,safe='/') if '/' in name else 'https://hub.docker.com/_/'+quote(name)
        def display():
            data=self.repo_data.get(name,self.metadata.get(name,{})); tags=self.repo_tags.get(name,[])
            description=data.get('description') or data.get('short_description') or 'No publisher description available.'
            full=data.get('full_description') or 'No publisher documentation available.'
            links=' '.join('<a style="color:#bfa5ec" href="tag:'+quote(t,safe='')+'">'+escape(t)+'</a>' for t in tags)
            def heading(t):return '<h4 style="background:#402667;color:white;padding:4px">'+t+'</h4>'
            self.details.setHtml('<h3 style="background:#380083;color:white">'+escape(name)+'</h3>'+heading('What it is')+escape(str(description))+heading('Publisher documentation / common use')+escape(str(full)[:12000]).replace('\n','<br>')+heading('Tags (first page)')+(links or 'No tags loaded')+heading('More information')+'<a href="'+escape(url)+'">Open Docker Hub repository</a>')
        display()
        if name in self.repo_data and name in self.repo_tags:
            self.tag.clear(); self.tag.addItems(self.repo_tags[name]); self.status.setText("Ready — Repository selected: "+name); return
        if self.busy():self.pending_info=name;return
        def work():
            data=api('repositories/'+quote(repo,safe='/')+'/',{})
            tags=api('repositories/'+quote(repo,safe='/')+'/tags/',{'page_size':100})
            return data,[r['name'] for r in tags.get('results',[]) if 'name' in r]
        def done(value):
            self.repo_data[name],self.repo_tags[name]=value
            if self.selected()==name:
                self.tag.clear(); self.tag.addItems(value[1]); display(); self.status.setText('Ready — Repository selected: '+name)
        self.start(work,done)
    def open_detail_link(self,url):
        from PySide6.QtGui import QDesktopServices
        from urllib.parse import unquote
        if url.scheme()=='tag':self.tag.setCurrentText(unquote(url.toString()[4:]))
        elif url.scheme()=='https':QDesktopServices.openUrl(url)
    def selected(self):
        i=self.items.currentRow(); item=self.items.item(i,0) if i>=0 else None; return item.text() if item else ''
    def tags(self):
        name=self.selected()
        if not name:return
        repo=name if '/' in name else 'library/'+name
        def done(data):
            if self.selected()!=name:return
            self.repo_tags[name]=[r['name'] for r in data.get('results',[]) if 'name' in r]; self.tag.clear(); self.tag.addItems(self.repo_tags[name]); self.info(name); self.status.setText('Tags loaded (first page; manual tag entry allowed)')
        self.start(lambda:api('repositories/'+quote(repo,safe='/')+'/tags/',{'page_size':100}),done)
    def pull(self, image_override=None):
        name=self.selected(); tag=self.tag.currentText().strip()
        if isinstance(image_override,str):name,tag=image_override.rsplit(":",1)
        if self.busy():return
        if not re.fullmatch(r'[a-z0-9]+(?:[._/-][a-z0-9]+)*',name) or not re.fullmatch(r'[\w][\w.-]{0,127}',tag,re.ASCII):return
        image=name+':'+tag; remote=self.target.currentIndex()!=0; host=self.owner.secondary if self.target.currentIndex()==2 else self.owner; ssh=host.ssh if remote and host else None
        if remote and (not ssh or not ssh.get_transport() or not ssh.get_transport().is_active()):self.activity.setChecked(True); self.log.appendPlainText('Connect to the administrative SSH host first.'); return
        target=str(ssh.get_transport().getpeername()) if remote else 'local Docker engine'
        if QMessageBox.question(self,'Confirm pull',f'Pull {image} to {target}?')!=QMessageBox.StandardButton.Yes:return
        self.activity.setChecked(True)
        def work():
            if not remote:
                p=subprocess.run(['docker','pull',image],capture_output=True,text=True,timeout=900); out=p.stdout+p.stderr; code=p.returncode
            else:
                ch=ssh.get_transport().open_session(timeout=15); ch.exec_command('docker pull '+shlex.quote(image)); end=time.monotonic()+900; out=''
                try:
                    while True:
                        if ch.recv_ready():out=(out+ch.recv(32768).decode(errors='replace'))[-100000:]
                        if ch.recv_stderr_ready():out=(out+ch.recv_stderr(32768).decode(errors='replace'))[-100000:]
                        if ch.exit_status_ready() and not ch.recv_ready() and not ch.recv_stderr_ready():break
                        if time.monotonic()>end:raise TimeoutError('Pull timed out')
                        time.sleep(.05)
                    code=ch.recv_exit_status()
                finally:ch.close()
            if code:raise RuntimeError(out[-12000:] or f'Docker exit {code}')
            return out[-12000:]
        self.progress_widget.show(); self.movie.start(); self.target.setEnabled(False)
        def complete(out):
            QSettings('IT610','SFTP Manager').setValue(self.history_key(target,image),time.strftime('%Y-%m-%d %H:%M')); self.log.appendPlainText(out+'\nPull complete: '+image); self.status.setText('Pull complete: '+image)
            if self.owner.docker_mode.currentIndex()==self.target.currentIndex():self.owner.docker_action('images')
            if self.tabs.currentIndex()==1:QTimer.singleShot(200,self.refresh_downloads)
        self.start(work,complete)

    def target_changed(self,*_):
        self.downloads.setRowCount(0)
        if self.tabs.currentIndex()==1:self.refresh_downloads()
    def engine(self):
        idx=self.target.currentIndex(); host=self.owner.secondary if idx==2 else self.owner
        ssh=host.ssh if idx and host else None
        if idx and (not ssh or not ssh.get_transport() or not ssh.get_transport().is_active()):raise RuntimeError('Connect to the Docker host first')
        target=str(ssh.get_transport().getpeername()) if idx else 'local Docker engine'
        def run(args):
            if not idx:
                p=subprocess.run(['docker']+args,capture_output=True,text=True,timeout=60); out,err,code=p.stdout,p.stderr,p.returncode
            else:
                ch=ssh.get_transport().open_session(timeout=15); ch.exec_command('docker '+shlex.join(args)); out=''; err=''; end=time.monotonic()+60
                try:
                    while True:
                        if ch.recv_ready():out+=ch.recv(32768).decode(errors='replace')
                        if ch.recv_stderr_ready():err+=ch.recv_stderr(32768).decode(errors='replace')
                        if ch.exit_status_ready() and not ch.recv_ready() and not ch.recv_stderr_ready():break
                        if time.monotonic()>end:raise TimeoutError('Docker command timed out')
                        time.sleep(.05)
                    code=ch.recv_exit_status()
                finally:ch.close()
            if code:raise RuntimeError(err or out or str(code))
            return out
        return target,run
    def history_key(self,target,image):
        import hashlib
        return 'dockerDownloads/'+hashlib.sha256((target+'|'+image).encode()).hexdigest()
    def refresh_downloads(self):
        if self.busy():return
        try:target,run=self.engine()
        except Exception as e:self.status.setText(str(e));return
        def work():return [json.loads(x) for x in run(['image','ls','--no-trunc','--format','{{json .}}']).splitlines() if x.strip()]
        def done(rows):
            self.downloads.setSortingEnabled(False); self.downloads.setRowCount(len(rows)); settings=QSettings('IT610','SFTP Manager')
            for r,d in enumerate(rows):
                ref=d.get('Repository','')+':'+d.get('Tag',''); values=[d.get(k,'—') for k in ('Repository','Tag','ID','Size')]+[settings.value(self.history_key(target,ref),'Unknown'),'Unknown',d.get('CreatedAt','—')]
                for c,v in enumerate(values):self.downloads.setItem(r,c,QTableWidgetItem(str(v)))
            fit(self.downloads); self.downloads.setSortingEnabled(True); self.status.setText(f'{len(rows)} installed image entries')
        self.start(work,done)
    def update_download(self):
        selected=image_ref(self.downloads)
        if selected and not selected[0].startswith('sha256:'):self.pull(selected[0])
    def remove_download(self):
        if self.busy():return
        selected=image_ref(self.downloads)
        if not selected:return
        try:target,run=self.engine()
        except Exception as e:self.status.setText(str(e));return
        ref,ident=selected
        if QMessageBox.question(self,'Remove Image',f'Remove {ref} from {target}?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        def work():
            if run(['image','inspect','--format','{{.Id}}',ref]).strip()!=ident:raise RuntimeError('Image changed; refresh first')
            if run(['ps','-aq','--filter','ancestor='+ident]).strip():raise RuntimeError('Image is used by a container')
            return run(['image','rm',ref])
        def done(out):
            self.log.appendPlainText(out); self.status.setText('Image removed: '+ref); QTimer.singleShot(200,self.refresh_downloads)
            if self.owner.docker_mode.currentIndex()==self.target.currentIndex():self.owner.docker_action('images')
        self.start(work,done)
