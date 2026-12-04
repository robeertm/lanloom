"""Translation module of the FRITZ!Box family: TR-064 replies and the mesh topology -> neutral model v2 and the
topology observation.

Pure functions, no network access. Shared by the read half and the tests, so both compute the same neutral state.

Two kinds of input are parsed here (bytes of a reply -> plain dicts), then one dict of the collected replies is
translated. The parsers refuse any document that carries a declaration (``<!``) or a processing instruction, so no
entity can be expanded; they read only the tags named below and ignore everything else.

Collected replies (every key is optional)::

    info      {model, firmware, uptime_s}            DeviceInfo GetInfo (name of the model, software version, uptime;
                                                     the device log of that reply and the serial number are never read);
                                                     absent when the account may not call it: model and firmware then
                                                     come from the mesh master (device_model, device_firmware_version)
    lan       {ip, mask, dhcp, first, last}          LANHostConfigManagement GetInfo
    lan_mac   hardware address of the box' LAN side  LANEthernetInterfaceConfig GetInfo
    wans      [{kind, status, uptime_s, error}]      WANIPConnection / WANPPPConnection GetStatusInfo
    hosts     [{ip, mac, active, name, interface, port, speed, guest, model}]   the host list (every device the box knows)
    mesh      {schema_version, nodes: [...]}          the mesh topology (JSON)
    wlan      {aps, clients}                         the wireless side (XF3), see below
    internet  {link, dsl, fiber, flow, ipv6}         the state of the internet line (XF4), see below
    denied    [area, ...]                            areas the account may not read (device, lan, wan, mesh, wlan, guest,
                                                     internet): the night report notes them

The wireless side (``wlan``)::

    aps       [{index, ssid, enabled, band, channel, standard, bssid, security, guest, isolation, timed}]
              one row per WLANConfiguration service the box offers. The band is what the box says (X_AVM-DE_FrequencyBand),
              never what the number of the service suggests; ``guest`` is the access point type (normal or guest) of the
              extended information (None when the account may not read it); ``isolation`` the client isolation, ``timed``
              the timed guest access. The network key is never read.
    clients   [{mac, ip, signal, rate, channel, width, guest, band}]
              the wireless clients (signal in percent as the box reports it, rate in Mbit/s, the channel the client is on)

The internet line (``internet``, every part optional, every figure a plain number or None)::

    link      {access, status, max_down_bps, max_up_bps, sync_down_bps, sync_up_bps, brutto_down_bps, brutto_up_bps, tariff_down_bps,
               tariff_up_bps}   how the box is connected (dsl, fiber, cable, ethernet, mobile, ip_client, other) and the rates it knows
    dsl       {state, modulation, profile, path, rate_down_kbit, rate_up_kbit, max_down_kbit, max_up_kbit, snr_down_db, snr_up_db,
               atten_down_db, atten_up_db, crc, fec, resyncs, errored_s, severe_s}    the DSL line
    fiber     {mode, level_dbm, level_low_dbm, level_high_dbm, tx_dbm, tx_low_dbm, tx_high_dbm, resyncs, showtime_min, errors_rx,
               errors_tx, uni, gem_ports}    the optical line (the serial number, PON and ONU ids are never copied)
    flow      {down_bps, up_bps, max_down_bps, max_up_bps, prio: {realtime, high, default, low}, source: monitor|counters}
    ipv6      {status, uptime_s}
    The external address of the connection is in the box's reply but is never read into any of these.

The guest access of the box is one more network without a VLAN tag (purpose ``guest``, ``vlan`` None): the box separates
exactly a home network and a guest network and knows no VLANs. Its range is read from the addresses of the guest devices
(and only assumed, with ``assumed`` set, when the box shows none).

It builds::

    equipment     the box and the mesh devices that are not the box (repeaters, powerline), with uplink and state
    devices       every host of the box with network, parent device, port or radio band, online flag
    networks      the home network with address range and DHCP
    wans          the internet connection and its state
    findings      plain checks: a mesh device is offline, the internet connection is down
    known_hosts   opaque ids of every host (the night report compares them between nights)

Never copied: the serial number, the device log, passwords and keys (the network key of a wireless network included), the
external address, the serial number and the PON and ONU ids of an optical line, the VPN details. Neutral ids are opaque hashes; hardware addresses are only used for the topology observation.
"""
import hashlib
import ipaddress
import re
import xml.etree.ElementTree as ET

from ...sources._ctlmap import _unique, ip_str, name_str, norm_mac

SALT = "lanloom-fritzbox:"
MAX_ITEMS = 5000
TEXT_MAX = 96
CONTROLLER_CLASS = "home_router"          # marks this family's state for its night report section (no product name in data)
BANDS = {"2G": "2.4ghz", "5G": "5ghz", "6G": "6ghz"}
MAX_DOC = 4 * 1024 * 1024
FAULT_NOT_AUTHORIZED = 606
FAULT_INVALID_ACTION = 401
GUEST_DEFAULT_CIDR = "192.168.179.0/24"   # the box's usual guest range: only an assumption, marked as one
BAND_OF_NUMBER = {"2400": "2.4ghz", "5000": "5ghz", "6000": "6ghz"}      # X_AVM-DE_FrequencyBand (MHz)
SECURITY = {"none": "open", "wpa": "wpa_personal", "11i": "wpa2_personal", "wpaand11i": "wpa2_personal",
            "11iandwpa3": "wpa2_wpa3_personal", "wpa3": "wpa3_personal"}   # BeaconType
WLAN_MAX = 256


# ---------------------------------------------------------------------------- small helpers
def oid(prefix: str, vendor_id) -> str:
    """Opaque, stable neutral id for an object (never the hardware address itself)."""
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


def flag(value):
    """True/False for a 0/1 or true/false field, None when it is not one."""
    if isinstance(value, bool):
        return value
    s = str(value).strip().lower() if value is not None else ""
    return True if s in ("1", "true", "yes") else False if s in ("0", "false", "no") else None


def _ip(value):
    return ip_str(value if isinstance(value, str) else None)


def _node_ip(n):
    """Address of a mesh node: the list ``ip_addresses`` of the mesh schema (v8.7: ``{version: "V4", value: "a.b.c.d/24",
    attributes: [...]}``, the value with its prefix), or the older single ``ip_address``. The first IPv4 address that is not
    link-local, a guest address or an automatic one wins."""
    one = _ip(n.get("ip_address"))
    if one:
        return one
    rows = n.get("ip_addresses")
    for row in rows[:MAX_ITEMS] if isinstance(rows, list) else []:
        if not isinstance(row, dict) or str(row.get("version") or "").upper() != "V4":
            continue
        attrs = {str(a).upper() for a in row.get("attributes") or [] if isinstance(a, (str, int))}
        ip = _ip(str(row.get("value") or "").split("/", 1)[0])
        if ip and not attrs & {"LINK_LOCAL", "GUEST", "AUTO_IP"} and not ip.startswith("169.254."):
            return ip
    return None


