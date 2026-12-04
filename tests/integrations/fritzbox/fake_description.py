"""Stand-in for the two device descriptions a home router hands out without any account (plain http on 127.0.0.1) and
for the few SOAP calls that answer without a sign-in. Records every request, including whether it carried credentials.
Descriptions follow the AVM documents: tr64desc.xml (TR-064_First_Steps.pdf, section device description; the AVM
extension systemVersion/Display) and igddesc.xml (IGD_v1.pdf)."""
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

NS = "urn:dslforum-org:device-1-0"
TR_SERVICES = ("urn:dslforum-org:service:DeviceInfo:1", "urn:dslforum-org:service:Hosts:1", "urn:dslforum-org:service:WANIPConnection:1")
IGD_SERVICES = ("urn:schemas-upnp-org:service:WANCommonInterfaceConfig:1", "urn:schemas-upnp-org:service:WANIPConnection:1")


def description(model, display, services, ns="urn:schemas-upnp-org:device-1-0"):
    sv = "<systemVersion><HW>226</HW><Major>7</Major><Minor>57</Minor><Patch>0</Patch><Buildnumber>99999</Buildnumber><Display>%s</Display></systemVersion>" % display
    svc = "".join("<service><serviceType>%s</serviceType><controlURL>/x</controlURL></service>" % s for s in services)
    return ('<?xml version="1.0"?><root xmlns="%s">%s<device><deviceType>x</deviceType><modelName>%s</modelName>'
            '<modelNumber>%s</modelNumber><serviceList>%s</serviceList></device></root>' % (ns, sv if display else "", model, model, svc)).encode()


def envelope(service, action, out):
    args = "".join("<%s>%s</%s>" % (k, v, k) for k, v in out.items())
    return ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
            '<s:Body><u:%sResponse xmlns:u="%s">%s</u:%sResponse></s:Body></s:Envelope>' % (action, service, args, action)).encode()


def fault(code):
    return ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><s:Fault><faultcode>s:Client</faultcode>'
            '<faultstring>UPnPError</faultstring><detail><UPnPError xmlns="urn:dslforum-org:control-1-0"><errorCode>%d</errorCode></UPnPError></detail>'
            '</s:Fault></s:Body></s:Envelope>' % code).encode()


class FakeDescriptions:
    def __init__(self, model="HR-1 Sample", display="7.57", tr064=True, igd=True, upnp_status=True):
        self.model, self.display, self.tr064, self.igd, self.upnp_status = model, display, tr064, igd, upnp_status
        self.requests = []
        self.sent, self.received = 4_000_000_000, 123_456
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                outer._handle(self, "GET", b"")

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                outer._handle(self, "POST", self.rfile.read(n))

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.url = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def _send(self, h, status, body, ctype="text/xml; charset=utf-8"):
        h.send_response(status)
        h.send_header("Content-Type", ctype)
        h.send_header("Content-Length", str(len(body)))
        h.end_headers()
        h.wfile.write(body)

    def _handle(self, h, method, raw):
        action = (h.headers.get("SOAPACTION") or "").strip('"').partition("#")[2]
        self.requests.append({"method": method, "path": h.path, "action": action,
                              "credentials": bool(h.headers.get("Authorization") or "@" in h.path)})
        if method == "GET" and h.path == "/tr64desc.xml" and self.tr064:
            return self._send(h, 200, description(self.model, self.display, TR_SERVICES, NS))
        if method == "GET" and h.path == "/igddesc.xml" and self.igd:
            return self._send(h, 200, description(self.model, self.display, IGD_SERVICES))
        service = (h.headers.get("SOAPACTION") or "").strip('"').partition("#")[0]
        if method == "POST" and h.path == "/upnp/control/deviceinfo" and action == "GetSecurityPort" and self.tr064:
            return self._send(h, 200, envelope(service, action, {"NewSecurityPort": "49443"}))
        if method == "POST" and h.path == "/igdupnp/control/WANCommonIFC1" and self.igd:
            if not self.upnp_status:
                return self._send(h, 500, fault(401))
            out = {"GetCommonLinkProperties": {"NewWANAccessType": "Ethernet", "NewLayer1UpstreamMaxBitRate": "50000000",
                                               "NewLayer1DownstreamMaxBitRate": "250000000", "NewPhysicalLinkStatus": "Up"},
                   "GetTotalBytesSent": {"NewTotalBytesSent": str(self.sent)},
                   "GetTotalBytesReceived": {"NewTotalBytesReceived": str(self.received)}}.get(action)
            if out:
                return self._send(h, 200, envelope(service, action, out))
        return self._send(h, 404, b"")

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(2)
