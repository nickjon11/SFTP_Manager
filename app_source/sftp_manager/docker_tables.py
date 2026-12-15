"""Shared bounded column sizing and non-forced image removal."""
import re
from PySide6.QtWidgets import QHeaderView,QMenu,QMessageBox
from PySide6.QtCore import Qt

def fit(table):
    header=table.horizontalHeader(); header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed); header.setStretchLastSection(True)
    for c in range(table.columnCount()):
        width=max(75,table.fontMetrics().horizontalAdvance(table.horizontalHeaderItem(c).text())+35)
        for r in range(table.rowCount()):
            item=table.item(r,c)
            if item:
                item.setToolTip(item.text()); width=max(width,table.fontMetrics().horizontalAdvance(item.text())+30)
        table.setColumnWidth(c,max(table.columnWidth(c) if getattr(table,'_fitted',False) and c!=table.columnCount()-1 else 0,min(width,320)))
    table._fitted=True

def image_ref(table):
    r=table.currentRow()
    if r<0:return None
    repo,tag,ident=(table.item(r,c).text() for c in range(3))
    if not re.fullmatch(r'sha256:[a-f0-9]{64}',ident):return None
    ref=repo+':'+tag if repo!='<none>' and tag!='<none>' else ident
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_./:-]*',ref):return None
    return ref,ident

def menu(table,callback):
    table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    def show(pos):
        item=table.itemAt(pos)
        if not item:return
        table.selectRow(item.row()); m=QMenu(table); a=m.addAction('Remove Image...'); a.triggered.connect(callback); m.exec(table.viewport().mapToGlobal(pos))
    table.customContextMenuRequested.connect(show)
