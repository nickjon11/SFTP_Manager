"""Experimental RFB 3.8 raw framebuffer viewer; trusted networks only."""
import socket, struct, queue, time, math
from pathlib import Path
from contextlib import ExitStack
import paramiko
from PySide6.QtCore import Qt, QThread, Signal, QTimer
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QDialog, QLabel, QVBoxLayout, QHBoxLayout, QPushButton, QCheckBox, QComboBox, QFrame, QSizePolicy, QMessageBox

class Worker(QThread):
    frame = Signal(QImage)
    status = Signal(str)
    failed = Signal(str)
    connected = Signal()
    def __init__(self, host, port, password, parent, ssh=None, transport=None):
        super().__init__(parent); self.host=host; self.port=port; self.password=password; self.events=queue.Queue(256); self.sock=None; self.ssh=ssh; self.transport=transport
    def send_event(self, data):
        try: self.events.put_nowait(data)
        except queue.Full: pass
    def stop(self):
        self.requestInterruption()
        if self.sock:
            try: self.sock.shutdown(socket.SHUT_RDWR)
            except Exception:
                try: self.sock.close()
                except Exception: pass
    def run(self):
        try:
            encrypted=bool(self.ssh or self.transport)
            with ExitStack() as stack:
                if self.transport is not None:
                    self.status.emit("Opening encrypted channel through existing SSH session…")
                    if not self.transport.is_active() or not self.transport.is_authenticated(): raise ValueError("Existing SSH session is no longer authenticated")
                    s=stack.enter_context(self.transport.open_channel("direct-tcpip", ("127.0.0.1",self.port), ("127.0.0.1",0), timeout=8))
                elif self.ssh:
                    user, ssh_port, secret = self.ssh
                    client = stack.enter_context(paramiko.SSHClient())
                    client.load_system_host_keys()
                    known = Path.home()/'.ssh'/'known_hosts'
                    if known.exists(): client.load_host_keys(str(known))
                    client.set_missing_host_key_policy(paramiko.RejectPolicy())
                    client.connect(self.host, port=ssh_port, username=user, password=secret or None, timeout=8, banner_timeout=8, auth_timeout=8, allow_agent=True, look_for_keys=True)
                    self.ssh=None; secret=None
                    s=stack.enter_context(client.get_transport().open_channel('direct-tcpip', ('127.0.0.1',self.port), ('127.0.0.1',0), timeout=8))
                else:
                    s=stack.enter_context(socket.create_connection((self.host,self.port), timeout=8))
                self.sock=s; s.settimeout(10)
                if self.isInterruptionRequested(): return
                def read(n):
                    if n>128*1024*1024: raise ValueError('Oversized server message')
                    b=bytearray()
                    while len(b)<n:
                        chunk=s.recv(n-len(b))
                        if not chunk: raise EOFError('Server disconnected')
                        b.extend(chunk)
                    return bytes(b)
                version=read(12)
                if version not in (b'RFB 003.008\n',b'RFB 003.889\n',b'RFB 003.007\n'): raise ValueError('Unsupported RFB version')
                s.sendall(b'RFB 003.008\n'); count=read(1)[0]; types=read(count)
                if 2 not in types: raise ValueError('Server must enable standard VNC password authentication')
                s.sendall(b'\x02'); challenge=read(16)
                from cryptography.hazmat.decrepit.ciphers.algorithms import TripleDES
                from cryptography.hazmat.primitives.ciphers import Cipher, modes
                key=bytes(int(f'{b:08b}'[::-1],2) for b in self.password.encode('latin-1')[:8].ljust(8,b'\0'))
                enc=Cipher(TripleDES(key*3),modes.ECB()).encryptor(); s.sendall(enc.update(challenge)+enc.finalize()); self.password=''
                if read(4)!=b'\0'*4: raise ValueError('VNC authentication failed')
                s.sendall(b'\x01'); w,h=struct.unpack('!HH',read(4)); read(16); n=struct.unpack('!I',read(4))[0]; read(n)
                if not 0<w<=8192 or not 0<h<=8192 or w*h>16777216: raise ValueError('Unsupported desktop dimensions')
                s.sendall(struct.pack('!BBBBBBBBHHHBBBxxx',0,0,0,0,32,24,0,1,255,255,255,16,8,0)); s.sendall(struct.pack('!BBHi',2,0,1,0))
                pixels=bytearray(w*h*4); self.connected.emit(); self.status.emit('Connected — encrypted VNC over SSH' if encrypted else 'Connected — unencrypted VNC')
                while not self.isInterruptionRequested():
                    while not self.events.empty(): s.sendall(self.events.get_nowait())
                    s.sendall(struct.pack('!BBHHHH',3,0,0,0,w,h)); kind=read(1)[0]
                    if kind==0:
                        read(1); count=struct.unpack('!H',read(2))[0]
                        for _ in range(count):
                            x,y,rw,rh,encoding=struct.unpack('!HHHHi',read(12))
                            if encoding!=0 or x+rw>w or y+rh>h: raise ValueError('Unsupported framebuffer update')
                            raw=read(rw*rh*4)
                            for j in range(rh):
                                offset=((y+j)*w+x)*4; pixels[offset:offset+rw*4]=raw[j*rw*4:(j+1)*rw*4]
                        self.frame.emit(QImage(bytes(pixels),w,h,w*4,QImage.Format.Format_RGB32).copy())
                    elif kind==2: pass
                    elif kind==3: read(3); read(struct.unpack('!I',read(4))[0])
                    else: raise ValueError('Unsupported server message')
                    self.msleep(100)
        except Exception as exc:
            if not self.isInterruptionRequested(): self.status.emit(str(exc) or type(exc).__name__); self.failed.emit(str(exc) or type(exc).__name__)
        finally: self.password=''; self.ssh=None; self.transport=None; self.sock=None