def _list(value) -> list:
    return [v for v in value[:MAX_ITEMS] if isinstance(v, dict)] if isinstance(value, list) else []


# ---------------------------------------------------------------------------- parsers (bytes -> dicts)
def _xml_root(data):
    if isinstance(data, bytes):
        if len(data) > MAX_DOC:
            return None
        try:
            data = data.decode("utf-8")
        except UnicodeDecodeError:
            return None
    if not isinstance(data, str) or len(data) > MAX_DOC or "<!" in data:
        return None
    body = re.sub(r"\A\s*<\?xml[^>]{0,200}\?>", "", data)       # the one declaration a document may start with
    if "<?" in body:
        return None
    try:
        return ET.fromstring(body)
    except ET.ParseError:
        return None


def _local(tag) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def parse_soap(data) -> dict:
    """Answer of one SOAP call: ``{out argument: text}``; a fault becomes ``{"_fault": code}`` (the device's UPnP
    error code, 0 when it names none); ``None`` when the reply is not a SOAP envelope."""
    root = _xml_root(data)
    if root is None or _local(root.tag) != "Envelope":
        return None
    body = next((c for c in root if _local(c.tag) == "Body"), None)
    if body is None or not len(body):
        return None
    first = body[0]
    if _local(first.tag) == "Fault":
        code = next((e.text for e in first.iter() if _local(e.tag) == "errorCode"), None)
        n = num(code)
        return {"_fault": n if isinstance(n, int) else 0}
    return {_local(c.tag): (c.text or "").strip() for c in first if not len(c)}


def parse_hostlist(data) -> list:
    """Rows of the host list document (``<List><Item>...</Item></List>``), None when it is not one."""
    root = _xml_root(data)
    if root is None or _local(root.tag) != "List":
        return None
    out = []
    for item in root:
        if _local(item.tag) != "Item" or len(out) >= MAX_ITEMS:
            continue
        f = {_local(c.tag): (c.text or "").strip() for c in item if not len(c)}
        out.append({"ip": f.get("IPAddress"), "mac": f.get("MACAddress"), "active": flag(f.get("Active")),
                    "name": f.get("HostName") or f.get("FriendlyName"), "interface": f.get("InterfaceType"),
                    "port": num(f.get("X_AVM-DE_Port")), "speed": num(f.get("X_AVM-DE_Speed")),
                    "guest": flag(f.get("X_AVM-DE_Guest")), "model": f.get("X_AVM-DE_Model")})
    return out


def parse_wlan_devicelist(data) -> list:
    """Rows of the wireless device list document (``<List><Item>...</Item></List>``), None when it is not one. A client
    on channel 0 is connected to no access point of the box and is left out (the box's own paper says so)."""
    root = _xml_root(data)
    if root is None or _local(root.tag) != "List":
        return None
    out = []
    for item in root:
        if _local(item.tag) != "Item" or len(out) >= WLAN_MAX:
            continue
        f = {_local(c.tag): (c.text or "").strip() for c in item if not len(c)}
        row = wlan_client(f.get("AssociatedDeviceMACAddress"), f.get("AssociatedDeviceIPAddress"), f.get("X_AVM-DE_SignalStrength"),
                          f.get("X_AVM-DE_Speed"), f.get("AssociatedDeviceChannel"), f.get("X_AVM-DE_ChannelWidth"),
                          flag(f.get("AssociatedDeviceGuest")))
        if row and row["channel"] != 0:
            out.append(row)
    return out


def wlan_client(mac, ip, signal, rate, channel, width, guest, band=None):
    """One wireless client as a plain row (None without a usable hardware address). The signal is the percentage the box
    reports (not dBm); numbers outside their range are dropped, never guessed."""
    mac = norm_mac(mac)
    if not mac:
        return None
    sig, spd, ch, wd = num(signal), num(rate), num(channel), num(width)
    return {"mac": mac, "ip": _ip(ip), "signal": sig if isinstance(sig, (int, float)) and 0 <= sig <= 100 else None,
            "rate": spd if isinstance(spd, (int, float)) and 0 < spd < 100000 else None,
            "channel": int(ch) if isinstance(ch, (int, float)) and 0 <= ch < 1000 else None,
            "width": int(wd) if isinstance(wd, (int, float)) and 0 <= wd <= 320 else None, "guest": guest, "band": band}


def wlan_ap(index: int, info, ext):
    """One wireless service as a row: ``info`` is the out arguments of ``GetInfo``, ``ext`` those of
    ``X_AVM-DE_GetWLANExtInfo`` (None when the account may not call it or the box does not offer it). Nothing of the
    network key is in either reply and nothing of it is kept."""
    i, e = _d(info), _d(ext)
    band = BAND_OF_NUMBER.get(str(e.get("NewX_AVM-DE_FrequencyBand") or i.get("NewX_AVM-DE_FrequencyBand") or "").strip())
    ap_type = str(e.get("NewX_AVM-DE_APType") or "").strip().lower()
    on = flag(i.get("NewEnable"))
    if ap_type == "guest" and flag(e.get("NewX_AVM-DE_APEnabled")) is not None:
        on = flag(e.get("NewX_AVM-DE_APEnabled"))
    channel = num(i.get("NewChannel"))
    return {"index": index, "ssid": text(i.get("NewSSID"), 32), "enabled": on, "band": band,
            "channel": int(channel) if isinstance(channel, (int, float)) and 0 < channel < 1000 else None,
            "standard": text(i.get("NewStandard"), 12), "bssid": norm_mac(i.get("NewBSSID")),
            "security": SECURITY.get(str(i.get("NewBeaconType") or "").strip().lower(), "other") if i.get("NewBeaconType") else None,
            "guest": (ap_type == "guest") if ap_type in ("guest", "normal") else None,
            "isolation": flag(e.get("NewX_AVM-DE_UserIsolation")), "timed": flag(e.get("NewX_AVM-DE_TimeoutActive"))}


# ---------------------------------------------------------------------------- the internet line (XF4)
# Field names: the box maker's TR-064 papers (https://fritz.support/resources/): WANCommonInterfaceConfig version 22 (2026-02-25: tables 1, 8,
# 9, 10), WANDSLInterfaceConfig version 9 (tables 1, 2, 6), X_AVM-DE_WANFiber version 2 (tables 1, 3, 5, 8), WANIPConnection version 7
# (GetInfo with the IPv6 fields). Units as the papers give them: link rates in bit/s, DSL rates in kbit/s, DSL noise margin and attenuation
# in tenths of a dB, optical levels in dBm/1000, the monitor's figures in bytes/s.
ACCESS_KINDS = {"dsl": "dsl", "x_avm-de_fiber": "fiber", "fiber": "fiber", "x_avm-de_cable": "cable", "cable": "cable",
                "ethernet": "ethernet", "x_avm-de_umts": "mobile", "x_avm-de_lte": "mobile", "mobile": "mobile",
                "ip-client": "ip_client", "other": "other", "unknown": None}
