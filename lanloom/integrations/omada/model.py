"""Translation module of the Omada family: Open API replies -> neutral model v2 and the topology observation.

Pure functions, no I/O. Shared by the read half and (later) a write half, so both compute the same neutral state.

Input is a dict of raw replies keyed by area (whatever the read half could get; every key is optional; lists are the
``result`` lists of the API, already collected over all pages)::

    info          controller info   {controllerVer, omadacId, apiVer}
    site          the chosen site   {siteId, name, ...}
    devices       gateway, switches and access points of the site
    clients       active clients of the site
    networks      LAN networks and VLANs (lan-networks)
    profiles      LAN (port) profiles (lan-profiles)
    ssids         wireless networks of every WLAN group (each item may carry ``wlan``: the group's name)
    acl_gateway / acl_switch / acl_eap    access control rules of the three device types
    wans          internet connections of the gateway (wan-status; items may carry ``gateway``: its hardware address)
    switch_info   {mac: switch info}   port list with profile names
    switch_stat   {mac: switch statistics}   port states, uplink, neighbours
    switch_lldp   {mac: [LLDP neighbours]}   the switch's own port (``portId``) and the neighbour's chassis ID (``deviceId``)
    switch_ports  {mac: [port rows]}   the site-wide port overview, only for switches whose statistics did not arrive:
                  ``port``, ``portName``, ``disable``, ``portStatus`` (link, speed, PoE, LLDP neighbour ``chassisId``)
    ap_uplinks    {mac: wired uplink of an access point}   ``wiredUplink``: uplink device, its port, link state
    poe_ports     the site's PoE port list (poe-ports), as the controller sent it   rows with the switch's hardware
                  address and ``poePortIds`` (directly or under ``poePort``): the ports that can deliver power

It builds::

    equipment       devices with kind, model, firmware, uplink, online flag, statistics
    ports           switch ports: link, speed, PoE, profile, native network, neighbour
    devices         end devices (clients) with network, parent device, port or SSID
    networks        LAN networks and VLANs with address range and DHCP
    ssids           wireless networks with bands, security, VLAN
    dhcp_reservations   clients that hold a fixed address
    wans            gateway ports in WAN mode with their internet state
    raw             access control rules (shown, never written)
    acl_digest      one line per rule (name, on/off, fingerprint) for the night report
    findings        plain checks: device offline, open wireless network, internet connection down, rules switched off

Never copied: the passphrase and RADIUS or PPSK settings of a wireless network, serial numbers, account data, the
client secret. A wireless network's detail reply (which carries the passphrase) is never asked for; the list reply the
adapter reads does not contain it. Neutral ids are opaque hashes; hardware addresses are only used for the topology
observation (the core needs them to match devices).
"""
import hashlib
import ipaddress
import json
import re

from ... import wifisignal
from ...sources._ctlmap import _unique, ip_str, name_str, norm_mac, port_str

SALT = "lanloom-omada:"
MAX_ITEMS = 5000
TEXT_MAX = 96

KINDS = {"gateway": "router", "switch": "switch", "ap": "ap"}
LINK_SPEED = {1: 10, 2: 100, 3: 1000, 4: 2500, 5: 10000, 6: 5000, 7: 25000, 8: 100000}     # Mbit/s by the API's code
RADIO_BANDS = {0: "2.4ghz", 1: "5ghz", 2: "5ghz", 3: "6ghz"}
SECURITY = {0: "open", 2: "wpa_enterprise", 3: "wpa_personal", 4: "ppsk", 5: "ppsk_radius"}
MEDIA = {1: "copper", 2: "combo", 3: "sfp"}
CONTROLLER_CLASS = "access_controller"          # marks this family's state for its night report section (no product name in data)
ONLINE = 1                       # device status: 0 disconnected, 1 connected, 2 pending, 3 heartbeat missed, 4 isolated
PENDING = 2
_DETAILED = {0: 0, 10: 1, 11: 1, 12: 1, 13: 1, 14: 1, 15: 1, 16: 1, 17: 1, 20: 2, 21: 2, 22: 2, 23: 2, 24: 2, 25: 2, 26: 2,
             27: 2, 30: 3, 31: 3, 32: 3, 33: 3, 40: 4, 41: 4, 50: 1}


# ---------------------------------------------------------------------------- small helpers
def oid(prefix: str, vendor_id) -> str:
    """Opaque, stable neutral id for a vendor object (never the hardware address itself)."""
    return prefix + hashlib.sha256((SALT + prefix + str(vendor_id)).encode("utf-8")).hexdigest()[:12]


def _d(value) -> dict:
    return value if isinstance(value, dict) else {}


def text(value, limit: int = TEXT_MAX):
    if value is None or isinstance(value, (dict, list, bool)):
        return None
    out = "".join(ch for ch in str(value) if ch >= " ")[:limit].strip()
    return out or None


def num(value):
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return value
    try:
        f = float(str(value).strip())
    except ValueError:
        return None
    return int(f) if f.is_integer() else round(f, 2)


