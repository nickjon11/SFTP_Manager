"""Preferences backed by existing application behavior; no credential export."""
from PySide6.QtWidgets import (QListWidget,QStackedWidget,QScrollArea,QStyle,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QCheckBox,QComboBox,QPushButton,QMessageBox,QFileDialog)
from pathlib import Path
from PySide6.QtGui import QIcon
from PySide6.QtCore import QSize
import json

def build_settings(m,layout):
    body=QHBoxLayout();layout.addLayout(body,1);m.setting_controls={}
    nav=QListWidget();nav.setObjectName("settingsNavigation");nav.setIconSize(QSize(20,20));nav.setSpacing(2);nav.setMinimumWidth(125);nav.setMaximumWidth(185);left=QVBoxLayout();body.addLayout(left);left.addWidget(nav,1)
    stack=QStackedWidget();body.addWidget(stack,1);m.settings_navigation=nav
    nav.currentRowChanged.connect(stack.setCurrentIndex)
    def page(name,description):
        w=QWidget();w.setObjectName("settingsContent");l=QVBoxLayout(w);title=QLabel({'Connections':'Connection','Transfers':'Transfer'}.get(name,name)+' Settings');title.setObjectName('sectionTitle');l.addWidget(title)
        label=QLabel(description);label.setWordWrap(True);l.addWidget(label)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(w);stack.addWidget(scroll);nav.addItem(name)
        icons={'Dashboard':'computer','General':'settings','Connections':'connect','Network':'network','Transfers':'upload','Appearance':'computer','Media Player':'optical_disc','Docker':'docker_hub','Administration':'server','Security':'permissions','Logging':'activity'}
        nav.item(nav.count()-1).setIcon(QIcon(str(Path(__file__).parent/'assets'/(icons[name]+'.png'))));return l
    def check(l,key,label,default,fn=None):
        c=QCheckBox(label);c.setChecked(m.preferences.value(key,default,type=bool));c.setToolTip(label);l.addWidget(c);m.setting_controls[key]=(c,default)
        def changed(v):
            m.preferences.setValue(key,v)
            if fn:fn(v)
            if m.secondary and key in m.secondary.setting_controls:
                other=m.secondary.setting_controls[key][0]
                if other.isChecked()!=v:other.setChecked(v)
        c.toggled.connect(changed);return c
    def combo(l,key,label,values,default,fn=None):
        row=QHBoxLayout();row.addWidget(QLabel(label));row.addStretch();c=QComboBox();c.addItems(values);c.setCurrentText(str(m.preferences.value(key,default)));c.setMaximumWidth(240);row.addWidget(c);l.addLayout(row);m.setting_controls[key]=(c,default)
        def changed(v):
            m.preferences.setValue(key,v)
            if fn:fn(v)
        c.currentTextChanged.connect(changed);return c
    def end(l):l.addStretch()
    l=page('General','Startup preferences apply on the next launch.')
    b=QPushButton('Run Setup Wizard');b.clicked.connect(lambda:__import__('sftp_manager.onboarding',fromlist=['rerun']).rerun(m));l.addWidget(b)
    check(l,'onboarding/show_welcome','Show compact Welcome Screen at startup',True)
    combo(l,'startup_mode','Startup window mode',['Maximized','Normal','Fullscreen'],'Maximized')
    combo(l,'startup_page','Default startup page',['Dashboard','Server Manager','My Files'],'Dashboard');check(l,'remote_desktop/hide_warning','Hide experimental Remote Desktop warning',False);end(l)
    l=page('Connections','Saved host, port and username are reused. Passwords are never saved.')
    check(l,'server_autosave','Automatically save connected servers',True,lambda v:m.server_manager.autosave.setChecked(v))
    check(l,'server_notifications','Notify when saved devices become reachable',True,lambda v:m.server_manager.notify.setChecked(v))
    check(l,'secondary_enabled','Enable secondary device connections',True)
    combo(l,'reachability_interval','Saved server monitoring interval',['5','10','30'],'30',lambda v:m.server_manager.timer.setInterval(int(v)*1000))
    b=QPushButton('Deployment records / Export');b.setMaximumWidth(240);b.clicked.connect(lambda:__import__('sftp_manager.records',fromlist=['show_records']).show_records(m));l.addWidget(b);end(l)
    l=page('Network','Discover authorized devices and run local network diagnostics.')
    from .network_ui import NetworkPanel
    m.network_panel=NetworkPanel(m);l.addWidget(m.network_panel)
    b=QPushButton('Saved server monitoring preferences');b.clicked.connect(lambda:nav.setCurrentRow(1));l.addWidget(b);end(l)
    l=page('Transfers','Transfer preferences apply to newly started jobs.')
    m.overwrite_check=check(l,'confirm_overwrites','Confirm before overwriting files',True,m.set_confirm_overwrites)
    check(l,'relay_confirm','Confirm server-to-server transfers',False)
    check(l,'relay_popup','Show floating server transfer progress window',True)
    check(l,'relay_arrows','Show directional transfer arrows',True,lambda v:m.relay.set_arrows_visible(v));end(l)
    l=page('Appearance','Theme and animation settings apply immediately.')
    m.theme_check=check(l,'dark_mode','Dark purple mode',False,m.set_dark)
    m.graph_check=check(l,'show_graph','Show network transfer graph',True,m.set_show_graph)
    m.globe_check=check(l,'animate_globe','Animate globe while connecting or transferring',True,m.set_animate_globe);end(l)
    l=page('Media Player','Defaults apply when opening a new player.')
    combo(l,'media_volume','Default volume',['25','50','70','75','100'],'70')
    combo(l,'media_speed','Default playback speed',['0.5x','1x','1.25x','1.5x','2x'],'1x')
    check(l,'media_hide_controls','Automatically hide fullscreen controls',True);end(l)
    l=page('Docker','Container actions always identify the selected engine. Destructive operations require confirmation.')
    combo(l,'docker_refresh','Live container refresh interval',['Off','3 seconds','5 seconds','10 seconds'],'3 seconds',lambda v:m.docker_interval.setCurrentIndex(['Off','3 seconds','5 seconds','10 seconds'].index(v)))
    end(l)
    l=page('Administration','Read-only host administration — permissions are enforced by the server.')
    from .administration import AdminPanel
    m.admin_panel=AdminPanel(m);l.addWidget(m.admin_panel,1);m.admin_settings_row=nav.count()-1
    l=page('Security','SSH host-key verification is always enabled. Unknown keys require approval. Passwords are never saved.')
    from .trusted_hosts import show_trusted_hosts
    b=QPushButton('Trusted Host Manager');b.setMaximumWidth(240);b.clicked.connect(lambda:show_trusted_hosts(m));l.addWidget(b);end(l)
    l=page('Logging','Logs are stored under your user profile; passwords are not logged.')
    m.log_check=check(l,'log_to_file','Save activity events to a local log file',False,m.set_log_to_file);end(l)
    l=page('Dashboard','Customize sidebar shortcuts. Core features and top menus remain available.')
    from .onboarding import MODULES,apply_workspace
    for name in ('Dashboard','My Files','Servers','Settings'):
        c=QCheckBox(name+' (required)');c.setChecked(True);c.setEnabled(False);l.addWidget(c)
    l.addWidget(QLabel('Users: top menu only.'))
    for name in MODULES:check(l,'onboarding/show_'+name,'Show '+name,True,lambda v:apply_workspace(m))
    b=QPushButton('Restore sidebar defaults');b.clicked.connect(lambda:[m.setting_controls['onboarding/show_'+name][0].setChecked(True) for name in MODULES]);l.addWidget(b);end(l)
    from .local_performance import LocalPerformance
    m.local_performance=LocalPerformance();left.addWidget(m.local_performance)
    nav.setCurrentRow(0)
    row=QHBoxLayout();layout.addLayout(row)
    for label,fn in [('Import Preferences',lambda:import_settings(m)),('Export Preferences',lambda:export_settings(m)),('Reset Preferences',lambda:reset_settings(m))]:
        b=QPushButton(label);b.clicked.connect(fn);row.addWidget(b)
    row.addStretch();layout.addWidget(QLabel('Preferences are saved automatically.'))