ACCESS_VALUES = frozenset(v for v in ACCESS_KINDS.values() if v)
WRAP_32 = 1 << 32


def access_kind(*names):
    """Kind of access from the names the box uses (``X_AVM-DE_GetAddonInfos`` says Fiber, ``GetCommonLinkProperties`` says
    X_AVM-DE_Fiber): the first name that is known wins; None when none is."""
    for n in names:
        kind = ACCESS_KINDS.get(str(n or "").strip().lower())
        if kind:
            return kind
    return None


def _rate(value, scale=1):
    """A rate as a number: None for a missing value, a negative one, or the default 0 (the box's 'not known')."""
    n = num(value)
    return n * scale if isinstance(n, (int, float)) and n > 0 else None


def _tenth(value):
    n = num(value)
    return round(n / 10.0, 1) if isinstance(n, (int, float)) and 0 <= n < 2000 else None


def _count(value):
    n = num(value)
    return int(n) if isinstance(n, (int, float)) and n >= 0 else None


def _dbm(value):
    n = num(value)
    return round(n / 1000.0, 2) if isinstance(n, (int, float)) and -60000 <= n <= 30000 and n != 0 else None


def parse_link(common, addon):
    """``{access, status, ...rates}`` from ``GetCommonLinkProperties`` and ``X_AVM-DE_GetAddonInfos`` (either may be None; None when
    both are)."""
    c, a = _d(common), _d(addon)
    if not c and not a:
        return None
    return {"access": access_kind(a.get("NewX_AVM-DE_WANAccessType"), c.get("NewWANAccessType")),
            "status": text(c.get("NewPhysicalLinkStatus"), 16),
            "max_down_bps": _rate(c.get("NewLayer1DownstreamMaxBitRate")), "max_up_bps": _rate(c.get("NewLayer1UpstreamMaxBitRate")),
            "sync_down_bps": _rate(a.get("NewX_AVM-DE_SyncDownstream")), "sync_up_bps": _rate(a.get("NewX_AVM-DE_SyncUpstream")),
            "brutto_down_bps": _rate(a.get("NewX_AVM-DE_BruttoDownstream")), "brutto_up_bps": _rate(a.get("NewX_AVM-DE_BruttoUpstream")),
            "tariff_down_bps": _rate(a.get("NewX_AVM-DE_TariffDataRateDownstream")),
            "tariff_up_bps": _rate(a.get("NewX_AVM-DE_TariffDataRateUpstream"))}


def parse_dsl(info, stats, dslinfo):
    """The DSL line from ``GetInfo``, ``GetStatisticsTotal`` and ``X_AVM-DE_GetDSLInfo`` (the last one wins where both answer);
    None when none of them answered."""
    i, s, x = _d(info), _d(stats), _d(dslinfo)
    if not (i or s or x):
        return None

    def pick(key):
        return x.get(key) if x.get(key) not in (None, "") else i.get(key)

    return {"state": text(pick("NewLinkStatus") or pick("NewStatus"), 16), "modulation": text(x.get("NewModulationType"), 24),
            "profile": text(x.get("NewCurrentProfile"), 16), "path": text(i.get("NewDataPath"), 16),
            "rate_down_kbit": _rate(pick("NewDownstreamCurrRate")), "rate_up_kbit": _rate(pick("NewUpstreamCurrRate")),
            "max_down_kbit": _rate(pick("NewDownstreamMaxRate")), "max_up_kbit": _rate(pick("NewUpstreamMaxRate")),
            "snr_down_db": _tenth(pick("NewDownstreamNoiseMargin")), "snr_up_db": _tenth(pick("NewUpstreamNoiseMargin")),
            "atten_down_db": _tenth(pick("NewDownstreamAttenuation")), "atten_up_db": _tenth(pick("NewUpstreamAttenuation")),
            "crc": _count(s.get("NewCRCErrors") if s.get("NewCRCErrors") not in (None, "") else x.get("NewCRCErrors")),
            "fec": _count(s.get("NewFECErrors") if s.get("NewFECErrors") not in (None, "") else x.get("NewFECErrors")),
            "resyncs": _count(s.get("NewLinkRetrain")), "errored_s": _count(s.get("NewErroredSecs")),
            "severe_s": _count(s.get("NewSeverelyErroredSecs"))}


def parse_fiber(info, stats, gpon):
    """The optical line from ``GetInfo``, ``GetStatistics`` and (for GPON) ``GetInfoGPON``; None when none answered. The serial
    number of the transceiver and of the GPON unit, the PON id and the ONU id are in those replies and are never read."""
    i, s, g = _d(info), _d(stats), _d(gpon)
    if not (i or s or g):
        return None
    return {"mode": text(i.get("NewFiberMode"), 16), "level_dbm": _dbm(i.get("NewOpticalSignalLevel")),
            "level_low_dbm": _dbm(i.get("NewLowerOpticalThreshold")), "level_high_dbm": _dbm(i.get("NewUpperOpticalThreshold")),
            "tx_dbm": _dbm(i.get("NewTransmitOpticalLevel")), "tx_low_dbm": _dbm(i.get("NewLowerTransmitPowerThreshold")),
            "tx_high_dbm": _dbm(i.get("NewUpperTransmitPowerThreshold")), "resyncs": _count(s.get("NewResyncs")),
            "showtime_min": _count(s.get("NewMinutesInShowtime")), "errors_rx": _count(s.get("NewPacketErrorsReceived")),
            "errors_tx": _count(s.get("NewPacketErrorsSent")), "uni": text(g.get("NewUNIType"), 8), "gem_ports": _count(g.get("NewGEMPortCount"))}


def parse_desc_control(data, service_type):
    """Control path of one service from the box's description document (``/tr64desc.xml``, public): the ``controlURL`` of the
    ``service`` whose ``serviceType`` is the given one, None when there is none or the path is not a plain control path."""
    root = _xml_root(data)
    if root is None:
        return None
    for svc in root.iter():
        if _local(svc.tag) != "service":
            continue
        f = {_local(c.tag): (c.text or "").strip() for c in svc if not len(c)}
        path = f.get("controlURL", "")
        if f.get("serviceType") == service_type and re.fullmatch(r"/upnp/control/[A-Za-z0-9_]{1,48}", path):
            return path
    return None


def _series(value):
    """Mean of a comma separated list of numbers (the monitor sends the last readings, bytes/s); None when there is none."""
    vals = []
    for part in str(value or "").split(",")[:64]:
        n = num(part)
        if isinstance(n, (int, float)) and n >= 0:
            vals.append(n)
    return sum(vals) / len(vals) if vals else None


