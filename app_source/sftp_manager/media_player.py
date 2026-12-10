from PySide6.QtCore import Qt, QUrl, QTimer, QEvent
from PySide6.QtGui import QShortcut, QKeySequence, QCursor
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QSlider, QComboBox, QWidget, QApplication, QMenu)
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
from PySide6.QtMultimediaWidgets import QVideoWidget
from .media_bridge import MediaBridge

class MediaPlayer(QDialog):
    def __init__(self, parent, ssh, path, size, host):
        super().__init__(parent)
        self.setWindowTitle('SFTP Manager — Media Player (Preview)')
        self.setWindowFlag(Qt.WindowType.Window, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setModal(False); self.resize(800,520)
        self.full=False; self.saved_geometry=None; self.saved_state=None
        self.layout_=QVBoxLayout(self)
        self.heading=QLabel('SFTP MEDIA PLAYER — '+path.rsplit('/',1)[-1]); self.layout_.addWidget(self.heading)
        self.video=QVideoWidget(); self.layout_.addWidget(self.video,1)
        self.player=QMediaPlayer(self); self.audio=QAudioOutput(self); self.audio.setVolume(.7)
        self.player.setAudioOutput(self.audio); self.player.setVideoOutput(self.video)
        self.controls=QWidget(); self.controls.setStyleSheet('QWidget {background:#181324;color:white;} QPushButton,QComboBox {background:#302341;border:1px solid #9476c3;padding:5px;}')
        self.layout_.addWidget(self.controls); panel=QVBoxLayout(self.controls)
        self.seek=QSlider(Qt.Orientation.Horizontal); self.seek.setRange(0,0); panel.addWidget(self.seek)
        self.seek.sliderReleased.connect(lambda:self.player.setPosition(self.seek.value()))
        self.player.durationChanged.connect(lambda n:self.seek.setRange(0,min(n,2147483647)))
        self.player.positionChanged.connect(self.position)
        self.time=QLabel('00:00 / 00:00'); panel.addWidget(self.time)
        row=QHBoxLayout(); panel.addLayout(row)
        self.play_button=QPushButton('Pause'); self.play_button.clicked.connect(self.toggle_play); row.addWidget(self.play_button)
        for name,fn in [('−10s',lambda:self.skip(-10000)),('+10s',lambda:self.skip(10000)),('Stop',self.player.stop)]:
            b=QPushButton(name); b.clicked.connect(fn); row.addWidget(b)
        self.mute=QPushButton('Mute'); self.mute.clicked.connect(self.toggle_mute); row.addWidget(self.mute)
        self.vol=QSlider(Qt.Orientation.Horizontal); self.vol.setRange(0,100); self.vol.setValue(int(parent.preferences.value("media_volume","70"))); self.audio.setVolume(self.vol.value()/100); self.vol.valueChanged.connect(lambda n:self.audio.setVolume(n/100)); row.addWidget(self.vol)
        self.speed=QComboBox(); self.speed.addItems(['0.25x','0.5x','0.75x','1x','1.25x','1.5x','1.75x','2x']); self.speed.setCurrentText(parent.preferences.value("media_speed","1x")); self.player.setPlaybackRate(float(self.speed.currentText()[:-1])); self.speed.currentTextChanged.connect(lambda s:self.player.setPlaybackRate(float(s[:-1]))); row.addWidget(self.speed)
        self.options=QPushButton('Options'); self.options.clicked.connect(self.show_options); row.addWidget(self.options)
        self.full_button=QPushButton('Fullscreen'); self.full_button.clicked.connect(self.toggle_full); row.addWidget(self.full_button)
        self.status=QLabel('Streaming via SFTP — '+host); panel.addWidget(self.status)
        self.player.mediaStatusChanged.connect(lambda s:self.status.setText('SFTP — '+s.name))
        self.player.errorOccurred.connect(lambda e,s:self.status.setText('Playback error: '+s))
        self.player.bufferProgressChanged.connect(lambda n:self.status.setText(f'Buffering: {n:.0%}') if self.player.mediaStatus()==QMediaPlayer.MediaStatus.BufferingMedia else None)
        self.timer=QTimer(self); self.timer.setSingleShot(True); self.timer.setInterval(3000); self.timer.timeout.connect(self.hide_controls)
        self.player.playbackStateChanged.connect(self.state_changed)
        self.shortcuts=[]
        for key,fn in [('Esc',self.exit_full),('F11',self.toggle_full),('Space',self.toggle_play),('Left',lambda:self.skip(-5000)),('Right',lambda:self.skip(5000)),('Up',lambda:self.vol.setValue(self.vol.value()+5)),('Down',lambda:self.vol.setValue(self.vol.value()-5))]:
            shortcut=QShortcut(QKeySequence(key),self); shortcut.setContext(Qt.ShortcutContext.WindowShortcut); shortcut.activated.connect(fn); self.shortcuts.append(shortcut)
        for widget in [self,self.video,self.controls,*self.controls.findChildren(QWidget)]:
            widget.setMouseTracking(True); widget.installEventFilter(self)
        self.bridge=MediaBridge(ssh,path,size)
        self.player.setSource(QUrl(self.bridge.url)); self.player.play()
    def reject(self):
        if self.full: self.exit_full()
        else: self.close()
    def toggle_play(self):
        if self.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState: self.player.pause()
        else: self.player.play()
    def toggle_mute(self):
        self.audio.setMuted(not self.audio.isMuted()); self.mute.setText('Unmute' if self.audio.isMuted() else 'Mute')
    def skip(self,delta):
        self.player.setPosition(max(0,min(self.player.duration(),self.player.position()+delta))); self.reveal()
    def state_changed(self,state):
        self.play_button.setText('Pause' if state==QMediaPlayer.PlaybackState.PlayingState else 'Play'); self.reveal()
    def toggle_full(self):
        if self.full: self.exit_full(); return
        self.saved_geometry=self.saveGeometry(); self.saved_state=self.windowState(); self.full=True
        self.heading.hide(); self.layout_.setContentsMargins(0,0,0,0); self.full_button.setText('Exit Fullscreen'); self.showFullScreen(); self.reveal()
    def exit_full(self):
        if not self.full: return
        self.full=False; self.timer.stop(); self.video.unsetCursor(); self.controls.show(); self.heading.show(); self.layout_.setContentsMargins(9,9,9,9)
        self.full_button.setText('Fullscreen'); self.showNormal(); self.restoreGeometry(self.saved_geometry); self.setWindowState(self.saved_state)
    def reveal(self):
        self.controls.show(); self.video.unsetCursor()
        if self.full: self.timer.start()
    def hide_controls(self):
        if not self.parent().preferences.value("media_hide_controls",True,type=bool):return
        if not self.full or self.player.playbackState()!=QMediaPlayer.PlaybackState.PlayingState: return
        if self.seek.isSliderDown() or self.vol.isSliderDown() or self.controls.underMouse() or QApplication.activePopupWidget() is not None:
            self.timer.start(); return
        self.controls.hide(); self.video.setCursor(Qt.CursorShape.BlankCursor)
    def eventFilter(self,obj,event):
        if event.type()==QEvent.Type.MouseMove and self.full: self.reveal()
        if obj is self.video and event.type()==QEvent.Type.MouseButtonDblClick:
            self.toggle_full(); return True
        return super().eventFilter(obj,event)
    def show_options(self):
        menu=QMenu(self)
        for label,tracks,active,setter in [('Audio tracks',self.player.audioTracks(),self.player.activeAudioTrack(),self.player.setActiveAudioTrack),('Subtitles',self.player.subtitleTracks(),self.player.activeSubtitleTrack(),self.player.setActiveSubtitleTrack)]:
            sub=menu.addMenu(label)
            if label=='Subtitles': sub.addAction('Off',lambda s=setter:s(-1))
            for i,track in enumerate(tracks):
                action=sub.addAction(f'Track {i+1}',lambda n=i,s=setter:s(n)); action.setCheckable(True); action.setChecked(i==active)
            if not tracks: sub.addAction('No tracks available').setEnabled(False)
        aspect=menu.addMenu('Aspect ratio')
        for label,mode in [('Fit',Qt.AspectRatioMode.KeepAspectRatio),('Fill',Qt.AspectRatioMode.KeepAspectRatioByExpanding),('Stretch',Qt.AspectRatioMode.IgnoreAspectRatio)]:
            aspect.addAction(label,lambda m=mode:self.video.setAspectRatioMode(m))
        menu.exec(self.options.mapToGlobal(self.options.rect().topLeft())); self.reveal()
    def position(self,n):
        if not self.seek.isSliderDown(): self.seek.setValue(n)
        def fmt(ms): return f'{ms//60000:02}:{ms//1000%60:02}'
        self.time.setText(fmt(n)+' / '+fmt(self.player.duration()))
    def closeEvent(self,event):
        self.timer.stop(); self.player.stop(); self.player.setSource(QUrl()); self.bridge.close(); super().closeEvent(event)
