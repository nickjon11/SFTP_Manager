"""Pure exit policy shared by the main Qt window and regression tests."""

def connected_devices(manager):
    """Return real live sessions, not visual dual-device placeholders."""
    result = []
    for device in (manager, getattr(manager, 'secondary', None)):
        if device is None:
            continue
        ssh = getattr(device, 'ssh', None)
        if ssh is not None:
            try:
                transport = ssh.get_transport()
                if transport and transport.is_active():
                    result.append(device)
            except Exception:
                pass
        elif getattr(device, 'sftp', None) is not None:
            result.append(device)
    return result


def exit_prompt(devices):
    count = len(devices)
    if not count:
        return None
    labels = '\n'.join('• ' + (device.device_display_name() or device.connected_host or 'Connected device') for device in devices)
    title = 'Disconnect before exiting'
    if count == 1:
        body = 'One device is connected. Disconnect this device and close SFTP Manager?'
        button = 'Disconnect & Exit'
    else:
        body = 'Two devices are connected. Disconnect both devices and close SFTP Manager?'
        button = 'Disconnect All & Exit'
    return title, body + '\n\n' + labels + '\n\nRemote servers and services will remain running.', button


def running(job):
    return bool(job and job.isRunning())


def exit_blocker(managers):
    """Inspect both managers before disconnecting either one."""
    for manager in managers:
        if manager is None:
            continue
        if any(dialog.busy() for dialog in getattr(manager, '_kube_installers', {}).values()):
            return 'Installation active', 'Wait for Kubernetes / Helm setup to finish before disconnecting or exiting.'
        panel = getattr(manager, 'kubernetes_panel', None)
        if panel and (panel.busy() or panel.catalog_busy()):
            return 'Kubernetes request active', 'Wait for the Kubernetes or Helm request to finish.'
        admin = getattr(manager, 'admin_panel', None)
        if admin and admin.busy():
            return 'Administration active', 'Wait for the administration query to finish.'
        optical = getattr(manager, 'optical_dialog', None)
        if optical and running(optical.worker):
            return 'Optical import active', 'Cancel or finish the optical media operation before closing.'
        backup = getattr(manager, 'backup_manager', None)
        if backup and running(backup.job):
            return 'Backup active', 'Wait for the backup or restore to finish.'
        relay = getattr(manager, 'relay', None)
        if relay and (running(relay.worker) or relay.pending):
            return 'Transfer active', 'Wait for or cancel server-to-server transfers before closing.'
        if running(getattr(manager, 'transfer_worker', None)) or getattr(manager, 'pending_transfers', None):
            return 'Transfer active', 'Wait for or cancel file transfers before closing.'
        if running(getattr(manager, 'docker_worker', None)):
            return 'Docker operation active', 'Wait for the Docker operation to finish.'
        server = getattr(manager, 'server_manager', None)
        if server and running(server.worker):
            return 'Server check active', 'Wait for the saved-server check to finish.'
        if any(getattr(window, 'busy', lambda: False)() for window in
               [*getattr(manager, '_utility_windows', {}).values(), getattr(manager, '_admin_window', None)]):
            return 'Operation active', 'Wait for the utility operation to finish before closing.'
    return None
