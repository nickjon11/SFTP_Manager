"""Non-modal, explicitly approved installer for authenticated SSH hosts."""
import time
from PySide6.QtCore import QThread, Signal, Slot, QTimer, Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QPlainTextEdit, QMessageBox, QCheckBox, QComboBox, QProgressBar, QInputDialog,
    QLineEdit, QFileDialog)
from .kube_install import stages_for, run_stage

class Deploy(QThread):
    progress = Signal(str)
    stage_changed = Signal(int, str)
    result = Signal(bool, str)

    def __init__(self, ssh, stages, password, parent):
        super().__init__(parent)
        self.ssh, self.stages, self.password = ssh, tuple(stages), password

    def run(self):
        changed = False
        i = -1
        try:
            for i, stage in enumerate(self.stages):
                self.stage_changed.emit(i, 'Running')
                self.progress.emit('--- ' + stage.label + ' ---')
                changed |= stage.changes
                run_stage(self.ssh, stage, self.password, self.progress.emit)
                self.stage_changed.emit(i, 'Passed')
            self.result.emit(True, 'Installation / verification completed successfully.')
        except Exception as exc:
            self.stage_changed.emit(i, 'Stopped')
            msg = str(exc)
            if self.password:
                msg = msg.replace(self.password, '[redacted]')
            self.result.emit(False, msg + ('\nInspect the host before retrying; changes may remain.' if changed else '\nStopped before installation changes.'))
        finally:
            self.password = None