def parse_monitor(out):
    """Throughput from ``X_AVM-DE_GetOnlineMonitor`` (sync group 0): ``{down_bps, up_bps, max_down_bps, max_up_bps, prio, source}`` in
    bit/s (the box counts bytes per second). ``ds_current_bps`` is the downstream figure, ``us_current_bps`` the upstream one; the
    paper's wording of the two (and of ``mc_current_bps``) is not clear, a reading from a running box settles it (XF8). None when the
    box gives neither figure."""
    o = _d(out)
    down, up = _series(o.get("Newds_current_bps")), _series(o.get("Newus_current_bps"))
    if down is None and up is None:
        return None
    prio = {k: (None if _series(o.get("Newprio_%s_bps" % k)) is None else round(_series(o.get("Newprio_%s_bps" % k)) * 8))
            for k in ("realtime", "high", "default", "low")}
    return {"down_bps": None if down is None else round(down * 8), "up_bps": None if up is None else round(up * 8),
            "max_down_bps": _rate(o.get("Newmax_ds"), 8), "max_up_bps": _rate(o.get("Newmax_us"), 8),
            "prio": prio if any(v for v in prio.values()) else None, "source": "monitor"}


def counter_delta(prev, cur, reset: bool):
    """Bytes moved between two readings of a 32 bit byte counter: the plain difference; after a new connection (``reset``) the new
    value itself (the counter restarted at 0); a lower value without a new connection is one overflow of the 32 bits when the old
    value was in the upper half of the range, else nothing is claimed (None)."""
    if prev is None or cur is None:
        return None
    if cur >= prev:
        return cur - prev
    if reset:
        return cur
    return cur + WRAP_32 - prev if prev >= WRAP_32 // 2 else None


def counter_flow(prev, cur, max_down_bps=None, max_up_bps=None):
    """Throughput from two readings ``{t, sent, recv, uptime_s}`` of the byte counters (the fall-back when the monitor does not
    answer); None when there is nothing to claim. The counters are 0 while the box does not offer its status over UPnP. A rate
    above what the line can carry (more than one overflow in between) is not claimed."""
    if not prev or not cur or cur["t"] <= prev["t"]:
        return None
    if cur["sent"] == 0 and cur["recv"] == 0:
        return None
    window = cur["t"] - prev["t"]
    up0, up1 = prev.get("uptime_s"), cur.get("uptime_s")
    reset = isinstance(up0, (int, float)) and isinstance(up1, (int, float)) and up1 < up0
    if reset:
        window = min(window, up1) if up1 else 0
    if window <= 0:
        return None
    sent, recv = counter_delta(prev["sent"], cur["sent"], reset), counter_delta(prev["recv"], cur["recv"], reset)
    if sent is None or recv is None:
        return None
    up_bps, down_bps = sent * 8 / window, recv * 8 / window
    if (max_down_bps and down_bps > max_down_bps * 1.25) or (max_up_bps and up_bps > max_up_bps * 1.25):
        return None
    return {"down_bps": round(down_bps), "up_bps": round(up_bps), "max_down_bps": None, "max_up_bps": None, "prio": None, "source": "counters"}


def parse_ipv6(info):
    """``{status, uptime_s}`` of the IPv6 side from ``WANIPConnection GetInfo``; None when the box does not tell. The external
    address of that reply is not read."""
    i = _d(info)
    status = text(i.get("NewX_AVM-DE_IPv6ConnectionStatus"), 24)
    if not status:
        return None
    up = num(i.get("NewX_AVM-DE_IPv6Uptime"))
    return {"status": status, "uptime_s": int(up) if isinstance(up, (int, float)) and up >= 0 else None}


def _channel_bands(channel) -> set:
    """Bands a channel number can belong to (the numbers of the 6 GHz band overlap the others)."""
    out = set()
    if not isinstance(channel, int) or channel <= 0:
        return out
    if channel <= 14:
        out.add("2.4ghz")
    if channel in range(36, 65, 4) or channel in range(100, 145, 4) or channel in range(149, 178, 4):
        out.add("5ghz")
    if channel <= 233 and channel % 4 == 1:
        out.add("6ghz")
    return out


# ---------------------------------------------------------------------------- mesh
def _iface_port(name) -> int:
    """Port number of a mesh interface called ``LAN:2`` (0/None for anything else)."""
    m = re.fullmatch(r"LAN:(\d{1,3})", str(name or ""))
    return int(m.group(1)) if m else None


def _iface_band(name):
    m = re.fullmatch(r"(?:AP|STA|WLAN)?:?(2G|5G|6G)(?::\d+)?", str(name or ""))
    return BANDS[m.group(1)] if m else None


def fritzos_version(software):
    """``154.07.57`` (the software version a box or the mesh list reports) as the version the box shows: ``7.57``."""
    m = re.fullmatch(r"\d+\.(\d+)\.(\d+)(?:-\d+)?", str(software or "").strip())      # the mesh list adds the build: 154.06.92-57341
    return "%d.%s" % (int(m.group(1)), m.group(2)) if m else text(software, 32)


def mesh_graph(mesh) -> dict:
    """Parsed mesh topology: ``{"nodes": {uid: node}, "links": [...], "root": uid, "parent": {uid: link info}}``.

    A node is ``{uid, mac, macs, ip, name, model, firmware, role, meshed}``. A link carries the two node uids and the
    two interface names; it is oriented from the box (the mesh master) outwards, whatever order the document lists the
    two ends in. Links that are not connected are ignored. Empty graph when the document has no usable nodes."""
    out = {"nodes": {}, "links": [], "root": None, "parent": {}, "schema": None}
    m = _d(mesh)
    out["schema"] = text(m.get("schema_version"), 16)
    ifaces = {}                                                  # interface uid -> (node uid, interface)
    for n in _list(m.get("nodes")):
        uid = text(n.get("uid"), 64)
        if not uid or uid in out["nodes"]:
            continue
        macs = {norm_mac(n.get("device_mac_address"))} - {None}
        role = str(n.get("mesh_role") or "").lower()
        node = {"uid": uid, "mac": norm_mac(n.get("device_mac_address")), "ip": _node_ip(n),
                "name": text(n.get("device_name"), 64), "model": text(n.get("device_model"), 48),
                "firmware": fritzos_version(n.get("device_firmware_version")), "role": role,
                "meshed": bool(n.get("is_meshed")) or role in ("master", "slave"), "ifaces": [], "macs": macs}
        for i in _list(n.get("node_interfaces")):
            iu = text(i.get("uid"), 64)
            if norm_mac(i.get("mac_address")):
                macs.add(norm_mac(i["mac_address"]))
            if iu:
                ifaces[iu] = (uid, text(i.get("name"), 32))
                node["ifaces"].append(iu)
        out["nodes"][uid] = node
    seen = set()
    for n in _list(m.get("nodes")):
        for i in _list(n.get("node_interfaces")):
            for lk in _list(i.get("node_links")):
                a, b = text(lk.get("node_1_uid"), 64), text(lk.get("node_2_uid"), 64)
                ia, ib = text(lk.get("node_interface_1_uid"), 64), text(lk.get("node_interface_2_uid"), 64)
                key = text(lk.get("uid"), 64) or "%s|%s" % (ia, ib)
                if key in seen or a not in out["nodes"] or b not in out["nodes"] or a == b:
                    continue
                seen.add(key)
                if str(lk.get("state") or "CONNECTED").upper() != "CONNECTED":
                    continue
                out["links"].append({"a": a, "b": b, "ia": (ifaces.get(ia) or (None, None))[1],
                                     "ib": (ifaces.get(ib) or (None, None))[1], "type": str(lk.get("type") or "").upper()})
    masters = [u for u, n in out["nodes"].items() if n["role"] == "master"]
    out["root"] = masters[0] if masters else None
    if out["root"]:                                              # breadth first from the box: the parent is the nearer end
        frontier, reached = [out["root"]], {out["root"]}
        while frontier:
            nxt = []
            for cur in frontier:
                for lk in out["links"]:
                    for here, there, ih, it in ((lk["a"], lk["b"], lk["ia"], lk["ib"]), (lk["b"], lk["a"], lk["ib"], lk["ia"])):
                        if here == cur and there not in reached:
                            reached.add(there)
                            out["parent"][there] = {"node": here, "parent_if": ih, "own_if": it, "type": lk["type"]}
                            nxt.append(there)
            frontier = nxt
    return out


