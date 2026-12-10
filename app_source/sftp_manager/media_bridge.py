"""Private loopback byte-range bridge; each request owns its SFTP channel."""
import re
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

class MediaBridge:
    def __init__(self, ssh, path, size):
        self.stop_event = threading.Event()
        self.token = '/' + secrets.token_urlsafe(32) + ('/audio.mp3' if path.lower().endswith('.mp3') else '/video.mkv' if path.lower().endswith('.mkv') else '/video.mp4')
        bridge = self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args): pass
            def do_HEAD(self): self.serve(False)
            def do_GET(self): self.serve(True)
            def serve(self, body):
                if self.path != bridge.token or bridge.stop_event.is_set():
                    self.send_error(404); return
                start, end = 0, size - 1
                range_header = self.headers.get('Range')
                if range_header:
                    match = re.fullmatch(r'bytes=(\d*)-(\d*)', range_header)
                    if match and any(match.groups()):
                        a,b = match.groups()
                        if a: start, end = int(a), min(int(b), end) if b else end
                        else: start = max(0, size-int(b))
                    else: start = size
                    if start >= size or end < start:
                        self.send_response(416); self.send_header('Content-Range', f'bytes */{size}'); self.send_header('Content-Length','0'); self.end_headers(); return
                channel = None
                try:
                    if body:
                        channel = ssh.open_sftp(); channel.get_channel().settimeout(10)
                        remote = channel.open(path, 'rb'); remote.seek(start)
                    self.send_response(206 if range_header else 200)
                    self.send_header('Content-Type','audio/mpeg' if path.lower().endswith('.mp3') else 'video/x-matroska' if path.lower().endswith('.mkv') else 'video/mp4'); self.send_header('Accept-Ranges','bytes')
                    self.send_header('Cache-Control','no-store'); self.send_header('Content-Length',str(end-start+1))
                    if range_header: self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
                    self.end_headers()
                    if body:
                        remaining = end-start+1
                        while remaining and not bridge.stop_event.is_set():
                            data = remote.read(min(128*1024, remaining))
                            if not data: break
                            self.wfile.write(data); remaining -= len(data)
                except Exception:
                    self.close_connection = True
                finally:
                    if channel:
                        try: channel.close()
                        except Exception: pass
        self.server = ThreadingHTTPServer(('127.0.0.1',0), Handler)
        self.server.daemon_threads = True
        self.url = f'http://127.0.0.1:{self.server.server_port}{self.token}'
        threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval':0.1}, daemon=True).start()
    def close(self):
        if not self.stop_event.is_set():
            self.stop_event.set(); self.server.shutdown(); self.server.server_close()
