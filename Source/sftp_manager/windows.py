from PySide6.QtCore import Qt

def open_window(owner,key,factory):
    windows=getattr(owner,'_utility_windows',None)
    if windows is None: windows=owner._utility_windows={}
    if key in windows:
        dlg=windows[key]; dlg.showNormal(); dlg.raise_(); dlg.activateWindow(); return dlg
    dlg=factory(); windows[key]=dlg
    dlg.setModal(False); dlg.setWindowModality(Qt.WindowModality.NonModal)
    dlg.setWindowFlag(Qt.WindowType.Window,True)
    dlg.finished.connect(lambda _: windows.pop(key,None))
    dlg.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose,True)
    dlg.show(); return dlg