def items(raw, key) -> list:
    """The list inside a collected reply: a list, or a page ``{"data": [...]}``."""
    value = raw.get(key) if isinstance(raw, dict) else None
    if isinstance(value, dict):
        value = value.get("data")
    if not isinstance(value, list):
        return []
    return [v for v in value[:MAX_ITEMS] if isinstance(v, dict)]


def _first_by_mac(rows) -> list:
    """Rows with a valid hardware address, each address once (the first row wins)."""
    seen, out = set(), []
    for r in rows:
        m = norm_mac(r.get("mac"))
        if m and m not in seen:
            seen.add(m)
            out.append(r)
    return out


def status_of(d):
    """Status category of a device row: 0 disconnected, 1 connected, 2 pending, 3 heartbeat missed, 4 isolated. The device
    list documents ``status`` with these codes; other replies of the same controller carry the detailed code in ``status``
    (14 connected, 20 pending ...) and the category in ``statusCategory``. Both are understood, the category first."""
    d = _d(d)
    cat = num(d.get("statusCategory"))
    if isinstance(cat, int) and 0 <= cat <= 4:
        return cat
    st = num(d.get("status"))
    if not isinstance(st, int):
        return None
    return st if 0 <= st <= 4 else _DETAILED.get(st)


def port_no(value):
    """A port number from a reply: 4, "4", "Port 4" or "1/0/4" -> 4; anything else -> None."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value if 0 < value < 10000 else None
    m = re.search(r"(\d{1,4})\s*\Z", str(value).strip()[:32])
    n = int(m.group(1)) if m else 0
    return n if n > 0 else None


def _mac_map(raw, key, kind=dict) -> dict:
    value = raw.get(key) if isinstance(raw, dict) else None
    return {norm_mac(k): v for k, v in value.items() if norm_mac(k) and isinstance(v, kind)} if isinstance(value, dict) else {}


def _ip(value):
    return ip_str(value if isinstance(value, str) else None)


def uptime_s(value):
    """Seconds from the API's text ``1day(s) 2h 3m 4s`` (also a plain number of seconds)."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value)
    s = str(value or "")
    parts = re.findall(r"(\d+)\s*(day|d|h|m|s)", s)
    if not parts:
        return None
    mult = {"day": 86400, "d": 86400, "h": 3600, "m": 60, "s": 1}
    return sum(int(n) * mult[u] for n, u in parts)


def cidr_of(subnet):
    try:
        return str(ipaddress.ip_interface(str(subnet).strip()).network)
    except ValueError:
        return None


def is_private_mac(mac) -> bool:
    m = norm_mac(mac)
    return bool(m) and bool(int(m[:2], 16) & 2)


def bands_of(mask) -> list:
    """Bit mask of a wireless network: 1 = 2.4 GHz, 2 = 5 GHz, 4 = 6 GHz."""
    m = num(mask)
    if not isinstance(m, int):
        return []
    return [b for bit, b in ((1, "2.4ghz"), (2, "5ghz"), (4, "6ghz")) if m & bit]


# ---------------------------------------------------------------------------- networks
def _networks(raw) -> list:
    out = []
    for n in items(raw, "networks"):
        dh = _d(n.get("dhcpSettingsVO"))
        cidr = cidr_of(n.get("gatewaySubnet")) if n.get("gatewaySubnet") else None
        host = _ip(dh.get("hostIP"))
        if not cidr and host and isinstance(dh.get("dhcpPoolMask"), int) and 0 < dh["dhcpPoolMask"] <= 32:
            cidr = cidr_of("%s/%d" % (host, dh["dhcpPoolMask"]))
        gw = host or (str(ipaddress.ip_interface(n["gatewaySubnet"]).ip) if cidr_of(n.get("gatewaySubnet")) else None)
        purpose, vtype = n.get("purpose"), n.get("vlanType")
        vlan = num(n.get("vlan")) if purpose == 0 or (purpose == 1 and vtype == 0) else None
        dhcp = {"on": bool(dh.get("enable")), "range": [_ip(dh.get("ipaddrStart")), _ip(dh.get("ipaddrEnd"))]
                if dh.get("enable") and _ip(dh.get("ipaddrStart")) else None}
        out.append({"id": oid("n", n.get("id")), "name": text(n.get("name")) or "?", "cidr": cidr,
                    "vlan": vlan if isinstance(vlan, int) and vlan > 1 else None, "zone": None,
                    "purpose": "lan", "dhcp": dhcp, "internet": True, "enabled": True,
                    "isolated": False, "gateway_ip": gw, "management": False,
                    "primary": bool(n.get("primary"))})
    return out


def _mark_management(networks: list, infra_ips: list) -> None:
    """The management network is the one that holds the addresses of the network equipment (most of them)."""
    best, best_n = None, 0
    for n in networks:
        if not n.get("cidr"):
            continue
        net = ipaddress.ip_network(n["cidr"])
        hits = sum(1 for ip in infra_ips if ip and ipaddress.ip_address(ip) in net)
        if hits > best_n:
            best, best_n = n, hits
    if best is not None:
        best["management"] = True


