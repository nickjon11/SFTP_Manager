"""Read-only volume discovery on the authenticated host."""
import json
from PySide6.QtWidgets import QMenu,QMessageBox
from PySide6.QtCore import QPoint

def show_drives(owner,button):
    if not owner.sftp: return QMessageBox.information(owner,'Drives','Connect to a server first.')
    menu=QMenu(button)
    seen=set()
    def add(label,path):
        if path in seen:return
        seen.add(path)
        menu.addAction(label,lambda checked=False,p=path:owner.change_remote_directory(p))
    try: add('Home directory',owner.sftp.normalize('.'))
    except Exception: pass
    add('Root filesystem','/')
    try:
        if owner.ssh:
            _,out,_=owner.ssh.exec_command('lsblk -J -o NAME,TYPE,LABEL,MOUNTPOINTS' ,timeout=5)
            data=json.loads(out.read(262144).decode())
            def walk(devices):
                for d in devices:
                    if d.get('type')!='loop':
                        for path in d.get('mountpoints') or []:
                            if path and path.startswith('/') and path!='/' and path!='[SWAP]': add((d.get('label') or d['name'])+' — '+path,path)
                        if d.get('type')=='rom': menu.addAction('Optical drive — /dev/'+d['name'],lambda checked=False,n=d['name']: optical(owner,n))
                    walk(d.get('children') or [])
            walk(data['blockdevices'])
    except Exception:
        for base in ('/Volumes','/media','/mnt'):
            try:
                for name in owner.sftp.listdir(base): add(name,base+'/'+name)
            except Exception: pass
        for letter in 'CDEFGHIJKLMNOPQRSTUVWXYZ':
            path='/'+letter+':/'
            try: owner.sftp.stat(path); add(letter+':',path)
            except Exception: pass
    menu.exec(button.mapToGlobal(QPoint(0,button.height())))
    menu.deleteLater()

def optical(owner,name):
    import re
    if not re.fullmatch(r'sr\d+',name): return
    if not owner.ssh: return QMessageBox.warning(owner,'Optical media','SSH command access is required.')
    from .optical_media import OpticalDialog
    existing=getattr(owner,'optical_dialog',None)
    if existing and existing.worker and existing.worker.isRunning():
        existing.show(); existing.raise_(); return
    if existing: existing.close(); existing.deleteLater()
    owner.optical_dialog=OpticalDialog(owner,'/dev/'+name)
    owner.optical_dialog.show()