# ---------------------------------------------------------------------------- hosts, equipment
def _is_wired(host) -> bool:
    return str(host.get("interface") or "").strip().lower() in ("ethernet", "lan", "usb")


def _hosts(raw) -> list:
    """Hosts with a valid hardware address, each address once (first wins)."""
    seen, out = set(), []
    for h in _list(raw.get("hosts")):
        mac = norm_mac(h.get("mac"))
        if mac and mac not in seen:
            seen.add(mac)
            out.append(dict(h, mac=mac))
    return out


def _link_medium(link_type, parent_if, own_if) -> str:
    if link_type in ("LAN", "WIRED", "ETH") or _iface_port(parent_if) or _iface_port(own_if):
        return "wired"
    return "radio" if link_type == "WLAN" or _iface_band(parent_if) or _iface_band(own_if) else None


class _Tree:
    """Who hangs where, from the mesh topology when there is one, else everything on the box."""

    def __init__(self, raw: dict):
        self.graph = mesh_graph(raw.get("mesh"))
        g = self.graph
        self.by_mac = {}                                        # hardware address -> node uid
        for uid, n in g["nodes"].items():
            for mac in n["macs"]:
                self.by_mac.setdefault(mac, uid)
        info = _d(raw.get("info"))
        self.box_ip = _ip(_d(raw.get("lan")).get("ip"))
        self.box_mac = (g["nodes"][g["root"]]["mac"] if g["root"] else None) or norm_mac(raw.get("lan_mac"))
        master = g["nodes"][g["root"]] if g["root"] else {}
        # without the device information (the account may not read it) model and firmware come from the mesh master
        self.box_model = text(info.get("model"), 48) or master.get("model")
        self.box_firmware = text(info.get("firmware"), 32) or master.get("firmware")
        # meshed devices other than the box: repeaters and powerline adapters of the mesh (also when no link is up)
        self.equipment_uids = [u for u, n in g["nodes"].items() if n["meshed"] and u != g["root"] and (n["mac"] or n["macs"])]

    def mac_of(self, uid):
        n = self.graph["nodes"][uid]
        return n["mac"] or next(iter(sorted(n["macs"])), None)

    def uplink_of_mac(self, mac):
        """The uplink of the mesh node that owns this hardware address (see ``uplink_of``), None when there is none."""
        uid = self.by_mac.get(mac)
        return self.uplink_of(uid) if uid else None

    def uplink_of(self, uid):
        """(parent mac or None for the box, port on the parent, own port, medium) of a mesh node, or None."""
        p = self.graph["parent"].get(uid)
        if not p:
            return None
        parent = self.graph["nodes"][p["node"]]
        return (None if p["node"] == self.graph["root"] else parent["mac"], _iface_port(p["parent_if"]),
                _iface_port(p["own_if"]), _link_medium(p["type"], p["parent_if"], p["own_if"]), _iface_band(p["parent_if"]) or _iface_band(p["own_if"]))


def _equipment(raw, tree: _Tree, hosts: list) -> tuple:
    """(equipment, hardware address -> equipment id). The box is first."""
    info = _d(raw.get("info"))
    g = tree.graph
    box_id = oid("e", tree.box_mac or "box")
    by_mac = {tree.box_mac: box_id} if tree.box_mac else {}
    active = {h["mac"]: h.get("active") for h in hosts}
    box_name = text(info.get("model"), 48) or (g["nodes"][g["root"]]["name"] if g["root"] else None) or "?"
    out = [{"id": box_id, "name": box_name, "kind": "router", "model": tree.box_model, "firmware": tree.box_firmware,
            "mgmt_ip": tree.box_ip, "online": True, "pending": False, "uplink": None,
            "stats": {"cpu": None, "mem": None, "uptime_s": num(info.get("uptime_s")), "clients": None}}]
    macs = {uid: tree.mac_of(uid) for uid in tree.equipment_uids}
    for uid, mac in macs.items():
        by_mac[mac] = oid("e", mac)
    for uid, mac in macs.items():
        n = g["nodes"][uid]
        up = tree.uplink_of(uid)
        parent = (by_mac.get(up[0]) if up[0] else box_id) if up else None
        seen_active = [active[m] for m in n["macs"] if m in active]
        online = bool(up) or any(seen_active)                # a live link or an active host entry: the device answers
        out.append({"id": by_mac[mac], "name": n["name"] or n["model"] or "?", "kind": "ap", "model": n["model"],
                    "firmware": n["firmware"], "mgmt_ip": n["ip"], "online": online, "pending": False,
                    "uplink": {"device": parent, "port": up[1], "medium": up[3]} if parent else None,
                    "stats": {"cpu": None, "mem": None, "uptime_s": None, "clients": None}})
    return out, by_mac


def _network(raw, box_ip):
    lan = _d(raw.get("lan"))
    ip, mask = _ip(lan.get("ip")), lan.get("mask")
    cidr = None
    if ip and isinstance(mask, str):
        try:
            cidr = str(ipaddress.ip_network("%s/%s" % (ip, mask), strict=False))
        except ValueError:
            cidr = None
    if not cidr:
        return None
    first, last = _ip(lan.get("first")), _ip(lan.get("last"))
    on = lan.get("dhcp") is True
    return {"id": oid("n", "lan"), "name": "Home network", "cidr": cidr, "vlan": None, "zone": None, "purpose": "lan",
            "dhcp": {"on": on, "range": [first, last] if on and first and last else None}, "internet": True,
            "enabled": True, "isolated": False, "gateway_ip": ip, "management": True, "primary": True}


