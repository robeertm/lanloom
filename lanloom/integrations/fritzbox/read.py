"""Read half of the FRITZ!Box family: reads the box through TR-064 and its mesh topology, never writes.

Every request goes through ``transport.Transport`` with a *read* allow-list (see ``ALLOW``):

* ``POST`` to the control path of one service with a SOAP call that is a row of a fixed table of ``Get`` actions
  (device info, LAN settings, internet connection state, whether a new firmware is offered, the two actions that hand
  out the path of the host list and of the mesh list). The transport builds the envelope from the checked row; the adapter never hands over XML, and a
  call that is not in the table (a ``Set``, ``Add``, ``Delete``, ``Reboot``, ``Reconnect`` ...) is refused before a byte is sent;
* ``GET`` of the two documents those actions point to (the host list as XML, the mesh topology as JSON), whose path
  must match one exact pattern.

The box asks for HTTP digest authentication on the SOAP calls. The transport answers the challenge (and reuses it),
the user name and password stay in this object and are handed over through a callable. A refused sign-in pauses all
further attempts for 15 minutes: the box delays logins after wrong passwords, so a wrong password must never be
retried in a loop. Sign-ins answered from a fresh challenge are capped per hour as well.

The box has no read-only user. The full picture needs the right *FRITZ!Box settings*; the host list, the mesh and the
wireless data need only the right for apps (or phone) - so every action is read on its own: an action the account may not
call (UPnP error 606 or HTTP 403) leaves its *area* out and is remembered (``denied_areas``), the others still show. Only
the host list is a must. The areas: ``device`` (model, firmware, uptime), ``lan`` (home network, DHCP, the box's address),
``wan`` (state of the internet connection), ``mesh`` (the repeater tree). Without the device information the model and
firmware come from the mesh list (the mesh master). A status ``source.family.limited`` (running, with the missing areas
as parameter) shows the state; ``account_scope()`` reports ``partial`` or ``full`` from what the polls saw (nothing is
tried extra), ``unknown`` before the first poll.

The box slows down when it is asked too much: HTTP 503 is the brake of the box, not a failed sign-in. Every request is
paused for 1, then 5, then 15 minutes (the pause grows with every 503 in a row and starts over after an answer; a longer
``Retry-After`` of the box wins, up to an hour) and never
counts as a refused sign-in. An answer that is not usable (UPnP error 714 entry missing, 820 internal error, a second
factor asked for: 866 to 868) leaves the area out and goes on; nothing is aborted for it.

Wireless (XF3): the four ``WLANConfiguration`` services are read one by one (``GetInfo``: name, channel, standard, address of the
radio; ``X_AVM-DE_GetWLANExtInfo``: access point type normal or guest, client isolation, timed guest access) and the band of an
index is always read from the box (``X_AVM-DE_FrequencyBand``), never taken from its number. The wireless clients come from one
document (``X_AVM-DE_GetWLANDeviceListPath``: signal, rate, channel, guest flag); an older release without that action is read
client by client (``GetTotalAssociations`` and ``GetGenericAssociatedDeviceInfo``, at most 64 per reading). The keys of the
wireless networks (``GetSecurityKeys``) are never asked: no call and no path of the table can hand out a password.

The internet line (XF4, area ``internet``, read every five minutes with the rest): how the box is connected (``GetCommonLinkProperties``,
``X_AVM-DE_GetAddonInfos`` where the release has it), for a DSL line the sync rates, noise margin, attenuation, error and retrain counters,
for an optical line the levels with their thresholds and the resyncs (the extra GPON details only when the fibre mode says GPON), the
throughput (``X_AVM-DE_GetOnlineMonitor``, sync group 0; without it the byte counters, whose 32 bits overflow and which restart at
0 with every new connection) and the IPv6 state. Every action is read on its own; one the account may not call (or the release does not
offer) leaves out only its part. The external address, the serial numbers and the PON and ONU ids of those replies are never read into
anything that is kept. The optical service has no fixed control path in the paper: it is taken from the box's own description (``/tr64desc.xml``,
a public document), checked against one pattern.

An account made only for Lanloom is the rule; what keeps Lanloom from changing anything is its own side: the allow-list above.

Cadence: hosts and mesh every 60 s (the "light" poll), everything else every 5 minutes. Events:

* ``{"type": "topology", "source": "controller", ...}`` - same shape as the generic controller source, so the topology
  resolver merges it with manual links, LLDP and address tables;
* ``{"type": "config", "source": "family", "family": "fritzbox", "state": <neutral model v2>, ...}`` - what the inventory
  shows (read only).

Product names are used only to identify compatible products; no affiliation or endorsement.
"""
import asyncio
import hashlib
import json
import re
import threading
import time

from . import CAPABILITIES, anon, model
from . import capture as boxcapture
from .. import capabilities
from ..credentials import Secret
from ..transport import Forbidden, Transport, TransportError, read_allowlist
from ...sources._common import SourceError, StatusTracker, emit_event, now, run_with_backoff, short_test

