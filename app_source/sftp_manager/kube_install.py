"""Remote installer stages and streaming execution; independent of Qt."""
from dataclasses import dataclass
import shlex
import time
import threading

PREFLIGHT = '''set -eu
. /etc/os-release
case "$ID:$VERSION_ID" in debian:12|debian:13|ubuntu:22.04|ubuntu:24.04) ;; *) echo Unsupported OS >&2; exit 1;; esac
for x in kubectl k3s kubeadm microk8s; do if command -v "$x" >/dev/null; then echo Existing Kubernetes tooling detected >&2; exit 1; fi; done
for x in /etc/rancher/k3s /etc/kubernetes /var/lib/rancher/k3s "$HOME/.kube/config"; do if test -e "$x"; then echo Existing cluster configuration detected >&2; exit 1; fi; done
command -v ss >/dev/null
if ss -H -lnt | grep -Eq ':(6443|10250|80|443)[[:space:]]'; then echo Port conflict detected >&2; exit 1; fi
[ "$(nproc)" -ge 2 ] || { echo At least two CPU cores required >&2; exit 1; }
[ "$(awk '/MemTotal/ {print $2}' /proc/meminfo)" -ge 1800000 ] || { echo At least 2 GB RAM recommended for this setup >&2; exit 1; }
echo Host checks passed
'''
INSTALL = '''set -eu
export DEBIAN_FRONTEND=noninteractive
apt-get -o Acquire::Retries=2 -o Acquire::http::Timeout=30 -o Acquire::https::Timeout=30 -o DPkg::Lock::Timeout=60 install -y curl ca-certificates
f=$(mktemp); trap 'rm -f "$f"' EXIT
curl -fLsS --connect-timeout 15 --max-time 120 --retry 2 https://get.k3s.io -o "$f"
sh "$f" server --disable traefik --disable servicelb
'''
HELM = '''set -eu
if command -v helm >/dev/null; then helm version --short; exit 0; fi
f=$(mktemp); trap 'rm -f "$f"' EXIT
echo Downloading Helm installer
curl -fsSL --connect-timeout 15 --max-time 120 --retry 2 https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 -o "$f"
echo Installing Helm with checksum verification
VERIFY_CHECKSUM=true USE_SUDO=false bash "$f"
'''
# Run the outer shell as the SSH user. Only cat is elevated. Never log kubeconfig
# contents or replace an existing configuration, even if created concurrently.
CONFIG = '''set -eu
umask 077
mkdir -p "$HOME/.kube"
if test -e "$HOME/.kube/config"; then echo Existing config preserved >&2; exit 1; fi
f=$(mktemp "$HOME/.kube/.sftp-manager.XXXXXX")
trap 'rm -f "$f"' EXIT
"$@" > "$f"
test -s "$f"
chmod 600 "$f"
ln "$f" "$HOME/.kube/config"
echo Private kubeconfig created
'''
VERIFY = '''set -eu
if test -r "$HOME/.kube/config"; then
    kubectl --kubeconfig="$HOME/.kube/config" --request-timeout=15s get nodes
else
    kubectl --request-timeout=15s get nodes
fi
'''
HELM_CHECK = '''set -eu
test "$(uname -s)" = Linux || { echo Linux host required >&2; exit 1; }
command -v curl >/dev/null || { echo Install curl and ca-certificates first >&2; exit 1; }
command -v timeout >/dev/null || { echo GNU timeout is required >&2; exit 1; }
echo Linux host checks passed
'''

@dataclass(frozen=True)
class Stage:
    label: str
    script: str
    timeout: int
    privilege: str = ''
    changes: bool = False

def stages_for(mode, also_helm=False):
    auth = Stage('Authorize administrator', 'true', 30, 'root')
    helm = [Stage('Install Helm', HELM, 300, 'root', True),
            Stage('Verify Helm', 'helm version --short', 30)]
    if mode == 'Install Helm Only':
        return [Stage('Check Linux host', HELM_CHECK, 30), auth, *helm]
    if mode == 'Configure Existing Cluster':
        return [Stage('Verify existing cluster', VERIFY, 30)]
    if mode != 'Install Kubernetes':
        raise ValueError('Unknown installation mode')
    return [Stage('Preflight', PREFLIGHT, 30), auth,
            Stage('Install K3s', INSTALL, 900, 'root', True),
            Stage('Configure private access', CONFIG, 45, 'config', True),
            * (helm if also_helm else []),
            Stage('Verify cluster', VERIFY, 45)]

