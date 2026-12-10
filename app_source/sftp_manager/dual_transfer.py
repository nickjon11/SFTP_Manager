"""Experimental bounded-memory remote-to-remote file copy."""
import posixpath, uuid, stat, errno
from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtWidgets import QPushButton, QMessageBox, QProgressDialog
class Relay(QThread):
    progress=Signal(int); result=Signal(str)
    def __init__(self,source,dest,paths,target,parent):
        super().__init__(parent); self.source=source; self.dest=dest; self.paths=paths; self.target=target
    def run(self):
        a=b=None; temp=None
        try:
            a=self.source.open_sftp(); b=self.dest.open_sftp()
            a.get_channel().settimeout(60); b.get_channel().settimeout(60)
            for path in self.paths:
                if self.isInterruptionRequested():raise InterruptedError('Cancelled')
                info=a.stat(path)
                if not stat.S_ISREG(info.st_mode):raise ValueError('Only regular files are supported in this preview.')
                target=posixpath.join(self.target,posixpath.basename(path))
                try:b.stat(target)
                except IOError as e:
                    if e.errno!=errno.ENOENT:raise
                else:raise FileExistsError('Destination exists: '+target)
                temp=posixpath.join(self.target,'.sftp-manager-'+uuid.uuid4().hex+'.part')
                with a.open(path,'rb') as src,b.open(temp,'wx') as dst:
                    count=0
                    while True:
                        if self.isInterruptionRequested():raise InterruptedError('Cancelled')
                        chunk=src.read(256*1024)
                        if not chunk:break
                        dst.write(chunk); count+=len(chunk); self.progress.emit(int(100*count/max(1,info.st_size)))
                if count!=info.st_size or b.stat(temp).st_size!=count:raise IOError('Size verification failed')
                b.rename(temp,target); temp=None
            self.result.emit('Transfer completed.')
        except Exception as e:
            msg=str(e) or type(e).__name__
            if temp and b:
                try:b.remove(temp)
                except Exception:msg+='\nIncomplete file may remain: '+temp
            self.result.emit(msg)
        finally:
            for c in (a,b):
                if c:
                    try:c.close()
                    except Exception:pass

def install(main,other):
    def copy(src,dst):
        if not src.sftp or not dst.sftp:return
        if getattr(main,'relay_worker',None) and main.relay_worker.isRunning():return
        paths=[posixpath.join(src.remote_path,src.file_table.item(i.row(),0).text()) for i in src.file_table.selectionModel().selectedRows()]
        if not paths:return
        if QMessageBox.question(main,'Server Transfer',f'Copy {len(paths)} selected file(s) to {dst.connected_host}:{dst.remote_path}?')!=QMessageBox.StandardButton.Yes:return
        worker=Relay(src.ssh,dst.ssh,paths,dst.remote_path,main); main.relay_worker=worker
        dialog=QProgressDialog('Copying between servers…','Cancel',0,100,main); dialog.setWindowModality(Qt.WindowModality.NonModal); dialog.setAutoClose(False); dialog.setAutoReset(False); dialog.show()
        worker.progress.connect(dialog.setValue); dialog.canceled.connect(worker.requestInterruption)
        def finish(message):
            dialog.close(); main.record_event(message); QMessageBox.information(main,'Server Transfer',message)
            if dst.sftp:dst.refresh_remote()
        worker.result.connect(finish); worker.start()
    wrapper=main.pages.widget(2)
    for panel,src,dst in ((wrapper.layout().itemAt(0).widget(),main,other),(wrapper.layout().itemAt(1).widget(),other,main)):
        button=QPushButton('Copy selected to other device'); panel.layout().insertWidget(1,button); button.clicked.connect(lambda checked=False,s=src,d=dst:copy(s,d))
