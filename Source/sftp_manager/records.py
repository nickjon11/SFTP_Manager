import json
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QDialog,QVBoxLayout,QPlainTextEdit,QPushButton,QFileDialog,QMessageBox,QComboBox

def store(record):
    settings=QSettings('IT610','SFTP Manager'); records=json.loads(settings.value('deployment_records','{}')); records[record['host']+':'+str(record['sftp_port'])]=record; settings.setValue('deployment_records',json.dumps(records)); settings.sync()

def show_records(parent):
    records=json.loads(parent.preferences.value('deployment_records','{}'))
    dlg=QDialog(parent); dlg.setWindowTitle('Deployment records'); dlg.resize(700,520); layout=QVBoxLayout(dlg); choice=QComboBox(); layout.addWidget(choice); view=QPlainTextEdit(); view.setReadOnly(True); layout.addWidget(view)
    choice.addItem('All saved servers',None)
    for key,r in records.items():choice.addItem(f"{r['host']} — SSH {r.get('ssh_port',22)} / SFTP {r['sftp_port']} — {r.get('container','')}",key)
    def selected():return records if choice.currentData() is None else records[choice.currentData()]
    def refresh():view.setPlainText(json.dumps(selected(),indent=2) if records else 'No saved deployment records. Earlier deployments may not have records.')
    choice.currentIndexChanged.connect(refresh); refresh()
    export=QPushButton('Export JSON'); export.setEnabled(bool(records)); layout.addWidget(export)
    def save():
        path,_=QFileDialog.getSaveFileName(dlg,'Export deployment records','deployment.json','JSON (*.json)')
        if path:
            try:
                with open(path,'w',encoding='utf-8') as f:json.dump(selected(),f,indent=2)
            except OSError as exc:QMessageBox.warning(dlg,'Export failed',str(exc))
    export.clicked.connect(save); close=QPushButton('Close'); close.clicked.connect(dlg.accept); layout.addWidget(close);
    from .windows import open_window
    open_window(parent,"records",lambda:dlg)