def command_for(stage, password):
    """Direct privilege elevation, never a cached sudo -v chained to sudo -n."""
    limit = ['timeout', '--signal=TERM', '--kill-after=10s', str(stage.timeout)]
    sudo = ['sudo', '-S', '-p', '', '--'] if password else ['sudo', '-n', '--']
    if stage.privilege == 'root':
        return [*sudo, *limit, 'sh', '-c', 'exec </dev/null; ' + stage.script]
    if stage.privilege == 'config':
        return ['sh', '-c', stage.script, 'configure',
                *sudo, *limit, 'cat', '/etc/rancher/k3s/k3s.yaml']
    return [*limit, 'sh', '-c', stage.script]

def run_stage(ssh, stage, password, emit, clock=time.monotonic, sleep=time.sleep):
    """Stream both SSH streams; close stdin, enforce deadlines and redact secrets."""
    transport = ssh.get_transport()
    if not transport or not transport.is_active():
        raise RuntimeError('SSH connection is no longer active.')
    channel = transport.open_session(timeout=10)
    deadline = clock() + stage.timeout + 20
    buffers = [bytearray(), bytearray()]
    tails = []
    # No PTY: sudo consumes the password from stdin without terminal echo.
    secret = password if stage.privilege and password else None
    def line(raw):
        value = raw.decode('utf-8', errors='replace').rstrip('\r')
        if secret:
            value = value.replace(secret, '[redacted]')
        # Strip terminal escape/control characters from logs.
        value = ''.join(c for c in value if c == '\t' or c.isprintable())
        if value:
            value = value[:4000]
            tails.append(value)
            del tails[:-10]
            emit(value)
    def feed(index, data):
        buffers[index].extend(data)
        while b'\n' in buffers[index]:
            raw, _, remainder = buffers[index].partition(b'\n')
            buffers[index] = bytearray(remainder)
            line(raw)
        # Avoid retaining unbounded remote output. Very long lines are withheld
        # as a whole, rather than potentially exposing a split password.
        if len(buffers[index]) > 65536:
            raise RuntimeError('Remote installer produced an excessively long log line.')
    # Also bound a stalled SSH exec-request acknowledgement (Paramiko's
    # channel timeout alone does not reliably bound that acknowledgement).
    expired = threading.Event()
    def expire():
        expired.set()
        channel.close()
    watchdog = threading.Timer(stage.timeout + 20, expire)
    watchdog.daemon = True
    watchdog.start()
    try:
        channel.settimeout(10)
        channel.exec_command(shlex.join(command_for(stage, password)))
        if secret:
            channel.sendall((secret + '\n').encode('utf-8'))
        channel.shutdown_write()
        while True:
            if expired.is_set() or clock() > deadline:
                raise TimeoutError(f'{stage.label} timed out. Inspect the remote host before retrying.')
            if channel.recv_ready():
                feed(0, channel.recv(65536))
            if channel.recv_stderr_ready():
                feed(1, channel.recv_stderr(65536))
            if channel.exit_status_ready() and not channel.recv_ready() and not channel.recv_stderr_ready():
                break
            if not transport.is_active():
                raise RuntimeError('SSH connection was lost during installation.')
            sleep(.03)
        for buffer in buffers:
            if buffer:
                line(buffer)
        if expired.is_set():
            raise TimeoutError(f'{stage.label} timed out. Inspect the remote host before retrying.')
        code = channel.recv_exit_status()
        if code:
            detail = '\n'.join(tails[-6:])
            if stage.privilege and ('sudo:' in detail.lower() or 'sorry, try again' in detail.lower()):
                raise RuntimeError('Administrator authorization failed. Check the sudo password and account permissions.\n' + detail)
            if code in (124, 137):
                raise TimeoutError(f'{stage.label} exceeded its remote time limit. Inspect the remote host before retrying.')
            raise RuntimeError(f'{stage.label} failed (exit {code}).' + ('\n' + detail if detail else ''))
    except Exception as exc:
        if expired.is_set():
            raise TimeoutError(f'{stage.label} timed out. Inspect the remote host before retrying.') from exc
        raise
    finally:
        watchdog.cancel()
        channel.close()
