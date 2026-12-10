from PySide6.QtWidgets import QToolButton, QMenu, QWidgetAction, QWidget, QVBoxLayout, QLabel, QPushButton, QApplication
from PySide6.QtCore import Qt
import shlex
BANNER = 'background:#380083;color:white;font-weight:bold;border:2px outset #a78be0;padding:4px;'
def fingerprint_text(key=''):
    kind='rsa' if 'rsa' in key else 'ecdsa' if 'ecdsa' in key else 'ed25519'
    return 'Run on the trusted target SSH server, not the client. Match the negotiated key type (ED25519, RSA or ECDSA). For a container, inspect its own host key.\n\nLinux / macOS:\nsudo ssh-keygen -lf /etc/ssh/ssh_host_'+kind+'_key.pub -E sha256\n\nWindows PowerShell (administrator):\nssh-keygen -lf "$env:ProgramData\\ssh\\ssh_host_'+kind+'_key.pub" -E sha256\n\nDo not accept a mismatch. If the server uses a custom HostKey path, use that path instead.'
def help_button(parent,text):
    b=QToolButton(parent); b.setText('?'); b.setToolTip('Context help'); menu=QMenu(b); action=QWidgetAction(menu); w=QWidget(menu); l=QVBoxLayout(w); label=QLabel(text); label.setWordWrap(True); label.setTextFormat(Qt.TextFormat.PlainText); label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse); label.setMinimumWidth(330); label.setMaximumWidth(520); l.addWidget(label); copy=QPushButton('Copy instructions'); copy.clicked.connect(lambda:QApplication.clipboard().setText(text)); l.addWidget(copy); action.setDefaultWidget(w); menu.addAction(action); b.setMenu(menu); b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup); return b
def docker_permission_text(user):
    cmd='sudo usermod -aG docker '+shlex.quote(user) if user else 'sudo usermod -aG docker "$USER"'
    return 'Docker access denied. On the Docker host, a trusted administrator may run:\n'+cmd+'\nDocker group membership grants effectively root-level access. Never grant it to restricted SFTP users. Disconnect and reconnect after changing membership.'