class _Wlan:
    """The wireless side of the collected replies: access points, clients by hardware address, the band a client is on."""

    def __init__(self, raw: dict):
        w = _d(raw.get("wlan"))
        self.aps = [a for a in _list(w.get("aps")) if isinstance(a.get("index"), int)]
        self.clients = {norm_mac(c.get("mac")): c for c in _list(w.get("clients")) if norm_mac(c.get("mac"))}
        self.bands = {a["band"] for a in self.aps if a.get("band") and a.get("enabled") is not False}

    def band_of(self, client):
        """Band of a client: what the reading said, else the one band its channel can be on among the bands the box sends."""
        if not client:
            return None
        if client.get("band") in BAND_OF_NUMBER.values():
            return client["band"]
        cand = _channel_bands(client.get("channel"))
        cand = cand & self.bands if self.bands else cand
        return next(iter(cand)) if len(cand) == 1 else None

    def ssid_for(self, band, guest: bool):
        """Name of the wireless network of this band and kind, only when there is exactly one (never a guess)."""
        names = {a["ssid"] for a in self.aps if a.get("ssid") and a.get("enabled") is not False and a.get("band") == band
                 and bool(a.get("guest")) == bool(guest)} if band else set()
        return next(iter(names)) if len(names) == 1 else None


def _guest_cidr(ips: list):
    """The smallest range (/24 down to /16) that holds every given address; the /24 of the first when none does."""
    addrs = []
    for ip in ips:
        try:
            a = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if a.version == 4:
            addrs.append(a)
    if not addrs:
        return None
    for prefix in range(24, 15, -1):
        net = ipaddress.ip_network("%s/%d" % (addrs[0], prefix), strict=False)
        if all(a in net for a in addrs):
            return str(net)
    return str(ipaddress.ip_network("%s/24" % addrs[0], strict=False))


def _guest_macs(hosts: list, wl: "_Wlan") -> set:
    return {h["mac"] for h in hosts if h.get("guest")} | {m for m, c in wl.clients.items() if c.get("guest")}


def _guest_network(hosts: list, wl: "_Wlan", home):
    """The guest access of the box as its own segment without a VLAN tag, or None when the box shows no guest access
    (no guest access point switched on, no guest device). The range comes from the addresses of the guest devices; the
    box's usual guest range is only assumed (``assumed``) when none shows. ``isolated`` is the client isolation as read
    (None when not known), ``via`` the ways guests come in (radio, lan: the guest LAN port), ``timed`` a timed guest access."""
    macs = _guest_macs(hosts, wl)
    on = [a for a in wl.aps if a.get("guest") and a.get("enabled") is not False]
    if not macs and not on:
        return None
    ips = [h.get("ip") for h in hosts if h["mac"] in macs] + [c.get("ip") for m, c in wl.clients.items() if m in macs]
    cidr = _guest_cidr([i for i in ips if i])
    assumed = cidr is None
    cidr = cidr or GUEST_DEFAULT_CIDR
    if home and ipaddress.ip_network(cidr).overlaps(ipaddress.ip_network(home["cidr"])):
        return None                                   # not a segment of its own on this box: its devices stay in the home network
    flags = [a["isolation"] for a in on if a.get("isolation") is not None]
    wired = any(_is_wired(h) for h in hosts if h["mac"] in macs and h["mac"] not in wl.clients)
    radio = bool(on) or any(m in wl.clients for m in macs) or any(h["mac"] in macs and not _is_wired(h) for h in hosts)
    return {"id": oid("n", "guest"), "name": "Guest network", "cidr": cidr, "vlan": None, "zone": None, "purpose": "guest",
            "dhcp": None, "internet": True, "enabled": bool(on) or bool(macs), "isolated": any(flags) if flags else None,
            "gateway_ip": None, "management": False, "primary": False, "assumed": assumed,
            "timed": any(a.get("timed") for a in on), "via": [v for v, yes in (("radio", radio), ("lan", wired)) if yes]}


def _ssids(wl: "_Wlan", net, gnet) -> list:
    """One entry per wireless network name and kind (a name on two radios is one network with two bands)."""
    out, by_key = [], {}
    for a in wl.aps:
        if not a.get("ssid"):
            continue
        guest = bool(a.get("guest"))
        key = (a["ssid"], guest)
        radio = {"band": a.get("band"), "channel": a.get("channel"), "standard": a.get("standard")}
        row = by_key.get(key)
        if row is None:
            home = gnet if guest else net
            row = {"id": oid("s", "%s|%d" % key), "name": a["ssid"], "network": home["id"] if home else None, "bands": [],
                   "security": a.get("security") or "other", "hidden": None, "enabled": a.get("enabled") is not False,
                   "guest": guest, "isolation": bool(a.get("isolation")), "timed": bool(a.get("timed")), "radios": []}
            by_key[key] = row
            out.append(row)
        else:
            row["enabled"] = row["enabled"] or a.get("enabled") is not False
            row["isolation"] = row["isolation"] or bool(a.get("isolation"))
            row["timed"] = row["timed"] or bool(a.get("timed"))
        if a.get("band") and a["band"] not in row["bands"]:
            row["bands"] = sorted(row["bands"] + [a["band"]])
        row["radios"].append(radio)
    return out[:MAX_ITEMS]


def _devices(raw, tree: _Tree, hosts: list, by_mac: dict, net, wl: "_Wlan" = None, gnet=None) -> list:
    wl = wl or _Wlan({})
    guests = _guest_macs(hosts, wl)
    box_id = by_mac.get(tree.box_mac) if tree.box_mac else oid("e", "box")
    cidr = ipaddress.ip_network(net["cidr"]) if net else None
    out, count = [], {}
    rows = []
    for h in hosts:
        if h["mac"] in by_mac or h["mac"] == tree.box_mac:
            continue                                            # a mesh device or the box itself is equipment
        wired, parent, port, band = _is_wired(h) and h["mac"] not in wl.clients, None, None, None
        up = tree.uplink_of_mac(h["mac"])
        if up:
            parent = by_mac.get(up[0]) if up[0] else box_id
            wired = up[3] == "wired" if up[3] else wired
            port, band = (up[1] if wired else None), (None if wired else up[4])
        elif h.get("active") and not tree.graph["root"]:
            parent = box_id                                      # no mesh data: the box is the nearest known device
            port = int(h["port"]) if wired and isinstance(h.get("port"), int) and h["port"] > 0 else None
        rows.append((h, wired, parent, port, band))
        if parent and port:
            count[(parent, port)] = count.get((parent, port), 0) + 1
    for h, wired, parent, port, band in rows[:MAX_ITEMS]:
        ip = _ip(h.get("ip"))
        net_id = net["id"] if net and ip and ipaddress.ip_address(ip).version == cidr.version and ipaddress.ip_address(ip) in cidr else None
        guest = h["mac"] in guests
        w = wl.clients.get(h["mac"]) if not wired else None
        if guest and gnet:
            net_id = gnet["id"]
        band = band or (wl.band_of(w) if w else None)
        ssid = wl.ssid_for(band, guest) if not wired else None
        out.append({"id": oid("c", h["mac"]), "name": text(h.get("name")) or "?", "kind": "client", "network": net_id, "ip": ip,
                    "fixed": False, "fixed_ip": None, "wired": wired,
                    "alone_on_port": bool(wired and parent and port and count.get((parent, port)) == 1),
                    "private_address": bool(int(h["mac"][:2], 16) & 2), "protected": None,
                    "parent": parent, "port": str(port) if port else None, "ssid": ssid, "band": band if not wired else None,
                    "blocked": False, "guest": guest, "online": bool(h.get("active")) or bool(w),
                    "network_by_port": False,
                    "signal_pct": w["signal"] if w else None, "rate_mbit": w["rate"] if w else None,
                    "channel": w["channel"] if w else None})
    return out


