"""Linux audio CD import using the already authenticated SSH transport."""
import tempfile, shutil, hashlib, os, posixpath, re, shlex, stat, threading, time
from PySide6.QtCore import QThread, Signal, Qt, QTimer
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QAbstractItemView, QComboBox, QLineEdit,
    QFileDialog, QMessageBox, QProgressBar, QMenu)


def parse_tracks(text):
    return [(int(m[1]), m[2]) for m in re.finditer(r'^\s*(\d+)\.\s+\d+\s+\[(\d+:\d+\.\d+)\]', text, re.M)]


def quote(s): return shlex.quote(str(s))


class OpticalWorker(QThread):
    message = Signal(str)
    progress = Signal(int)
    tracks = Signal(object)
    outcome = Signal(str)

    def __init__(self, source, device, parent, job=None):
        super().__init__(parent)
        self.source, self.device, self.job = source, device, job
        self.cancel = threading.Event()

    def check(self):
        if self.cancel.is_set(): raise InterruptedError('Cancelled')

    def command(self, cmd, limit=1800, poll=None):
        self.check()
        transport = self.source.get_transport()
        if not transport or not transport.is_active(): raise IOError('SSH connection lost')
        ch = transport.open_session(timeout=10)
        output = bytearray(); start = time.monotonic(); next_poll = start
        try:
            ch.set_combine_stderr(True); ch.exec_command('LC_ALL=C SYSTEMD_PAGER=cat SYSTEMD_COLORS=0 PAGER=cat TERM=dumb timeout '+str(limit)+'s sh -c '+quote(cmd))
            while True:
                if self.cancel.is_set():
                    raise InterruptedError('Cancelled; SSH channel closed (remote process may run until timeout)')
                if poll and time.monotonic() >= next_poll:
                    poll(); next_poll = time.monotonic() + .5
                if ch.recv_ready():
                    output.extend(ch.recv(65536)); del output[:-262144]
                elif ch.exit_status_ready(): break
                elif ch.closed: raise IOError('SSH channel closed')
                elif time.monotonic()-start > limit+15: raise TimeoutError('Remote command timed out')
                else: time.sleep(.08)
            result = output.decode(errors='replace').replace('\r','')
            if ch.recv_exit_status()!=0: raise IOError(result[-1800:] or 'Remote command failed')
            return result
        finally: ch.close()

    def probe(self):
        d=quote(self.device)
        info=self.command('udevadm info --query=property --name='+d,15)
        if not re.search(r'^ID_CDROM_MEDIA_TRACK_COUNT_AUDIO=[1-9]\d*$',info,re.M):
            raise IOError('No audio CD detected. For a data disc, mount it on the host and browse its mount path.')
        return parse_tracks(self.command('command -v cdparanoia >/dev/null || { echo "Install cdparanoia on the remote host first."; exit 1; }; cdparanoia -Q -d '+d,60))

    def run(self):
        error=''; a=b=None; temp=None; completed=0
        try:
            tracks=self.probe()
            if not tracks: raise IOError('No readable audio tracks found')
            if self.job is None:
                self.tracks.emit(tracks); return
            numbers,fmt,destination,folder,expected=self.job
            if tracks!=expected: raise IOError('Disc track layout changed; refresh before importing')
            if not set(numbers)<=set(n for n,_ in tracks): raise IOError('Invalid track selection')
            if fmt!='wav': self.command('command -v ffmpeg >/dev/null || { echo "Install ffmpeg on the remote host first."; exit 1; }',15)
            a=self.source.open_sftp(); a.get_channel().settimeout(30)
            if destination:
                b=destination.open_sftp(); b.get_channel().settimeout(30)
                if not stat.S_ISDIR(b.stat(folder).st_mode): raise IOError('Destination is not a directory')
            elif not os.path.isdir(folder): raise IOError('Destination is not a directory')
            temp=self.command('mktemp -d /tmp/sftp-cd.XXXXXXXXXX',15).strip()
            if not re.fullmatch(r'/tmp/sftp-cd\.[A-Za-z0-9]{10}',temp):
                temp=None; raise IOError('Unexpected staging directory')
            for i,n in enumerate(numbers):
                self.check(); name=f'track{n:02d}.{fmt}'; wav=temp+'/track.wav'; src=temp+'/'+name
                target=posixpath.join(folder,name) if b else os.path.join(folder,name)
                self.message.emit(f'Extracting track {n} ({i+1}/{len(numbers)})')
                duration=dict(tracks)[n]
                minutes, rest=duration.split(':'); seconds, frames=rest.split('.')
                expected_bytes=(int(minutes)*60*75+int(seconds)*75+int(frames))*2352+44
                def extraction_progress():
                    try: written=a.stat(wav).st_size
                    except FileNotFoundError: return
                    self.progress.emit(int(100*(i+0.65*min(written/max(expected_bytes,1),1))/len(numbers)))
                self.command('cdparanoia -d '+quote(self.device)+' '+str(n)+' '+quote(wav), poll=extraction_progress)
                self.progress.emit(int(100*(i+.65)/len(numbers)))
                if fmt!='wav':
                    self.message.emit('Converting '+name)
                    codec='-c:a flac' if fmt=='flac' else '-c:a libmp3lame -b:a 320k'
                    self.command('ffmpeg -nostdin -v error -n -i '+quote(wav)+' '+codec+' '+quote(src))
                else: src=wav
                self.progress.emit(int(100*(i+.75)/len(numbers)))
                self.message.emit('Transferring '+name)
                size=a.stat(src).st_size; digest=hashlib.sha256(); created=False
                try:
                    with a.open(src,'rb') as reader:
                        writer=b.open(target,'wbx') if b else open(target,'xb')
                        created=True
                        with writer:
                            count=0
                            while True:
                                self.check(); data=reader.read(262144)
                                if not data: break
                                writer.write(data); digest.update(data); count+=len(data)
                                self.progress.emit(int(100*(i+.75+.20*count/max(size,1))/len(numbers)))
                    if count!=size: raise IOError('Incomplete transfer')
                    self.message.emit('Verifying SHA256 — '+name)
                    self.progress.emit(int(100*(i+.95)/len(numbers)))
                    verify=hashlib.sha256()
                    with (b.open(target,'rb') if b else open(target,'rb')) as reader:
                        while True:
                            self.check(); data=reader.read(262144)
                            if not data: break
                            verify.update(data)
                    if digest.digest()!=verify.digest(): raise IOError('SHA256 verification failed')
                except Exception:
                    if created:
                        try: b.remove(target) if b else os.remove(target)
                        except Exception: raise IOError('Import interrupted; incomplete destination may remain: '+target)
                    raise
                completed+=1
                a.remove(wav)
                if src!=wav: a.remove(src)
                self.progress.emit(int(100*completed/len(numbers)))
        except Exception as exc: error=str(exc) or type(exc).__name__
        finally:
            if temp and a:
                try:
                    for name in a.listdir(temp):
                        if name in ('track.wav',) or re.fullmatch(r'track\d+\.(wav|flac|mp3)',name): a.remove(temp+'/'+name)
                    a.rmdir(temp)
                except Exception: error+=( '\n' if error else '')+'Remote staging cleanup incomplete: '+temp
            for client in (a,b):
                if client:
                    try: client.close()
                    except Exception: pass
            if self.job and error: error+=f'\n{completed} verified track(s) retained.'
            self.outcome.emit(error)


