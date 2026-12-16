from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel,QPushButton
import time
import psutil

class LocalPerformance(QWidget):
    def __init__(self):
        super().__init__();self.process=psutil.Process();self.process.cpu_percent();psutil.cpu_percent();self.expanded=False
        l=QVBoxLayout(self);l.setContentsMargins(0,4,0,0);l.setSpacing(3)
        self.toggle=QPushButton('▸ Local Performance');self.toggle.setCheckable(True);self.toggle.toggled.connect(self.expand);l.addWidget(self.toggle)
        self.summary=QLabel('CPU — | RAM —');l.addWidget(self.summary)
        self.details=QLabel();self.details.setWordWrap(True);self.details.hide();l.addWidget(self.details)
        self.timer=QTimer(self);self.timer.setInterval(5000);self.timer.timeout.connect(self.sample);self.timer.start()
    def expand(self,value):
        self.expanded=value;self.toggle.setText(('▾' if value else '▸')+' Local Performance');self.sample()
    def sample(self):
        if not self.isVisible():return
        compact=self.window().height()<900
        self.details.setVisible(self.expanded and not compact)
        try:
            self.summary.setText(f'CPU {psutil.cpu_percent():.1f}% | RAM {psutil.virtual_memory().percent:.1f}%')
            age=max(0,int(time.time()-self.process.create_time()));h,r=divmod(age,3600);m,s=divmod(r,60)
            self.details.setText(f'Manager CPU: {self.process.cpu_percent():.1f}%\nManager RAM: {self.process.memory_info().rss/1048576:.1f} MiB\nUptime: {h:02}:{m:02}:{s:02}')
        except (OSError,psutil.Error):self.summary.setText('Performance unavailable');self.details.clear()
    def showEvent(self,event):
        super().showEvent(event);self.sample()
