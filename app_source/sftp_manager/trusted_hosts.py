"""Manage the existing OpenSSH trust store without automatically replacing keys."""
import os, tempfile, socket
from pathlib import Path
import paramiko
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QTableWidget, QTableWidgetItem, QPushButton, QMessageBox, QApplication, QAbstractItemView)
from .deploy import fingerprint
from .context_help import fingerprint_text

PATH_HINT = 'Settings → Security → Trusted Host Manager'

def store():
    return Path.home()/'.ssh'/'known_hosts'

def mismatch_text(exc):
    if isinstance(exc,paramiko.BadHostKeyException):
        return (f'Server identity could not be verified: {exc.hostname}\nPreviously trusted: {fingerprint(exc.expected_key)}\nReceived: {fingerprint(exc.key)} ({exc.key.get_name()})\n\nConnection rejected. If this is a legitimate device using the same IP, independently verify its fingerprint, then manually remove the outdated key in {PATH_HINT}. Reconnect and approve the verified key. Never accept an unexplained change.')
    return str(exc)

def connection_error(parent, title, exc, extra=''):
    if not isinstance(exc,paramiko.BadHostKeyException):
        QMessageBox.warning(parent,title,str(exc)+extra); return
    box=QMessageBox(parent); box.setWindowTitle('Connection failed — Host Key Mismatch'); box.setIcon(QMessageBox.Icon.Warning); box.setText(mismatch_text(exc)); box.setTextFormat(Qt.TextFormat.PlainText)
    box.setStandardButtons(QMessageBox.StandardButton.Ok); box.setDefaultButton(QMessageBox.StandardButton.Ok)
    button=box.addButton('Open Trusted Host Manager',QMessageBox.ButtonRole.ActionRole)
    box.exec()
    if box.clickedButton()==button: show_trusted_hosts(parent,exc.hostname)

def records(path):
    if not path.exists(): return []
    rows=[]
    for line in path.read_text(encoding='utf-8').splitlines():
        try: entry=paramiko.hostkeys.HostKeyEntry.from_line(line)
        except Exception: continue
        if entry and entry.key:
            for host in entry.hostnames: rows.append((host,entry.key.get_name(),fingerprint(entry.key)))
    return rows

def remove_key(path, record):
    # Preserve comments, unrelated keys and other aliases on shared lines.
    original=path.read_bytes(); output=[]; removed=False
    for raw in original.splitlines(keepends=True):
        try: entry=paramiko.hostkeys.HostKeyEntry.from_line(raw.decode('utf-8').strip())
        except Exception: entry=None
        if entry and entry.key and record[0] in entry.hostnames and (entry.key.get_name(),fingerprint(entry.key))==record[1:]:
            removed=True; aliases=[h for h in entry.hostnames if h!=record[0]]
            if aliases: output.append(raw.replace(entry.hostnames[0].encode() if len(entry.hostnames)==1 else ','.join(entry.hostnames).encode(),','.join(aliases).encode(),1))
        else: output.append(raw)
    if not removed: raise ValueError('Key no longer exists. Refresh and try again.')
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.known_hosts-')
    try:
        with os.fdopen(fd,'wb') as f: f.write(b''.join(output)); f.flush(); os.fsync(f.fileno())
        if path.read_bytes()!=original: raise RuntimeError('Trust store changed; refresh and retry.')
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

class Probe(QThread):
    result=Signal(str)
    def __init__(self,host,port,record,parent): super().__init__(parent); self.host=host; self.port=port; self.record=record
    def run(self):
        try:
            with socket.create_connection((self.host,self.port),timeout=7) as sock:
                t=paramiko.Transport(sock)
                try:
                    opts=t.get_security_options(); kind=self.record[1]; opts.key_types=tuple(k for k in opts.key_types if k==kind or (kind=='ssh-rsa' and k.startswith('rsa-sha2')))
                    t.start_client(timeout=7); key=t.get_remote_server_key(); fp=fingerprint(key)
                    self.result.emit('Received: '+fp+'\nStored: '+self.record[2]+'\n'+('Matches stored key.' if fp==self.record[2] else 'MISMATCH — no trust changes made.')+'\n\n'+fingerprint_text(key.get_name()))
                finally: t.close()
        except Exception as exc: self.result.emit('Unable to retrieve key: '+str(exc))