MODULE = "family"
SOURCE = "family"
URL_RE = re.compile(r"\A(https?)://([A-Za-z0-9.-]{1,253}|\[[0-9A-Fa-f:.]{2,45}\])(?::(\d{1,5}))?/?\Z", re.I)
USER_RE = re.compile(r"\A[^\x00-\x1f\"\\]{1,64}\Z")
DEFAULT_PORTS = {"http": 49000, "https": 49443}
LIGHT_S = 60.0
FULL_S = 300.0
CAPTURE_TEST_KEYS = {"no_right": "source.family.capture_no_right", "login_failed": "source.family.capture_login_failed",
                     "blocked": "source.family.capture_blocked", "unreachable": "source.family.capture_unreachable",
                     "not_offered": "source.family.capture_not_offered"}      # what the connection test says when the recording cannot start
CAPTURE_FIRST_S = 2.0                       # the first hand-over comes soon, and the next ones while the recording is still starting:
CAPTURE_QUICK = 12                          # the reason (right missing, sign-in refused) shows within seconds, not after a quarter minute
CAPTURE_EVERY_S = 15.0                      # the recording hands its sums to the data paths this often
LOGINS_PER_HOUR = 60
PAUSE_AFTER_REFUSAL_S = 900.0
RETRY_AFTER_MAX_S = 3600.0                  # a Retry-After of the box is followed up to this long
BRAKE_STEPS_S = (60.0, 300.0, 900.0)        # pause after the 1st, 2nd, 3rd and every further 503 in a row
AREAS = ("device", "lan", "wan", "mesh", "wlan", "guest", "internet", "forwards")   # areas an account may be denied (the host list is a must)
WLAN_CLIENTS_MAX = 64                       # clients read one by one when the release has no device list document
FORWARDS_MAX = 64                           # port forwardings read per box (index 0..63)
WLAN_LIST_MAX = 256                         # clients taken from the device list document

# TR-064 services: control path and service type (the box's own description lists the same pairs)
HOSTS = ("/upnp/control/hosts", "urn:dslforum-org:service:Hosts:1")
DEVICEINFO = ("/upnp/control/deviceinfo", "urn:dslforum-org:service:DeviceInfo:1")
LAN = ("/upnp/control/lanhostconfigmgm", "urn:dslforum-org:service:LANHostConfigManagement:1")
LANIF = ("/upnp/control/lanethernetifcfg", "urn:dslforum-org:service:LANEthernetInterfaceConfig:1")
WANIP = ("/upnp/control/wanipconnection1", "urn:dslforum-org:service:WANIPConnection:1")
WANPPP = ("/upnp/control/wanpppconn1", "urn:dslforum-org:service:WANPPPConnection:1")
# the wireless services: WLANConfiguration:1..4 (which one is which band the box tells: never the number)
WLANS = tuple(("/upnp/control/wlanconfig%d" % n, "urn:dslforum-org:service:WLANConfiguration:%d" % n) for n in (1, 2, 3, 4))
WANCOMMON = ("/upnp/control/wancommonifconfig1", "urn:dslforum-org:service:WANCommonInterfaceConfig:1")
WANDSL = ("/upnp/control/wandslifconfig1", "urn:dslforum-org:service:WANDSLInterfaceConfig:1")
FIBER_STYPE = "urn:dslforum-org:service:X_AVM-DE_WANFiber:1"
FIBER_PATH_RE = r"/upnp/control/[A-Za-z0-9_]{1,48}"      # the optical service's control path is taken from the box's description
FIBER_DEFAULT_PATH = "/upnp/control/wanfiber"
FIBER_ACTIONS = ("GetInfo", "GetInfoGPON", "GetStatistics")
DESC_PATH = "/tr64desc.xml"
DESC_PATH_RE = re.escape(DESC_PATH)
WLAN_ACTIONS = ("GetInfo", "X_AVM-DE_GetWLANExtInfo", "X_AVM-DE_GetWLANDeviceListPath", "GetTotalAssociations")
USERIF = ("/upnp/control/userif", "urn:dslforum-org:service:UserInterface:1")
CALLS = {                                   # service -> the Get actions that may be called (no arguments)
    HOSTS: ("X_AVM-DE_GetHostListPath", "X_AVM-DE_GetMeshListPath"),
    DEVICEINFO: ("GetInfo",),
    LAN: ("GetInfo",),
    LANIF: ("GetInfo",),
    WANIP: ("GetStatusInfo", "GetInfo", "GetPortMappingNumberOfEntries"),
    WANPPP: ("GetStatusInfo", "GetPortMappingNumberOfEntries"),
    WANCOMMON: ("GetCommonLinkProperties", "X_AVM-DE_GetAddonInfos", "GetTotalBytesSent", "GetTotalBytesReceived"),
    WANDSL: ("GetInfo", "GetStatisticsTotal", "X_AVM-DE_GetDSLInfo"),
    USERIF: ("GetInfo",),           # UpgradeAvailable and the offered version only; the download and info addresses are never read
}
CALLS.update({svc: WLAN_ACTIONS for svc in WLANS})
# the one action with an argument (fallback for releases without the device list): the index of the client, 0..63
INDEX_ARG = "NewAssociatedDeviceIndex"