# ---------------------------------------------------------------------------- equipment and ports
HINT_MAX_S = 1800.0        # how long a full poll's switch-port picture may stand in for the light polls (``topology.STALE_S``)


def port_rows(raw) -> dict:
    """{switch mac: {port: row}} with the port state of each switch: its own port statistics (``ports``), else its rows of
    the site-wide port overview. Both carry ``port``, ``disable``, ``type`` and ``portStatus``; the overview names a port
    ``portName``, which is copied to ``name``."""
    out = {}
    for mac, st in _mac_map(raw, "switch_stat").items():
        rows = {num(p.get("port")): p for p in st.get("ports") or [] if isinstance(p, dict) and num(p.get("port")) is not None}
        out[mac] = rows
    for mac, rows in _mac_map(raw, "switch_ports", list).items():
        if mac in out:
            continue
        got = {}
        for r in rows[:MAX_ITEMS]:
            idx = num(r.get("port")) if isinstance(r, dict) else None
            if isinstance(idx, int) and idx > 0 and idx not in got:
                got[idx] = dict(r, name=r.get("name") or r.get("portName"))
        out[mac] = got
    return out


def link_of(row):
    """True / False from the ``portStatus`` of a port row (a switched-off port is down), None when the row tells nothing."""
    row = _d(row)
    ps = _d(row.get("portStatus"))
    if row.get("disable"):
        return False
    st = num(ps.get("linkStatus"))
    return True if st == 1 else (False if st == 0 else None)


def lldp_map(raw) -> dict:
    """{switch mac: {port: {neighbour mac, ...}}} from the LLDP neighbour tables of the switches: ``portId`` is the switch's
    own port (else the number at the end of ``standardPort``), ``deviceId`` the neighbour's chassis ID - the hardware address
    for the network devices of this family. Rows without both are left out. The port state of a port row adds its LLDP
    neighbour (``chassisId``) when that is a hardware address."""
    out = {}
    for mac, ports in port_rows(raw).items():
        for idx, r in ports.items():
            nb = norm_mac(_d(r.get("portStatus")).get("chassisId"))
            if nb and nb != mac and link_of(r) is not False:
                out.setdefault(mac, {}).setdefault(idx, set()).add(nb)
    for mac, rows in _mac_map(raw, "switch_lldp", list).items():
        for r in rows[:MAX_ITEMS]:
            if not isinstance(r, dict):
                continue
            idx = port_no(r.get("portId")) if isinstance(r.get("portId"), int) else None
            idx = idx or port_no(r.get("standardPort"))
            nb = norm_mac(r.get("deviceId"))
            if idx and nb and nb != mac:
                out.setdefault(mac, {}).setdefault(idx, set()).add(nb)
    return out


def ap_uplinks(raw) -> dict:
    """{access point mac: {"mac": uplink device mac, "port": "4" or None}} from the wired uplink of each access point - the
    access point's own report of the device and port its cable ends on. Only devices of the site count; an uplink whose
    link is reported down (a meshed access point) is left out."""
    devs = {norm_mac(d["mac"]) for d in _first_by_mac(items(raw, "devices"))}
    out = {}
    for mac, v in sorted(_mac_map(raw, "ap_uplinks").items()):
        w = _d(v.get("wiredUplink")) or v
        up = norm_mac(w.get("uplinkMac"))
        if mac not in devs or not up or up == mac or up not in devs or num(w.get("linkStatus")) == 0:
            continue
        port = port_no(w.get("uplinkPort"))
        out[mac] = {"mac": up, "port": str(port) if port else None}
    return out


