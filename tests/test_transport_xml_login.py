"""The XML sign-in option of the read allow-list: exactly one POST, three fixed fields, a document built by the transport."""
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from lanloom.integrations import transport

FIELDS = ("Username", "Password", "password_type")
LOGIN = "/api/user/login"
GOOD = {"Username": "admin", "Password": "pw", "password_type": "4"}


class _Handler(BaseHTTPRequestHandler):
    seen = []

    def log_message(self, *a):
        pass

    def _reply(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        _Handler.seen.append((self.command, self.path, self.headers.get("Content-Type"), body))
        out = b"<response>OK</response>"
        self.send_response(200)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    do_GET = do_POST = do_PUT = do_DELETE = _reply


@pytest.fixture()
def server():
    _Handler.seen = []
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield "http://127.0.0.1:%d" % srv.server_address[1]
    srv.shutdown()
    srv.server_close()
    t.join(2)


def allow():
    return transport.read_allowlist([r"/api/x"], xml_login=(LOGIN, FIELDS))


def test_only_the_exact_login_is_allowed():
    a = allow()
    assert a.check("POST", LOGIN, dict(GOOD)).xml is True
    for method, path, body in (("POST", LOGIN, {"Username": "a", "Password": "b"}),                                  # a field missing
                               ("POST", LOGIN, dict(GOOD, extra="x")),                                               # an extra field
                               ("POST", LOGIN, dict(GOOD, password_type="3")),                                       # another scheme
                               ("POST", LOGIN, dict(GOOD, password_type=4)),
                               ("POST", LOGIN, dict(GOOD, Username=None)),
                               ("POST", LOGIN, dict(GOOD, Password="a\x00b")),                                       # no control characters
                               ("POST", LOGIN, "<request/>"),                                                        # never a ready-made document
                               ("POST", LOGIN, None),
                               ("POST", "/api/sms/send-sms", dict(GOOD)), ("POST", LOGIN + "/x", dict(GOOD)),
                               ("POST", "/api/x", dict(GOOD)), ("PUT", LOGIN, dict(GOOD)), ("GET", LOGIN, None),
                               ("DELETE", LOGIN, None), ("POST", "/api/sms/sms-list", {"PageIndex": "1"})):
        with pytest.raises(transport.Forbidden):
            a.check(method, path, body)


def test_the_list_only_takes_the_three_fixed_fields():
    for fields in (("Username", "Password"), FIELDS + ("extra",), ("username", "password", "password_type"), ()):
        with pytest.raises(ValueError):
            transport.read_allowlist([], xml_login=(LOGIN, fields))
    with pytest.raises(ValueError):                      # an xml rule is always a sign-in
        transport.Rule("POST", LOGIN, fields=FIELDS, xml=True)
    with pytest.raises(ValueError):
        transport.Rule("PUT", LOGIN, fields=FIELDS, login=True, xml=True)


def test_the_body_is_built_by_the_transport_and_values_are_escaped(server):
    t = transport.Transport(server, allow())
    status, _, data = t.request("POST", LOGIN, {"Username": "a<b>&c", "Password": "x]]></request><y>'\"", "password_type": "4"})
    assert status == 200 and data == b"<response>OK</response>"
    method, path, ctype, body = _Handler.seen[0]
    assert (method, path) == ("POST", LOGIN) and ctype.startswith("text/xml")
    assert body == (b'<?xml version="1.0" encoding="UTF-8"?><request><Username>a&lt;b&gt;&amp;c</Username>'
                    b'<Password>x]]&gt;&lt;/request&gt;&lt;y&gt;\'"</Password><password_type>4</password_type></request>')
    import xml.etree.ElementTree as ET
    root = ET.fromstring(body)
    assert [c.tag for c in root] == list(FIELDS) and root.find("Password").text == "x]]></request><y>'\""


def test_a_refused_request_sends_nothing(server):
    t = transport.Transport(server, allow())
    for method, path, body in (("POST", LOGIN, dict(GOOD, extra="1")), ("POST", "/api/sms/send-sms", dict(GOOD)), ("PUT", LOGIN, dict(GOOD))):
        with pytest.raises(transport.Forbidden):
            t.request(method, path, body)
    assert t.refused == 3 and t.sent == 0 and _Handler.seen == []
    assert t.request("GET", "/api/x")[0] == 200
    assert [s[:2] for s in _Handler.seen] == [("GET", "/api/x")]
