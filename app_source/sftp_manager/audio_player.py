from .media_types import AUDIO, VIDEO
import posixpath, stat, os, shutil
from pathlib import Path
from PySide6.QtGui import QPixmap,QMovie
from PySide6.QtCore import Qt,QUrl,QTimer
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QSlider,QListWidget,QFileDialog,QMessageBox
from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
from .media_bridge import MediaBridge
from .dual import DeviceTable

class Playlist(QListWidget):
    def __init__(self,owner):
        super().__init__();self.owner=owner;self.setAcceptDrops(True)
    def dragEnterEvent(self,e):
        if isinstance(e.source(),DeviceTable):e.acceptProposedAction()
    def dragMoveEvent(self,e):
        if isinstance(e.source(),DeviceTable):e.acceptProposedAction()
    def dropEvent(self,e):
        if isinstance(e.source(),DeviceTable):self.owner.add(e.source().owner,False);e.acceptProposedAction()

class AudioPlayer(QDialog):
    def __init__(self,root):
        super().__init__(root);self.setWindowTitle('SFTP Manager Audio Player');self.setModal(False);self.resize(350,490);self.tracks=[];self.bridge=None;self.current=-1;self.disc_paths=set();self.disc_folders=set()
        l=QVBoxLayout(self);self.display=QLabel('READY • CHOOSE AUDIO');self.display.setStyleSheet('background:#090b10;color:#69ff8c;padding:14px;font-weight:bold');self.display.setWordWrap(True);panel=QHBoxLayout();panel.setSpacing(0);panel.addWidget(self.display,1);self.disc=QLabel();self.disc.setFixedSize(64,76);self.disc.setStyleSheet('background:#090b10');self.disc.setAlignment(Qt.AlignmentFlag.AlignCenter);panel.addWidget(self.disc);self.disc.hide();l.addLayout(panel)
        self.disc_pix=QPixmap(str(Path(__file__).parent/'assets/optical_disc.png'));self.disc_movie=QMovie(str(Path(__file__).parent/'assets/optical_disc.gif'));self.disc_movie.setScaledSize(self.disc_pix.size());self.destroyed.connect(lambda *_: [shutil.rmtree(d,ignore_errors=True) for d in self.disc_folders])
        self.player=QMediaPlayer(self);self.audio=QAudioOutput(self);self.audio.setVolume(.7);self.player.setAudioOutput(self.audio);self.player.playbackStateChanged.connect(self.disc_state)
        self.seek=QSlider(Qt.Orientation.Horizontal);l.addWidget(self.seek);self.seek.setRange(0,0);self.player.durationChanged.connect(lambda n:self.seek.setRange(0,min(n,2147483647)));self.player.positionChanged.connect(lambda n:self.seek.setValue(n) if not self.seek.isSliderDown() else None);self.seek.sliderReleased.connect(lambda:self.player.setPosition(self.seek.value()))
        row=QHBoxLayout();l.addLayout(row)
        for text,fn in [('Previous',lambda:self.play(self.current-1)),('Play',self.player.play),('Pause',self.player.pause),('Stop',self.player.stop),('Next',lambda:self.play(self.current+1))]:
            b=QPushButton(text);b.clicked.connect(fn);row.addWidget(b)
        volume=QSlider(Qt.Orientation.Horizontal);volume.setRange(0,100);volume.setValue(70);volume.valueChanged.connect(lambda n:self.audio.setVolume(n/100));l.addWidget(QLabel('Volume'));l.addWidget(volume)
        b=QPushButton('Download Selected Track');b.clicked.connect(self.download);l.addWidget(b)
        l.addWidget(QLabel('PLAYLIST — drag remote audio files here'));self.list=Playlist(self);l.addWidget(self.list,1);self.list.itemDoubleClicked.connect(lambda *_:self.play(self.list.currentRow()))
        self.player.mediaStatusChanged.connect(lambda status:self.play(self.current+1) if status==QMediaPlayer.MediaStatus.EndOfMedia else None);self.player.errorOccurred.connect(lambda _,msg:self.display.setText(msg))
        b=QPushButton('Remove selected');b.clicked.connect(self.remove);l.addWidget(b)
        self.timer=QTimer(self);self.timer.timeout.connect(self.check);self.timer.start(1000)
    def disc_state(self,state):
        if self.disc.isHidden(): return
        if state==QMediaPlayer.PlaybackState.PlayingState:
            self.disc.setMovie(self.disc_movie);self.disc_movie.start()
        else:
            self.disc_movie.stop();self.disc.setPixmap(self.disc_pix)
    def add_disc(self,owner,ssh,folder,numbers,play):
        first=len(self.tracks);self.disc_folders.add(folder)
        for n in numbers:
            path=os.path.join(folder,f'track{n:02d}.wav');self.disc_paths.add(path);self.tracks.append((owner,ssh,path,os.path.getsize(path)));self.list.addItem(f'Track {n:02d} — Audio CD — '+owner.connected_host)
        if play:self.play(first)
    def discard_disc(self,path):
        if path in self.disc_paths:
            self.disc_paths.discard(path)
            try:os.remove(path)
            except OSError:pass
            folder=os.path.dirname(path)
            try:os.rmdir(folder);self.disc_folders.discard(folder)
            except OSError:pass
    def add(self,owner,play):
        first=len(self.tracks)
        for idx in owner.file_table.selectionModel().selectedRows():
            name=owner.file_table.item(idx.row(),0).text();entry=next((e for e in owner.remote_entries if e.filename==name),None)
            if entry and stat.S_ISREG(entry.st_mode) and name.lower().endswith(AUDIO) and entry.st_size:
                self.tracks.append((owner,owner.ssh,posixpath.join(owner.remote_path,name),entry.st_size));self.list.addItem(name+' — '+owner.connected_host)
        if play and len(self.tracks)>first:self.play(first)
    def check(self):
        active = self.tracks[self.current] if 0 <= self.current < len(self.tracks) else None
        for i in range(len(self.tracks)-1,-1,-1):
            owner,ssh,_,_=self.tracks[i]
            if owner.ssh is not ssh or not ssh or not ssh.get_transport() or not ssh.get_transport().is_active():
                if i == self.current:
                    self.stop(); self.current=-1; self.seek.setRange(0,0); self.display.setText('Source disconnected')
                elif i < self.current: self.current-=1
                self.discard_disc(self.tracks[i][2]);self.tracks.pop(i); self.list.takeItem(i)
        if not self.tracks: self.display.setText('READY • CHOOSE AUDIO')
    def stop(self):
        self.player.stop();self.player.setSource(QUrl());self.disc_movie.stop();self.disc.hide();
        if self.bridge:self.bridge.close();self.bridge=None
    def play(self,i):
        if not 0<=i<len(self.tracks):return
        self.stop();self.current=i;owner,ssh,path,size=self.tracks[i]
        if owner.ssh is not ssh or not ssh.get_transport() or not ssh.get_transport().is_active():self.display.setText('Source unavailable');return
        if path in self.disc_paths:
            self.disc.setPixmap(self.disc_pix);self.disc.show();self.list.setCurrentRow(i);self.display.setText('NOW PLAYING\n'+os.path.basename(path)+'\n'+owner.connected_host);self.player.setSource(QUrl.fromLocalFile(path));self.player.play();return
        self.bridge=MediaBridge(ssh,path,size);self.list.setCurrentRow(i);self.display.setText('NOW PLAYING\n'+posixpath.basename(path)+'\n'+owner.connected_host);self.player.setSource(QUrl(self.bridge.url));self.player.play()
    def remove(self):
        i=self.list.currentRow()
        if i<0:return
        if i==self.current:self.stop();self.current=-1
        elif i<self.current:self.current-=1
        self.discard_disc(self.tracks[i][2]);self.tracks.pop(i);self.list.takeItem(i)
    def download(self):
        i=self.list.currentRow()
        if i<0:return
        owner,ssh,path,_=self.tracks[i]
        if owner.ssh is not ssh:return QMessageBox.warning(self,'Download','Source disconnected')
        name=posixpath.basename(path);dest,_=QFileDialog.getSaveFileName(self,'Save track',name)
        if dest and os.path.exists(dest) and QMessageBox.question(self,'Overwrite?','Replace existing local file?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        if dest and path in self.disc_paths:
            try:shutil.copyfile(path,dest)
            except OSError as exc:QMessageBox.warning(self,'Download',str(exc))
            return
        if dest:owner.start_transfer('Download',path,dest,name)
    def closeEvent(self,e):self.stop();super().closeEvent(e)

def open_audio(owner,play):
    root=getattr(owner,'dual_root',None) or owner
    if not getattr(root,'audio_player',None):root.audio_player=AudioPlayer(root)
    root.audio_player.add(owner,play);root.audio_player.show();root.audio_player.raise_()


def open_disc_audio(owner,ssh,folder,numbers,play):
    root=getattr(owner,'dual_root',None) or owner
    if not getattr(root,'audio_player',None):root.audio_player=AudioPlayer(root)
    root.audio_player.add_disc(owner,ssh,folder,numbers,play);root.audio_player.show();root.audio_player.raise_()