def port_uplinks(raw) -> dict:
    """{device mac: {"mac": switch mac, "port": "4"}}: fallback for devices whose own list row names no uplink (access points
    often do not). In this order: the access point's own wired uplink; the device a switch reports behind one of its ports
    (``downlink`` of the port statistics) or as the one LLDP neighbour on a port. A device seen behind two ports, behind the
    port that is its switch's own uplink, that is that switch's uplink, a gateway, or two switches that each see the other
    are left out: the picture of a cable must not be a guess.

    An access point whose wired uplink names the switch but no port (some controller releases leave the port out, #32) gets
    the port from the same switch's statistics or LLDP, else from ``_only_free_port``."""
    rows = {norm_mac(d["mac"]): d for d in _first_by_mac(items(raw, "devices"))}
    out = ap_uplinks(raw)
    open_ = {m for m, v in out.items() if not v.get("port")}          # switch known, port not
    stat = _mac_map(raw, "switch_stat")
    own = {}                                           # switch -> ({its uplink macs}, its uplink port)
    for mac, d in rows.items():
        own[mac] = ({norm_mac(d.get("uplinkDeviceMac"))} - {None}, None)
    for mac, st in stat.items():
        up = _d(st.get("uplink"))
        own[mac] = (own.get(mac, (set(), None))[0] | ({norm_mac(up.get("mac"))} - {None}), num(up.get("port")))
    seen, bad = {}, set()

    def see(sw, idx, child):
        if sw not in rows or child not in rows or child == sw or idx is None:
            return
        if child in out and not (child in open_ and out[child]["mac"] == sw):
            return
        if str(rows[child].get("type") or "").lower() == "gateway":
            return
        ups, upport = own.get(sw, (set(), None))
        if child in ups or (upport is not None and idx == upport):
            bad.add(child)
        seen.setdefault(child, set()).add((sw, idx))

    for sw, st in sorted(stat.items()):
        for p in st.get("ports") or []:
            if isinstance(p, dict):
                see(sw, num(p.get("port")), norm_mac(_d(p.get("downlink")).get("mac")))
    for sw, ports in sorted(lldp_map(raw).items()):
        for idx, nbs in sorted(ports.items()):
            known = sorted(n for n in nbs if n in rows)
            if len(known) == 1:                        # several devices on one port: something unmanaged sits between
                see(sw, idx, known[0])
    pairs = {(child, sw) for child, obs in seen.items() for sw, _ in obs}
    for child, obs in sorted(seen.items()):
        if len(obs) != 1 or child in bad:
            continue
        sw, idx = next(iter(obs))
        if (sw, child) in pairs:                       # each switch sees the other: which one is upstream is not known
            continue
        out[child] = {"mac": sw, "port": str(idx)}
    for child in sorted(open_):
        if not out[child].get("port"):
            idx = _only_free_port(raw, rows, out, child)
            if idx:
                out[child] = {"mac": out[child]["mac"], "port": str(idx)}
    return out


def _only_free_port(raw, rows, out, child):
    """The port of an access point whose wired uplink names its switch but no port: the one port of that switch whose link
    is up and that nothing else explains - no wired client, no other device's uplink, no LLDP neighbour, not the switch's
    own uplink, the speed (when both sides tell it) the access point's - while the access point is the only device placed on
    that switch without a port. Needs the link state of every port of the switch; otherwise, or with two such ports, None."""
    sw = out[child]["mac"]
    ports = port_rows(raw).get(sw) or {}
    if not ports or any(link_of(r) is None for r in ports.values()):
        return None
    if any(v["mac"] == sw and not v.get("port") for m, v in out.items() if m != child):
        return None                                    # two devices on this switch without a port: no telling which is which
    taken = set()
    for c in items(raw, "clients"):
        wired, parent = _client_parent(c)
        if wired and parent == sw and c.get("active") is not False and port_no(c.get("port")):
            taken.add(port_no(c.get("port")))
    for mac, d in rows.items():
        if mac != child and norm_mac(d.get("uplinkDeviceMac")) == sw:
            if not port_no(d.get("uplinkDevicePort")):
                return None                            # another device hangs on this switch at an unknown port
            taken.add(port_no(d.get("uplinkDevicePort")))
    taken |= {port_no(v.get("port")) for m, v in out.items() if m != child and v["mac"] == sw and v.get("port")}
    taken |= set((lldp_map(raw).get(sw) or {}).keys())
    taken.add(num(_d(_d(_mac_map(raw, "switch_stat").get(sw)).get("uplink")).get("port")))
    w = _d(_mac_map(raw, "ap_uplinks").get(child))
    w = _d(w.get("wiredUplink")) or w
    want = num(w.get("rate"))                          # negotiated rate in Mbit/s
    free = []
    for idx, r in sorted(ports.items()):
        if idx in taken or link_of(r) is not True:
            continue
        speed = LINK_SPEED.get(num(_d(r.get("portStatus")).get("linkSpeed")))
        if want and speed and want != speed:
            continue
        free.append(idx)
    return free[0] if len(free) == 1 else None


def _equipment(raw) -> tuple:
    """(equipment, mac -> equipment id)."""
    devs = _first_by_mac(items(raw, "devices"))
    by_mac = {norm_mac(d["mac"]): oid("e", norm_mac(d["mac"])) for d in devs}
    per_parent = {}
    for c in items(raw, "clients"):
        for key in ("apMac", "switchMac", "gatewayMac"):
            m = norm_mac(c.get(key))
            if m and c.get("active") is not False:
                per_parent[m] = per_parent.get(m, 0) + 1
                break
    out = []
    behind = port_uplinks(raw)
    for d in devs:
        mac = norm_mac(d["mac"])
        umac = norm_mac(d.get("uplinkDeviceMac"))
        status = status_of(d)
        port = text(d.get("uplinkDevicePort"), 32)
        if not (umac and umac in by_mac) and mac in behind:        # the list row names no uplink: the switch port behind it does
            umac, port = behind[mac]["mac"], behind[mac]["port"]
        pn = port_no(port)
        out.append({"id": by_mac[mac], "name": text(d.get("name")) or text(d.get("modelName")) or text(d.get("model")) or "?",
                    "kind": KINDS.get(str(d.get("type") or "").lower(), "other"),
                    "model": text(d.get("modelName") or d.get("model"), 32), "firmware": text(d.get("firmwareVersion"), 32),
                    "mgmt_ip": _ip(d.get("ip")), "online": status == ONLINE, "pending": status == PENDING,
                    "uplink": {"device": by_mac.get(umac), "port": pn,
                               "medium": None} if umac and umac in by_mac else None,
                    "stats": {"cpu": num(d.get("cpuUtil")), "mem": num(d.get("memUtil")), "uptime_s": uptime_s(d.get("uptime")),
                              "clients": per_parent.get(mac)}})
    return out, by_mac


