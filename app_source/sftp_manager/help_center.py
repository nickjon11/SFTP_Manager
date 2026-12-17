from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,QListWidget,QTextBrowser,QPushButton,QTabWidget,QTreeWidget,QTreeWidgetItem
from PySide6.QtCore import QSettings, QUrl, Qt
from pathlib import Path
from .version import APP_VERSION
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QStyle

def show_help(parent, topic='Getting Started'):
    from .app import GETTING_STARTED, USER_GUIDE, SHORTCUTS
    owner = parent.window()
    while owner.parentWidget() is not None:
        owner = owner.parentWidget().window()
    existing = getattr(owner, '_help_window', None)
    if existing is not None:
        existing._show_topic(topic)
        existing.showNormal(); existing.raise_(); existing.activateWindow()
        return existing
    pages={
        'Getting Started':GETTING_STARTED,
        'Connections': '# Connections\nUse Connect to enter host, port, username and password. The discovery panel can find SSH hosts on the detected IPv4 subnet or authorized custom CIDR. Verify the SHA256 host key before trusting it. Disconnect before switching servers.',
        'Configuring a New Computer': '''# Configuring a New Computer
## Windows
Enable OpenSSH Server in Optional Features. In administrator PowerShell run Start-Service sshd and Set-Service sshd -StartupType Automatic. Use ipconfig for the LAN IPv4 address, whoami for the account, and Get-NetTCPConnection -State Listen -OwningProcess (Get-Process sshd).Id for listening ports. Check the OpenSSH firewall rule.
## macOS
Enable Remote Login in System Settings > General > Sharing (System Preferences > Sharing on older versions). Allow your account. Run ifconfig for the active interface IP, whoami for username. Remote Login normally uses port 22; check sudo /usr/sbin/sshd -T for configured port and sudo lsof -nP -iTCP -sTCP:LISTEN for listeners.
## Linux (Debian/Ubuntu)
Run sudo apt install openssh-server and sudo systemctl enable --now ssh. Use hostname -I for IP, whoami for username, sudo ss -lntp for listening ports. If UFW is active, allow the configured SSH port from trusted clients.
## Connect
Verify the server host key independently, then enter IP, port and username in Connect. Test from another computer with ssh -p PORT USER@IP. Docker published ports can differ: docker ps shows mappings. For internet access prefer a trusted VPN rather than exposing SSH directly.''',
        'Media Player': '# Media Player (Preview)\nFullscreen: F11 or double-click toggles fullscreen; Esc exits. Move the mouse to reveal the scrubber, playback speed, volume and Options. Audio and subtitle tracks depend on backend support.\nConnect to SFTP, open My Files and right-click an MP4 or MKV and select Stream Media Content. Playback reads remote byte ranges through encrypted SFTP; no permanent download is created. Codec support depends on Qt Multimedia. Close the player to stop streaming. Disconnecting closes playback. Internet playback requires sufficient bandwidth; no transcoding.',
        'Files and Transfers':USER_GUIDE.split('## Docker')[0],
        'Users and Permissions':'# Users and Permissions\nInspect ownership and Unix permissions using File Properties and Permissions. Changes require server-side authorization. Server-wide user administration is not granted by SFTP alone.',
        'SSH Console':'# SSH Console\nOpen Console while connected. Commands run with the remote account permissions. SFTP-only accounts cannot open a shell. Do not assume administrative access. Common password prompts automatically enable Hide input; use it manually for unrecognized prompts.',
        'Docker Management':'# Docker Management\nChoose Local Docker Desktop or Remote Docker (SSH). Summary cards show containers, images, volumes, networks and engine availability. Select a container to inspect, view logs, start, stop, restart or remove it. Compose controls require an installed Compose implementation. Use Docker Hub to search public images, browse tags and pull to the selected engine. Docker access is root-equivalent; a restricted SFTP container account cannot manage the host engine.',
        'Server Manager':'# Server Manager\nConnect normally to save a server automatically, or use Add Server. Select a profile and Edit to configure its custom name, IP address, SSH administrator and port, and SFTP account and port. Connect SFTP opens files; SSH Console opens a shell; Manage Docker selects the remote engine; Device Information retrieves read-only system details. Saved endpoints connect directly. If the address changes, use Network Discovery and verify the host fingerprint before editing. Export saves profiles without passwords. Last Updated records the last successful information retrieval, while SSH status reflects reachability. Cached information remains available offline. Select an individual device, not a group, before using action buttons. Notes can be edited directly; Save Notes persists them and Revert restores saved text. Unsaved drafts remain in memory when switching devices. Services monitors selected Linux systemd units.',
        'Services':'# Services\nMonitor firewall, web server, database and custom systemd service units. Open an administrative SSH connection to the selected Linux host, then select Refresh. Add Custom Service accepts a systemd unit name; Remove Custom Service removes monitoring only. View Logs retrieves recent journal entries subject to permissions. Firewall unit status does not prove firewall rules are active. Cached results remain available offline. Service controls are read-only.',
        'Docker Hub':'# Docker Hub\nOpen Docker → Docker Hub. Search public images, select a repository and tag, then pull to the selected local or remote engine. Remote pulls require an authenticated SSH account with Docker permissions. Account sign-in and push are deferred.',
        'System Monitor':'# System Monitor\nHost System reads Linux CPU, memory, disk and network counters over authenticated SSH without Docker. Select Selected Docker Container for container statistics. Host sampling interval is selectable in the sidebar. Windows and macOS host sampling is pending. The transfer graph measures application throughput, not total NIC traffic.',
        'Deploy New Server':'# Deploy New Server\nEnable SSH and administrative access on the target. Open Docker → Deploy Server. Scan for the host SSH port (usually 22), select a device, and enter credentials. Retrieve the fingerprint and compare it with the server console (`ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` for an ED25519 key). Use the copy button only after verification. Test connection, choose a unique container name and a new password of at least 12 characters, then Deploy server. The live checklist tracks seven stages. After success, close deployment and Connect using the published port (default 2223), sftpuser and the new password. Docker deployment targets Debian 11–13 and Ubuntu 22.04+ (experimental except prior Debian 13 test). Windows/macOS remote provisioning and native deployment are not implemented.',
        'Network Scanner':'# Network Scanner\nSettings → Network (or Server → Network Management) provides interface selection, authorized IPv4 multi-port scans, TCP latency, ping, traceroute, DNS lookup and port testing. Saved server monitoring preferences remain under Connections.\n\nIn Deploy New Server choose Scan, enter the host SSH port and scan the authorized detected IPv4 subnet or authorized custom CIDR. Select a device and Use Selected. Host and port are populated; credentials and identity still require verification. Names depend on reverse DNS. NAT, firewalls and other subnets can prevent discovery. Available on client platforms with IPv4 networking.',
        'Security':'# Security\nCompare host fingerprints independently. The host and deployed container have separate keys. Never accept unexpected changes without investigation. Unknown keys require explicit approval. Passwords are not included in deployment records.',
        'Server Information':'# Server Information\nSettings → Deployment records displays all saved servers and their administrative and SFTP ports. Export writes a JSON report with deployment metadata and stage events, not passwords or raw command output.',
        'Appearance':'# Appearance\nUse View and Settings for light/dark mode, available color themes, display scaling, window sizing and fullscreen. Startup defaults to maximized; choose Maximized, Fullscreen or Normal in Settings. F11 toggles fullscreen.',
        'Compatibility':'# Compatibility\nClient targets: Windows 10/11, macOS 12+, Debian 11+, Ubuntu 22.04+, subject to compatible Python and PySide6 packages. Windows 10/11 and macOS 15, 26 and 27 were reported verified; Debian 13 was previously tested. Other targets remain pending. This does not certify the current release. Remote Docker provisioning: Debian 11–13 and Ubuntu 22.04+ using apt and systemd; only Debian 13 was demonstrated in the previous release. Windows/macOS remote deployment and native provisioning are not implemented. SSH/SFTP and discovery are independent of Docker.',
        'Troubleshooting':'# Troubleshooting\nConnection refused: check address, port, SSH and firewall. Authentication failed: check account credentials. Fingerprint mismatch: verify independently. Docker failure: inspect deployment output and host permissions. Missing known_hosts is initialized when a new key is approved. Existing container or volume names are not overwritten.',
        'Keyboard Shortcuts':SHORTCUTS,
        'What’s New':'# v0.9.7.3 — Hotfix #2\nImproved fullscreen media playback and controls.\n\n## v0.9.7.2 — Hotfix #2\nFixed transfer progress visibility, error reporting and incomplete upload cleanup. Added experimental MKV streaming and improved file context menus.\n\n## v0.9.7.1 — Media Streaming Preview\nAdded experimental MP4 streaming and computer connection setup guidance.\n\n## v0.9.7\nIntroduced Server Manager for centralized device management and expanded Docker management capabilities. Improved network discovery, connection monitoring, application usability and documentation.\n\n## v0.9.6.3 — Hotfix #3\nFixed an issue preventing the Deploy New Server window from opening.\n\n## v0.9.6.2 — Hotfix #2\nFixed Docker Hub repository selection and improved image browsing. Enhanced the SSH Console.\n\n## v0.9.6.1 — Hotfix #2\nFixed bugs affecting Docker Hub search functionality, initial loading, and window layout.\n\n## v0.9.6\nImproved interactive SSH terminal controls and fingerprint guidance. Enhanced Docker Hub browsing and Docker permission handling.\n\n## v0.9.5\nImproved independent window management and context-sensitive Help. Added public Docker Hub image discovery and pulling.\n\n## v0.9.4\nImproved documentation on the help.\n\n## v0.9.3 Preview\nImproved network discovery, console password protection, server administration and deployment records. Consolidated Docker deployment with the new server image.\n\n## v0.9.2 Beta\nIntroduced the live deployment checklist, network scanning and simplified fingerprint verification. Added local deployment records and expanded Linux deployment compatibility.\n\n## v0.9.1\nImproved the deployment interface and window management. Updated startup behavior.\n\n## v0.9.0\nIntroduced automatic Docker installation and SFTP deployment through SSH. Administrators can provision a server directly from SFTP Manager.'}
    pages['Settings']='# Settings\nPreferences are organized into ten vertical categories and saved automatically. Import and export include preferences only. Reset preserves saved servers and pending cleanup records.\n\nSecurity → Trusted Host Manager lists the shared OpenSSH known_hosts keys. Verify the target fingerprint independently, remove only the outdated key, then reconnect and explicitly approve the verified key. A mismatch always blocks connection.'
    pages['What’s New']='# v0.9.9 — Final Testing Phase\nAdaptive columns, branding cleanup, explicit media streaming, audio playlist and manual backup/restore preview.\n\n## v0.9.8.6 — Hotfix #6\nCorrected Light Mode Server Manager row colors and selection highlighting.\n\n## v0.9.8.5 — Hotfix #5\nAdded recursive folder transfers, responsive dual-device dashboards and scrollable activity tables. Improved Server Manager grid layout.\n\n## v0.9.8.4 — Hotfix #4\nIntroduced Trusted Host Manager and improved host key mismatch messages while maintaining SSH security.\n\n## v0.9.8.3 — Hotfix #3\nImproved dual-device file management, transfer monitoring and Docker integration. Reorganized Settings and corrected Light Mode progress bars.\n\n## v0.9.8.2 — Hotfix #2\nFixed Server Manager startup initialization.\n\n## v0.9.8.1 — Hotfix #2\nImproved dual-device interface rendering.\n\n## v0.9.8\nIntroduced dual-device connections and server transfers.\n\n'+pages['What’s New']
    pages['What’s New']='# v0.9.9.2 — Hotfix #2\nUpdated context menu routing, sidebar navigation, Linux host monitoring and centralized transfer view. Runtime testing pending.\n\n'+pages['What’s New']
    pages['Transfer Manager']='# Transfer Manager\nView existing upload, download and relay queues. Select a running transfer to pause or cancel. Clear Completed hides completed entries in this view only.'
    pages['What’s New']='# v0.9.9.3 — Hotfix #3\nImproved backup device selection, connection loss notifications, adaptive toolbar and detachable file browsers. Runtime testing pending.\n\n'+pages['What’s New']
    pages['What’s New']='# v0.9.9.5 — Hotfix #5\nAdded privacy-first diagnostic report export and Windows installer CI workflow. Runtime testing pending.\n\n'+pages['What’s New']
    pages['What’s New']=pages['What’s New'].replace('\n\n# v0.9.9.3', '\n\n# v0.9.9.4 — Hotfix #4\nIntroduced Windows installer preview, compact toolbar and connection test progress corrections.\n\n# v0.9.9.3').replace('\n\n# v0.9.9 —', '\n\n# v0.9.9.1 — Hotfix #1\nImproved file size display, backup manager and user management.\n\n# v0.9.9 —')
    import re
    pages['What’s New']='# v1.0.0 RC1 — Release Candidate 1\nExperimental remote desktop warning and connection recovery.\n\n### v0.9.13 — Connected Device Remote Desktop Preview\nReuse authenticated SSH sessions for integrated VNC, automatic device selection and improved error reporting.\n\n### v0.9.12 — Secure Remote Desktop Preview\nExperimental SSH-encrypted VNC, retro icon, viewer banner and input improvements. RDP remains external.\n\n### v0.9.11 — Integrated VNC Preview\nExperimental raw VNC viewer, fixed connection window and updated icon. RDP remains external.\n\n### v0.9.10 — Remote Desktop Preview II\nRedesigned connection window, bounded network discovery and corrected SSH endpoint prefilling.\n\n### v0.9.9.9 — Hotfix #9 / Remote Desktop Preview\nExternal RDP and VNC client launcher; macOS binary cryptography build mitigation.\n\n### v0.9.9.8 — Hotfix #8\nIsolated source layout, consolidated documentation and remote desktop groundwork.\n\n### v0.9.9.7 — Hotfix #7\nImproved installer packaging for Windows, macOS and Linux.\n\n### v0.9.9.6 — Hotfix #6\nStandardized the diagnostics banner and release history formatting.\n\n'+re.sub(r'(?m)^#+ ', '### ', pages['What’s New'])
    pages['What’s New']='# v1.0.1 — First Bug Fix Update\nAudio playlist reset on disconnect, expanded audio formats and media icons, drive browsing, terminal paste, experimental desktop warning, and Linux remote audio CD extraction with progress and cached playback.\n\n### v1.0.0 — Official Release\nCross-platform installer distribution; experimental VNC with SSH encryption and connection recovery. RDP uses an external client.\n\n### v0.9.9 — Final Testing Phase\nMedia, backups, diagnostics and installer previews.\n\n### v0.9.8 — Dual Device Management\nIndependent sessions and server-to-server transfers.\n\n### v0.9.7 — Media and Console Improvements\nMedia preview and administration improvements.\n\n### v0.9.6 — Docker Hub Improvements\nImage browsing and console fixes.\n\n### v0.9.5 — Window Management\nHelp and Docker Hub improvements.\n\n### v0.9.4 — Documentation Update\nExpanded contextual help.\n\n### v0.9.3 — Help and Deployment Records\nScanner and documentation improvements.\n\n### v0.9.2 — Deployment UX\nDeployment progress and host verification.\n\n### v0.9.1 — Automated Deployment\nAutomated SFTP server setup.'
    pages['Optical Media Manager'] = '# Optical Media Manager\nOn a Linux SSH host, select an optical drive using the drive menu. Refresh Disc lists audio tracks when cdparanoia is available. Select tracks to import or play. Playback may use temporary cached audio; imported files remain at the selected destination.'
    pages['Remote Desktop'] = '# Remote Desktop (Experimental)\nIntegrated VNC supports verified SSH tunneling. RDP uses an external client. A remote desktop service must already be running on the selected host.'
    pages['Docker Management'] += '\n\nSelect a running container to switch its host sidebar to container statistics. Terminal opens a shell inside the selected remote container using verified SSH and docker exec. Refresh Logs retrieves recent logs; local container terminal is not supported in this preview.'
    pages['Kubernetes Management'] = '# Kubernetes Management\nSelect Local Kubernetes or an authenticated remote SSH device. Test Connection reads the current kubectl context; Refresh verifies API access and lists the selected resource. Select a pod and container to read recent logs. Existing kubectl configuration and RBAC permissions are required. The resource browser is read-only. Setup can install K3s on a supported fresh Linux host or install Helm separately. Confirm the target and enter the remote sudo password; no sudoers changes are made. Setup runs in a separate window with live output, progress and elapsed time. Hide the installer to continue using the manager. Wait for setup to finish before disconnecting. After installation inspect the verification result.\n\nLocal Performance in Settings displays local CPU and RAM independently of remote devices.'
    pages['What’s New'] = '# v'+APP_VERSION+' — Docker Compose and Backups\nThe source repository includes a two-service Docker Compose lab with a local SFTP server and hourly backups. See README.md and docs/DEMO_GUIDE.md in the source for setup and recovery. Deploy New Server still creates a single server.\n\n### v1.0.5.1 — Welcome and Upgrade Update\nFirst-time setup runs once per account. Use Settings → General to change the compact startup screen, or Help → Run Setup Wizard to personalize again. Windows Setup offers an in-place upgrade that retains saved servers and preferences.\n\n### v1.0.5 — Kubernetes Management Update\nNon-modal Kubernetes / Helm installer, password-based sudo, streaming progress and logs, light/dark compatibility, and safe disconnect-before-exit prompts.\n\n'+pages['What’s New']
    pages['Administration Settings']='# Administration Settings\nOpen Settings → Administration or Server → Server Logs. Select a connected SSH host and information category. Filter output, refresh or export displayed text. Auto-refresh stops when the page is hidden. Commands are read-only and use existing server permissions.'
    pages['Docker Container Terminal']='# Docker Container Terminal\nOpen Terminal on a running remote container. This uses the verified host SSH connection to run docker exec inside the selected container. Container permissions may differ from host permissions. Closing the terminal does not stop the container.'
    pages['Docker Hub'] += '\n\nSearch results use sortable repository rows. Select a row to load its details and tags. Pull Image downloads to the selected engine.'
    pages['Troubleshooting'] += '\n\nWhen exiting, SFTP Manager only prompts if a live device is connected. Choose Disconnect & Exit or Disconnect All & Exit; Cancel leaves the sessions intact. Transfers, backups and active installation must finish or be cancelled first. Remote services are not stopped.'
    pages['What’s New']=pages.pop('What’s New')
    dlg=QDialog(owner); dlg.setWindowModality(Qt.WindowModality.NonModal); dlg.setModal(False); dlg.setWindowFlag(Qt.WindowType.Window, True); dlg.setWindowTitle('SFTP Manager — Help and Documentation'); dlg.setMinimumSize(810,625); dlg.resize(810,625)
    layout=QVBoxLayout(dlg); toolbar=QHBoxLayout(); layout.addLayout(toolbar)
    row=QHBoxLayout(); layout.addLayout(row,1); tabs=QTabWidget(); tabs.setMaximumWidth(280); row.addWidget(tabs); browser=QTextBrowser(); row.addWidget(browser,1)
    settings=QSettings('IT610','SFTP Manager'); favorites=settings.value('help_favorites',[],type=list); history=[]; position=[-1]
    contents=QTreeWidget(); contents.setHeaderHidden(True); tabs.addTab(contents,'Contents')
    index=QListWidget(); index.addItems(sorted(pages)); tabs.addTab(index,'Index')
    searchpane=QVBoxLayout(); from PySide6.QtWidgets import QWidget
    panel=QWidget(); panel.setLayout(searchpane); search=QLineEdit(); search.setPlaceholderText('Search documentation'); results=QListWidget(); searchpane.addWidget(search); searchpane.addWidget(results); tabs.addTab(panel,'Search')
    fav=QListWidget(); tabs.addTab(fav,'Favorites')
    def refresh_fav():
        fav.clear(); fav.addItems([k for k in favorites if k in pages]); settings.setValue('help_favorites',favorites)
    def show(k,remember=True):
        if k not in pages:return
        if k == 'Connections':
            assets=Path(__file__).resolve().parent/'assets'
            browser.document().setBaseUrl(QUrl.fromLocalFile(str(assets)+'/'))
            browser.setHtml('<h1>Connections</h1><h2>Connect to a server</h2><p>Enter the host or IP, port, username and password. Port 22 is typical for SSH/SFTP; a Docker SFTP container may publish port 2223. Select OK to connect or Cancel to close. Verify the SHA256 host fingerprint independently before trusting it.</p><img src="connect_dark.png"><h2>Network Discovery</h2><p>Scan Network searches the detected IPv4 subnet or an authorized custom CIDR using the selected port. Refresh repeats discovery. Select a row to view network information. Use Selected fills the connection fields; Save to Server Manager stores a profile. Retrieve Device Information requires authenticated SSH and a trusted host key.</p><img src="connect_light.png"><h2>Scanning</h2><img src="scan_progress.png"><p>The globe indicates that discovery is in progress. Results may appear before scanning finishes.</p><h2>Scan complete</h2><img src="scan_complete.png"><p>The count reports discovered SSH services. A verified SSH banner does not establish identity or authenticate the user. Saved profiles can connect directly without scanning again.</p>')
        elif k == 'Appearance':
            assets = Path(__file__).resolve().parent / 'assets'
            browser.document().setBaseUrl(QUrl.fromLocalFile(str(assets) + '/'))
            browser.setHtml('<h1>Appearance</h1><p>Use View and Settings to switch between light and dark mode, change color themes, display scaling and window sizing.</p>'
                '<h2>Light Mode</h2><p><img src="sftp_light_preview.png" width="460"></p>'
                '<h2>Dark Mode</h2><p><img src="sftp_dark_preview.png" width="460"></p>'
                '<h2>Startup and fullscreen</h2><p>Startup defaults to maximized. Choose Maximized, Fullscreen or Normal in Settings. F11 toggles fullscreen.</p>')
        elif k in ('SSH Console','System Monitor','Compatibility'):
            assets = Path(__file__).resolve().parent / 'assets'
            browser.document().setBaseUrl(QUrl.fromLocalFile(str(assets) + '/'))
            if k == 'Compatibility':
                browser.setHtml('<h1>Compatibility</h1><h2>Desktop client targets</h2><table cellspacing="12">'+ ''.join('<tr><td><img src="os_'+key+'.png" width="48"></td><td><b>'+name+'</b><br>'+status+'</td></tr>' for key,name,status in [('windows','Windows 10 / 11','Windows 10 and 11 verified'),('mac','macOS 12+','macOS 15, 26 and 27 verified'),('debian','Debian 11+','Debian 13 previously tested'),('ubuntu','Ubuntu 22.04+','Pending validation')])+'</table><h2>Automatic server deployment</h2><p>Debian 11–13 and Ubuntu 22.04+ are targets; Debian 13 previously tested. Windows and macOS remote provisioning is not implemented.</p><p>Compatible Python and PySide6 packages are required. SSH/SFTP and discovery are independent of Docker.</p>')
            else:
                img = 'ssh_help.png' if k == 'SSH Console' else 'monitor_help.png'
                width = 460 if k == 'SSH Console' else 239
                body = pages[k].split('\n',1)[1]
                extra = ('Use Send or Enter to submit commands, Ctrl+C to interrupt, and Hide input for unrecognized password prompts. The header shows connection and session uptime. Use Esc, Tab, Shift+Tab, arrows and Space for interactive input. Appearance supports custom static or animated wallpaper, opacity and scaling. Full-screen terminal applications may not render perfectly.' if k == 'SSH Console' else 'CPU measures processor usage; Memory measures RAM consumption; Disk I/O measures storage activity; Network I/O measures traffic. Refresh Now retrieves updated statistics. Graphs may remain empty until a running container is selected.')
                browser.setHtml(f'<h1>{k}</h1><p>{body}</p><p><img src="{img}" width="{width}"></p><p>{extra}</p>')
        elif k in ('Kubernetes Management', 'Media Player', 'Docker Management', 'Settings', 'Remote Desktop', 'Administration Settings'):
            import html
            assets = Path(__file__).resolve().parent / 'assets'
            browser.document().setBaseUrl(QUrl.fromLocalFile(str(assets) + '/'))
            screenshots = {'Kubernetes Management': ('help_kubernetes_management.png', 460), 'Media Player': ('help_media_player.png', 460), 'Docker Management': ('help_docker_management.png', 460), 'Settings': ('help_settings.png', 440), 'Remote Desktop': ('help_remote_desktop.png', 460), 'Administration Settings': ('help_administration_settings.png', 430)}
            img, width = screenshots[k]
            heading, body = pages[k].split('\n', 1)
            browser.setHtml('<h1>' + html.escape(heading.lstrip('# ')) + '</h1>' + ''.join('<p>' + html.escape(part) + '</p>' for part in body.split('\n\n')) + f'<p><img src="{img}" width="{width}"></p><p><i>Illustrative interface screenshot.</i></p>')
        elif k in ('Deploy New Server','Docker Hub','Server Manager','Network Scanner'):
            import html
            assets=Path(__file__).resolve().parent/'assets'; browser.document().setBaseUrl(QUrl.fromLocalFile(str(assets)+'/'))
            browser.setHtml('<h1>'+k+'</h1><p>'+html.escape(pages[k].split('\n',1)[1])+'</p><img src="help_'+k.lower().replace(' ','_')+'.png">')
        else:
            browser.setMarkdown(pages[k])
        browser.setProperty('topic',k)
        for i in range(contents.topLevelItemCount()):
            item=contents.topLevelItem(i)
            if item.text(0)==k: contents.setCurrentItem(item); contents.scrollToItem(item); break
        for widget in (index,results,fav):
            old=widget.blockSignals(True)
            widget.setCurrentRow(next((i for i in range(widget.count()) if widget.item(i).text()==k),-1))
            widget.blockSignals(old)
        if remember and (position[0]<0 or history[position[0]]!=k):
            del history[position[0]+1:]; history.append(k); position[0]=len(history)-1
        back.setEnabled(position[0]>0); forward.setEnabled(position[0]<len(history)-1)
    def move(delta):
        n=position[0]+delta
        if 0<=n<len(history):position[0]=n; show(history[n],False)
    def pin():
        k=browser.property('topic')
        if k in pages and k not in favorites:favorites.append(k); refresh_fav()
    def unpin():
        k=browser.property('topic')
        if k in favorites:favorites.remove(k); refresh_fav()
    hide=QPushButton('Hide / Show'); hide.clicked.connect(lambda:tabs.setVisible(not tabs.isVisible())); toolbar.addWidget(hide)
    back=QPushButton('Back'); back.setIcon(dlg.style().standardIcon(QStyle.StandardPixmap.SP_ArrowBack)); back.clicked.connect(lambda:move(-1)); toolbar.addWidget(back)
    forward=QPushButton('Forward'); forward.setIcon(dlg.style().standardIcon(QStyle.StandardPixmap.SP_ArrowForward)); forward.clicked.connect(lambda:move(1)); toolbar.addWidget(forward)
    banner=QLabel(f'  SFTP MANAGER v{APP_VERSION}'); banner.setStyleSheet('background:#380083;color:white;font-weight:bold;border:2px outset #a78be0;padding:4px;'); toolbar.addWidget(banner,1)
    logo=QLabel(); logo.setPixmap(QIcon(str(Path(__file__).resolve().parent/'assets'/'app.ico')).pixmap(32,32)); toolbar.addWidget(logo)
    for k in pages:QTreeWidgetItem(contents,[k])
    contents.itemClicked.connect(lambda item,col:show(item.text(0)))
    for widget in (index,results,fav):widget.currentTextChanged.connect(show)
    def find(q):
        results.clear(); results.addItems([k for k,v in pages.items() if q.casefold() in (k+' '+v).casefold()])
    search.textChanged.connect(find); refresh_fav(); show(topic if topic in pages else 'Getting Started')
    bottom=QHBoxLayout(); layout.addLayout(bottom)
    for label,fn in [('Add Favorite',pin),('Remove Favorite',unpin)]:
        b=QPushButton(label); b.clicked.connect(fn); bottom.addWidget(b)
    bottom.addStretch(); close=QPushButton('Close'); close.clicked.connect(dlg.close); bottom.addWidget(close)
    dlg._show_topic=show; owner._help_window=dlg; dlg.show(); return dlg