def apply_value(m,key,value):
    c,default=m.setting_controls[key]
    if isinstance(c,QCheckBox) and isinstance(value,bool):c.setChecked(value)
    elif isinstance(c,QComboBox) and c.findText(str(value))>=0:c.setCurrentText(str(value))

def reset_settings(m):
    if QMessageBox.question(m,'Reset Preferences','Restore application preferences? Saved servers and cleanup records will be retained.')!=QMessageBox.StandardButton.Yes:return
    for key,(_,default) in m.setting_controls.items():apply_value(m,key,default)

def export_settings(m):
    path,_=QFileDialog.getSaveFileName(m,'Export Preferences','preferences.json','JSON (*.json)')
    if path:
        try:
            with open(path,'w',encoding='utf8') as f:json.dump({k:c.isChecked() if isinstance(c,QCheckBox) else c.currentText() for k,(c,_) in m.setting_controls.items()},f,indent=2)
        except OSError as e:QMessageBox.warning(m,'Export failed',str(e))

def import_settings(m):
    path,_=QFileDialog.getOpenFileName(m,'Import Preferences','','JSON (*.json)')
    if path:
        try:
            with open(path,encoding='utf8') as f:data=json.load(f)
            if not isinstance(data,dict):raise ValueError('Expected a preferences object')
            for key in m.setting_controls:
                if key in data:apply_value(m,key,data[key])
        except (OSError,ValueError) as e:QMessageBox.warning(m,'Import failed',str(e))