def _port_evidence(raw, by_mac) -> dict:
    """{(switch mac, port): neighbour equipment mac or None} for ports that something else shows to be in use: a wired
    client the controller places on the port, a device whose uplink (its list row, its own wired uplink, the switch
    statistics or LLDP) ends on the port while it is connected, or an LLDP neighbour. Used for switches whose port statistics did not arrive."""
    out = {}
    for c in items(raw, "clients"):
        wired, parent = _client_parent(c)
        idx = port_no(c.get("port"))
        if wired and parent in by_mac and idx and c.get("active") is not False:
            out.setdefault((parent, idx), None)
    behind = port_uplinks(raw)
    for d in _first_by_mac(items(raw, "devices")):
        if status_of(d) != ONLINE:
            continue                                   # an offline device does not hold its port up
        mac = norm_mac(d["mac"])
        umac, idx = norm_mac(d.get("uplinkDeviceMac")), port_no(d.get("uplinkDevicePort"))
        if not (umac in by_mac and idx) and mac in behind:
            umac, idx = behind[mac]["mac"], port_no(behind[mac]["port"])
        if umac in by_mac and idx and umac != mac:
            out[(umac, idx)] = mac
    for sw, ports in lldp_map(raw).items():
        for idx, nbs in ports.items():
            known = [n for n in nbs if n in by_mac]
            out[(sw, idx)] = out.get((sw, idx)) or (known[0] if len(known) == 1 else None)
    return out


def _poe_ids(value):
    """The port numbers of one ``poePortIds`` list (numbers, number strings or rows with ``port``); None when unreadable."""
    if not isinstance(value, list):
        return None
    out = set()
    for v in value[:MAX_ITEMS]:
        n = num(_d(v).get("port") if isinstance(v, dict) else v)
        if isinstance(n, (int, float)) and n == int(n) and 0 < n < 1000:
            out.add(int(n))
    return out


def poe_port_ids(raw) -> dict:
    """{switch hardware address: set of port numbers that can deliver power} from the site's PoE port list (#42).

    The reply is read leniently (a list of rows, one row, or a page ``{"data": [...]}``; the ports in ``poePortIds``
    or ``poePort.poePortIds``). A row without a hardware address only counts when exactly one switch's ports were read. An
    empty list is a real answer: this switch has no port with power. Switches the list does not name stay unknown."""
    value = raw.get("poe_ports") if isinstance(raw, dict) else None
    if isinstance(value, dict):
        value = value["data"] if isinstance(value.get("data"), list) else [value]
    if not isinstance(value, list):
        return {}
    switches = set(_mac_map(raw, "switch_info")) | set(_mac_map(raw, "switch_stat")) | set(_mac_map(raw, "switch_ports", list))
    out, loose = {}, []
    for row in value[:MAX_ITEMS]:
        if not isinstance(row, dict):
            continue
        ids = _poe_ids(row["poePortIds"]) if "poePortIds" in row else _poe_ids(_d(row.get("poePort")).get("poePortIds"))
        if ids is None:
            continue
        mac = norm_mac(row.get("mac")) or norm_mac(row.get("switchMac")) or norm_mac(row.get("deviceMac"))
        if mac:
            out[mac] = out.get(mac, set()) | ids
        else:
            loose.append(ids)
    if loose and len(loose) == 1 and len(switches) == 1:
        out.setdefault(next(iter(switches)), loose[0])          # one switch, one row without an address: never a guess
    return out


