"""Two-device preview. Each endpoint owns its SSH transport and browser state."""
import errno, json, posixpath, stat, threading, uuid, time
from PySide6.QtCore import Qt, QThread, Signal, QMimeData, QTimer
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import (QApplication,QTableWidget,QAbstractItemView,QMessageBox,QWidget,QVBoxLayout,QHBoxLayout,QSplitter,QLabel,QPushButton,QProgressBar,QDialog,QTableWidgetItem)

class DeviceTable(QTableWidget):
    def __init__(self, owner):
        super().__init__(0,4); self.owner=owner
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragEnabled(True); self.setAcceptDrops(True); self.viewport().setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragDrop)
        self.setDefaultDropAction(Qt.DropAction.CopyAction)
        self.click_timer=QTimer(self); self.click_timer.setSingleShot(True); self.click_timer.timeout.connect(self.play_click)
        # Single click selects; streaming is explicit via context menu.
    def schedule_click(self,index):
        self.click_timer.stop()
        if not self.owner.preferences.value('media_single_click',True,type=bool):return
        if QApplication.keyboardModifiers() & (Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier):return
        item=self.item(index.row(),0)
        if item and item.text().lower().endswith(('.mp4','.mkv')):
            self.click_name=item.text(); self.click_path=self.owner.remote_path
            self.click_timer.start(QApplication.doubleClickInterval()+30)
    def play_click(self):
        if self.owner.sftp and len(self.selectionModel().selectedRows())==1 and self.owner.remote_path==self.click_path and self.owner.selected_remote()==self.click_name:self.owner.stream_selected()
    def mouseDoubleClickEvent(self,event):
        self.click_timer.stop(); super().mouseDoubleClickEvent(event); self.click_timer.stop()
    def startDrag(self,actions):
        self.click_timer.stop()
        if not self.owner.sftp:return
        drag=QDrag(self); mime=QMimeData(); mime.setData('application/x-sftp-manager-remote',b'1'); drag.setMimeData(mime); drag.exec(Qt.DropAction.CopyAction)
    def valid(self,event):
        source=event.source()
        return isinstance(source,DeviceTable) and source is not self and source.owner.sftp and self.owner.sftp and event.mimeData().hasFormat('application/x-sftp-manager-remote')
    def dragEnterEvent(self,event):
        if self.valid(event):event.acceptProposedAction()
        else:event.ignore()
    def dragMoveEvent(self,event):
        if self.valid(event):event.acceptProposedAction()
        else:event.ignore()
    def dropEvent(self,event):
        if not self.valid(event):event.ignore();return
        source=event.source().owner; dest=self.owner
        names=[source.file_table.item(i.row(),0).text() for i in source.file_table.selectionModel().selectedRows()]
        folder=dest.remote_path; item=self.itemAt(event.position().toPoint())
        if item:
            name=self.item(item.row(),0).text()
            if any(e.filename==name and stat.S_ISDIR(e.st_mode) for e in dest.remote_entries):folder=posixpath.join(folder,name)
        root=getattr(dest,'dual_root',None) or dest
        root.relay.enqueue(source,dest,names,folder); event.acceptProposedAction()

def remove_staging(sftp,path):
    # Never follow symlinks during cleanup.
    info=sftp.lstat(path)
    if stat.S_ISDIR(info.st_mode):
        for name in sftp.listdir(path):
            if name in ('.','..') or '/' in name or '\\' in name:raise IOError('Unsafe cleanup entry')
            remove_staging(sftp,posixpath.join(path,name))
        sftp.rmdir(path)
    else:sftp.remove(path)