def _index_ok(value) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9]{1,2}", value) is not None and int(value) < WLAN_CLIENTS_MAX


ARG_CALLS = {svc: {"GetGenericAssociatedDeviceInfo": {INDEX_ARG: _index_ok}} for svc in WLANS}
# port forwardings (XF7): the entry of one index, 0..63; reading only, there is no Add or Delete anywhere in the table
FORWARD_INDEX_ARG = "NewPortMappingIndex"
assert WLAN_CLIENTS_MAX == FORWARDS_MAX
ARG_CALLS[WANIP] = {"GetGenericPortMappingEntry": {FORWARD_INDEX_ARG: _index_ok}}
ARG_CALLS[WANPPP] = {"GetGenericPortMappingEntry": {FORWARD_INDEX_ARG: _index_ok}}
# the online monitor: sync group 0 only (the first connection)
ARG_CALLS[WANCOMMON] = {"X_AVM-DE_GetOnlineMonitor": {"NewSyncGroupIndex": lambda v: v == "0"}}
LIST_PATH_RE = r"/(?:[a-z]{1,16}/)?(?:hostlist|meshlist)\.lua\?sid=[0-9a-f]{16}"
# the document that lists the wireless clients (the name of the page is not in the box's own paper: both spellings are taken)
WLAN_LIST_PATH_RE = r"/(?:[a-z]{1,16}/)?(?i:wlan)?(?i:devicelist)\.lua\?sid=[0-9a-f]{16}"


def _soap_rows() -> list:
    rows = []
    for (path, stype), actions in CALLS.items():
        table = {(stype, action): {} for action in actions}
        for action, args in ARG_CALLS.get((path, stype), {}).items():
            table[(stype, action)] = dict(args)
        rows.append((re.escape(path), table))
    rows.append((FIBER_PATH_RE, {(FIBER_STYPE, action): {} for action in FIBER_ACTIONS}))
    return rows


ALLOW = read_allowlist((LIST_PATH_RE + "|" + WLAN_LIST_PATH_RE, DESC_PATH_RE), soap=_soap_rows())

_LOCK = threading.Lock()
_LEDGER = {}                                # key -> ([sign-in times], pause-until)
_BRAKE = {}                                 # key -> [503s in a row, pause-until]
DENIED = object()                           # the account may not call this action
UNUSABLE = object()                         # the box answered, but not with anything usable (714, 820, second factor)
UNUSABLE_FAULTS = (714, 820, 866, 867, 868)


def _secret(value) -> Secret:
    return value if isinstance(value, Secret) else Secret(value)


def _key(host: str, user: str, secret: str) -> str:
    return hashlib.sha256(("%s\0%s\0%s" % (host, user, secret)).encode("utf-8")).hexdigest()


def _reset_for_tests() -> None:
    with _LOCK:
        _LEDGER.clear()
        _BRAKE.clear()


fritzos_version = model.fritzos_version