def _ports(raw, by_mac, nets) -> list:
    info, stat = _mac_map(raw, "switch_info"), _mac_map(raw, "switch_stat")
    state = port_rows(raw)                     # the switch's statistics, else its rows of the site-wide port overview
    poe_lists = poe_port_ids(raw)
    profiles = {p.get("id"): p for p in items(raw, "profiles") if p.get("id")}
    vlan_of = {n.get("id"): num(n.get("vlan")) for n in items(raw, "networks")}
    evidence = _port_evidence(raw, by_mac) if set(info) - set(state) else {}
    lldp = lldp_map(raw)
    out = []
    for mac in sorted(set(info) | set(state)):
        if mac not in by_mac:
            continue
        eid = by_mac[mac]
        st, inf = stat.get(mac, {}), info.get(mac, {})
        measured = mac in state                # without the port state the link is unknown, not "down"
        plist = {num(p.get("port")): p for p in inf.get("portList") or [] if isinstance(p, dict) and num(p.get("port")) is not None}
        slist = state.get(mac, {})
        uplink = num(_d(st.get("uplink")).get("port"))
        for idx in sorted(set(plist) | set(slist)):
            p, s = plist.get(idx, {}), slist.get(idx, {})
            ps = _d(s.get("portStatus"))
            if measured:
                up = num(ps.get("linkStatus")) == 1 and not s.get("disable")
                neighbour = by_mac.get(norm_mac(_d(s.get("downlink")).get("mac")))
                if neighbour is None and up:           # the overview carries no ``downlink``: its LLDP neighbour, if one
                    nbs = [n for n in (lldp.get(mac) or {}).get(idx, ()) if n in by_mac]
                    neighbour = by_mac[nbs[0]] if len(nbs) == 1 else None
            else:
                up = False if num(p.get("status")) == 0 else (True if (mac, idx) in evidence else None)   # switched off / in use / unknown
                neighbour = by_mac.get(evidence.get((mac, idx)))
            prof = profiles.get(p.get("profileId"))
            native = vlan_of.get(prof.get("nativeNetworkId")) if prof else None
            poe_on = ps.get("poe") if "poe" in ps else (num(p.get("poeMode")) == 1 if p.get("poeMode") is not None else None)
            # Power over Ethernet only where the hardware says so (#42): the PoE port list of the site, else the port's
            # own flag (a row of the site-wide port overview), else the switch's. The stored PoE mode of a port is a
            # setting a switch without PoE carries as well, never a proof.
            if mac in poe_lists:
                capable = idx in poe_lists[mac]
            elif "supportPoe" in s:
                capable = bool(s.get("supportPoe"))
            elif "supportPoe" in st or "supportPoe" in inf:
                capable = bool(st.get("supportPoe") if "supportPoe" in st else inf.get("supportPoe"))
            else:
                capable = False
            out.append({"id": oid("p", "%s:%s" % (mac, idx)), "device": eid, "idx": idx,
                        "name": text(s.get("name") or p.get("name"), 32) or str(idx), "link": up,
                        "speed": LINK_SPEED.get(num(ps.get("linkSpeed"))) if up else None,
                        "media": MEDIA.get(num(s.get("type"))),
                        "poe": {"capable": capable, "on": bool(poe_on) if capable else False, "watts": None} if capable else None,
                        "profile": oid("pp", p["profileId"]) if p.get("profileId") else "",
                        "profile_name": text(p.get("profileName")) or (text(prof.get("name")) if prof else None),
                        "native_vlan": native if isinstance(native, int) and native > 1 else None,
                        "native_network": oid("n", prof["nativeNetworkId"]) if prof and prof.get("nativeNetworkId") else None,
                        "tagged": None, "is_uplink": uplink == idx, "infra": neighbour is not None,
                        "lldp_neighbor": neighbour, "rx_bytes": None, "tx_bytes": None,
                        "disabled": bool(s.get("disable")) or num(p.get("status")) == 0})
    return out[:MAX_ITEMS]


# ---------------------------------------------------------------------------- clients
def _client_parent(c) -> tuple:
    wired = c.get("wireless") is False or c.get("connectType") == 2 or str(c.get("connectDevType") or "") in ("switch", "gateway")
    parent = norm_mac(c.get("apMac")) if not wired else (norm_mac(c.get("switchMac")) or norm_mac(c.get("gatewayMac")))
    return wired, parent


def _clients(raw, by_mac, nets) -> tuple:
    by_cidr = [(ipaddress.ip_network(n["cidr"]), n["id"]) for n in nets if n.get("cidr")]
    by_name = {n["name"]: n["id"] for n in nets}
    clients = _first_by_mac(items(raw, "clients"))
    port_count = {}
    for c in clients:
        wired, parent = _client_parent(c)
        if wired and parent and port_str(c.get("port")) is not None:
            key = (parent, port_str(c["port"]))
            port_count[key] = port_count.get(key, 0) + 1
    devices, reservations = [], []
    for c in clients[:MAX_ITEMS]:
        mac = norm_mac(c["mac"])
        wired, parent = _client_parent(c)
        ip = _ip(c.get("ip"))
        net = by_name.get(text(c.get("networkName"))) if wired else None
        if not net and ip:
            a = ipaddress.ip_address(ip)
            net = next((nid for n, nid in by_cidr if a.version == n.version and a in n), None)
        ips = _d(c.get("ipSetting"))
        fixed = bool(ips.get("useFixedAddr"))
        port = port_str(c.get("port")) if wired else None
        devices.append({"id": oid("c", mac), "name": text(c.get("name") or c.get("hostName")) or text(c.get("vendor"), 32) or "?",
                        "kind": "client", "network": net, "ip": ip, "fixed": fixed, "fixed_ip": ip if fixed else None,
                        "wired": wired, "alone_on_port": wired and parent is not None and port is not None
                        and port_count.get((parent, port)) == 1,
                        "private_address": is_private_mac(mac), "protected": None,
                        "parent": by_mac.get(parent) if parent else None,
                        "port": port, "ssid": None if wired else text(c.get("ssid"), 32),
                        "band": None if wired else RADIO_BANDS.get(num(c.get("radioId"))),
                        "blocked": bool(c.get("blocked")), "guest": bool(c.get("guest")) or c.get("connectType") == 0,
                        "online": c.get("active") is not False, "network_by_port": wired})
        if fixed and ip:
            reservations.append({"id": oid("d", mac), "client": oid("c", mac), "name": text(c.get("name") or c.get("hostName")) or "?",
                                 "ip": ip, "network": net})
    return devices, reservations


