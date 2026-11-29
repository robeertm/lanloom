"""A local stand-in for a mobile router's web interface (plain http on 127.0.0.1) shared by the mobile-WAN adapter tests.

``FakeDevice(handler)``: ``handler(method, path, headers, body)`` returns ``(status, headers dict, bytes)``. Every request is
recorded (method, path, body text) *without* the credentials headers, so a test can prove what was sent and that nothing
but reads left the reader. ``ok_json`` and ``ok_xml`` build the answers."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def ok_json(obj, status=200, headers=None):
    return status, dict(headers or {}, **{"Content-Type": "application/json"}), json.dumps(obj).encode("utf-8")


def ok_xml(text, status=200, headers=None):
    return status, dict(headers or {}, **{"Content-Type": "text/xml"}), text.encode("utf-8")


class FakeDevice:
    def __init__(self, handler):
        self.handler = handler
        self.requests = []
        self._lock = threading.Lock()
        outer = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, *a):
                pass

            def _do(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n).decode("utf-8", "replace") if n else ""
                with outer._lock:
                    outer.requests.append({"method": self.command, "path": self.path, "body": body})
                status, heads, data = outer.handler(self.command, self.path, {k.lower(): v for k, v in self.headers.items()}, body)
                self.send_response(status)
                for k, v in heads.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = _do

        self._srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = "http://127.0.0.1:%d" % self._srv.server_address[1]
        self._thread = threading.Thread(target=self._srv.serve_forever, daemon=True)
        self._thread.start()

    def stop(self):
        self._srv.shutdown()
        self._srv.server_close()
        self._thread.join(2)

    @property
    def methods(self):
        return {r["method"] for r in self.requests}