class Canvas(QLabel):
    def __init__(self, worker):
        super().__init__('Waiting for desktop…'); self.worker=worker; self.image=None; self.view_only=True; self.setAlignment(Qt.AlignmentFlag.AlignCenter); self.setFocusPolicy(Qt.FocusPolicy.StrongFocus); self.setMouseTracking(True); self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored); self.keys={}; self.last=(0,0)
    def update_frame(self,image): self.image=image; self.refresh()
    def refresh(self):
        if self.image is not None: self.setPixmap(QPixmap.fromImage(self.image).scaled(self.size(),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
    def resizeEvent(self,e): super().resizeEvent(e); self.refresh()
    def pointer(self,e):
        if self.view_only or self.image is None: return
        p=self.pixmap(); x=e.position().x()-(self.width()-p.width())/2; y=e.position().y()-(self.height()-p.height())/2
        x=max(0,min(self.image.width()-1,int(x*self.image.width()/max(1,p.width())))); y=max(0,min(self.image.height()-1,int(y*self.image.height()/max(1,p.height())))); self.last=(x,y); buttons=e.buttons(); mask=sum(bit for flag,bit in [(Qt.MouseButton.LeftButton,1),(Qt.MouseButton.MiddleButton,2),(Qt.MouseButton.RightButton,4)] if buttons & flag); self.worker.send_event(struct.pack('!BBHH',5,mask,x,y))
    def mousePressEvent(self,e): self.setFocus(); self.pointer(e)
    mouseReleaseEvent=pointer; mouseMoveEvent=pointer
    def wheelEvent(self,e):
        if self.view_only or self.image is None: return
        x,y=self.last; bit=8 if e.angleDelta().y()>0 else 16
        self.worker.send_event(struct.pack('!BBHH',5,bit,x,y)); self.worker.send_event(struct.pack('!BBHH',5,0,x,y))
    def release_inputs(self):
        for k in self.keys.values(): self.worker.send_event(struct.pack('!BBHI',4,0,0,k))
        self.keys.clear();
        if self.worker is None: return
        self.worker.send_event(struct.pack('!BBHH',5,0,*self.last))
    def focusOutEvent(self,e):
        self.release_inputs(); super().focusOutEvent(e)
    def set_control(self,enabled):
        if not enabled: self.release_inputs()
        self.view_only=not enabled
        if enabled: self.setFocus()
    def key(self,e,down):
        if self.view_only: return
        special={Qt.Key.Key_Return:0xff0d,Qt.Key.Key_Backspace:0xff08,Qt.Key.Key_Tab:0xff09,Qt.Key.Key_Escape:0xff1b,Qt.Key.Key_Left:0xff51,Qt.Key.Key_Up:0xff52,Qt.Key.Key_Right:0xff53,Qt.Key.Key_Down:0xff54,Qt.Key.Key_Shift:0xffe1,Qt.Key.Key_Control:0xffe3,Qt.Key.Key_Alt:0xffe9,Qt.Key.Key_Delete:0xffff,Qt.Key.Key_Meta:0xffe7,Qt.Key.Key_Home:0xff50,Qt.Key.Key_End:0xff57,Qt.Key.Key_PageUp:0xff55,Qt.Key.Key_PageDown:0xff56}
        k=special.get(e.key()); t=e.text()
        if k is None and len(t)==1 and 32<=ord(t)<=126: k=ord(t)
        if down and k is not None: self.keys[e.key()]=k
        if not down: k=self.keys.pop(e.key(),None)
        if k is not None: self.worker.send_event(struct.pack('!BBHI',4,down,0,k))
    def keyPressEvent(self,e): self.key(e,1)
    def keyReleaseEvent(self,e): self.key(e,0)

class Viewer(QDialog):
    def __init__(self,parent,host,port,password,ssh=None,transport=None):
        super().__init__(parent); self.setWindowTitle('SFTP Manager — Integrated VNC Viewer'); self.resize(1000,700); self.setWindowModality(Qt.WindowModality.NonModal); self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        from .app import icon
        self.setWindowIcon(icon('remote_desktop'))
        self.host,self.port,self.password,self.ssh,self.transport=host,port,password,ssh,transport
        self.identity=None
        if transport is not None:
            self.identity=(transport.get_username(),transport.get_remote_server_key().get_base64())
        self.worker=None; self.deadline=None; self.next_retry=0; self.ever_connected=False; self.closing=False; self.recovery=None
        layout=QVBoxLayout(self); self.canvas=Canvas(None); self.canvas.setMinimumSize(200,150)
        banner=QFrame(); banner.setStyleSheet('QFrame {background:#390080;border:2px outset #a78be0;} QLabel {color:white;border:none;background:transparent;}'); row=QHBoxLayout(banner); pic=QLabel(); pic.setPixmap(icon('remote_desktop').pixmap(36,36)); row.addWidget(pic); row.addWidget(QLabel('<b>REMOTE DESKTOP VIEWER</b><br>'+__import__('html').escape(host)),1); layout.addWidget(banner)
        bar=QHBoxLayout(); layout.addLayout(bar); self.mode=QComboBox(); self.mode.addItems(['View only','Remote control']); self.mode.currentIndexChanged.connect(lambda i:self.canvas.set_control(i==1)); bar.addWidget(self.mode)
        full=QPushButton('Full screen / restore'); full.clicked.connect(lambda:self.showNormal() if self.isFullScreen() else self.showFullScreen()); bar.addWidget(full); close=QPushButton('Disconnect'); close.clicked.connect(self.close); bar.addWidget(close); layout.addWidget(self.canvas,1); self.status=QLabel('Connecting…'); layout.addWidget(self.status)
        self.timer=QTimer(self); self.timer.setInterval(250); self.timer.timeout.connect(self.tick); self.start_attempt()
    def resolve_transport(self):
        if self.identity is None: return None
        from .desktop_discovery import ssh_host
        parent=self.parent()
        for m in (parent,getattr(parent,'primary',None),getattr(parent,'secondary',None)):
            client=getattr(m,'ssh',None); t=client.get_transport() if client else None
            if t and t.is_active() and t.is_authenticated() and ssh_host(m.connected_host)==self.host and (t.get_username(),t.get_remote_server_key().get_base64())==self.identity:
                return t
        raise RuntimeError('Waiting for the original trusted SSH device to reconnect in Manager.')
    def start_attempt(self):
        if self.closing or (self.worker and self.worker.isRunning()): return
        if self.deadline is not None and time.monotonic()>=self.deadline: return
        try: t=self.resolve_transport()
        except Exception as exc:
            self.status.setText(str(exc)); self.next_retry=time.monotonic()+5; return
        if self.worker: self.worker.deleteLater()
        self.next_retry=time.monotonic()+5
        self.worker=Worker(self.host,self.port,self.password,self,self.ssh,t); self.canvas.worker=self.worker
        self.worker.frame.connect(self.canvas.update_frame); self.worker.status.connect(self.status.setText); self.worker.failed.connect(self.connection_failed); self.worker.connected.connect(self.restored); self.worker.start()
    def restored(self):
        if self.closing or (self.deadline is not None and time.monotonic()>=self.deadline): return
        self.ever_connected=True; self.deadline=None; self.timer.stop()
        if self.recovery: self.recovery.hide(); self.recovery.deleteLater(); self.recovery=None
        self.mode.setEnabled(True); self.canvas.set_control(self.mode.currentIndex()==1)
    def connection_failed(self,message):
        if self.closing: return
        self.canvas.view_only=True; self.canvas.keys.clear(); self.canvas.image=None; self.canvas.clear(); self.canvas.setText('Connection lost — waiting for recovery'); self.mode.setEnabled(False)
        if not self.ever_connected:
            QMessageBox.warning(self,'Remote Desktop connection failed',message or 'Connection failed.'); return
        if self.deadline is None:
            self.deadline=time.monotonic()+120; self.next_retry=time.monotonic()+5
            d=QDialog(self); self.recovery=d; d.setWindowTitle('Remote Desktop — Connection Lost'); d.setWindowModality(Qt.WindowModality.NonModal)
            l=QVBoxLayout(d); label=QLabel('Connection to '+self.host+' was lost. The device may be asleep or offline.'); label.setWordWrap(True); l.addWidget(label)
            self.countdown=QLabel('Time remaining: 02:00'); l.addWidget(self.countdown); self.auto=QCheckBox('Automatically reconnect'); self.auto.setChecked(True); l.addWidget(self.auto)
            row=QHBoxLayout(); l.addLayout(row); retry=QPushButton('Retry Now'); retry.clicked.connect(self.start_attempt); row.addWidget(retry); close=QPushButton('Close Viewer'); close.clicked.connect(self.close); row.addWidget(close); d.rejected.connect(self.close); d.show(); self.timer.start()
        self.next_retry=time.monotonic()+5
    def tick(self):
        if self.deadline is None: return
        remaining=max(0,math.ceil(self.deadline-time.monotonic())); self.countdown.setText(f'Time remaining: {remaining//60:02d}:{remaining%60:02d}')
        if remaining==0:
            self.timer.stop(); parent=self.parent(); self.hide(); self.close(); QMessageBox.warning(parent,'Remote Desktop connection lost','The connection could not be restored within two minutes. The viewer has been closed.'); return
        if self.auto.isChecked() and time.monotonic()>=self.next_retry: self.start_attempt()
    def closeEvent(self,e):
        self.closing=True; self.timer.stop(); self.password=''; self.ssh=None
        if self.recovery: self.recovery.hide()
        if self.worker and self.worker.isRunning():
            self.worker.stop(); e.ignore(); self.hide(); QTimer.singleShot(250,self.close); return
        super().closeEvent(e)
