"""Read-only Kubernetes CLI adapter. No elevation or cluster mutations."""
import json, shlex, subprocess, time

RESOURCES = {'Nodes':'nodes','Pods':'pods','Namespaces':'namespaces','Deployments':'deployments','Services':'services','Storage':'persistentvolumeclaims','Events':'events'}
NAMESPACED = {'Pods','Deployments','Services','Storage','Events'}

def arguments(resource, context=None, pod=None, namespace=None, container=None):
    args=['kubectl','--request-timeout=10s']
    if context: args += ['--context',context]
    if resource=='Contexts': return args+['config','current-context']
    if resource=='Version': return args+['version','-o','json']
    if resource=='Logs':
        if not pod or not namespace or not container: raise ValueError('Select a pod and container')
        return args+['logs','--namespace='+namespace,'--container='+container,'--tail=100','--limit-bytes=65536','--',pod]
    return args+['get',RESOURCES[resource]]+(['--all-namespaces'] if resource in NAMESPACED else [])+['-o','json']

def execute(args, ssh=None, timeout=15, stdin=None):
    if ssh is None:
        p=subprocess.run(args,capture_output=True,timeout=timeout,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if p.returncode: raise RuntimeError(p.stderr.decode(errors='replace')[:4000])
        if len(p.stdout)>8*1024*1024: raise RuntimeError('Response too large')
        return p.stdout.decode(errors='replace')
    transport=ssh.get_transport()
    if not transport or not transport.is_active(): raise RuntimeError('SSH connection unavailable')
    ch=transport.open_session(timeout=5)
    try:
        ch.settimeout(5); ch.exec_command(shlex.join(args));
        if stdin is not None: ch.sendall(stdin); ch.shutdown_write()
        out=bytearray(); err=bytearray(); deadline=time.monotonic()+timeout
        while True:
            if time.monotonic()>deadline: raise TimeoutError('Kubernetes request timed out')
            if ch.recv_ready(): out.extend(ch.recv(65536))
            if ch.recv_stderr_ready(): err.extend(ch.recv_stderr(16384))
            if len(out)+len(err)>8*1024*1024: raise RuntimeError('Response too large')
            if ch.exit_status_ready() and not ch.recv_ready() and not ch.recv_stderr_ready(): break
            time.sleep(.02)
        if ch.recv_exit_status(): raise RuntimeError(err.decode(errors='replace')[:4000] or 'kubectl failed')
        return out.decode(errors='replace')
    finally: ch.close()

def rows(text):
    data=json.loads(text)
    return data['items']


def configured_args(args, ssh=None, path=None):
    """Use a private user config explicitly, including in noninteractive SSH."""
    if path:
        return [args[0], '--kubeconfig', path, *args[1:]]
    if ssh is not None:
        home=execute(['sh','-c','printf %s "$HOME"'],ssh).strip()
        candidate=home+'/.kube/config'
        try:
            execute(['test','-r',candidate],ssh)
        except RuntimeError:
            return args
        return [args[0],'--kubeconfig',candidate,*args[1:]]
    from pathlib import Path
    candidate=Path.home()/'.kube/config'
    return [args[0],'--kubeconfig',str(candidate),*args[1:]] if candidate.is_file() else args


