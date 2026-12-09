"""Anonymous half of the FRITZ!Box family: what a box tells without any account (nothing is ever signed in here).

Two uses, one allow-list (``ALLOW``, checked below the adapter by the transport):

* ``probe()`` / ``assistant_probe()`` - the setup assistant's look at a box the scan already recognised: ``GET /tr64desc.xml`` and
  ``GET /igddesc.xml`` (port 49000, the two device descriptions every box hands out), from which come the model, the
  FRITZ!OS version (``systemVersion/Display``), whether the TR-064 services are listed (on/off) and whether the UPnP
  gateway services are; plus the one SOAP call ``DeviceInfo:GetSecurityPort`` that answers without a sign-in. Never a
  sign-in attempt: no credential exists in this module, a 401 simply means "off".
  The scanner only asks addresses it recognised as such a box (``allowed_target``), each box at most once per scan
  (``ProbeLedger``).
* ``IgdReader`` helpers - "stage 0", the reading without an account: UPnP gateway ``WANCommonIFC1`` with
  ``GetCommonLinkProperties``, ``GetTotalBytesSent`` and ``GetTotalBytesReceived`` - only when the box was told to
  transmit status information over UPnP. A separate, plainly named kind of reading (see ``READING``). The external
  address (``GetExternalIPAddress``) is not in the list and is never asked.

Documents (field names checked against the AVM descriptions): the TR-064 device description ``tr64desc.xml``
(``TR-064_First_Steps.pdf`` §4: ``<device><modelName>``, ``<modelNumber>``, ``<serviceList>`` with ``<serviceType>``;
the AVM extension ``<systemVersion><Display>`` carries the FRITZ!OS version as the box shows it, ``HW``/``Major``/``Minor``/
``Patch``/``Buildnumber`` the parts); the UPnP gateway description ``igddesc.xml`` (``IGD_v1.pdf``) lists
``urn:schemas-upnp-org:service:WANCommonInterfaceConfig:1`` among its services; the IGD actions are in the same PDF.

Product names are used only to identify compatible products; no affiliation or endorsement.
"""
import ipaddress
import re
import xml.etree.ElementTree as ET

from ..transport import Forbidden, Transport, TransportError, read_allowlist
from . import model

PORT = 49000
READING = "upnp-no-account"                 # the plainly named kind of reading of stage 0
DEVICEINFO = ("/upnp/control/deviceinfo", "urn:dslforum-org:service:DeviceInfo:1")
WANCOMMON = ("/igdupnp/control/WANCommonIFC1", "urn:schemas-upnp-org:service:WANCommonInterfaceConfig:1")
CALLS = {                                   # service -> the Get actions that may be called (no arguments)
    DEVICEINFO: ("GetSecurityPort",),
    WANCOMMON: ("GetCommonLinkProperties", "GetTotalBytesSent", "GetTotalBytesReceived"),
}
DESCRIPTIONS = ("/tr64desc.xml", "/igddesc.xml")
ALLOW = read_allowlist(
    tuple(re.escape(p) for p in DESCRIPTIONS),
    soap=[(re.escape(path), {(stype, action): {} for action in actions}) for (path, stype), actions in CALLS.items()])
TR064_MARK = "urn:dslforum-org:service:"
IGD_WAN_MARK = "urn:schemas-upnp-org:service:WANCommonInterfaceConfig:1"
COUNTER_WRAP = 1 << 32                      # the 32 bit counters of the box wrap (and restart on a new dial-in)


def allowed_target(ip) -> bool:
    """Only a private (or link-local) IPv4/IPv6 address of the own network is ever asked."""
    try:
        a = ipaddress.ip_address(str(ip))
    except ValueError:
        return False
    return (a.is_private or a.is_link_local) and not a.is_loopback and not a.is_multicast and not a.is_unspecified


def _local(tag) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _text_of(root, name):
    for el in root.iter():
        if _local(el.tag) == name and not len(el):
            return model.text(el.text, 48)
    return None