class TrustedHosts(QDialog):
    def __init__(self,parent,host=''):
        super().__init__(parent); self.setWindowTitle('Trusted Host Manager'); self.resize(790,490); self.setModal(False); self.worker=None
        l=QVBoxLayout(self); title=QLabel('  TRUSTED HOST MANAGER'); title.setStyleSheet('background:#380083;color:white;font-weight:bold;border:2px outset #a78be0;padding:4px'); l.addWidget(title)
        label=QLabel('Manage previously trusted SSH identities. This is your shared OpenSSH known_hosts file; removal also affects other SSH clients. Verify independently before removing a key.'); label.setWordWrap(True); l.addWidget(label)
        self.search=QLineEdit(); self.search.setPlaceholderText('Search host, key type or fingerprint'); l.addWidget(self.search)
        self.table=QTableWidget(0,3); self.table.setHorizontalHeaderLabels(['Host / port (22 if omitted)','Key type','SHA256 fingerprint']); self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection); self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers); self.table.horizontalHeader().setStretchLastSection(True); l.addWidget(self.table)
        self.details=QLabel(); self.details.setWordWrap(True); self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse); l.addWidget(self.details)
        row=QHBoxLayout(); l.addLayout(row)
        for name,fn in [('Refresh',self.refresh),('Verify Host',self.verify),('Copy Fingerprint',self.copy),('Remove Key',self.remove),('Help',self.help),('Close',self.close)]:
            b=QPushButton(name); b.clicked.connect(fn); row.addWidget(b)
        self.search.textChanged.connect(self.refresh); self.table.itemSelectionChanged.connect(self.selected); self.search.setText(host); self.refresh()
    def refresh(self):
        try: self.rows=[r for r in records(store()) if self.search.text().lower() in ' '.join(r).lower()]
        except Exception as exc: self.rows=[]; QMessageBox.warning(self,'Trust store',str(exc))
        self.table.setRowCount(len(self.rows))
        for i,r in enumerate(self.rows):
            for j,v in enumerate(r): self.table.setItem(i,j,QTableWidgetItem(v))
        self.table.resizeColumnsToContents(); self.selected()
    def current(self):
        i=self.table.currentRow(); return self.rows[i] if 0<=i<len(self.rows) else None
    def selected(self):
        r=self.current(); self.details.setText(('\n'.join(r) if r else 'Select a stored key.')+'\nStore: '+str(store()))
    def copy(self):
        r=self.current()
        if r: QApplication.clipboard().setText(r[2])
    def help(self):
        r=self.current(); QMessageBox.information(self,'Verification help',fingerprint_text(r[1] if r else '')+'\n\nRemoving a key does not remove saved server profiles. Hashed entries are displayed as stored; do not remove an entry you cannot identify.')
    def verify(self):
        r=self.current()
        if not r or (self.worker and self.worker.isRunning()): return
        host=r[0]; port=22
        if host.startswith('|'): QMessageBox.information(self,'Hashed host','Use independent server verification for hashed entries.'); return
        if host.startswith('['): host,port=host[1:].rsplit(']:',1); port=int(port)
        self.worker=Probe(host,port,r,self); self.worker.result.connect(lambda msg: QMessageBox.information(self,'Host verification (no authentication)',msg)); self.worker.start()
    def remove(self):
        r=self.current()
        if not r: return
        if QMessageBox.question(self,'Remove trusted key',f'Remove the trusted key for {r[0]}?\nOnly proceed after independently verifying the device. Other SSH clients using this file are affected. The next connection requires verification.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Yes: return
        try: remove_key(store(),r)
        except Exception as exc: QMessageBox.warning(self,'Removal failed',str(exc)); return
        p=self.parent()
        while p and not hasattr(p,'record_event'): p=p.parent()
        if p: p.record_event('Trusted SSH key manually removed: '+r[0]+' '+r[2])
        self.refresh()
    def closeEvent(self,event):
        if self.worker and self.worker.isRunning(): event.ignore(); return
        super().closeEvent(event)

def show_trusted_hosts(parent,host=''):
    # Keep a single non-modal window alive on the main application.
    owner=parent
    while owner.parent() and not hasattr(owner,'record_event'): owner=owner.parent()
    dlg=getattr(owner,'trusted_hosts_window',None)
    if dlg is None: dlg=TrustedHosts(owner,host); owner.trusted_hosts_window=dlg
    else: dlg.search.setText(host); dlg.refresh()
    dlg.show(); dlg.raise_(); dlg.activateWindow()