def _igd_wan(igd) -> list:
    """The one internet entry of the reading without an account: only the link of the gateway is known, not the connection."""
    link = igd.get("link")
    if link is None:
        return []
    up = link == "up"
    return [{"id": oid("w", "igd"), "name": "Internet", "type": "ip", "failover": None, "enabled": True,
             "up": up, "link": up, "latency_ms": None, "loss": None, "device": None}]


def igd_summary(igd) -> dict:
    """What the UPnP gateway told without an account (link rate in bit/s, the two 32 bit byte counters); never the external address."""
    igd = _d(igd)
    out = {"reading": "upnp-no-account"}
    for k in ("link", "access"):
        if text(igd.get(k), 24):
            out[k] = text(igd.get(k), 24)
    for k in ("up_bps", "down_bps", "sent", "received"):
        n = num(igd.get(k))
        if isinstance(n, (int, float)) and n >= 0:
            out[{"sent": "sent_bytes", "received": "received_bytes"}.get(k, k)] = int(n)
    return out


LINK_KEYS = ("access", "status", "max_down_bps", "max_up_bps", "sync_down_bps", "sync_up_bps", "brutto_down_bps", "brutto_up_bps",
             "tariff_down_bps", "tariff_up_bps")
DSL_KEYS = ("state", "modulation", "profile", "path", "rate_down_kbit", "rate_up_kbit", "max_down_kbit", "max_up_kbit", "snr_down_db",
            "snr_up_db", "atten_down_db", "atten_up_db", "crc", "fec", "resyncs", "errored_s", "severe_s")
FIBER_KEYS = ("mode", "level_dbm", "level_low_dbm", "level_high_dbm", "tx_dbm", "tx_low_dbm", "tx_high_dbm", "resyncs", "showtime_min",
              "errors_rx", "errors_tx", "uni", "gem_ports")
FLOW_KEYS = ("down_bps", "up_bps", "max_down_bps", "max_up_bps", "source")
PRIO_KEYS = ("realtime", "high", "default", "low")


def _pick(d, keys) -> dict:
    """Only the named keys of a reply row, numbers and short texts only (nothing else of a reply reaches the state)."""
    out = {}
    for k in keys:
        v = _d(d).get(k)
        out[k] = v if isinstance(v, (int, float)) and not isinstance(v, bool) else text(v, 32) if isinstance(v, str) else None
    return out


def _internet(raw):
    """The internet line (see the module paper) as a dict of the neutral state, or None when the box told nothing of it."""
    i = _d(raw.get("internet"))
    link, dsl, fiber, flow, ipv6 = (_d(i.get(k)) for k in ("link", "dsl", "fiber", "flow", "ipv6"))
    if not (link or dsl or fiber or flow or ipv6):
        return None
    access = link.get("access") if link.get("access") in ACCESS_VALUES else ("dsl" if dsl else "fiber" if fiber else None)
    out = {"v": 1, "access": access, "link": _pick(link, LINK_KEYS) if link else None, "dsl": None, "fiber": None, "flow": None,
           "ipv6": None}
    if dsl and access in ("dsl", None):
        out["dsl"] = _pick(dsl, DSL_KEYS)
    if fiber and access in ("fiber", None):
        out["fiber"] = _pick(fiber, FIBER_KEYS)
    if flow:
        out["flow"] = _pick(flow, FLOW_KEYS)
        out["flow"]["prio"] = _pick(flow.get("prio"), PRIO_KEYS) if isinstance(flow.get("prio"), dict) else None
    if ipv6:
        out["ipv6"] = {"status": text(ipv6.get("status"), 24), "uptime_s": _count(ipv6.get("uptime_s"))}
    return out


def _wans(raw, internet=None) -> list:
    out, seen = [], set()
    flow = _d(_d(internet).get("flow"))
    access = _d(internet).get("access")
    for w in _list(raw.get("wans")):
        kind = text(w.get("kind"), 8) or "ip"
        status = str(w.get("status") or "").lower()
        if status in ("", "unconfigured") or kind in seen:
            continue
        seen.add(kind)
        up = status == "connected"
        row = {"id": oid("w", kind), "name": "Internet", "type": "ppp" if kind == "ppp" else "ip", "failover": None, "enabled": True,
               "up": up, "link": up, "latency_ms": None, "loss": None, "device": None}
        if len(out) == 0:                                    # the first connection carries what the line measures
            if access in ("cable", "mobile"):
                row["kind"] = "cable" if access == "cable" else "cellular"
            if up and flow.get("down_bps") is not None:
                row["rx_bps"] = flow["down_bps"]
            if up and flow.get("up_bps") is not None:
                row["tx_bps"] = flow["up_bps"]
        out.append(row)
    return out


# ---------------------------------------------------------------------------- checks
SNR_WARN_DB = 6.0           # below this noise margin a DSL line has little room left (warn), below SNR_ALERT_DB it is about to drop
SNR_ALERT_DB = 3.0
FIBER_MARGIN_DB = 2.0       # an optical level closer than this to one of its thresholds is a warning, beyond it an alert
AREAS_DENIED = ("device", "lan", "wan", "mesh", "wlan", "guest", "internet")