class SetupDialog(QDialog):
    completed = Signal(bool, str, str)

    def __init__(self, ssh, target, parent, mode=None):
        super().__init__(parent)
        self.setObjectName('kubeSetup')
        self.setWindowFlag(Qt.WindowType.Window, True)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.setModal(False)
        self.ssh, self.target, self.job = ssh, target, None
        self.success = False
        self._running = False
        self._result = None
        self._locked_mode = mode is not None
        self.setWindowTitle('Kubernetes / Helm Setup')
        self.resize(660, 570)
        layout = QVBoxLayout(self)
        title = QLabel('  Kubernetes / Helm Setup')
        title.setObjectName('sectionTitle')
        layout.addWidget(title)
        target_label = QLabel('Target: ' + target)
        target_label.setWordWrap(True)
        target_label.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(target_label)
        self.mode = QComboBox()
        self.mode.addItems(['Install Kubernetes', 'Configure Existing Cluster', 'Install Helm Only'])
        if mode:
            self.mode.setCurrentText(mode)
        self.mode.setEnabled(not self._locked_mode)
        layout.addWidget(self.mode)
        label = QLabel('K3s: Debian 12/13 or Ubuntu 22.04/24.04. Existing cluster verification does not reinstall. Helm does not modify workloads. New K3s creates private full-admin credentials.')
        label.setWordWrap(True)
        layout.addWidget(label)
        self.helm = QCheckBox('Also install Helm')
        layout.addWidget(self.helm)
        self.checklist = QLabel()
        layout.addWidget(self.checklist)
        self.bar = QProgressBar()
        layout.addWidget(self.bar)
        metrics = QHBoxLayout()
        self.phase = QLabel('Ready to start')
        self.elapsed = QLabel('Elapsed: 0 s')
        metrics.addWidget(self.phase, 1)
        metrics.addWidget(self.elapsed)
        layout.addLayout(metrics)
        self.activity = QProgressBar()
        self.activity.setRange(0, 0)
        self.activity.setTextVisible(False)
        self.activity.setFixedHeight(8)
        self.activity.hide()
        layout.addWidget(self.activity)
        self.log = QPlainTextEdit()
        self.log.setObjectName('kubeInstallLog')
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(4000)
        self.log.setPlaceholderText('Live output appears here during installation.')
        layout.addWidget(self.log, 1)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self.start = QPushButton('Start…')
        buttons.addWidget(self.start)
        self.start.clicked.connect(self.begin)
        export = QPushButton('Export log')
        buttons.addWidget(export)
        export.clicked.connect(self.export)
        self.close_button = QPushButton('Close')
        buttons.addWidget(self.close_button)
        self.close_button.clicked.connect(self.reject)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.mode.currentTextChanged.connect(self.preview)
        self.helm.toggled.connect(self.preview)
        self.preview()

    def busy(self):
        return self._running

    def preview(self, *_):
        self.helm.setVisible(self.mode.currentText() == 'Install Kubernetes')
        self.stages = stages_for(self.mode.currentText(), self.helm.isChecked())
        self.states = ['Pending'] * len(self.stages)
        self.bar.setRange(0, len(self.stages))
        self.update_stage(-1, '')

    def tick(self):
        self.elapsed.setText(f'Elapsed: {int(time.monotonic() - self.started)} s')

    def export(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Export log', 'kubernetes-setup.txt', 'Text (*.txt)')
        if path:
            try:
                with open(path, 'w', encoding='utf-8') as file:
                    file.write(self.log.toPlainText())
            except OSError as exc:
                QMessageBox.warning(self, 'Export failed', str(exc))

    def begin(self):
        if self.busy():
            return
        transport = self.ssh.get_transport()
        if not transport or not transport.is_active():
            self.phase.setText('SSH connection lost — reopen setup after reconnecting.')
            return
        mode = self.mode.currentText()
        if QMessageBox.question(self, 'Confirm installation', mode + ' on ' + self.target + '?',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        password = None
        if any(stage.privilege for stage in self.stages):
            password, ok = QInputDialog.getText(self, 'Administrator authorization',
                'Enter the remote account’s sudo password. Leave blank only if sudo does not require one.',
                QLineEdit.EchoMode.Password)
            if not ok:
                return
            if '\n' in password or '\r' in password:
                QMessageBox.warning(self, 'Invalid password', 'Line breaks cannot be sent to sudo.')
                return
        self.preview()
        self.log.clear()
        self.success = False
        self._result = None
        self._running = True
        self.start.setEnabled(False)
        self.mode.setEnabled(False)
        self.helm.setEnabled(False)
        self.close_button.setText('Hide')
        self.phase.setText('Connecting over SSH…')
        self.activity.show()
        self.started = time.monotonic()
        self.tick()
        self.timer.start(1000)
        if self.job:
            self.job.deleteLater()
        self.job = Deploy(self.ssh, self.stages, password, self)
        self.job.progress.connect(self.append_log, Qt.ConnectionType.QueuedConnection)
        self.job.stage_changed.connect(self.update_stage, Qt.ConnectionType.QueuedConnection)
        self.job.result.connect(self.capture_result, Qt.ConnectionType.QueuedConnection)
        self.job.finished.connect(self.worker_finished, Qt.ConnectionType.QueuedConnection)
        self.job.start()

    @Slot(str)
    def append_log(self, message):
        self.log.appendPlainText(message)

    @Slot(int, str)
    def update_stage(self, i, state):
        if 0 <= i < len(self.states):
            self.states[i] = state
            self.phase.setText(self.stages[i].label + ' — ' + state)
        marks = {'Passed': '✓', 'Running': '▶', 'Stopped': '⚠', 'Pending': '○'}
        self.checklist.setText('\n'.join(f'{marks[s]}  {stage.label} — {s}' for stage, s in zip(self.stages, self.states)))
        self.bar.setValue(self.states.count('Passed'))
        self.bar.setFormat(f'{self.states.count("Passed")} / {len(self.stages)} steps complete (%p%)')

    @Slot(bool, str)
    def capture_result(self, ok, msg):
        self._result = (ok, msg)

    @Slot()
    def worker_finished(self):
        ok, msg = self._result or (False, 'Installer stopped unexpectedly.')
        self._running = False
        self.success = ok
        self.timer.stop()
        self.tick()
        self.activity.hide()
        self.append_log(msg)
        self.phase.setText('Completed successfully' if ok else 'Stopped — see output')
        self.close_button.setText('Close')
        # Failures require inspection before a new explicit setup; no blind retry.
        self.start.setEnabled(False)
        self.completed.emit(ok, msg, self.mode.currentText())
        self.show()

    def reject(self):
        if self.busy():
            self.hide()
            return
        super().reject()

    def closeEvent(self, event):
        if self.busy():
            event.ignore()
            self.hide()
            return
        super().closeEvent(event)