def parse_description(data) -> dict:
    """``{"model", "os", "services": [type, ...]}`` of one device description; None when it is not one."""
    root = model._xml_root(data)
    if root is None or _local(root.tag) != "root":
        return None
    services = []
    for el in root.iter():
        if _local(el.tag) == "serviceType" and el.text and len(services) < 200:
            services.append(el.text.strip()[:96])
    system = next((el for el in root.iter() if _local(el.tag) == "systemVersion"), None)
    shown = None
    if system is not None:
        shown = next((model.text(c.text, 24) for c in system if _local(c.tag) == "Display" and not len(c)), None)
    return {"model": _text_of(root, "modelName"), "number": _text_of(root, "modelNumber"),
            "os": shown, "services": services}


def _os_label(value):
    """``154.07.57`` or ``7.57`` as the version the box shows."""
    return model.fritzos_version(value) if value else None


def parse_security_port(out) -> dict:
    """``{"port": int, "tls": bool}`` of a ``GetSecurityPort`` answer, None when it is not usable."""
    if not isinstance(out, dict) or "_fault" in out:
        return None
    port = model.num(out.get("NewSecurityPort"))
    return {"port": int(port)} if isinstance(port, (int, float)) and 0 < port < 65536 else None


def _reach_of(detail) -> str:
    """``closed`` (the port refused: the interface is off, or this host is outside the box's home network), ``silent``
    (no answer at all: a firewall or another network in between) or ``unreachable``."""
    d = str(detail or "").lower()
    if "refused" in d or "reset" in d:
        return "closed"
    if "timeout" in d:
        return "silent"
    return "unreachable"


SILENT_REASONS = {"closed": "setup.reason.probe_closed", "silent": "setup.reason.probe_silent",
                  "no_description": "setup.reason.probe_no_description"}
MESH_WORDS = ("repeater", "powerline")         # a mesh device of the family: the main box's mesh list already holds it


def _short(ip) -> str:
    return "http://[%s]:%d" % (ip, PORT) if ":" in str(ip) else "http://%s:%d" % (ip, PORT)


def probe(ip, timeout: float = 4.0) -> dict:
    """Blocking: what the box at ``ip`` says without an account. Keys: ``model``, ``os`` (FRITZ!OS as shown, or None),
    ``tr064`` (True/False: the box lists its TR-064 services), ``igd`` (True/False: the UPnP gateway services are
    listed), ``wan_status`` (True: the gateway's WAN services answer, i.e. status over UPnP is on), ``security_port``
    (int or None). Raises nothing for a box that does not answer: ``{"seen": False}``."""
    out = {"seen": False, "model": None, "os": None, "tr064": False, "igd": False, "security_port": None}
    if not allowed_target(ip):
        return out
    t = Transport(_short(ip), ALLOW, timeout=timeout)
    docs, reach = {}, None
    for path in DESCRIPTIONS:
        try:
            status, _, data = t.request("GET", path, headers={"Accept": "text/xml, application/xml"})
        except Forbidden:
            continue
        except TransportError as exc:
            reach = reach or _reach_of(exc.detail)
            continue
        parsed = parse_description(data) if status == 200 else None
        if parsed:
            docs[path] = parsed
        else:
            reach = reach or "no_description"
    tr, igd = docs.get("/tr64desc.xml"), docs.get("/igddesc.xml")
    if not tr and not igd:
        out["reach"] = reach or "no_description"       # why the box said nothing (the assistant tells what to check)
        return out
    out["seen"] = True
    both = [d for d in (tr, igd) if d]
    out["model"] = next((d["model"] for d in both if d["model"]), None)
    out["os"] = next((_os_label(d["os"]) for d in both if d["os"]), None)
    out["tr064"] = bool(tr) and any(s.startswith(TR064_MARK) for s in tr["services"])
    out["igd"] = bool(igd) and any(s == IGD_WAN_MARK for s in igd["services"])
    if out["tr064"]:
        try:
            status, _, data = t.request("POST", DEVICEINFO[0], {"service": DEVICEINFO[1], "action": "GetSecurityPort", "args": {}})
            if status == 200:
                out["security_port"] = (parse_security_port(model.parse_soap(data)) or {}).get("port")
        except (Forbidden, TransportError):
            pass
    if out["igd"]:
        try:
            status, _, data = t.request("POST", WANCOMMON[0], {"service": WANCOMMON[1], "action": "GetCommonLinkProperties", "args": {}})
            parsed = model.parse_soap(data) if status in (200, 500) else None
            out["upnp_status"] = bool(parsed) and "_fault" not in parsed        # status information over UPnP is on
        except (Forbidden, TransportError):
            out["upnp_status"] = False
    return out