class RelayWorker(QThread):
    progress=Signal(object,object); result=Signal(str,bool)
    def __init__(self,src,dst,path,target,temp,parent):
        super().__init__(parent); self.src=src;self.dst=dst;self.path=path;self.target=target;self.temp=temp
        self.cancel=threading.Event();self.pause=threading.Event();self.cleanup_pending=False
    def run(self):
        a=b=None; error=''; created=False
        try:
            a=self.src.open_sftp();b=self.dst.open_sftp()
            a.get_channel().settimeout(30);b.get_channel().settimeout(30)
            def check():
                while self.pause.is_set() and not self.cancel.is_set():time.sleep(.08)
                if self.cancel.is_set():raise InterruptedError('Cancelled')
            entries=[]; stack=[(self.path,'')]; total=0; current=0
            while stack:
                check(); path,rel=stack.pop(); info=a.lstat(path)
                if stat.S_ISDIR(info.st_mode):
                    entries.append((path,rel,True,0))
                    for child in a.listdir_attr(path):
                        name=child.filename
                        if name in ('.','..') or '/' in name or '\\' in name:raise IOError('Unsafe directory entry')
                        stack.append((posixpath.join(path,name),posixpath.join(rel,name)))
                elif stat.S_ISREG(info.st_mode):
                    entries.append((path,rel,False,info.st_size)); total+=info.st_size
                else:raise IOError('Symbolic links and special files are not supported: '+path)
            try:b.lstat(self.target)
            except IOError as e:
                if e.errno!=errno.ENOENT:raise
            else:raise FileExistsError('Destination exists: '+self.target)
            for path,rel,is_dir,size in entries:
                check(); target=posixpath.join(self.temp,rel) if rel else self.temp
                if is_dir:
                    b.mkdir(target); created=True; self.cleanup_pending=True
                else:
                    if not stat.S_ISREG(a.lstat(path).st_mode):raise IOError('Source changed: '+path)
                    with a.open(path,'rb') as reader,b.open(target,'wx') as writer:
                        created=True; self.cleanup_pending=True; count=0
                        while True:
                            check(); data=reader.read(256*1024)
                            if not data:break
                            writer.write(data); count+=len(data); current+=len(data); self.progress.emit(current,total)
                    if count!=size or b.stat(target).st_size!=size:raise IOError('Size verification failed: '+path)
            check(); b.rename(self.temp,self.target);self.cleanup_pending=False; self.progress.emit(total,total)
        except Exception as exc:
            error=str(exc).strip() or type(exc).__name__
            if any(not c.get_transport() or not c.get_transport().is_active() for c in (self.src,self.dst)):error='Connection lost during server transfer.'
            if created and b:
                try:remove_staging(b,self.temp);self.cleanup_pending=False
                except IOError as e:
                    if e.errno==errno.ENOENT:self.cleanup_pending=False
                except Exception:pass
        finally:
            for channel in (a,b):
                if channel:
                    try:channel.close()
                    except Exception:pass
        self.result.emit(error,self.cleanup_pending)