class FritzboxReader:
    family = "fritzbox"
    name = SOURCE

    def __init__(self, url=None, username=None, password=None, allow_self_signed=False, interval=LIGHT_S,
                 full_interval=FULL_S, timeout=15.0, capture=False):
        m = URL_RE.match(str(url or "").strip())
        if not m:
            raise SourceError("source.family.config", "address missing or invalid")
        scheme = m.group(1).lower()
        port = int(m.group(3)) if m.group(3) else DEFAULT_PORTS[scheme]
        if not 0 < port < 65536:
            raise SourceError("source.family.config", "port invalid")
        self._host = m.group(2)
        if model.link_local(self._host.strip("[]")):
            # every device of the family also answers on 169.254.1.1: that address names no box in particular
            raise SourceError("source.family.link_local", "a link-local address names no box: use its address in the home network")
        self._base = "%s://%s:%d" % (scheme, self._host, port)
        self._user = str(username or "").strip()
        self._secret = _secret(password)
        # stage 0: neither a user nor a password = the reading without an account (UPnP gateway counters only)
        self._upnp_only = not self._user and not self._secret
        if not self._upnp_only and (not self._user or not self._secret):
            raise SourceError("source.family.config", "user name and password are needed")
        if not self._upnp_only and not USER_RE.match(self._user):
            raise SourceError("source.family.config", "user name invalid")
        if self._upnp_only:
            self._base = "%s://%s:%d" % ("http", self._host, anon.PORT if port in (49000, 49443) else port)   # the gateway services are plain http
            self._t = Transport(self._base, anon.ALLOW, timeout=timeout)
        else:
            self._t = Transport(self._base, ALLOW, allow_self_signed=bool(allow_self_signed), timeout=timeout,
                                digest=lambda: (self._user, self._secret.reveal()))
        self._lkey = _key(self._host, self._user, self._secret.reveal())
        self.interval = max(5.0, float(interval))
        self.full_interval = max(self.interval, float(full_interval))
        self._caps = capabilities.validate(CAPABILITIES, self.family)
        self._static = {}                   # info, lan, lan_mac, wans of the last full poll
        self._static_denied = set()         # areas of the last full poll the account may not read
        self._mesh_denied = False
        self._seen = False                  # a poll has finished: the rights are known
        self.unusable_areas = ()            # areas the box answered without anything usable (last poll)
        self._unusable = set()
        self.last_areas = ()
        self._fiber_path = None             # control path of the optical service (from the box's description)
        self._counters = None               # last reading of the byte counters {t, sent, recv, uptime_s}
        # data paths of the whole network: the box's packet capture, only when the administrator ticked it (needs an account)
        self._capture = None
        if capture is True and not self._upnp_only:
            self._capture = boxcapture.Capture(boxcapture.web_base(scheme, self._host, port), self._user, self._secret,
                                               allow_self_signed=bool(allow_self_signed))

    def __repr__(self):
        return "FritzboxReader(%s)" % self._host

    __str__ = __repr__

    # ------------------------------------------------------------------ sign-in bookkeeping
    def _before(self) -> None:
        t = time.time()
        with _LOCK:
            if t < _BRAKE.get(self._lkey, (0, 0.0))[1]:
                raise SourceError("source.family.busy", "the box asked to slow down")
            times, pause = _LEDGER.get(self._lkey, ([], 0.0))
            times = [x for x in times if t - x < 3600]
            _LEDGER[self._lkey] = (times, pause)
            if t < pause or len(times) >= LOGINS_PER_HOUR:
                raise SourceError("source.family.paused", "sign-in paused")

    def _after(self, challenges_before: int, refused: bool) -> None:
        t = time.time()
        with _LOCK:
            times, pause = _LEDGER.get(self._lkey, ([], 0.0))
            times = times + [t] * max(0, self._t.challenges - challenges_before)
            if refused:
                pause = t + PAUSE_AFTER_REFUSAL_S
            _LEDGER[self._lkey] = (times, pause)

    @staticmethod
    def _retry_after(headers) -> float:
        """Seconds the box asked for in a ``Retry-After`` header (whole seconds only; 0 when absent or not a number)."""
        for k, v in headers or ():
            if str(k).lower() == "retry-after":
                try:
                    return max(0.0, min(RETRY_AFTER_MAX_S, float(str(v).strip())))
                except ValueError:
                    return 0.0
        return 0.0

    def _brake(self, headers=None) -> None:
        """The box answered 503: pause (1, 5, 15 min, growing; longer when the box asked for longer), never a refused sign-in."""
        t = time.time()
        with _LOCK:
            n = _BRAKE.get(self._lkey, (0, 0.0))[0] + 1
            wait = max(BRAKE_STEPS_S[min(n, len(BRAKE_STEPS_S)) - 1], self._retry_after(headers))
            _BRAKE[self._lkey] = [n, t + wait]
        raise SourceError("source.family.busy", "the box asked to slow down")

    def _relieve(self) -> None:
        """The box answered: the 503 count starts over (a running pause stays what it is)."""
        with _LOCK:
            row = _BRAKE.get(self._lkey)
            if row and row[0]:
                row[0] = 0

    # ------------------------------------------------------------------ requests
    def _send(self, method: str, path: str, body=None, headers=None):
        try:
            return self._t.request(method, path, body, headers=headers)
        except Forbidden:
            raise SourceError("source.family.refused", "request outside the allow-list") from None
        except TransportError as exc:
            key = "source.family.unreachable" if exc.key.endswith("unreachable") else \
                "source.family.tls" if exc.key.endswith("certificate") else "source.family.protocol"
            raise SourceError(key) from None

    def _soap(self, service: tuple, action: str, args=None):
        """Out arguments of one call (dict); None when the box does not offer it; DENIED when the account may not call it."""
        self._before()
        before = self._t.challenges
        status, heads, data = self._send("POST", service[0], {"service": service[1], "action": action, "args": dict(args or {})})
        refused = status == 401
        self._after(before, refused)
        if status == 503:
            self._brake(heads)
        if refused:
            raise SourceError("source.family.auth_failed", "sign-in refused")
        if status == 403:
            self._relieve()
            return DENIED
        if status in (404, 405):
            return None
        parsed = model.parse_soap(data)
        if parsed is None:
            if 200 <= status < 300 or status == 500:
                raise SourceError("source.family.protocol", "reply is not a SOAP answer")
            raise SourceError("source.family.protocol", "unexpected status %d" % status)
        fault = parsed.get("_fault")
        if fault is not None:
            self._relieve()
            if fault == model.FAULT_NOT_AUTHORIZED:
                return DENIED
            if fault in UNUSABLE_FAULTS:
                return UNUSABLE
            return None                                 # unknown action, action failed: this release does not offer it
        if not 200 <= status < 300:
            raise SourceError("source.family.protocol", "unexpected status %d" % status)
        self._relieve()
        return parsed

    def _document(self, path, accept: str, pattern: str = LIST_PATH_RE):
        """Body of a document whose path a call handed out (checked against the allow-list pattern); None on any problem."""
        if not isinstance(path, str) or not re.fullmatch(pattern, path):
            return None
        status, heads, data = self._send("GET", path, headers={"Accept": accept})
        if status == 503:
            self._brake(heads)
        return data if status == 200 else None

    # ------------------------------------------------------------------ polls
    def _hosts(self):
        out = self._soap(HOSTS, "X_AVM-DE_GetHostListPath")
        if out is DENIED:
            raise SourceError("source.family.forbidden", "the account may not read the host list")
        if out is UNUSABLE:
            raise SourceError("source.family.protocol", "the box could not hand out the host list")
        if out is None:
            raise SourceError("source.family.protocol", "the box offers no host list")
        doc = self._document(out.get("NewX_AVM-DE_HostListPath"), "text/xml, application/xml")
        rows = model.parse_hostlist(doc) if doc else None
        if rows is None:
            raise SourceError("source.family.protocol", "the host list could not be read")
        return rows

    def _mesh(self):
        out = self._soap(HOSTS, "X_AVM-DE_GetMeshListPath")
        self._mesh_denied = out is DENIED
        if out is UNUSABLE:
            self._unusable.add("mesh")
        if not isinstance(out, dict):
            return None                                 # an older release has no mesh list; hosts alone still show
        doc = self._document(out.get("NewX_AVM-DE_MeshListPath"), "application/json")
        try:
            mesh = json.loads(doc.decode("utf-8")) if doc else None
        except (ValueError, UnicodeDecodeError):
            return None
        return mesh if isinstance(mesh, dict) and isinstance(mesh.get("nodes"), list) else None

    def _ask(self, area: str, denied: set, service: tuple, action: str, args=None):
        """One action of the static part: its out arguments, or None (not offered, denied or not usable; the area is noted)."""
        out = self._soap(service, action, args)
        if out is DENIED:
            denied.add(area)
        elif out is UNUSABLE:
            self._unusable.add(area)
        return out if isinstance(out, dict) else None

    def _read_static(self, denied: set) -> dict:
        """Every action on its own: one the account may not call (or the box does not offer) leaves only its area out."""
        raw = {}
        info = self._ask("device", denied, DEVICEINFO, "GetInfo")
        if info is not None:
            raw["info"] = {"model": model.text(info.get("NewModelName"), 48), "firmware": fritzos_version(info.get("NewSoftwareVersion")),
                           "uptime_s": model.num(info.get("NewUpTime"))}
        lan = self._ask("lan", denied, LAN, "GetInfo")
        if lan is not None:
            routers = [x.strip() for x in str(lan.get("NewIPRouters") or "").split(",") if x.strip()]
            raw["lan"] = {"ip": routers[0] if routers else None, "routers": routers[:4], "mask": lan.get("NewSubnetMask"),
                          "dhcp": model.flag(lan.get("NewDHCPServerEnable")), "first": lan.get("NewMinAddress"),
                          "last": lan.get("NewMaxAddress")}
        eth = self._ask("lan", denied, LANIF, "GetInfo")
        if eth is not None:
            raw["lan_mac"] = eth.get("NewMACAddress")
        ui = self._ask("update", denied, USERIF, "GetInfo")
        if ui is not None:                  # no area of its own: without it only the update hint for the box is missing
            upgrade = model.flag(ui.get("NewUpgradeAvailable"))
            if upgrade is not None:
                raw["ui"] = {"update": upgrade, "version": model.fritzos_version(ui.get("NewX_AVM-DE_Version")) if upgrade else None}
        wans = []
        for kind, service in (("ip", WANIP), ("ppp", WANPPP)):
            res = self._ask("wan", denied, service, "GetStatusInfo")
            if res is not None:
                wans.append({"kind": kind, "status": res.get("NewConnectionStatus"), "uptime_s": model.num(res.get("NewUptime")),
                             "error": model.text(res.get("NewLastConnectionError"), 48)})
        raw["wans"] = wans
        forwards = self._read_forwards(denied, [w["kind"] for w in wans if str(w.get("status") or "").lower() not in ("", "unconfigured")])
        if forwards:
            raw["forwards"] = forwards
        internet = self._read_internet(denied, next((w["uptime_s"] for w in wans if w.get("status") == "Connected"), None))
        if internet:
            raw["internet"] = internet
        wlan = self._read_wlan(denied)
        if wlan:
            raw["wlan"] = wlan
        return raw

    def _read_forwards(self, denied: set, kinds: list) -> list:
        """Port forwardings (XF7): per connection of the box the number of entries (when the release tells it), then entry by entry
        until the box says there is none (UPnP 713 reads as "not offered"), at most ``FORWARDS_MAX``. An account that may not call
        it leaves the area ``forwards`` out. Only ``Get`` actions; the external address of a reply is never read."""
        services = [svc for kind, svc in (("ip", WANIP), ("ppp", WANPPP)) if kind in kinds] or [WANIP]
        rows = []
        for svc in services:
            if "forwards" in denied or len(rows) >= FORWARDS_MAX:
                break
            total = self._ask("forwards", denied, svc, "GetPortMappingNumberOfEntries")
            total = model.num((total or {}).get("NewPortMappingNumberOfEntries"))
            if "forwards" in denied or total == 0:
                continue
            for i in range(min(int(total), FORWARDS_MAX) if isinstance(total, (int, float)) and total > 0 else FORWARDS_MAX):
                if len(rows) >= FORWARDS_MAX:
                    break
                one = self._ask("forwards", denied, svc, "GetGenericPortMappingEntry", {FORWARD_INDEX_ARG: str(i)})
                if one is None:
                    break
                row = model.parse_forward(one)
                if row:
                    rows.append(row)
        return rows

    def _fiber_service(self):
        """(control path, service type) of the optical service: from the box's description, the usual path when the description cannot be read."""
        if self._fiber_path is None:
            doc = self._document(DESC_PATH, "text/xml, application/xml", DESC_PATH_RE)
            self._fiber_path = (model.parse_desc_control(doc, FIBER_STYPE) if doc else None) or FIBER_DEFAULT_PATH
            if not re.fullmatch(FIBER_PATH_RE, self._fiber_path):
                self._fiber_path = FIBER_DEFAULT_PATH
        return (self._fiber_path, FIBER_STYPE)

    def _read_internet(self, denied: set, wan_uptime):
        """The internet line (XF4): the kind of access, the line's own figures, the throughput and the IPv6 state; every action on
        its own (one the account may not call leaves out only its part and notes the area ``internet``)."""
        link = model.parse_link(self._ask("internet", denied, WANCOMMON, "GetCommonLinkProperties"),
                                self._ask("internet", denied, WANCOMMON, "X_AVM-DE_GetAddonInfos"))
        out = {}
        access = (link or {}).get("access")
        if link:
            out["link"] = link
        if access == "dsl":
            dsl = model.parse_dsl(self._ask("internet", denied, WANDSL, "GetInfo"), self._ask("internet", denied, WANDSL, "GetStatisticsTotal"),
                                  self._ask("internet", denied, WANDSL, "X_AVM-DE_GetDSLInfo"))
            if dsl:
                out["dsl"] = dsl
        elif access == "fiber":
            svc = self._fiber_service()
            info = self._ask("internet", denied, svc, "GetInfo")
            stats = self._ask("internet", denied, svc, "GetStatistics")
            gpon = self._ask("internet", denied, svc, "GetInfoGPON") if str((info or {}).get("NewFiberMode") or "").upper() == "GPON" else None
            fiber = model.parse_fiber(info, stats, gpon)
            if fiber:
                out["fiber"] = fiber
        flow = model.parse_monitor(self._ask("internet", denied, WANCOMMON, "X_AVM-DE_GetOnlineMonitor", {"NewSyncGroupIndex": "0"}))
        if flow is None:
            flow = self._counter_flow(denied, wan_uptime, link or {})
        if flow:
            out["flow"] = flow
        ipv6 = model.parse_ipv6(self._ask("internet", denied, WANIP, "GetInfo"))
        if ipv6:
            out["ipv6"] = ipv6
        return out

    def _counter_flow(self, denied: set, wan_uptime, link: dict):
        """Throughput from the byte counters when the monitor gives none: two readings five minutes apart, 32 bit overflow and the restart
        at 0 with a new connection handled (see ``model.counter_flow``)."""
        sent = model.num((self._ask("internet", denied, WANCOMMON, "GetTotalBytesSent") or {}).get("NewTotalBytesSent"))
        recv = model.num((self._ask("internet", denied, WANCOMMON, "GetTotalBytesReceived") or {}).get("NewTotalBytesReceived"))
        if not isinstance(sent, (int, float)) or not isinstance(recv, (int, float)):
            return None
        cur = {"t": now(), "sent": sent, "recv": recv, "uptime_s": wan_uptime}
        prev, self._counters = self._counters, cur
        return model.counter_flow(prev, cur, link.get("max_down_bps"), link.get("max_up_bps"))

    def _read_wlan(self, denied: set):
        """The wireless side: every WLANConfiguration service the box offers (one reading of its own and its extended
        information each), then the clients. The account that may read none of it leaves the areas ``wlan`` / ``guest`` out
        and the first refusal ends the round (the other services would be refused the same way)."""
        aps, services = [], []
        for index, svc in enumerate(WLANS, 1):
            if "wlan" in denied:
                break
            info = self._ask("wlan", denied, svc, "GetInfo")
            if info is None:
                continue                                    # this service is not there (a box has two to four)
            ext = None if "guest" in denied else self._ask("guest", denied, svc, "X_AVM-DE_GetWLANExtInfo")
            aps.append(model.wlan_ap(index, info, ext))
            services.append(svc)
        if not aps:
            return None
        return {"aps": aps, "clients": self._wlan_clients(denied, aps, services) or []}

    def _wlan_clients(self, denied: set, aps: list, services: list):
        """Wireless clients: the device list document of the first service (it lists the clients of every access point);
        a release without that action is read client by client (at most ``WLAN_CLIENTS_MAX`` per reading)."""
        out = self._ask("wlan", denied, services[0], "X_AVM-DE_GetWLANDeviceListPath")
        if out is not None:
            doc = self._document(out.get("NewX_AVM-DE_WLANDeviceListPath"), "text/xml, application/xml", WLAN_LIST_PATH_RE)
            return model.parse_wlan_devicelist(doc) if doc else None
        if "wlan" in denied:
            return None
        rows, budget = [], WLAN_CLIENTS_MAX
        for ap, svc in zip(aps, services):
            if budget <= 0 or "wlan" in denied:
                break
            total = model.num((self._ask("wlan", denied, svc, "GetTotalAssociations") or {}).get("NewTotalAssociations"))
            for i in range(min(int(total), budget) if isinstance(total, (int, float)) and total > 0 else 0):
                one = self._ask("wlan", denied, svc, "GetGenericAssociatedDeviceInfo", {INDEX_ARG: str(i)})
                if one is None:
                    break
                budget -= 1
                if str(one.get("NewAssociatedDeviceAuthState") or "1").strip() not in ("0", "false"):
                    row = model.wlan_client(one.get("NewAssociatedDeviceMACAddress"), one.get("NewAssociatedDeviceIPAddress"),
                                            one.get("NewX_AVM-DE_SignalStrength"), one.get("NewX_AVM-DE_Speed"), ap["channel"],
                                            one.get("NewX_AVM-DE_ChannelWidth"), ap["guest"], ap["band"])
                    if row:
                        rows.append(row)
        return rows

    def collect(self, light: bool = False) -> dict:
        """Blocking: every reply this poll could get (keys see ``model``). Call from a thread."""
        self._unusable = set()
        if self._upnp_only:
            raw = {"igd": self._igd(), "denied": []}
            self.last_areas = ("igd",)
            self._seen = True
            return raw
        raw = {"hosts": self._hosts()}
        if light and self._mesh_denied:
            mesh = None                                 # the rights do not change between two polls: asked again on the next full one
        else:
            mesh = self._mesh()
        if mesh is not None:
            raw["mesh"] = mesh
        if not light or not self._static:
            denied = set()
            self._static = self._read_static(denied)
            self._static_denied = denied
        raw.update(self._static)
        if model.ip_str(self._host):
            raw["addr"] = self._host                    # the address Lanloom reads the box at (tells the box from the router it hands out)
        self.last_areas = tuple(sorted(k for k, v in raw.items() if v))
        raw["denied"] = list(self.denied_areas)
        self.unusable_areas = tuple(sorted(self._unusable))
        self._seen = True
        return raw

    def _igd(self) -> dict:
        """Stage 0: link properties and byte counters of the UPnP gateway (no account). The 503 brake and the pauses apply."""
        self._before()
        try:
            out = anon.read_igd(self._t)
        except Forbidden:
            raise SourceError("source.family.refused", "request outside the allow-list") from None
        except TransportError as exc:
            if exc.detail == "busy":
                self._brake()
            raise SourceError("source.family.unreachable" if exc.key.endswith("unreachable") else "source.family.protocol") from None
        self._relieve()
        if not out:
            raise SourceError("source.family.upnp_off", "the box offers no status information over UPnP")
        return out

    @property
    def upnp_only(self) -> bool:
        return self._upnp_only

    @property
    def denied_areas(self) -> tuple:
        """Areas the account may not read, as the polls saw it (``AREAS`` order)."""
        have = self._static_denied | ({"mesh"} if self._mesh_denied else set())
        return tuple(a for a in AREAS if a in have)

    def capabilities(self) -> dict:
        return self._caps

    def _refine(self, raw: dict, state: dict) -> dict:
        missing = set()
        if not state["networks"]:
            missing.add("networks")
        if not state["wans"]:
            missing.add("wans")
        if not state["ssids"]:
            missing.add("ssids")
        caps = capabilities.refine(capabilities.validate(CAPABILITIES, self.family), version=state["controller"]["version"] or "",
                                   read_missing=missing)
        self._caps = caps
        return caps

    def config_event(self, raw: dict) -> dict:
        state = model.to_neutral(raw)
        return {"type": "config", "source": SOURCE, "family": self.family, "t": now(), "state": state,
                "capabilities": self._refine(raw, state)}

    async def poll(self, light: bool = False) -> list:
        raw = await asyncio.to_thread(self.collect, light)
        if self._upnp_only:
            return [self.config_event(raw)]             # nothing to say about the topology without an account
        events = [model.topology_event(raw, now())]
        if not light:
            events.append(self.config_event(raw))
        return events

    # ------------------------------------------------------------------ source contract
    @property
    def captures(self) -> bool:
        return self._capture is not None

    def capture_event(self) -> dict:
        """What the recording added up since the last call: ``router_flows`` with ``[(source, destination, bytes)]`` and
        the recording's state (the core books the bytes like NetFlow: device, country, bytes)."""
        flows, info = self._capture.take()
        return {"type": "router_flows", "source": SOURCE, "family": self.family, "t": now(), "flows": flows,
                "capture": {k: info.get(k) for k in ("state", "since", "packets", "bytes", "error", "until", "dropped")}}

    async def _capture_loop(self, emit) -> None:
        self._capture.start()
        quick = CAPTURE_QUICK
        while True:
            await asyncio.sleep(CAPTURE_FIRST_S if quick > 0 else CAPTURE_EVERY_S)
            ev = self.capture_event()
            await emit_event(emit, ev)
            if ev["capture"].get("state") in ("running", "stopped"):
                quick = 0
            else:
                quick -= 1

    async def run(self, emit):
        if self._capture is None:
            return await self._run(emit)
        task = asyncio.create_task(self._capture_loop(emit))
        try:
            await self._run(emit)
        finally:
            task.cancel()
            await asyncio.to_thread(self._capture.stop)
            await emit_event(emit, self.capture_event())         # the last bytes and the stopped state

    async def _run(self, emit):
        async def one_session(emit_, status: StatusTracker):
            last_full = None                  # the first poll is always a full one (monotonic time may start near 0)
            while True:
                full = last_full is None or time.monotonic() - last_full >= self.full_interval
                for ev in await self.poll(light=not full):
                    await emit_event(emit_, ev)
                if full:
                    last_full = time.monotonic()
                denied = self.denied_areas
                if self._upnp_only:
                    await status.set(emit_, True, "source.family.upnp_only")
                elif denied:                    # running, but the account may not read everything: say what is missing
                    await status.set(emit_, True, "source.family.limited", {"areas": ",".join(denied)})
                else:
                    await status.set(emit_, True, "source.family.ok")
                await asyncio.sleep(self.interval)

        await run_with_backoff(SOURCE, MODULE, emit, one_session)

    async def test(self):
        async def probe():
            raw = await asyncio.to_thread(self.collect, False)
            st = model.to_neutral(raw)
            if self._upnp_only:
                return {"link": raw["igd"].get("link"), "counters": "sent" in raw["igd"] or "received" in raw["igd"]}
            box = next((e for e in st["equipment"] if e.get("kind") == "router"), None) or {}
            box = box or (st["equipment"][0] if st["equipment"] else {})
            ctl = st["controller"]
            out = {"version": ctl["version"] or None, "model": (raw.get("info") or {}).get("model") or box.get("model"),
                   "operating_mode": ctl.get("mode") or "unknown",
                   "devices": len(st["devices"]), "equipment": len(st["equipment"]), "mesh": ctl["mesh"]}
            if ctl.get("mode") == "ip_client" and ctl.get("upstream_ip"):
                out["upstream"] = ctl["upstream_ip"]
            if self.denied_areas:
                out["denied"] = list(self.denied_areas)
            if self._capture is not None:        # the recording is ticked: the right and the offer are part of "works"
                why = await asyncio.to_thread(self._capture.check)
                if why:
                    raise SourceError(CAPTURE_TEST_KEYS.get(why, "source.family.capture_not_offered"), "the packet capture cannot start: " + why)
            return out

        return await short_test(MODULE, probe(), self._t.timeout * 12 + 10)

    async def account_scope(self) -> str:
        """``partial`` when a poll saw an action the account may not call, ``full`` when it saw none, ``unknown`` before the
        first poll. TR-064 does not tell the rights of the account and Lanloom asks nothing extra for it. Lanloom's own
        side cannot send a change in any case."""
        if not self._seen:
            return "unknown"
        if self._upnp_only:
            return "none"
        return "partial" if self.denied_areas else "full"