SAMPLE = {"seen": True, "model": "Sample Home Router HR-1", "os": "7.57", "tr064": True, "igd": True, "security_port": 49443,
          "upnp_status": True}                  # the sample home router of the demo network (no network traffic in the demo)


def is_mesh_device(model_name) -> bool:
    m = str(model_name or "").lower()
    return any(w in m for w in MESH_WORDS)


def reasons_of(res) -> list:
    """The assistant's lines for one probe result (translation keys ``setup.reason.probe_*``): what the box said, and what
    is missing with the place to switch it on. A box that stayed silent gets one line why (port closed, no answer)."""
    if not res:
        return []
    if not res.get("seen"):
        key = SILENT_REASONS.get(res.get("reach"))
        return [{"key": key, "params": {}}] if key else []
    out = []
    if res.get("model") and res.get("os"):
        out.append({"key": "setup.reason.probe_box", "params": {"model": res["model"], "os": res["os"]}})
    elif res.get("model"):
        out.append({"key": "setup.reason.probe_box_model", "params": {"model": res["model"]}})
    if is_mesh_device(res.get("model")):
        out.append({"key": "setup.reason.probe_mesh_device", "params": {}})
    out.append({"key": "setup.reason.probe_remote_on" if res.get("tr064") else "setup.reason.probe_remote_off", "params": {}})
    if res.get("upnp_status"):
        out.append({"key": "setup.reason.probe_upnp", "params": {}})
    elif res.get("igd"):
        out.append({"key": "setup.reason.probe_upnp_off", "params": {}})
    if res.get("security_port"):
        out.append({"key": "setup.reason.probe_tls", "params": {"port": res["security_port"]}})
    return out


def assistant_probe(ip, demo: bool = False) -> dict:
    """The setup assistant's hook (manifest ``probe``): ``{"seen", "reasons", "facts"}`` for the box at ``ip``."""
    res = dict(SAMPLE) if demo else probe(ip)
    facts = {k: res.get(k) for k in ("model", "os", "tr064", "upnp_status", "reach") if res.get(k) is not None}
    if res.get("seen") and is_mesh_device(res.get("model")):
        facts["role"] = "mesh_device"
    return {"seen": bool(res.get("seen")), "reasons": reasons_of(res), "facts": facts}


# ---------------------------------------------------------------------------- stage 0: counters without an account
def read_igd(transport) -> dict:
    """Blocking: link properties and byte counters of the gateway; ``{}`` when the box does not offer them (status over
    UPnP is off, or no gateway). Nothing else is asked, in particular not the external address."""
    out = {}
    for action, keys in (("GetCommonLinkProperties", {"NewLayer1UpstreamMaxBitRate": "up_bps", "NewLayer1DownstreamMaxBitRate": "down_bps",
                                                      "NewPhysicalLinkStatus": "link", "NewWANAccessType": "access"}),
                         ("GetTotalBytesSent", {"NewTotalBytesSent": "sent"}),
                         ("GetTotalBytesReceived", {"NewTotalBytesReceived": "received"})):
        status, _, data = transport.request("POST", WANCOMMON[0], {"service": WANCOMMON[1], "action": action, "args": {}})
        if status == 503:
            raise TransportError("integration.err.protocol", "busy")
        parsed = model.parse_soap(data) if status in (200, 500) else None
        if not parsed or "_fault" in parsed:
            continue
        for src, dst in keys.items():
            val = parsed.get(src)
            out[dst] = (model.text(val, 24) if dst in ("link", "access") else model.num(val))
    if "link" in out and isinstance(out["link"], str):
        out["link"] = out["link"].lower()
    return {k: v for k, v in out.items() if v is not None}


def counter_delta(prev, now) -> int:
    """Bytes between two readings of a 32 bit counter (a wrap counts once; a reset that goes backwards by more than a
    half range is a new dial-in and counts as nothing)."""
    if not isinstance(prev, (int, float)) or not isinstance(now, (int, float)):
        return 0
    d = now - prev
    if d >= 0:
        return int(d)
    return int(d + COUNTER_WRAP) if prev > COUNTER_WRAP / 2 and now < COUNTER_WRAP / 2 else 0
