"""Central view of existing queues; never starts a separate transfer engine."""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QLabel,QTableWidget,QTableWidgetItem,QHBoxLayout,QPushButton,QComboBox,QHeaderView,QAbstractItemView

class TransferView:
    def __init__(self,owner,layout):
        self.owner=owner;self.rows=[];self.hidden=set();self.summary=QLabel();layout.addWidget(self.summary)
        controls=QHBoxLayout();layout.addLayout(controls);self.filter=QComboBox();self.filter.addItems(['All','Running','Queued','Paused','Complete','Failed','Cancelled']);controls.addWidget(self.filter)
        for text,fn in [('Pause / Resume',self.pause),('Cancel',self.cancel),('Clear Completed',self.clear)]:
            b=QPushButton(text);b.clicked.connect(fn);controls.addWidget(b)
        self.table=QTableWidget(0,5);self.table.setHorizontalHeaderLabels(['Device','File','Direction','Status','Progress']);self.table.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch);self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);layout.addWidget(self.table,1)
        self.timer=QTimer(owner);self.timer.timeout.connect(self.refresh);self.timer.start(500);self.filter.currentIndexChanged.connect(self.refresh)
    def refresh(self,*_):
        if self.owner.pages.currentIndex()!=3:return
        old=self.rows[self.table.currentRow()] if 0<=self.table.currentRow()<len(self.rows) else None
        rows=[];root=self.owner
        for m in (root,root.secondary):
            if not m:continue
            for r in range(m.queue.rowCount()):
                vals=[m.queue.item(r,c).text() if m.queue.item(r,c) else '' for c in range(4)]
                if vals[1].startswith(('Outgoing','Incoming')):continue
                rows.append((m,r,False,vals))
        for r in range(root.relay.table.rowCount()):
            vals=[root.relay.table.item(r,c).text() for c in range(4)];rows.append((root,r,True,vals))
        rows=[x for x in rows if (id(x[0]),x[1],x[2]) not in self.hidden]
        self.summary.setText('   |   '.join(f'{s}: {sum(x[3][2].startswith(s) for x in rows)}' for s in ('Running','Queued','Paused','Complete','Failed')))
        f=self.filter.currentText();self.rows=[x for x in rows if f=='All' or x[3][2].startswith(f)]
        self.table.setRowCount(len(self.rows))
        for i,(m,r,relay,vals) in enumerate(self.rows):
            for c,v in enumerate(['Server relay' if relay else m.device_display_name()]+vals):self.table.setItem(i,c,QTableWidgetItem(v))
            if old and (m,r,relay)==old[:3]:self.table.selectRow(i)
    def selected(self):
        r=self.table.currentRow();return self.rows[r] if 0<=r<len(self.rows) else None
    def pause(self):
        x=self.selected()
        if not x:return
        m,r,relay,v=x
        if v[2] not in ('Running','Paused'):return
        if relay:
            if getattr(m.relay,'active_row',None)==r:m.relay.pause()
        elif getattr(m,"active_queue_row",None)==r:m.pause_transfer()
    def cancel(self):
        x=self.selected()
        if not x:return
        m,r,relay,v=x
        if relay:
            if getattr(m.relay,'active_row',None)==r:m.relay.cancel()
        elif v[2] in ('Running','Paused','Queued'):m.queue.selectRow(r);m.cancel_transfer()
    def clear(self):
        self.hidden.update((id(m),r,relay) for m,r,relay,v in self.rows if v[2]=='Complete');self.refresh()