class OpticalDialog(QDialog):
    def __init__(self, owner, device):
        super().__init__(owner); self.owner=owner; self.device=device; self.source=owner.ssh; self.worker=None; self.track_list=[]; self.row=None; self.closing=False; self.playback=None
        self.setWindowTitle('SFTP Manager — Optical Media Manager'); self.resize(620,500); self.setModal(False)
        layout=QVBoxLayout(self); title=QLabel('  OPTICAL MEDIA MANAGER — '+device); title.setObjectName('sectionTitle'); layout.addWidget(title)
        layout.addWidget(QLabel('Source: '+owner.connected_host+' • Audio CD'))
        self.table=QTableWidget(0,2); self.table.setHorizontalHeaderLabels(['Track','Duration (min:sec.frames)']); self.table.horizontalHeader().setStretchLastSection(True); self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection); self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); layout.addWidget(self.table,1); self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu); self.table.customContextMenuRequested.connect(self.track_menu)
        controls=QHBoxLayout(); layout.addLayout(controls)
        self.refresh=QPushButton('Refresh Disc'); self.refresh.clicked.connect(self.probe); controls.addWidget(self.refresh)
        all_btn=QPushButton('Select All'); all_btn.clicked.connect(self.table.selectAll); controls.addWidget(all_btn)
        self.format=QComboBox(); self.format.addItems(['WAV','FLAC','MP3']); controls.addWidget(self.format)
        self.dest=QComboBox(); self.dest.addItem('Source device',owner); self.dest.addItem('Local computer',None)
        peer=owner.primary or owner.secondary
        if peer and peer.ssh and peer.sftp: self.dest.addItem('Other device — '+peer.connected_host,peer)
        layout.addWidget(self.dest); self.folder=QLineEdit(); self.folder.setPlaceholderText('Existing destination folder'); layout.addWidget(self.folder)
        self.sessions={id(self.dest.itemData(i)): self.dest.itemData(i).ssh for i in range(self.dest.count()) if self.dest.itemData(i) is not None}
        self.dest.currentIndexChanged.connect(self.destination_changed); self.destination_changed()
        browse=QPushButton('Browse local folder…'); browse.clicked.connect(self.browse); layout.addWidget(browse)
        self.status=QLabel('Detecting disc…'); self.status.setWordWrap(True); self.status.setMaximumHeight(80); layout.addWidget(self.status)
        self.bar=QProgressBar(); layout.addWidget(self.bar)
        self.elapsed=QLabel("Elapsed: 00:00"); layout.addWidget(self.elapsed); self.clock=QTimer(self); self.clock.timeout.connect(self.tick); self.started=0
        buttons=QHBoxLayout(); layout.addLayout(buttons); self.start=QPushButton('Import Selected Tracks'); self.start.clicked.connect(self.import_tracks); buttons.addWidget(self.start)
        self.stop=QPushButton('Cancel'); self.stop.clicked.connect(self.cancel_job); buttons.addWidget(self.stop)
        self.probe()

    def tick(self):
        seconds=int(time.monotonic()-self.started); self.elapsed.setText(f"Elapsed: {seconds//60:02d}:{seconds%60:02d}")

    def destination_changed(self):
        target=self.dest.currentData(); self.folder.setText(target.remote_path if target else os.path.expanduser('~'))

    def browse(self):
        if self.dest.currentData() is not None: return QMessageBox.information(self,'Remote folder','Enter an existing remote folder path, or navigate to it in My Files before opening this window.')
        path=QFileDialog.getExistingDirectory(self,'Import destination',self.folder.text())
        if path: self.folder.setText(path)

    def launch(self,job=None):
        if self.worker and self.worker.isRunning(): return
        if self.owner.ssh is not self.source: return QMessageBox.warning(self,'Disconnected','Reconnect and reopen Optical Media Manager.')
        self.start.setEnabled(False); self.refresh.setEnabled(False); self.stop.setEnabled(True); self.stop.setText("Cancel"); self.bar.setValue(0)
        self.started=time.monotonic(); self.tick(); self.clock.start(1000)
        self.worker=OpticalWorker(self.source,self.device,self,job); self.worker.tracks.connect(self.show_tracks); self.worker.message.connect(self.status.setText); self.worker.progress.connect(self.update_progress); self.worker.outcome.connect(self.handle_worker_outcome); self.worker.finished.connect(self.ready); self.worker.start()

    def probe(self):
        if self.worker and self.worker.isRunning(): return
        self.row=None; self.track_list=[]; self.table.setRowCount(0); self.launch()

    def show_tracks(self,tracks):
        self.track_list=tracks; self.table.setRowCount(len(tracks))
        for i,(n,d) in enumerate(tracks):
            self.table.setItem(i,0,QTableWidgetItem(f'Track {n:02d}')); self.table.setItem(i,1,QTableWidgetItem(d))
        self.table.selectAll(); self.status.setText(f'{len(tracks)} audio tracks detected')

    def import_tracks(self):
        numbers=[self.track_list[i.row()][0] for i in self.table.selectionModel().selectedRows()]; folder=self.folder.text().strip(); target=self.dest.currentData()
        if not numbers or not folder: return QMessageBox.warning(self,'Import','Select tracks and a destination folder.')
        if target and (not target.ssh or target.ssh is not self.sessions.get(id(target))): return QMessageBox.warning(self,'Import','Destination disconnected.')
        if self.owner.ssh is not self.source: return QMessageBox.warning(self,'Import','Source disconnected.')
        self.target_owner=target
        self.row=self.owner.add_transfer('Audio CD — '+str(len(numbers))+' tracks','Import','Running')
        self.launch((sorted(numbers),self.format.currentText().lower(),target.ssh if target else None,folder,list(self.track_list)))

    def update_progress(self,p):
        self.bar.setValue(p)
        if self.row is not None and self.owner.queue.item(self.row,3): self.owner.queue.item(self.row,3).setText(str(p)+'%')

    def handle_worker_outcome(self,error):
        if self.playback:
            folder, numbers, play = self.playback; self.playback=None
            if error or self.closing:
                shutil.rmtree(folder,ignore_errors=True); self.status.setText(error or "Cancelled"); return
            from .audio_player import open_disc_audio
            open_disc_audio(self.owner,self.source,folder,numbers,play); self.status.setText("Tracks ready in Audio Player"); return
        if self.row is not None:
            self.owner.queue.item(self.row,2).setText('Cancelled' if error.startswith('Cancelled') else 'Failed' if error else 'Complete')
            self.status.setText(error or 'Import complete — SHA256 verified'); self.owner.record_event('Optical import: '+(error or 'Complete'))
            target=getattr(self,'target_owner',None)
            if target and target.ssh is self.sessions.get(id(target)) and target.sftp: target.refresh_remote()
        elif error: self.status.setText(error)

    def track_menu(self,point):
        if self.worker and self.worker.isRunning(): return
        if not self.table.selectedItems(): return
        item=self.table.itemAt(point)
        if item and not item.isSelected(): self.table.selectRow(item.row())
        menu=QMenu(self); menu.addAction('Play Audio',lambda: self.prepare_audio(True)); menu.addAction('Add to Playlist',lambda: self.prepare_audio(False)); menu.exec(self.table.viewport().mapToGlobal(point))

    def prepare_audio(self,play):
        numbers=sorted(self.track_list[i.row()][0] for i in self.table.selectionModel().selectedRows())
        if not numbers or self.owner.ssh is not self.source: return
        folder=tempfile.mkdtemp(prefix='sftp-disc-play-'); self.playback=(folder,numbers,play); self.row=None
        self.launch((numbers,'wav',None,folder,list(self.track_list)))

    def ready(self):
        self.tick(); self.clock.stop()
        self.refresh.setEnabled(True); self.start.setEnabled(bool(self.track_list)); self.stop.setEnabled(True); self.stop.setText('Close')
        if self.closing: QTimer.singleShot(0,self.reject)
    def cancel_job(self):
        if self.worker and self.worker.isRunning():
            self.closing=True; self.worker.cancel.set(); self.status.setText('Cancelling…'); self.stop.setEnabled(False)
        else: self.reject()
    def reject(self):
        if self.worker and self.worker.isRunning(): self.cancel_job(); return
        super().reject()
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning(): self.cancel_job(); event.ignore()
        else: super().closeEvent(event)
