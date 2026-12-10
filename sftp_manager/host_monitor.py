"""Read-only Linux host metrics over the existing authenticated SSH transport."""
import time
from PySide6.QtCore import QThread, Signal, QTimer
from PySide6.QtWidgets import QLabel, QComboBox

COMMAND = "cat /proc/stat /proc/meminfo; echo __DISK__; cat /proc/diskstats; echo __NET__; cat /proc/net/dev; echo __DEV__; ls /sys/block"

def parse(text):
    head, rest = text.split('__DISK__',1); disk, rest = rest.split('__NET__',1); net, devices = rest.split('__DEV__',1)
    cpu = list(map(int, next(l for l in head.splitlines() if l.startswith('cpu ')).split()[1:9]))
    mem = {l.split(':')[0]:int(l.split()[1]) for l in head.splitlines() if l.startswith(('MemTotal:', 'MemAvailable:'))}
    names = set(devices.split()); disks = [l.split() for l in disk.splitlines() if len(l.split()) >= 14 and l.split()[2] in names and not l.split()[2].startswith(('loop','ram','dm-','md'))]
    interfaces = [l.split(':',1)[1].split() for l in net.splitlines() if ':' in l and l.split(':',1)[0].strip() != 'lo']
    return (sum(cpu),cpu[3]+cpu[4],100*(mem['MemTotal']-mem['MemAvailable'])/mem['MemTotal'],sum((int(d[5])+int(d[9]))*512 for d in disks),sum(int(n[0])+int(n[8]) for n in interfaces))

class Sample(QThread):
    result=Signal(object,object,str)
    def __init__(self,ssh,parent):super().__init__(parent);self.ssh=ssh
    def run(self):
        channel=None
        try:
            channel=self.ssh.get_transport().open_session(timeout=4);channel.settimeout(4);channel.exec_command(COMMAND)
            data=bytearray(); deadline=time.monotonic()+6
            while time.monotonic()<deadline:
                if channel.recv_ready():data.extend(channel.recv(65536))
                elif channel.exit_status_ready():break
                else:time.sleep(.03)
                if len(data)>2000000:raise ValueError('Response too large')
            else:raise TimeoutError('Monitoring timed out')
            if channel.recv_exit_status()!=0:raise ValueError('Linux statistics unavailable')
            self.result.emit(self.ssh,(time.monotonic(),parse(data.decode())), '')
        except Exception as e:self.result.emit(self.ssh,None,str(e))
        finally:
            if channel:channel.close()

class HostMonitor:
    def __init__(self,owner,layout):
        self.owner=owner;self.previous=None;self.identity=None;self.worker=None
        self.mode=QComboBox();self.mode.addItems(['Host System','Selected Docker Container']);layout.addWidget(self.mode)
        self.note=QLabel('Not connected');self.note.setWordWrap(True);layout.addWidget(self.note)
        self.interval=QComboBox();self.interval.addItems(['5 seconds','10 seconds','30 seconds']);layout.addWidget(self.interval)
        self.timer=QTimer(owner);self.timer.timeout.connect(self.tick);self.timer.start(5000)
        self.interval.currentIndexChanged.connect(lambda i:self.timer.setInterval([5000,10000,30000][i]))
        self.mode.currentIndexChanged.connect(self.changed)
    def clear(self):
        self.previous=None
        for val,bar,graph in self.owner.docker_metrics.values():val.setText('—');bar.setValue(0);graph.clear()
    def changed(self,*_):
        self.clear();self.note.setText('Select a running container in Docker' if self.mode.currentIndex() else 'Waiting for host sample');self.tick()
    def tick(self):
        ssh=self.owner.ssh
        if ssh is not self.identity:self.identity=ssh;self.clear()
        if self.mode.currentIndex():return
        if not ssh:self.note.setText('Not connected');return
        if self.worker and self.worker.isRunning():return
        self.worker=Sample(ssh,self.owner);self.worker.result.connect(self.accept);self.worker.finished.connect(self.finished);self.worker.finished.connect(self.worker.deleteLater);self.worker.start()
    def finished(self):self.worker=None
    def accept(self,ssh,sample,error):
        if ssh is not self.owner.ssh or self.mode.currentIndex():return
        if error:self.clear();self.note.setText('Host monitoring unavailable');self.note.setToolTip(error);return
        now,cur=sample;prev=self.previous;self.previous=sample;self.note.setText('Linux host • live');self.note.setToolTip('')
        values={'Memory':cur[2]}
        if prev:
            t,old=prev;dt=now-t;total=cur[0]-old[0]
            if total>0:values['CPU']=max(0,min(100,100*(1-(cur[1]-old[1])/total)))
            if dt>0:
                values['Disk I/O']=max(0,(cur[3]-old[3])/dt);values['Network I/O']=max(0,(cur[4]-old[4])/dt)
        for key,v in values.items():
            label,bar,graph=self.owner.docker_metrics[key];label.setText(f'{v:.1f}%' if key in ('CPU','Memory') else f'{v/1048576:.2f} MB/s');graph.add_value(v)
