import socket, threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from tools.photo_first.live import players


def _free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def test_refused_means_nobody_playing():
    assert players(f"http://127.0.0.1:{_free_port()}/api/live") == 0


def test_timeout_means_someone_may_be_playing():
    srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1)  # accepts, never answers
    try:
        assert players(f"http://127.0.0.1:{srv.getsockname()[1]}/api/live", timeout=0.5) == 1
    finally:
        srv.close()


def test_reads_the_count():
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200); self.end_headers(); self.wfile.write(b'{"players":2}')
        def log_message(self, *a): pass
    httpd = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=httpd.handle_request, daemon=True).start()
    assert players(f"http://127.0.0.1:{httpd.server_port}/api/live") == 2
    httpd.server_close()