# ---------------------------------------------------------------------------- wireless, WAN, rules
def _ssids(raw, nets) -> list:
    by_vlan = {n["vlan"]: n["id"] for n in nets if n.get("vlan")}
    out, seen = [], set()
    for w in items(raw, "ssids"):
        sid = w.get("id") or w.get("ssidId")
        key = (w.get("wlan"), sid, w.get("name"))
        if key in seen:
            continue
        seen.add(key)
        vlan = num(w.get("vlanId")) if w.get("vlanEnable") else None
        out.append({"id": oid("s", "%s:%s" % (w.get("wlan") or "", sid or w.get("name"))), "name": text(w.get("name"), 32) or "?",
                    "network": by_vlan.get(vlan) if isinstance(vlan, int) else None, "vlan": vlan if isinstance(vlan, int) else None,
                    "bands": bands_of(w.get("band")), "security": SECURITY.get(num(w.get("security")), "other"),
                    "hidden": w.get("broadcast") is False, "enabled": True,
                    "guest": bool(w.get("guestNetEnable")), "isolation": False, "group": text(w.get("wlan"), 32)})
    return out[:MAX_ITEMS]


def _wans(raw, by_mac) -> list:
    out = []
    for w in items(raw, "wans"):
        if num(w.get("mode")) not in (None, 0):
            continue                                              # the gateway's LAN ports
        gw = norm_mac(w.get("gateway"))
        out.append({"id": oid("w", "%s:%s" % (gw or "", w.get("port") if w.get("port") is not None else w.get("name"))),
                    "name": text(w.get("name")) or "?", "type": text(w.get("proto"), 16), "failover": None, "enabled": True,
                    "up": num(w.get("internetState")) == 1, "link": num(w.get("status")) == 1,
                    "latency_ms": num(w.get("latency")), "loss": num(w.get("loss")),
                    "device": by_mac.get(gw) if gw else None})
    return out


ACL_SCOPES = (("acl_gateway", "gateway"), ("acl_switch", "switch"), ("acl_eap", "eap"))


def _sig(scope: str, r: dict) -> str:
    keys = ("policy", "sourceType", "sourceIds", "destinationType", "destinationIds", "protocols", "direction", "states",
            "stateMode", "bindingType", "bindingBridgeVlan", "customAclPorts", "customAclOsws", "etherType", "networkId",
            "timeRangeId")
    blob = json.dumps({k: r.get(k) for k in keys if k in r}, sort_keys=True, default=str)
    return hashlib.sha256(("%s|%s" % (scope, blob)).encode("utf-8")).hexdigest()[:12]


def _acls(raw) -> tuple:
    """(raw items, digest). Shown, never written: the rule's own order is kept, names are the rule's description."""
    shown, digest = [], []
    for key, scope in ACL_SCOPES:
        for r in items(raw, key):
            ref = oid("x", "acl:%s:%s" % (scope, r.get("id")))
            name = text(r.get("description"), 120) or "#%s" % (num(r.get("index")) if num(r.get("index")) is not None else "?")
            allow = num(r.get("policy")) == 1
            enabled = bool(r.get("status"))
            shown.append({"id": ref, "area": "acl", "editable": False, "title": name, "scope": scope,
                          "action": "allow" if allow else "block", "enabled": enabled, "order": num(r.get("index"))})
            digest.append({"ref": ref, "name": name, "scope": scope, "enabled": enabled, "allow": allow, "sig": _sig(scope, r)})
    return shown[:MAX_ITEMS], digest[:MAX_ITEMS]


# ---------------------------------------------------------------------------- checks
def findings(state: dict) -> list:
    """Plain checks of the adapter, most important first. Kinds (texts in the translations as fwr.finding.<kind>):
    ``device_offline``, ``wan_down``, ``ssid_open``, ``acls_off``."""
    out = []

    def add(kind, level, subject, **params):
        out.append({"id": oid("f", "%s:%s" % (kind, subject)), "kind": kind, "level": level, "subject": subject, "params": params})

    for w in state.get("wans") or []:
        if w.get("up") is False:
            add("wan_down", "alert", w["id"], wan=w.get("name"))
    for e in state.get("equipment") or []:
        if not e.get("online") and not e.get("pending"):
            add("device_offline", "alert" if e.get("kind") == "router" else "warn", e["id"], device=e.get("name"))
    for s in state.get("ssids") or []:
        if s.get("security") == "open" and s.get("enabled", True):
            add("ssid_open", "info" if s.get("guest") else "warn", s["id"], ssid=s.get("name"))
    off = sum(1 for r in state.get("acl_digest") or [] if not r.get("enabled"))
    if off:
        add("acls_off", "info", "acls", n=off)
    order = {"alert": 0, "warn": 1, "info": 2}
    out.sort(key=lambda f: order[f["level"]])
    return out


