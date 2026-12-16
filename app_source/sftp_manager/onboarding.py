"""Local-only first-run personalization; no installation or network actions."""
from pathlib import Path
from PySide6.QtCore import Qt, QSettings
from PySide6.QtGui import QPixmap, QPalette, QColor
from PySide6.QtWidgets import (QApplication,QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QComboBox,QCheckBox,QStackedWidget,QWidget,QListWidget,QScrollArea)

MODULES={'Activity':5,'Transfers':3,'Backups':7,'Docker':6,'Kubernetes':9}

def preferences():
    return QSettings('IT610','SFTP Manager')

from .version import APP_VERSION
from .startup import finish_setup, show_welcome, WELCOME

class Setup(QDialog):
    def __init__(self,p,parent=None):
        super().__init__(parent);self.p=p;self.setWindowTitle('SFTP Manager — First-Time Setup');self.resize(760,510)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint,False)
        outer=QVBoxLayout(self);body=QHBoxLayout();outer.addLayout(body,1)
        side=QVBoxLayout();body.addLayout(side);logo=QLabel();logo.setPixmap(QPixmap(str(Path(__file__).parent/'assets'/'computer.png')).scaled(80,80,Qt.AspectRatioMode.KeepAspectRatio));side.addWidget(logo);side.addWidget(QLabel(f'SFTP Manager\nVersion {APP_VERSION}'))
        self.completed=set();self.nav=QListWidget();self.nav.setFixedWidth(155);self.nav.addItems(['Welcome','Appearance','Usage profile','Features','Preferences','Finish']);self.nav.setFocusPolicy(Qt.FocusPolicy.NoFocus);self.nav.setSelectionMode(QListWidget.SelectionMode.SingleSelection);self.nav.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents);side.addWidget(self.nav,1)
        self.stack=QStackedWidget();body.addWidget(self.stack,1)
        def page(title,description):
            w=QWidget();l=QVBoxLayout(w);h=QLabel(title);h.setObjectName('heading');h.setWordWrap(True);l.addWidget(h);d=QLabel(description);d.setWordWrap(True);l.addWidget(d);self.stack.addWidget(w);return l
        def combo(l,label,items,value):
            l.addWidget(QLabel(label));c=QComboBox();c.addItems(items);c.setCurrentText(value);l.addWidget(c);return c
        l=page('Welcome to SFTP Manager','Your workspace for secure file transfers, server administration, Docker and Kubernetes.');
        for name,asset in [('Secure File Transfers','folder'),('Server Administration','server'),('Docker Management','docker_hub'),('Kubernetes Management','kubernetes')]:
            r=QHBoxLayout();i=QLabel();i.setPixmap(QPixmap(str(Path(__file__).parent/'assets'/(asset+'.png'))).scaled(32,32,Qt.AspectRatioMode.KeepAspectRatio));r.addWidget(i);r.addWidget(QLabel(name),1);l.addLayout(r)
        l.addStretch()
        l=page('Personalize your workspace','Choose your appearance and interface density.');self.theme=combo(l,'Appearance',['Dark','Light','System'],'System' if p.value('onboarding/theme','')=='System' else ('Dark' if p.value('dark_mode',not p.contains('onboarding/completed'),type=bool) else 'Light'));self.scale=combo(l,'Interface scaling',['Automatic','Standard','Compact'],str(p.value('interface_density','Automatic')));l.addStretch();self.theme.currentTextChanged.connect(self.style_preview)
        l=page('Choose your usage profile','Profiles suggest visible sidebar shortcuts. All tools remain available through menus or Settings.');self.profile=combo(l,'Profile',['Everything','File Management','Container Developer','System Administrator'],str(p.value('onboarding/profile','Everything')));l.addStretch()
        l=page('Customize your features','Choose optional sidebar shortcuts. This is not an access-control setting.');self.checks={}
        for name in ('Dashboard','My Files','Servers','Settings'):
            c=QCheckBox(name+' (required)');c.setChecked(True);c.setEnabled(False);l.addWidget(c)
        l.addWidget(QLabel('Users remains available from the top menu.'))
        for name in MODULES:
            c=QCheckBox(name);c.setChecked(p.value('onboarding/show_'+name,True,type=bool));l.addWidget(c);self.checks[name]=c
        l.addStretch();self.profile.currentTextChanged.connect(self.profile_changed)
        l=page('Startup preferences','SSH host verification remains enabled. Passwords are never saved.');self.startup=QCheckBox('Show Welcome Screen on startup');self.startup.setChecked(show_welcome(p));l.addWidget(self.startup);self.monitor=QCheckBox('Show local performance monitor');self.monitor.setChecked(p.value('show_local_performance',True,type=bool));l.addWidget(self.monitor);l.addStretch()
        l=page('Ready to get started','Review your choices and click Finish.');self.summary=QLabel();self.summary.setWordWrap(True);l.addWidget(self.summary);l.addStretch()
        row=QHBoxLayout();outer.addLayout(row);self.progress=QLabel();row.addWidget(self.progress);row.addStretch();skip=QPushButton('Skip');skip.clicked.connect(self.skip);row.addWidget(skip);self.back=QPushButton('Back');self.back.clicked.connect(lambda:self.go(self.stack.currentIndex()-1));row.addWidget(self.back);self.next=QPushButton('Next');self.next.clicked.connect(self.advance);row.addWidget(self.next);self.go(0);self.style_preview()
    def style_preview(self,*_):
        dark=self.theme.currentText()=='Dark' or (self.theme.currentText()=='System' and QApplication.palette().color(QPalette.ColorRole.Window).lightness()<128)
        bg,fg=('#171322','#f5edff') if dark else ('#e4e0ed','#171322');self.setStyleSheet(f'QDialog,QWidget {{background:{bg};color:{fg};}} QLabel#heading {{background:#350579;color:white;border:2px outset #ad96cf;padding:9px;font-size:19px;font-weight:bold;}} QPushButton,QComboBox {{border:2px outset #a58cbd;padding:6px;}} QListWidget {{border:2px inset #9580b6;}}')
    def profile_changed(self,v):
        for name,c in self.checks.items():c.setChecked(v in ('Everything','System Administrator') or name=='Backups' or (v=='Container Developer' and name in ('Docker','Kubernetes')))
    def go(self,i):
        
        for j,name in enumerate(('Welcome','Appearance','Usage profile','Features','Preferences','Finish')):
            item=self.nav.item(j);item.setText(('✓ ' if j in self.completed else '› ' if j==i else '   ')+name);item.setForeground(QColor('#65bf72') if j in self.completed else QColor('#a58cbd'))
        self.stack.setCurrentIndex(i);self.nav.setCurrentRow(i);self.progress.setText(f'Step {i+1} of 6');self.back.setEnabled(i>0);self.next.setText('Finish' if i==5 else 'Next');self.summary.setText(f'Appearance: {self.theme.currentText()}\nScaling: {self.scale.currentText()}\nProfile: {self.profile.currentText()}\nVisible shortcuts: '+', '.join(k for k,c in self.checks.items() if c.isChecked()))
    def advance(self):
        self.completed.add(self.stack.currentIndex())
        if self.stack.currentIndex()!=5:self.go(self.stack.currentIndex()+1);return
        p=self.p;theme=self.theme.currentText();p.setValue('onboarding/theme',theme);p.setValue('dark_mode',theme=='Dark' or (theme=='System' and QApplication.palette().color(QPalette.ColorRole.Window).lightness()<128));p.setValue('interface_density',self.scale.currentText());p.setValue('onboarding/profile',self.profile.currentText());p.setValue('onboarding/show_welcome',self.startup.isChecked());p.setValue('show_local_performance',self.monitor.isChecked())
        for name,c in self.checks.items():p.setValue('onboarding/show_'+name,c.isChecked())
        self.save_completion(False)
    def skip(self):
        self.save_completion(True)
    def save_completion(self, skipped):
        finish_setup(self.p, skipped)
        if self.p.status() != QSettings.Status.NoError:
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.warning(self, 'Preferences unavailable', 'Could not save setup. Check write access to your user settings.')
            return
        self.accept()

