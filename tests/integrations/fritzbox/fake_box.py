"""A local fake of the home router's TR-064 interface (plain http on 127.0.0.1): digest authentication on every SOAP
call (challenge, nonce reuse, a stale nonce once on request, wrong password refused), the SOAP actions of the sample
home, the two documents behind the list paths, UPnP faults. Records every request (never the password)."""
import hashlib
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import fixtures as fx


def _md5(s):
    return hashlib.md5(s.encode("utf-8")).hexdigest()


class FakeBox:
    def __init__(self):
        self.answers = fx.services()
        self.hosts_xml = fx.hostlist_xml()
        self.mesh_json = fx.mesh_json()
        self.wlan_xml = fx.wlan_list_xml()
        self.desc_xml = fx.tr64desc_xml()      # the box's public description (no sign-in)
        self.wlan_list = True         # the device list action is offered (False: the release has only GetTotalAssociations ...)
        self.assoc = {}               # control path -> [(mac, ip, signal, rate, guest)] answered by the per-client actions
        self.mode = "ok"              # ok | tr064_off | http
        self.faults = {}              # (path, action) -> UPnP error code answered as HTTP 500 (403: a plain HTTP 403)
        self.retry_after = None       # value of a Retry-After header sent with every 503 (None: the box sends none)
        self.delay = {}               # (path, action) or "*" -> seconds the box takes to answer (a slow box under load)
        self.sid_expired = False      # the session behind the list paths ended: the documents are answered with HTTP 403
        self.busy_next = 0            # the next N authenticated calls (SOAP or list document) are answered with HTTP 503
        self.portmaps = {}            # control path -> [answer dict of GetGenericPortMappingEntry] (XF7; absent: not answered)
        self.requests = []            # dicts: method, path, action, auth (scheme or ""), headers, body
        self.bad_attempts = 0
        self.good_calls = 0
        self.stale_next = False       # the next authenticated call is answered with a fresh challenge (stale nonce)
        self.nonces = set()
        self.last_nc = {}
        self._n = 0
        self._lock = threading.Lock()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                outer._handle(self, "GET", b"")

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                outer._handle(self, "POST", self.rfile.read(n))

            def do_PUT(self):
                outer._handle(self, "PUT", b"")

            do_DELETE = do_PATCH = do_PUT

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.url = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def _send(self, h, status, body, ctype="text/xml; charset=utf-8", extra=None):
        data = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        h.send_response(status)
        h.send_header("Content-Type", ctype)
        h.send_header("Content-Length", str(len(data)))
        for k, v in (extra or {}).items():
            h.send_header(k, v)
        h.end_headers()
        h.wfile.write(data)

    def _busy_head(self):
        return {"Retry-After": str(self.retry_after)} if self.retry_after is not None else {}

    def _challenge(self, h, stale=False):
        with self._lock:
            self._n += 1
            nonce = "%032x" % (0xC0FFEE00 + self._n)
            self.nonces.add(nonce)
        value = 'Digest realm="%s", nonce="%s", algorithm=MD5, qop="auth"%s' % (fx.REALM, nonce, ", stale=true" if stale else "")
        self._send(h, 401, b"", extra={"WWW-Authenticate": value})

    def _auth_ok(self, h, method) -> bool:
        head = h.headers.get("Authorization") or ""
        if not head.startswith("Digest "):
            return False
        f = {k.lower(): (q or v) for k, q, v in re.findall(r'(\w+)=(?:"([^"]*)"|([^\s,]+))', head)}
        if f.get("nonce") not in self.nonces or f.get("realm") != fx.REALM or f.get("qop") != "auth" or f.get("algorithm") != "MD5":
            return False
        nc = int(f.get("nc", "0"), 16)
        if nc <= self.last_nc.get(f["nonce"], 0):
            return False                                       # a replayed counter
        self.last_nc[f["nonce"]] = nc
        ha1 = _md5("%s:%s:%s" % (fx.USER, fx.REALM, fx.PASSWORD))
        ha2 = _md5("%s:%s" % (method, f.get("uri")))
        want = _md5("%s:%s:%s:%s:auth:%s" % (ha1, f["nonce"], f["nc"], f.get("cnonce"), ha2))
        return f.get("username") == fx.USER and f.get("uri") == h.path and f.get("response") == want

    def _handle(self, h, method, raw):
        action = (h.headers.get("SOAPACTION") or "").strip('"').partition("#")[2]
        auth = h.headers.get("Authorization") or ""
        rec = {"method": method, "path": h.path, "action": action, "auth": auth.split(" ", 1)[0], "body": raw,
               "headers": {k: v for k, v in h.headers.items() if k.lower() != "authorization"}}
        with self._lock:
            self.requests.append(rec)
        if self.mode == "http":
            return self._send(h, 500, b"<html>error</html>", "text/html")
        if method == "GET" and (h.path.startswith("/hostlist.lua?sid=") or h.path.startswith("/meshlist.lua?sid=")
                                or h.path.startswith("/wlandevicelist.lua?sid=")):
            if self.busy_next > 0:
                self.busy_next -= 1
                return self._send(h, 503, b"", extra=self._busy_head())
            if self.sid_expired or h.path.split("sid=")[1] != fx.SID:
                return self._send(h, 403, b"")
            if h.path.startswith("/wlandevicelist.lua"):
                return self._send(h, 200, self.wlan_xml)
            if h.path.startswith("/hostlist.lua"):
                return self._send(h, 200, self.hosts_xml)
            return self._send(h, 200, self.mesh_json, "application/json")
        if method == "GET" and h.path == "/tr64desc.xml":
            return self._send(h, 200, self.desc_xml)
        if method != "POST" or not h.path.startswith("/upnp/control/"):
            return self._send(h, 405, b"")
        if self.mode == "tr064_off":
            return self._send(h, 404, b"")
        if not auth:
            return self._challenge(h)
        if self.stale_next:
            self.stale_next = False
            self.nonces.clear()
            return self._challenge(h, stale=True)
        if not self._auth_ok(h, method):
            self.bad_attempts += 1
            return self._challenge(h)
        if self.busy_next > 0:
            self.busy_next -= 1
            return self._send(h, 503, b"", extra=self._busy_head())
        service = (h.headers.get("SOAPACTION") or "").strip('"').partition("#")[0]
        key = (h.path, action)
        slow = self.delay.get(key, self.delay.get("*", 0))
        if slow:
            time.sleep(slow)
        if key in self.faults:
            if self.faults[key] == 403:
                return self._send(h, 403, b"")
            return self._send(h, 500, fx.fault(self.faults[key]))
        self.good_calls += 1
        if key == ("/upnp/control/hosts", "X_AVM-DE_GetHostListPath"):
            return self._send(h, 200, fx.envelope(service, action, {"NewX_AVM-DE_HostListPath": "/hostlist.lua?sid=%s" % fx.SID}))
        if key == ("/upnp/control/hosts", "X_AVM-DE_GetMeshListPath"):
            return self._send(h, 200, fx.envelope(service, action, {"NewX_AVM-DE_MeshListPath": "/meshlist.lua?sid=%s" % fx.SID}))
        if action == "X_AVM-DE_GetWLANDeviceListPath" and h.path.startswith("/upnp/control/wlanconfig"):
            if not self.wlan_list:
                return self._send(h, 500, fx.fault(401, "Invalid Action"))
            return self._send(h, 200, fx.envelope(service, action, {"NewX_AVM-DE_WLANDeviceListPath": "/wlandevicelist.lua?sid=%s" % fx.SID}))
        if action == "GetTotalAssociations" and h.path in self.assoc:
            return self._send(h, 200, fx.envelope(service, action, {"NewTotalAssociations": len(self.assoc[h.path])}))
        if action == "GetGenericAssociatedDeviceInfo" and h.path in self.assoc:
            i = int(re.search(rb"<NewAssociatedDeviceIndex>(\d+)<", raw).group(1))
            if i >= len(self.assoc[h.path]):
                return self._send(h, 500, fx.fault(714, "NoSuchEntryInArray"))
            m, ip, sig, rate, guest = self.assoc[h.path][i]
            return self._send(h, 200, fx.envelope(service, action, {
                "NewAssociatedDeviceMACAddress": m, "NewAssociatedDeviceIPAddress": ip, "NewAssociatedDeviceAuthState": "1",
                "NewX_AVM-DE_Speed": rate, "NewX_AVM-DE_SignalStrength": sig, "NewX_AVM-DE_ChannelWidth": "0"}))
        if h.path in self.portmaps and action == "GetPortMappingNumberOfEntries":
            return self._send(h, 200, fx.envelope(service, action, {"NewPortMappingNumberOfEntries": len(self.portmaps[h.path])}))
        if h.path in self.portmaps and action == "GetGenericPortMappingEntry":
            i = int(re.search(rb"<NewPortMappingIndex>(\d+)<", raw).group(1))
            if i >= len(self.portmaps[h.path]):
                return self._send(h, 500, fx.fault(713, "SpecifiedArrayIndexInvalid"))
            return self._send(h, 200, fx.envelope(service, action, self.portmaps[h.path][i]))
        if key in self.answers:
            return self._send(h, 200, fx.envelope(service, action, self.answers[key]))
        return self._send(h, 500, fx.fault(401, "Invalid Action"))

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(2)
