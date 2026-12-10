"""Bounded, opt-in TCP reachability discovery; not protocol authentication."""
import ipaddress
import socket
from concurrent.futures import ThreadPoolExecutor

def network_for(cidr=''):
    if not cidr.strip():
        import psutil
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(('192.0.2.1', 80))
            local = sock.getsockname()[0]
        matches = [a for entries in psutil.net_if_addrs().values() for a in entries if a.family == socket.AF_INET and a.address == local and a.netmask]
        if not matches: raise ValueError('Cannot detect subnet; enter an authorized IPv4 CIDR.')
        cidr = local + '/' + matches[0].netmask
    net = ipaddress.ip_network(cidr.strip(), strict=False)
    if net.version != 4 or net.num_addresses > 1024:
        raise ValueError('Enter an IPv4 range of at most 1024 addresses.')
    return net

def discover(net, ports, cancelled, found):
    def probe(item):
        ip, port = item
        if cancelled(): return
        try:
            with socket.create_connection((ip, port), timeout=.4): pass
        except OSError: return
        if not cancelled(): found(ip, port)
    with ThreadPoolExecutor(max_workers=24) as pool:
        for _ in pool.map(probe, ((str(ip), p) for ip in net.hosts() for p in ports)): pass

def ssh_host(value):
    host, sep, port = str(value or '').rpartition(':')
    return host.strip('[]') if sep and port.isdigit() else str(value or '')