# ---------------------------------------------------------------------------- the whole state
def version_of(raw) -> str:
    info = _d(raw.get("info"))
    return text(info.get("controllerVer"), 32) or ""


def to_neutral(raw: dict) -> dict:
    """Neutral model v2 from whatever replies are present. Raises nothing for missing areas (they stay empty)."""
    raw = raw if isinstance(raw, dict) else {}
    nets = _networks(raw)
    eq, by_mac = _equipment(raw)
    _mark_management(nets, [e.get("mgmt_ip") for e in eq])
    devices, reservations = _clients(raw, by_mac, nets)
    acl_raw, digest = _acls(raw)
    state = {"v": 2, "zones": [], "networks": nets, "devices": devices, "equipment": eq,
             "ports": _ports(raw, by_mac, nets), "policies": [], "ssids": _ssids(raw, nets),
             "dhcp_reservations": reservations, "port_forwards": [], "wans": _wans(raw, by_mac), "vpn": [],
             "raw": acl_raw, "acl_digest": digest, "allow": []}
    for key in ("networks", "ssids", "wans", "ports", "dhcp_reservations"):      # ids must be unique (a reply may repeat an object)
        seen = set()
        state[key] = [o for o in state[key] if not (o["id"] in seen or seen.add(o["id"]))]
    state["findings"] = findings(state)
    site = _d(raw.get("site"))
    state["controller"] = {"version": version_of(raw), "class": CONTROLLER_CLASS, "apis": ["official"],
                           "site": text(site.get("name"), 48)}
    return state


RATE_MAX = 1e10                    # bytes per second: 80 Gbit/s, more is not a reading but a broken field


def _rate(value, ceiling=RATE_MAX):
    """A non-negative whole number below ``ceiling`` (a rate or a byte counter), else None. Text and booleans never count."""
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    n = num(value)
    if n is None or n != n or n < 0 or n >= ceiling:
        return None
    return int(n)


def topology_event(raw: dict, t: float, hints: dict = None) -> dict:
    """The topology observation for the core: same shape as the generic controller source (so the resolver ranks
    it as ``controller`` and merges it with manual links, LLDP and address tables)."""
    raw = raw if isinstance(raw, dict) else {}
    devs = _first_by_mac(items(raw, "devices"))
    known = {norm_mac(d["mac"]) for d in devs}
    full = any(k in raw for k in ("switch_stat", "switch_info", "switch_lldp", "switch_ports", "ap_uplinks"))     # a full poll: its own picture
    behind = port_uplinks(raw) if full else (hints if isinstance(hints, dict) else {})
    devices = []
    for d in devs:
        mac = norm_mac(d["mac"])
        umac = norm_mac(d.get("uplinkDeviceMac"))
        port = text(d.get("uplinkDevicePort"), 32)
        uplink = {"mac": umac, "port": port, "own_port": None, "medium": None} if umac and umac in known else None
        fb = behind.get(mac)
        if uplink is None and isinstance(fb, dict) and fb.get("mac") in known and fb.get("mac") != mac:
            uplink = {"mac": fb["mac"], "port": text(fb.get("port"), 32), "own_port": None, "medium": "wired"}
        devices.append({"mac": mac, "ip": _ip(d.get("ip")), "name": name_str(d.get("name")),
                        "role": KINDS.get(str(d.get("type") or "").lower(), "other"), "model": name_str(d.get("modelName"), d.get("model")),
                        "uplink": uplink})
    clients = []
    for c in items(raw, "clients"):
        mac = norm_mac(c.get("mac"))
        wired, parent = _client_parent(c)
        if not mac or not parent:
            continue
        row = {"mac": mac, "ip": _ip(c.get("ip")), "name": name_str(c.get("name"), c.get("hostName")),
               "medium": "wired" if wired else "radio", "parent_mac": parent,
               "port": port_str(c.get("port")) if wired else None,
               "band": None if wired else RADIO_BANDS.get(num(c.get("radioId"))),
               "ssid": None if wired else name_str(c.get("ssid"))}
        if not wired:
            row["signal"] = wifisignal.clean(c.get("rssi"))        # whole dBm; the percentage ``signalLevel`` is not read
        # live rate toward the client (``activity``, bytes per second - downlink only, an upload never shows in it) and its byte
        # counters (``trafficDown`` toward the client, ``trafficUp`` from it): the core books the download from the rate and the
        # upload from the growth of ``trafficUp`` along the path of the client (#34). A missing or senseless field is left out.
        for field, key, ceiling in (("rate", "activity", RATE_MAX), ("down", "trafficDown", 2.0 ** 63), ("up", "trafficUp", 2.0 ** 63)):
            value = _rate(c.get(key), ceiling)
            if value is not None:
                row[field] = value
        clients.append(row)
    return {"type": "topology", "source": "controller", "t": t, "devices": _unique(devices, 1000),
            "clients": _unique(clients, MAX_ITEMS)}