class RelayController:
    def __init__(self,root):
        self.root=root;self.pending=[];self.worker=None;self.mirrors={};self.arrows=None;self.bar=None;self.active_direction=0;self.arrow_color="#777482";self.arrow_phase=False;self.arrow_timer=QTimer(root);self.arrow_timer.setInterval(450);self.arrow_timer.timeout.connect(self.pulse_arrows)
        self.panel=QWidget();layout=QVBoxLayout(self.panel)
        self.title=QLabel('  Server-to-Server Transfers');self.title.setObjectName('sectionTitle');layout.addWidget(self.title)
        self.table=QTableWidget(0,4);self.table.setHorizontalHeaderLabels(['File','Direction','Status','Progress']);self.table.horizontalHeader().setStretchLastSection(True);layout.addWidget(self.table)
        row=QHBoxLayout();layout.addLayout(row)
        for name,fn in [('Pause / Resume',self.pause),('Cancel',self.cancel)]:
            b=QPushButton(name);b.clicked.connect(fn);row.addWidget(b)
        self.panel.hide()
    def attach_arrows(self):
        wrapper=self.root.pages.widget(2);self.arrows=QWidget(wrapper);layout=QVBoxLayout(self.arrows);layout.addStretch(1)
        self.right=QLabel('→');self.left=QLabel('←')
        for label in (self.right,self.left):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter);layout.addWidget(label)
        self.arrows.setFixedWidth(38);wrapper.layout().insertWidget(1,self.arrows);self.set_arrows_visible(self.root.preferences.value('relay_arrows',True,type=bool));self.paint_arrows()
    def set_arrows_visible(self,value):
        if self.arrows:self.arrows.setVisible(value)
    def pulse_arrows(self):
        self.arrow_phase=not self.arrow_phase
        self.paint_arrows(self.arrow_color,False)
    def paint_arrows(self,color='#777482',restart=True):
        if restart:
            self.arrow_color=color;self.arrow_phase=False
            if color=='#48c878' and self.active_direction:self.arrow_timer.start()
            else:self.arrow_timer.stop()
        if not self.arrows:return
        for i,label in enumerate((self.right,self.left),1):label.setStyleSheet('font-size:26px;font-weight:bold;color:'+(('#8ce9a5' if self.arrow_phase and color=='#48c878' else color) if self.active_direction==i else '#777482'))
    def update_style(self):
        if self.bar:
            self.bar.setStyleSheet('' if self.root.dark else 'QProgressBar {background:#d1d1d9;color:#17212b;border:1px solid #92929e;text-align:center;} QProgressBar::chunk {background:#79c9f5;}')
    def mirror(self,row,col,value):
        self.table.item(row,col).setText(value)
        for manager,r in self.mirrors.get(row,[]):
            cell=manager.queue.item(r,col)
            if cell:cell.setText(value)

    def enqueue(self,src,dst,names,folder):
        if self.root.preferences.value("relay_confirm",False,type=bool) and QMessageBox.question(self.root,"Server Transfer",f"Copy {len(names)} item(s) to {dst.device_display_name()}?")!=QMessageBox.StandardButton.Yes:return
        for name in names:
            entry=next((e for e in src.remote_entries if e.filename==name),None)
            if not entry or not (stat.S_ISREG(entry.st_mode) or stat.S_ISDIR(entry.st_mode)):
                QMessageBox.information(self.root,'Server Transfer','Symbolic links and special files are not supported.');continue
            row=self.table.rowCount();self.table.insertRow(row)
            for i,v in enumerate((name,src.connected_host+' → '+dst.connected_host,'Queued','0%')):self.table.setItem(row,i,QTableWidgetItem(v))
            self.mirrors[row]=[(src,src.add_transfer(name,"Outgoing → "+dst.connected_host,"Queued")),(dst,dst.add_transfer(name,"Incoming ← "+src.connected_host,"Queued"))]
            self.pending.append((src,dst,src.ssh,dst.ssh,posixpath.join(src.remote_path,name),posixpath.join(folder,name),row))
        self.next()
    def next(self):
        if self.worker and self.worker.isRunning():return
        if not self.pending:return
        src,dst,a,b,path,target,row=self.pending.pop(0)
        if src.ssh is not a or dst.ssh is not b:
            self.mirror(row,2,'Failed — connection changed');QTimer.singleShot(0,self.next);return
        temp=posixpath.join(posixpath.dirname(target),'.sftp-manager-'+uuid.uuid4().hex+'.part')
        record={'identity':dst.cleanup_identity(),'path':temp,'relay_tree':True};prefs=self.root.preferences
        records=json.loads(prefs.value('pending_upload_cleanup','[]'));records.append(record);prefs.setValue('pending_upload_cleanup',json.dumps(records));prefs.sync()
        worker=RelayWorker(a,b,path,target,temp,self.root);self.worker=worker;self.active_row=row;self.mirror(row,2,'Running');self.active_direction=1 if src is self.root else 2;self.paint_arrows('#48c878')
        dialog=QDialog(self.root);dialog.setWindowTitle('Active Server Transfer');layout=QVBoxLayout(dialog);layout.addWidget(QLabel(posixpath.basename(path)));bar=QProgressBar();self.bar=bar;self.update_style();layout.addWidget(bar)
        for name,fn in [('Pause / Resume',self.pause),('Cancel',self.cancel),('Hide',dialog.hide)]:
            button=QPushButton(name);button.clicked.connect(fn);layout.addWidget(button)
        if self.root.preferences.value('relay_popup',True,type=bool):dialog.show()
        self.root.globe_movie.setPaused(not self.root.animate_globe);self.root.globe2_movie.setPaused(not self.root.animate_globe)
        def progress(n,total):
            pct=int(n*100/total) if total else 100;bar.setValue(pct);self.mirror(row,3,str(pct)+'%');self.root.status.setText(f'Server transfer: {posixpath.basename(path)} | {pct}%')
        def done(error,pending):
            if not pending:
                records=json.loads(prefs.value('pending_upload_cleanup','[]'));prefs.setValue('pending_upload_cleanup',json.dumps([r for r in records if r!=record]));prefs.sync()
            self.mirror(row,2,'Failed: '+error if error else 'Complete');self.paint_arrows('#e05a5a' if error else '#48c878');self.active_direction=0;self.arrow_timer.stop();QTimer.singleShot(900,lambda:self.paint_arrows() if not self.active_direction else None);self.bar=None;dialog.close();dialog.deleteLater();self.root.globe_movie.setPaused(True);self.root.globe2_movie.setPaused(True)
            if not error:self.mirror(row,3,'100%')
            self.root.record_event('Server transfer '+('failed: '+error if error else 'completed: '+target),'ERROR' if error else 'OK')
            if dst.ssh is b:dst.refresh_remote()
            if error and error!='Cancelled':QMessageBox.warning(self.root,'Server Transfer',error+ ('\nIncomplete file cleanup pending.' if pending else ''))
        worker.progress.connect(progress);worker.result.connect(done);worker.finished.connect(self.next);worker.start()
    def pause(self):
        if self.worker and self.worker.isRunning():
            if self.worker.pause.is_set():self.worker.pause.clear();self.paint_arrows('#48c878');self.mirror(self.active_row,2,'Running')
            else:self.worker.pause.set();self.paint_arrows('#e5b83d');self.mirror(self.active_row,2,'Paused')
    def cancel(self):
        if self.worker and self.worker.isRunning():self.worker.cancel.set();self.worker.pause.clear()