def findings(state: dict, denied=()) -> list:
    """Plain checks, most important first. Kinds (texts in the translations as fwr.finding.<kind>):
    ``wan_down``, ``mesh_device_offline``, ``guest_timed`` (the guest access switches itself off), ``no_vlan`` (the box
    separates only home and guest network, a note while a guest network is there), and a note per area the account may
    not read (``denied_device``, ``denied_lan``, ``denied_wan``, ``denied_mesh``, ``denied_wlan``, ``denied_guest``, ``denied_internet``),
    and the plain checks of the line (XF4): ``line_snr_low`` (the noise margin of a DSL line is below what the line needs),
    ``fiber_level_low`` / ``fiber_level_high`` (the optical level is near or beyond one of its thresholds)."""
    out = []

    def add(kind, level, subject, **params):
        out.append({"id": oid("f", "%s:%s" % (kind, subject)), "kind": kind, "level": level, "subject": subject, "params": params})

    for w in state.get("wans") or []:
        if w.get("up") is False:
            add("wan_down", "alert", w["id"], wan=w.get("name"))
    for e in state.get("equipment") or []:
        if not e.get("online") and not e.get("pending") and e.get("kind") != "router":
            add("mesh_device_offline", "warn", e["id"], device=e.get("name"))
    inet = _d(state.get("internet"))
    dsl, fiber = _d(inet.get("dsl")), _d(inet.get("fiber"))
    snr = [v for v in (dsl.get("snr_down_db"), dsl.get("snr_up_db")) if isinstance(v, (int, float))]
    if snr and dsl.get("state") in (None, "Up") and min(snr) < SNR_WARN_DB:
        add("line_snr_low", "alert" if min(snr) < SNR_ALERT_DB else "warn", "line", snr=min(snr))
    level, low, high = fiber.get("level_dbm"), fiber.get("level_low_dbm"), fiber.get("level_high_dbm")
    if isinstance(level, (int, float)):
        if isinstance(low, (int, float)) and level - low < FIBER_MARGIN_DB:
            add("fiber_level_low", "alert" if level < low else "warn", "line", dbm=level, limit=low)
        if isinstance(high, (int, float)) and high - level < FIBER_MARGIN_DB:
            add("fiber_level_high", "alert" if level > high else "warn", "line", dbm=level, limit=high)
    for n in state.get("networks") or []:
        if n.get("purpose") == "guest":
            if n.get("timed"):
                add("guest_timed", "info", n["id"])
            add("no_vlan", "info", n["id"])
    for area in AREAS_DENIED:
        if area in (denied or ()):
            add("denied_%s" % area, "info", area)
    order = {"alert": 0, "warn": 1, "info": 2}
    out.sort(key=lambda f: order[f["level"]])
    return out


# ---------------------------------------------------------------------------- the whole state
def to_neutral(raw: dict) -> dict:
    """Neutral model v2 from whatever replies are present. Raises nothing for missing areas (they stay empty)."""
    raw = raw if isinstance(raw, dict) else {}
    tree = _Tree(raw)
    hosts = _hosts(raw)
    eq, by_mac = _equipment(raw, tree, hosts)
    igd = _d(raw.get("igd"))
    net = _network(raw, tree.box_ip)
    wl = _Wlan(raw)
    gnet = _guest_network(hosts, wl, net)
    devices = _devices(raw, tree, hosts, by_mac, net, wl, gnet)
    internet = _internet(raw)
    clients_of = {}
    for d in devices:
        if d["parent"] and d["online"]:
            clients_of[d["parent"]] = clients_of.get(d["parent"], 0) + 1
    for e in eq:
        e["stats"]["clients"] = clients_of.get(e["id"])
    state = {"v": 2, "zones": [], "networks": [n for n in (net, gnet) if n], "devices": devices, "equipment": eq, "ports": [],
             "policies": [], "ssids": _ssids(wl, net, gnet), "dhcp_reservations": [], "port_forwards": [], "wans": _wans(raw, internet) or _igd_wan(igd), "vpn": [],
             "raw": [], "acl_digest": [], "allow": []}
    # the night report keeps no device list between nights (core drops ``devices``): the opaque ids are what it compares
    state["known_hosts"] = sorted(d["id"] for d in devices)[:MAX_ITEMS]
    if internet:
        state["internet"] = internet
    state["findings"] = findings(state, raw.get("denied"))
    state["controller"] = {"version": tree.box_firmware or "", "class": CONTROLLER_CLASS, "apis": ["official"],
                           "site": None, "mesh_schema": tree.graph["schema"], "mesh": bool(tree.graph["root"]),
                           "segments": "home_guest"}      # the box separates a home and a guest network only: no VLAN
    if igd:
        state["controller"]["upnp"] = igd_summary(igd)
    return state


def topology_event(raw: dict, t: float) -> dict:
    """The topology observation for the core: same shape as the generic controller source (so the resolver ranks
    it as ``controller`` and merges it with manual links, LLDP and address tables). Only devices that are active
    now appear as clients."""
    raw = raw if isinstance(raw, dict) else {}
    tree = _Tree(raw)
    hosts = _hosts(raw)
    wl = _Wlan(raw)
    guests = _guest_macs(hosts, wl)
    devices, clients = [], []
    box_mac = tree.box_mac
    if box_mac:
        devices.append({"mac": box_mac, "ip": tree.box_ip, "name": name_str(_d(raw.get("info")).get("model"), tree.box_model),
                        "role": "router", "model": name_str(tree.box_model), "uplink": None})
    eq_macs = {box_mac} if box_mac else set()
    for uid in tree.equipment_uids:
        n = tree.graph["nodes"][uid]
        mac = tree.mac_of(uid)
        eq_macs.add(mac)
        up = tree.uplink_of(uid)
        parent = (up[0] or box_mac) if up else None
        devices.append({"mac": mac, "ip": n["ip"], "name": name_str(n["name"], n["model"]), "role": "ap", "model": name_str(n["model"]),
                        "uplink": {"mac": parent, "port": str(up[1]) if up[1] else None, "own_port": str(up[2]) if up[2] else None,
                                   "medium": up[3]} if parent else None})
    for h in hosts:
        mac = h["mac"]
        if mac in eq_macs or not h.get("active"):
            continue
        wired, parent, port, band = _is_wired(h) and mac not in wl.clients, None, None, None
        up = tree.uplink_of_mac(mac)
        if up:
            parent = up[0] or box_mac
            wired = up[3] == "wired" if up[3] else wired
            port, band = (up[1] if wired else None), (None if wired else up[4])
        elif not tree.graph["root"]:
            parent = box_mac
            port = int(h["port"]) if wired and isinstance(h.get("port"), int) and h["port"] > 0 else None
        if not parent:
            continue
        band = band or (wl.band_of(wl.clients.get(mac)) if not wired else None)
        clients.append({"mac": mac, "ip": _ip(h.get("ip")), "name": name_str(h.get("name")), "medium": "wired" if wired else "radio",
                        "parent_mac": parent, "port": str(port) if port else None, "band": band if not wired else None,
                        "ssid": wl.ssid_for(band, mac in guests) if not wired else None})
    return {"type": "topology", "source": "controller", "t": t, "devices": _unique(devices, 1000), "clients": _unique(clients, MAX_ITEMS)}
