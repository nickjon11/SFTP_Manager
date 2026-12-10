"""Protocol-neutral groundwork; no network connections or native engines yet."""
from dataclasses import dataclass
from enum import Enum
from typing import Protocol

class DesktopProtocol(str, Enum):
    RDP = 'rdp'
    VNC = 'vnc'

@dataclass(frozen=True)
class DesktopProfile:
    host: str
    protocol: DesktopProtocol
    port: int | None = None
    ssh_tunnel: bool = True
    view_only: bool = True
    clipboard: bool = False

    def __post_init__(self):
        if not self.host.strip() or any(c.isspace() for c in self.host):
            raise ValueError('A valid host is required')
        if not isinstance(self.protocol, DesktopProtocol):
            raise ValueError('Unsupported protocol')
        if self.port is not None and (type(self.port) is not int or not 1 <= self.port <= 65535):
            raise ValueError('Invalid port')

    @property
    def effective_port(self) -> int:
        return self.port if self.port is not None else (3389 if self.protocol is DesktopProtocol.RDP else 5900)

class DesktopBackend(Protocol):
    def connect(self, profile: DesktopProfile) -> None: ...
    def disconnect(self) -> None: ...

class BackendUnavailable(RuntimeError):
    pass

def create_backend(protocol: DesktopProtocol) -> DesktopBackend:
    raise BackendUnavailable(f'{protocol.value.upper()} engine not implemented in this preview')