def apply_workspace(m):
    m.nav_buttons[4].hide()
    for name,index in MODULES.items():
        key='onboarding/show_'+name;visible=m.preferences.value(key,True,type=bool)
        m.nav_buttons[index].setVisible(visible)
        if key in m.setting_controls:
            c=m.setting_controls[key][0];old=c.blockSignals(True);c.setChecked(visible);c.blockSignals(old)
    m.local_performance.setVisible(m.preferences.value('show_local_performance',True,type=bool))
    m.update_dual_layout()

def welcome(m):
    d=QDialog(m);d.setWindowTitle('Welcome to SFTP Manager');l=QVBoxLayout(d);l.addWidget(QLabel(f'Welcome back to SFTP Manager v{APP_VERSION}'))
    for label,action in [('Connect to a Server',m.begin_connection_attempt),('Deploy New Server',m.open_deploy),('Docker Manager',lambda:m.change_page(6)),('Kubernetes Manager',lambda:m.change_page(9)),('Getting Started',lambda:m.menu_action('Getting Started')),('Continue to Manager',lambda:None)]:
        b=QPushButton(label);b.clicked.connect(lambda checked=False,a=action:(d.accept(),a()));l.addWidget(b)
    c=QCheckBox('Show at startup');c.setChecked(show_welcome(m.preferences));c.toggled.connect(lambda v:set_welcome(m,v));l.addWidget(c);d.exec()

def set_welcome(m, value):
    m.preferences.setValue(WELCOME, value)
    m.preferences.sync()
    for manager in (m, m.secondary):
        if manager and WELCOME in manager.setting_controls:
            control = manager.setting_controls[WELCOME][0]
            old = control.blockSignals(True)
            control.setChecked(value)
            control.blockSignals(old)

def rerun(m):
    if Setup(m.preferences,m).exec():
        set_welcome(m, show_welcome(m.preferences))
        m.set_dark(m.preferences.value('dark_mode',m.dark,type=bool));apply_workspace(m)
        if m.secondary:apply_workspace(m.secondary)
