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
    ui        {update, version}                      UserInterface GetInfo: a new firmware is offered for the box (and which
                                                     version; the download address is never read)
    hosts     [{ip, mac, active, name, interface, port, speed, guest, model, update}]   the host list (every device the box
                                                     knows; ``update`` = the box offers a new firmware for that device)
    mesh      {schema_version, nodes: [...]}          the mesh topology (JSON, every schema version from 1.0 to 8.7: a field a
                                                     version does not have is unknown, never 0)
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

    equipment     the box, the mesh devices that are not the box (repeaters, powerline) and the switches the box learned over
                  LLDP, with uplink (port, medium, link rate in kbit/s, wireless signal in dBm), state, radios (channel,
                  width, utilisation, noise per access point interface) and whether a new firmware is offered
    ports         the LAN ports of the box, the repeaters and the LLDP switches (link, speed, uplink, loop block)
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

from ... import wifisignal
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


LINK_LOCAL = ipaddress.ip_network("169.254.0.0/16")


def _ip(value):
    """An address as text, None when it is none - or when it is link-local: every device of the family also answers on
    169.254.1.1 (and an automatic address of that range says nothing about the network), so such an address is never
    taken as the address of the box, a mesh device or a host."""
    out = ip_str(value if isinstance(value, str) else None)
    if out and ipaddress.ip_address(out).version == 4 and ipaddress.ip_address(out) in LINK_LOCAL:
        return None
    return out


def link_local(value) -> bool:
    """True for an IPv4 address of the link-local range (169.254.0.0/16)."""
    try:
        a = ipaddress.ip_address(str(value or "").strip())
    except ValueError:
        return False
    return a.version == 4 and a in LINK_LOCAL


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


# Field readers of the mesh list. A field a schema version does not have, null, 255 ("unknown" in the schema) or a value that
# cannot be a reading is None - never 0, so "unknown" never shows up as a dead link or a silent radio.
UNKNOWN_BYTE = 255
MAX_KBPS = 100_000_000              # 100 Gbit/s: more is not a link rate but a broken field


def _int(value):
    n = num(value)
    return int(n) if isinstance(n, (int, float)) and n == int(n) else None


def kbps(value):
    """A link rate in kbit/s (the unit of the mesh list), None when it is missing, 0 or senseless."""
    n = _int(value)
    return n if n is not None and 0 < n <= MAX_KBPS else None


def percent(value):
    """A percentage 0..100; 255 (the schema's "unknown") and everything else is None."""
    n = _int(value)
    return n if n is not None and 0 <= n <= 100 else None


def rcpi_dbm(value):
    """Receive channel power (RCPI, IEEE 802.11 encoding 0..220 in steps of half a dB: dBm = RCPI/2 - 110) as whole dBm.
    255 is "unknown"; a negative number is taken as dBm already (some firmware versions); both go through the one cleaning
    rule of the signal readings (-100..-10, else None)."""
    n = _int(value)
    if n is None or n == UNKNOWN_BYTE:
        return None
    return wifisignal.clean(n / 2.0 - 110 if 0 <= n <= 220 else n if n < 0 else None)


def rsni_db(value):
    """Receive signal to noise indicator (RSNI, IEEE 802.11 encoding: dB = RSNI/2 - 10) in dB, one decimal; 255 is unknown."""
    n = _int(value)
    return round(n / 2.0 - 10, 1) if n is not None and 0 <= n <= 220 else None


def width_mhz(value):
    """``80 MHz`` -> 80 (``80+80 MHz`` -> 160); None for ``INVALID``, null or anything else."""
    m = re.fullmatch(r"(\d{2,3})(?:\+(\d{2,3}))? ?MHz", str(value or "").strip(), re.I)
    return int(m.group(1)) + int(m.group(2) or 0) if m else None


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
                    "guest": flag(f.get("X_AVM-DE_Guest")), "model": f.get("X_AVM-DE_Model"),
                    "update": flag(f.get("X_AVM-DE_UpdateAvailable"))})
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


def parse_forward(out):
    """One port forwarding (WANIPConnection/WANPPPConnection ``GetGenericPortMappingEntry``, fields NewExternalPort,
    NewProtocol, NewInternalPort, NewInternalClient, NewEnabled, NewPortMappingDescription, NewRemoteHost, NewLeaseDuration;
    the two papers WAN_IP_Connection and WAN_PPP_Connection). None when the entry carries no usable target. The address
    the box answers to (``NewRemoteHost``) is only noted as *limited to one source*, never kept."""
    out = _d(out)
    ip, ext, internal = _ip(out.get("NewInternalClient")), num(out.get("NewExternalPort")), num(out.get("NewInternalPort"))
    proto = str(out.get("NewProtocol") or "").strip().lower()
    if not ip or not isinstance(ext, int) or not 0 <= ext <= 65535:
        return None
    if not isinstance(internal, int) or not 0 <= internal <= 65535:
        internal = ext
    return {"proto": proto if proto in ("tcp", "udp") else "tcp_udp", "wan_port": ext, "dst_ip": ip, "dst_port": internal,
            "enabled": flag(out.get("NewEnabled")) is not False, "name": text(out.get("NewPortMappingDescription"), 48),
            "source_limited": bool(str(out.get("NewRemoteHost") or "").strip()),
            "timed": (num(out.get("NewLeaseDuration")) or 0) > 0}


def _forwards(raw, devices: list) -> list:
    """Neutral ``port_forwards`` (external port to device and port) with the device each one points at (by address)."""
    by_ip = {d["ip"]: d for d in devices if d.get("ip")}
    out, seen = [], set()
    for f in _list(raw.get("forwards"))[:MAX_ITEMS]:
        if not isinstance(f, dict) or not f.get("dst_ip"):
            continue
        key = "%s:%s:%s:%s" % (f.get("proto"), f.get("wan_port"), f.get("dst_ip"), f.get("dst_port"))
        if key in seen:
            continue
        seen.add(key)
        dev = by_ip.get(f["dst_ip"])
        out.append({"id": oid("p", key), "name": text(f.get("name"), 48) or "%s/%s" % (f.get("proto"), f.get("wan_port")),
                    "proto": f.get("proto") or "tcp_udp", "wan_port": str(f.get("wan_port")), "dst_ip": f["dst_ip"],
                    "dst_port": str(f.get("dst_port")), "enabled": bool(f.get("enabled")),
                    "source_limited": bool(f.get("source_limited")), "timed": bool(f.get("timed")),
                    "device": dev["id"] if dev else None, "device_name": dev["name"] if dev else None})
    return out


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


def _chassis(n):
    """Chassis id of a node as a hardware address (LLDP chassis id of subtype MAC address), None otherwise."""
    d = n.get("device_id")
    if isinstance(d, dict) and str(d.get("subtype") or "").upper() == "MAC_ADDRESS":
        return norm_mac(d.get("value"))
    return None


def _caps(n) -> set:
    out = set()
    for key in ("device_capabilities", "enabled_device_capabilities"):
        rows = n.get(key)
        out |= {str(c).strip().lower() for c in rows[:32] if isinstance(c, str)} if isinstance(rows, list) else set()
    return out


def _iface(i) -> dict:
    """One interface of a node: what the faceplate and the radio view need. Fields of the other kind stay None."""
    name = text(i.get("name"), 32)
    typ = str(i.get("type") or "").upper()
    ch = _d(i.get("current_channel_info"))
    out = {"uid": text(i.get("uid"), 64), "name": name, "type": typ, "port": _iface_port(name), "band": _iface_band(name),
           "link": flag(i.get("link_detected")), "rate": kbps(i.get("cur_data_rate")), "upstream": flag(i.get("is_upstream")),
           "blocked": str(i.get("blocking_state") or "").upper() == "BLOCKED", "lldp": flag(i.get("lldp_active")),
           "opmode": str(i.get("opmode") or "").upper(), "ssid": text(i.get("ssid"), 32), "channel": _int(i.get("current_channel")),
           "width": width_mhz(ch.get("channel_width")), "util": percent(i.get("channel_utilization")),
           "noise": rcpi_dbm(i.get("anpi"))}
    if out["channel"] is not None and not 0 < out["channel"] < 400:
        out["channel"] = None
    return out


def mesh_graph(mesh) -> dict:
    """Parsed mesh topology: ``{"nodes": {uid: node}, "links": [...], "root": uid, "parent": {uid: link info}}``.

    A node is ``{uid, mac, macs, chassis, ip, name, model, firmware, role, meshed, lldp, switch, ifaces, ifdata}``. A link
    carries the two node uids, the two interface names and uids and the readings of the link (rates in kbit/s, wireless
    receive power and signal-to-noise, availability); it is oriented from the box (the mesh master) outwards, whatever order
    the document lists the two ends in. Links that are not connected are ignored. Empty graph when the document has no
    usable nodes.

    Fields follow the AVM mesh schema (``Mesh-Topology_Schema_v8.7.json``): ``node_links[]`` ``cur_data_rate_rx`` is the rate
    from node 2 to node 1 and ``cur_data_rate_tx`` from node 1 to node 2 (kbit/s), ``rx_rcpi`` is the power measured at node 1,
    ``tx_rcpi`` the one measured at node 2, ``learned_via_lldp`` marks a cable the box learned over LLDP. Older schema versions
    lack some of these; a missing field is None."""
    out = {"nodes": {}, "links": [], "root": None, "parent": {}, "schema": None, "if_links": {}}
    m = _d(mesh)
    out["schema"] = text(m.get("schema_version"), 16)
    ifaces = {}                                                  # interface uid -> (node uid, interface)
    for n in _list(m.get("nodes")):
        uid = text(n.get("uid"), 64)
        if not uid or uid in out["nodes"]:
            continue
        macs = {norm_mac(n.get("device_mac_address"))} - {None}
        chassis = _chassis(n)
        if chassis:
            macs.add(chassis)
        role = str(n.get("mesh_role") or "").lower()
        node = {"uid": uid, "mac": norm_mac(n.get("device_mac_address")), "chassis": chassis, "ip": _node_ip(n),
                "name": text(n.get("device_name"), 64), "model": text(n.get("device_model"), 48),
                "firmware": fritzos_version(n.get("device_firmware_version")), "role": role,
                "meshed": bool(n.get("is_meshed")) or role in ("master", "slave"), "ifaces": [], "ifdata": {}, "macs": macs,
                "lldp": bool(text(n.get("device_name_lldp"), 64)),
                "klass": str(n.get("device_class_user") or n.get("device_class") or "").upper(), "caps": _caps(n)}
        for i in _list(n.get("node_interfaces")):
            iu = text(i.get("uid"), 64)
            if norm_mac(i.get("mac_address")):
                macs.add(norm_mac(i["mac_address"]))
            if iu:
                ifaces[iu] = (uid, text(i.get("name"), 32))
                node["ifaces"].append(iu)
                node["ifdata"][iu] = _iface(i)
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
                row = {"a": a, "b": b, "ia": (ifaces.get(ia) or (None, None))[1], "ib": (ifaces.get(ib) or (None, None))[1],
                       "ua": ia, "ub": ib, "type": str(lk.get("type") or "").upper(),
                       "lldp": flag(lk.get("learned_via_lldp")) is True,
                       "rate_rx": kbps(lk.get("cur_data_rate_rx")), "rate_tx": kbps(lk.get("cur_data_rate_tx")),
                       "max_rx": kbps(lk.get("max_data_rate_rx")), "max_tx": kbps(lk.get("max_data_rate_tx")),
                       "avail_rx": percent(lk.get("cur_availability_rx")), "avail_tx": percent(lk.get("cur_availability_tx")),
                       "rcpi_1": rcpi_dbm(lk.get("rx_rcpi")), "rcpi_2": rcpi_dbm(lk.get("tx_rcpi")),
                       "rsni_1": rsni_db(lk.get("rx_rsni")), "rsni_2": rsni_db(lk.get("tx_rsni"))}
                out["links"].append(row)
                for u in (ia, ib):
                    if u:
                        out["if_links"].setdefault(u, []).append(row)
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
                            out["parent"][there] = {"node": here, "parent_if": ih, "own_if": it, "type": lk["type"],
                                                    "facts": link_facts(lk, here == lk["a"]), "lldp": lk["lldp"]}
                            nxt.append(there)
            frontier = nxt
    for uid, n in out["nodes"].items():                          # a switch the box learned over LLDP (not a mesh device)
        n["switch"] = bool(not n["meshed"] and uid in out["parent"] and (n["klass"] == "NETWORK_SWITCH"
                           or ((n["lldp"] or out["parent"][uid]["lldp"]) and "bridge" in n["caps"])))
    return out


def link_facts(lk: dict, parent_is_first: bool) -> dict:
    """The readings of a link seen from the parent (the end nearer to the box): rates toward the child (``down``) and from it
    (``up``) in kbit/s, the wireless receive power at the parent (the access point's reading of its client, W2) with the
    child's reading as a fallback, the signal-to-noise at the same end and the lower of the two availabilities (percent). ``None`` for every reading the box did not give."""
    if parent_is_first:       # parent is node 1: tx = node 1 -> node 2 = down; rx at node 1 = the parent's reading
        down, up, mdown, mup = lk["rate_tx"], lk["rate_rx"], lk["max_tx"], lk["max_rx"]
        sig, snr = (lk["rcpi_1"], lk["rsni_1"]) if lk["rcpi_1"] is not None else (lk["rcpi_2"], lk["rsni_2"])
    else:
        down, up, mdown, mup = lk["rate_rx"], lk["rate_tx"], lk["max_rx"], lk["max_tx"]
        sig, snr = (lk["rcpi_2"], lk["rsni_2"]) if lk["rcpi_2"] is not None else (lk["rcpi_1"], lk["rsni_1"])
    known = [v for v in (lk["avail_rx"], lk["avail_tx"]) if v is not None]
    return {"down": down, "up": up, "max_down": mdown, "max_up": mup, "signal": sig, "snr": snr,
            "avail": min(known) if known else None}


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


WAN_IDLE = ("", "unconfigured")


def operating_mode(raw: dict, tree) -> tuple:
    """How the box runs: ``(mode, signals, upstream address)``. ``mode`` is ``router`` (the gateway of its network: own
    internet connection, own home network), ``ip_client`` (behind another router: access point, phone system and DECT base
    only) or ``unknown`` (the account may read neither the LAN settings nor the internet connection: the box is then shown
    as before, as the router).

    Signals (all read with the calls the reader makes anyway, nothing extra is asked):

    * ``router_elsewhere`` - the default router the box hands out (``NewIPRouters``) is not the box: not the address Lanloom
      reads it at or the one its own mesh node has, or the host list names that address with a hardware address that is
      not one of the box's;
    * ``no_wan`` - no internet connection service of the box is configured (none answers, or each says ``Unconfigured``);
    * ``dhcp_off`` - the box hands out no addresses;
    * ``mesh_repeater`` - the box's own node is a repeater (role ``slave``) of a mesh: never the gateway;
    * ``access_ip_client`` - the internet line itself says the box reaches the internet through another router (the access
      kind ``IP-Client`` of the line properties, XF4).

    ``ip_client`` needs ``mesh_repeater``, ``router_elsewhere`` or ``access_ip_client``, or ``no_wan`` together with
    ``dhcp_off``. The mesh list of
    the family carries no counters of an internet line, so the mesh master alone tells nothing about the mode."""
    lan = _d(raw.get("lan"))
    denied = set(raw.get("denied") or ())
    signals = []
    routers = [r for r in (_ip(x) for x in (lan.get("routers") or [lan.get("ip")])[:4]) if r]
    own_ips = {x for x in (_ip(raw.get("addr")), (tree.graph["nodes"].get(tree.own) or {}).get("ip") if tree.own else None)
               if x and ipaddress.ip_address(x).version == 4}      # the routers the box hands out are IPv4 addresses
    box_macs = set((tree.graph["nodes"].get(tree.own) or {}).get("macs") or ()) if tree.own else set()
    if norm_mac(raw.get("lan_mac")):
        box_macs.add(norm_mac(raw.get("lan_mac")))
    upstream = None
    if routers:
        seen_elsewhere = [r for r in routers for h in _list(raw.get("hosts"))
                          if _ip(h.get("ip")) == r and norm_mac(h.get("mac")) and norm_mac(h.get("mac")) not in box_macs]
        if (own_ips and not own_ips & set(routers)) or seen_elsewhere:
            signals.append("router_elsewhere")
            upstream = (seen_elsewhere or [r for r in routers if r not in own_ips] or [None])[0]
    wans = _list(raw.get("wans"))
    wan_read = "wans" in raw and "wan" not in denied
    if wan_read and all(str(w.get("status") or "").strip().lower() in WAN_IDLE for w in wans):
        signals.append("no_wan")
    if lan.get("dhcp") is False:
        signals.append("dhcp_off")
    if tree.role == "slave":
        signals.append("mesh_repeater")
    if _d(_d(raw.get("internet")).get("link")).get("access") == "ip_client":
        signals.append("access_ip_client")
    if {"mesh_repeater", "router_elsewhere", "access_ip_client"} & set(signals) or {"no_wan", "dhcp_off"} <= set(signals):
        return "ip_client", signals, upstream
    if not lan and not wan_read and not _d(raw.get("internet")).get("link"):
        return "unknown", signals, None
    return "router", signals, None


class _Tree:
    """Who hangs where, from the mesh topology when there is one, else everything on the box.

    ``own`` is the node of the device Lanloom talks to: the mesh master as a rule, but a repeater (or a second box of the
    mesh) with a TR-064 interface of its own hands out the same mesh list, and there the own node is found by its LAN
    hardware address or the address Lanloom reads it at. The box is always the own node; the mesh master is then one more
    device of the mesh. ``upstream`` holds the nodes on the far side of the own node's uplink port when the box runs behind
    another router (``ip_client``): they are the other router's side and never hang below the box."""

    def __init__(self, raw: dict, mode: str = None):
        self.graph = mesh_graph(raw.get("mesh"))
        g = self.graph
        self.by_mac = {}                                        # hardware address -> node uid
        for uid, n in g["nodes"].items():
            for mac in n["macs"]:
                self.by_mac.setdefault(mac, uid)
        info = _d(raw.get("info"))
        self.root = g["root"]
        self.own = self._own_node(raw) or self.root
        own = g["nodes"][self.own] if self.own else {}
        self.addr = own.get("ip") or _ip(raw.get("addr"))     # the box's own address: its mesh node, else where Lanloom reads it
        self.role = own.get("role") or None                    # the box's own role in the mesh (master, slave) when it has one
        self.mode, self.signals, self.upstream_ip = operating_mode(raw, self) if mode is None else (mode, [], None)
        lan_ip = _ip(_d(raw.get("lan")).get("ip"))
        # the box's address: in router mode the first IPRouter is the box itself; behind another router it is that router,
        # so the box is then the address Lanloom reads it at (or what the mesh list gives its own node)
        self.box_ip = (self.addr or None) if self.mode == "ip_client" else lan_ip
        self.box_mac = own.get("mac") or norm_mac(raw.get("lan_mac"))
        # without the device information (the account may not read it) model and firmware come from the own mesh node
        self.box_model = text(info.get("model"), 48) or own.get("model")
        self.box_firmware = text(info.get("firmware"), 32) or own.get("firmware")
        self.uplink_port = self._uplink_port()
        self.upstream = self._upstream_nodes() if self.mode == "ip_client" else set()
        # meshed devices other than the box (repeaters, powerline adapters of the mesh, the mesh master when the box is a
        # repeater; also when no link is up) and the switches the box learned over LLDP (a link is the proof that they are
        # there) - but nothing on the other router's side
        self.equipment_uids = [u for u, n in g["nodes"].items() if u != self.own and (n["mac"] or n["macs"])
                               and (n["meshed"] or n["switch"]) and u not in self.upstream]

    def _own_node(self, raw):
        g = self.graph
        mac = norm_mac(raw.get("lan_mac"))
        addr = _ip(raw.get("addr"))
        hit = next((u for u, n in g["nodes"].items() if mac and mac in n["macs"] and (n["meshed"] or u == g["root"])), None)
        return hit or next((u for u, n in g["nodes"].items() if addr and n["ip"] == addr and (n["meshed"] or u == g["root"])), None)

    def _uplink_port(self):
        """LAN port of the box that leads to the other router: the interface the mesh list marks as upstream; behind another
        router without that mark LAN 1 (the port the family's IP client mode uses for the shared connection)."""
        if not self.own:
            return 1 if self.mode == "ip_client" else None
        n = self.graph["nodes"][self.own]
        for iu in n["ifaces"]:
            d = n["ifdata"][iu]
            if d["type"] == "LAN" and d["upstream"] is True and d["port"]:
                return d["port"]
        return 1 if self.mode == "ip_client" else None

    def _upstream_nodes(self) -> set:
        """Nodes reached through the box's uplink port (and everything behind them, the box itself excluded)."""
        g = self.graph
        if not self.own or not self.uplink_port:
            return set()
        n = g["nodes"][self.own]
        start = set()
        for iu in n["ifaces"]:
            if n["ifdata"][iu]["type"] == "LAN" and n["ifdata"][iu]["port"] == self.uplink_port:
                for lk in g["if_links"].get(iu, []):
                    start.add(lk["b"] if lk["a"] == self.own else lk["a"])
        out, frontier = set(start), list(start)
        while frontier:
            cur = frontier.pop()
            for lk in g["links"]:
                for here, there in ((lk["a"], lk["b"]), (lk["b"], lk["a"])):
                    if here == cur and there != self.own and there not in out:
                        out.add(there)
                        frontier.append(there)
        return out

    def upstream_neighbor(self):
        """(hardware address, port on that device) of the node directly on the box's uplink port, or None."""
        g = self.graph
        if not self.own or not self.upstream:
            return None
        n = g["nodes"][self.own]
        for iu in n["ifaces"]:
            if n["ifdata"][iu]["type"] == "LAN" and n["ifdata"][iu]["port"] == self.uplink_port:
                for lk in g["if_links"].get(iu, []):
                    other, oif = (lk["b"], lk["ib"]) if lk["a"] == self.own else (lk["a"], lk["ia"])
                    if other in self.upstream and self.mac_of(other):
                        return self.mac_of(other), _iface_port(oif)
        return None

    def mac_of(self, uid):
        n = self.graph["nodes"][uid]
        return (n["chassis"] if n["switch"] else None) or n["mac"] or next(iter(sorted(n["macs"])), None)

    def uplink_of_mac(self, mac):
        """The uplink of the mesh node that owns this hardware address (see ``uplink_of``), None when there is none or the
        node is on the other router's side."""
        uid = self.by_mac.get(mac)
        return self.uplink_of(uid) if uid and uid not in self.upstream else None

    def uplink_of(self, uid):
        """(parent mac or None for the box, port on the parent, own port, medium, band) of a mesh node, or None. The mesh
        list is a tree from the mesh master: below a repeater's own connection the box is that repeater, the master one more
        device."""
        if uid == self.own:
            return None
        p = self.graph["parent"].get(uid)
        if not p or p["node"] in self.upstream:
            return None
        if p["node"] == self.own and self.uplink_port and _iface_port(p["parent_if"]) == self.uplink_port and self.mode == "ip_client":
            return None                                         # on the box's uplink port: the other router's side
        return (None if p["node"] == self.own else self.mac_of(p["node"]), _iface_port(p["parent_if"]),
                _iface_port(p["own_if"]), _link_medium(p["type"], p["parent_if"], p["own_if"]), _iface_band(p["parent_if"]) or _iface_band(p["own_if"]))

    def own_uplink(self):
        """Uplink of the box itself inside the mesh (a repeater's connection: towards the mesh master), else None."""
        if not self.own or self.own == self.root:
            return None
        p = self.graph["parent"].get(self.own)
        if not p:
            return None
        return (self.mac_of(p["node"]), _iface_port(p["parent_if"]), _iface_port(p["own_if"]),
                _link_medium(p["type"], p["parent_if"], p["own_if"]), _iface_band(p["parent_if"]) or _iface_band(p["own_if"]))

    def facts_of_mac(self, mac) -> dict:
        """Readings of the link a node hangs on (see ``link_facts``), empty when it is not in the mesh."""
        uid = self.by_mac.get(mac)
        p = self.graph["parent"].get(uid) if uid else None
        return p["facts"] if p else {}


def _view_rates(facts: dict):
    """Link rates of a link in kbit/s as the topology carries them (only the readings that exist), None when there are none."""
    out = {k: facts[k] for k in ("down", "up", "max_down", "max_up") if facts.get(k) is not None}
    return {"down_kbps" if k == "down" else "up_kbps" if k == "up" else k + "_kbps": v for k, v in out.items()} or None


def _update_flags(raw, tree: _Tree, hosts: list) -> dict:
    """node uid -> (offered, version) for every mesh node the host list or the device information says something about."""
    out = {}
    ui = _d(raw.get("ui"))
    if tree.own and ui.get("update") is not None:
        out[tree.own] = (ui["update"], text(ui.get("version"), 32) if ui["update"] else None)
    for h in hosts:
        uid = tree.by_mac.get(h["mac"])
        if uid and uid != tree.own and h.get("update") is not None:
            out.setdefault(uid, (h["update"], None))
    return out


def _radios(tree: _Tree, uid: str, equipment: set) -> list:
    """Access point interfaces of a node as radio cells (guest networks left out): band, channel, width, utilisation, noise,
    the network name and how many clients hang on it now. One cell per band."""
    g = tree.graph
    n = g["nodes"][uid]
    out, seen = [], set()
    for iu in n["ifaces"]:
        d = n["ifdata"][iu]
        if d["type"] != "WLAN" or not d["opmode"].startswith("AP") or "GUEST" in d["opmode"] or not d["band"] or d["band"] in seen:
            continue
        seen.add(d["band"])
        clients = 0
        for lk in g["if_links"].get(iu, []):
            other = lk["b"] if lk["a"] == uid else lk["a"]
            if (g["parent"].get(other) or {}).get("node") == uid and other not in equipment:
                clients += 1
        out.append({"band": d["band"], "channel": d["channel"], "clients": clients, "ssid": d["ssid"], "width": d["width"],
                    "util": d["util"], "noise": d["noise"]})
    return out[:6]


def _equipment(raw, tree: _Tree, hosts: list) -> tuple:
    """(equipment, hardware address -> equipment id). The box is first: a router (``function: router``) when it is the
    gateway of its network, an access point and phone system (``kind: ap``, ``function: ap_phone``) when it runs behind
    another router or is a repeater of a mesh."""
    info = _d(raw.get("info"))
    g = tree.graph
    box_id = oid("e", tree.box_mac or "box")
    by_mac = {tree.box_mac: box_id} if tree.box_mac else {}
    active = {h["mac"]: h.get("active") for h in hosts}
    flags = _update_flags(raw, tree, hosts)
    eq_uids = set(tree.equipment_uids)
    box_name = text(info.get("model"), 48) or (g["nodes"][tree.own]["name"] if tree.own else None) or "?"
    offered = flags.get(tree.own) if tree.own else None
    router = tree.mode != "ip_client"
    out = [{"id": box_id, "host_id": oid("c", tree.box_mac) if tree.box_mac else None, "name": box_name,
            "kind": "router" if router else "ap", "function": "router" if router else "ap_phone",
            "model": tree.box_model, "firmware": tree.box_firmware,
            "mgmt_ip": tree.box_ip, "online": True, "pending": False, "uplink": None,
            "update_available": offered[0] if offered else None, "update_version": offered[1] if offered else None,
            "radios": _radios(tree, tree.own, eq_uids) if tree.own else [],
            "stats": {"cpu": None, "mem": None, "uptime_s": num(info.get("uptime_s")), "clients": None}}]
    macs = {uid: tree.mac_of(uid) for uid in tree.equipment_uids}
    for uid, mac in macs.items():
        by_mac[mac] = oid("e", mac)
        for other in g["nodes"][uid]["macs"]:                 # every address of a device is that device
            by_mac.setdefault(other, by_mac[mac])
    if tree.box_mac and tree.own:
        for other in g["nodes"][tree.own]["macs"]:
            by_mac.setdefault(other, box_id)
    own_up = tree.own_uplink()                                 # a repeater's own connection: the box hangs on the mesh master
    if own_up and by_mac.get(own_up[0]):
        out[0]["uplink"] = {"device": by_mac[own_up[0]], "port": own_up[1], "medium": own_up[3]}
    for uid, mac in macs.items():
        n = g["nodes"][uid]
        up = tree.uplink_of(uid)
        parent = (by_mac.get(up[0]) if up[0] else box_id) if up else None
        seen_active = [active[m] for m in n["macs"] if m in active]
        online = bool(up) or any(seen_active)                # a live link or an active host entry: the device answers
        offered = flags.get(uid)
        facts = (g["parent"].get(uid) or {}).get("facts") or {}
        link = {"device": parent, "port": up[1], "medium": up[3]} if parent else None
        if link and facts:
            link.update({k: v for k, v in (("rate_down", facts.get("down")), ("rate_up", facts.get("up")),
                                           ("signal", facts.get("signal"))) if v is not None})
        out.append({"id": by_mac[mac], "host_id": oid("c", mac), "name": n["name"] or n["model"] or "?", "kind": "switch" if n["switch"] else "ap",
                    "function": "switch" if n["switch"] else "mesh_master" if uid == tree.root else "ap",
                    "model": n["model"], "firmware": n["firmware"], "mgmt_ip": n["ip"], "online": online, "pending": False,
                    "uplink": link, "update_available": offered[0] if offered else None,
                    "update_version": offered[1] if offered else None,
                    "radios": [] if n["switch"] else _radios(tree, uid, eq_uids),
                    "stats": {"cpu": None, "mem": None, "uptime_s": None, "clients": None}})
    return out, by_mac


def _ports(tree: _Tree, by_mac: dict) -> list:
    """Faceplate rows for the LAN interfaces of the box, the mesh devices and the LLDP switches: link, speed (Mbit/s), the
    upstream port, the neighbour device behind the cable, and whether the device blocks the port to break a loop."""
    g = tree.graph
    out = []
    uids = ([tree.own] if tree.own else []) + list(tree.equipment_uids)
    ids = {uid: (by_mac.get(tree.box_mac) if uid == tree.own else by_mac.get(tree.mac_of(uid))) for uid in uids}
    for uid in uids:
        eid, n = ids.get(uid), g["nodes"][uid]
        if not eid:
            continue
        lans = [n["ifdata"][iu] for iu in n["ifaces"] if n["ifdata"][iu]["type"] == "LAN"]
        seen = set()
        for d in lans:
            idx = d["port"] or (1 if len(lans) == 1 else None)
            if idx is None or idx in seen:
                continue
            seen.add(idx)
            links = g["if_links"].get(d["uid"], [])
            link = d["link"] if d["link"] is not None else (True if links else None)
            neighbor = None
            for lk in links:
                other = lk["b"] if lk["a"] == uid else lk["a"]
                if other in ids and ids[other]:
                    neighbor = ids[other]
            out.append({"id": oid("p", "%s:%s" % (tree.mac_of(uid) or uid, idx)), "device": eid, "idx": idx, "name": str(idx),
                        "link": link, "speed": d["rate"] // 1000 if link and d["rate"] and d["rate"] >= 1000 else None,
                        "media": None, "poe": None, "profile": None, "native_vlan": None, "native_network": None, "tagged": None,
                        "is_uplink": d["upstream"] is True or (uid == tree.own and tree.mode == "ip_client" and idx == tree.uplink_port),
                        "infra": bool(neighbor), "lldp_neighbor": neighbor,
                        "blocked": bool(d["blocked"]), "rx_bytes": None, "tx_bytes": None})
    return out[:MAX_ITEMS]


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


BOX = object()                              # "the box itself" as the parent of a host (its hardware address may be unknown)


def _attach(tree: _Tree, wl: "_Wlan", h: dict) -> tuple:
    """Where a host hangs: (wired, parent, port, band, guessed). ``parent`` is ``BOX``, the hardware address of a mesh device
    or None (the host is only visible at the box: behind another router the host list also names devices of the other
    router's side). ``guessed`` marks the fallback "nothing better known: the box is the nearest device" of a router without
    mesh data; a source that knows better wins over it."""
    mac = h["mac"]
    wired, parent, port, band, guessed = _is_wired(h) and mac not in wl.clients, None, None, None, False
    up = tree.uplink_of_mac(mac)
    hport = int(h["port"]) if isinstance(h.get("port"), int) and h["port"] > 0 else None
    if up:
        parent = up[0] or BOX
        wired = up[3] == "wired" if up[3] else wired
        port, band = (up[1] if wired else None), (None if wired else up[4])
    elif not h.get("active"):
        pass
    elif tree.mode == "ip_client":
        if mac in wl.clients:
            parent, wired = BOX, False                          # a wireless client of the box itself
        elif wired and not tree.graph["root"] and hport and hport != tree.uplink_port:
            parent, port = BOX, hport                           # on a LAN port of the box other than its uplink
    elif not tree.graph["root"]:
        parent, guessed = BOX, True                             # no mesh data: the box is the nearest known device
        port = hport if wired else None
    return wired, parent, port, band, guessed


def _devices(raw, tree: _Tree, hosts: list, by_mac: dict, net, wl: "_Wlan" = None, gnet=None) -> list:
    """Every host of the box. Behind another router (``ip_client``) the network belongs to that router's source: a host
    carries no network of this box (the guest network excepted) and only the box's own wireless and LAN clients hang below
    it; every other host is only an observation (``seen_only``: visible at this box)."""
    wl = wl or _Wlan({})
    guests = _guest_macs(hosts, wl)
    box_id = by_mac.get(tree.box_mac) if tree.box_mac else oid("e", "box")
    cidr = ipaddress.ip_network(net["cidr"]) if net else None
    out, count = [], {}
    rows = []
    for h in hosts:
        if h["mac"] in by_mac or h["mac"] == tree.box_mac:
            continue                                            # a mesh device or the box itself is equipment
        wired, parent, port, band, guessed = _attach(tree, wl, h)
        parent = box_id if parent is BOX else by_mac.get(parent) if parent else None
        rows.append((h, wired, parent, port, band, guessed))
        if parent and port:
            count[(parent, port)] = count.get((parent, port), 0) + 1
    for h, wired, parent, port, band, guessed in rows[:MAX_ITEMS]:
        ip = _ip(h.get("ip"))
        net_id = net["id"] if net and ip and ipaddress.ip_address(ip).version == cidr.version and ipaddress.ip_address(ip) in cidr else None
        guest = h["mac"] in guests
        w = wl.clients.get(h["mac"]) if not wired else None
        if guest and gnet:
            net_id = gnet["id"]
        band = band or (wl.band_of(w) if w else None)
        ssid = wl.ssid_for(band, guest) if not wired else None
        row = {"id": oid("c", h["mac"]), "name": text(h.get("name")) or "?", "kind": "client", "network": net_id, "ip": ip,
               "fixed": False, "fixed_ip": None, "wired": wired,
               "alone_on_port": bool(wired and parent and port and count.get((parent, port)) == 1),
               "private_address": bool(int(h["mac"][:2], 16) & 2), "protected": None,
               "parent": parent, "port": str(port) if port else None, "ssid": ssid, "band": band if not wired else None,
               "blocked": False, "guest": guest, "online": bool(h.get("active")) or bool(w),
               "network_by_port": False,
               "signal_pct": w["signal"] if w else None, "rate_mbit": w["rate"] if w else None,
               "channel": w["channel"] if w else None}
        if guessed:
            row["guessed"] = True
        if tree.mode == "ip_client" and not parent:
            row["seen_only"] = True
        out.append(row)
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
FORWARD_FINDINGS_MAX = 16     # an open forwarding is a check of its own up to this many; beyond it the list on the card tells the rest
FIBER_MARGIN_DB = 2.0       # an optical level closer than this to one of its thresholds is a warning, beyond it an alert
AREAS_DENIED = ("device", "lan", "wan", "mesh", "wlan", "guest", "internet", "forwards")


def findings(state: dict, denied=()) -> list:
    """Plain checks, most important first. Kinds (texts in the translations as fwr.finding.<kind>):
    ``wan_down``, ``mesh_device_offline``, ``loop_blocked`` (a device blocks a LAN port to break a loop), ``update_available``
    (the box offers a new firmware for the box or a mesh device; a note, not an alarm), ``guest_timed`` (the guest access
    switches itself off), ``no_vlan`` (the box separates only home and guest network, a note while a guest network is there),
    and a note per area the account may not read (``denied_device``, ``denied_lan``, ``denied_wan``, ``denied_mesh``, ``denied_wlan``, ``denied_guest``, ``denied_internet``, ``denied_forwards``),
    ``port_forward_open`` (XF7: an enabled port forwarding makes a device reachable from the internet; a note when it is limited to one source),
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
    exposed = [f for f in state.get("port_forwards") or [] if f.get("enabled")]
    for f in exposed[:FORWARD_FINDINGS_MAX]:                  # "reachable from the internet": one note per open forwarding
        add("port_forward_open", "info" if f.get("source_limited") else "warn", f["id"], rule=f.get("name"),
            proto=str(f.get("proto")).replace("_", "/").upper(), port=f.get("wan_port"), target=f.get("device_name") or f.get("dst_ip"),
            target_port=f.get("dst_port"))
    names = {e["id"]: e.get("name") for e in state.get("equipment") or []}
    for p in state.get("ports") or []:
        if p.get("blocked"):
            add("loop_blocked", "warn", p["id"], device=names.get(p.get("device")), port=p.get("idx"))
    for e in state.get("equipment") or []:
        if e.get("update_available") is True:
            add("update_available", "info", e["id"], device=e.get("name"), version=e.get("update_version"))
    for area in AREAS_DENIED:
        if area in (denied or ()):
            add("denied_%s" % area, "info", area)
    order = {"alert": 0, "warn": 1, "info": 2}
    out.sort(key=lambda f: order[f["level"]])
    return out


# ---------------------------------------------------------------------------- the whole state
def to_neutral(raw: dict) -> dict:
    """Neutral model v2 from whatever replies are present. Raises nothing for missing areas (they stay empty).

    Behind another router (``controller.mode`` ``ip_client``) the box is an access point and phone system in that router's
    network: no home network of its own (the network belongs to the other router's source or the scan), no internet
    connection of its own (so no ``wan_down``), and only its own wireless and LAN clients hang below it."""
    raw = raw if isinstance(raw, dict) else {}
    tree = _Tree(raw)
    hosts = _hosts(raw)
    eq, by_mac = _equipment(raw, tree, hosts)
    igd = _d(raw.get("igd"))
    behind = tree.mode == "ip_client"
    net = None if behind else _network(raw, tree.box_ip)
    wl = _Wlan(raw)
    gnet = _guest_network(hosts, wl, net if net else _network(raw, tree.box_ip) if behind else None)
    devices = _devices(raw, tree, hosts, by_mac, net, wl, gnet)
    internet = _internet(raw)
    clients_of = {}
    for d in devices:
        if d["parent"] and d["online"]:
            clients_of[d["parent"]] = clients_of.get(d["parent"], 0) + 1
    for e in eq:
        e["stats"]["clients"] = clients_of.get(e["id"])
    state = {"v": 2, "zones": [], "networks": [n for n in (net, gnet) if n], "devices": devices, "equipment": eq, "ports": _ports(tree, by_mac),
             "policies": [], "ssids": _ssids(wl, net, gnet), "dhcp_reservations": [], "port_forwards": _forwards(raw, devices) if not behind else [],
             "wans": [] if behind else (_wans(raw, internet) or _igd_wan(igd)), "vpn": [], "raw": [], "acl_digest": [], "allow": []}
    # the night report keeps no device list between nights (core drops ``devices``): the opaque ids are what it compares
    state["known_hosts"] = sorted(d["id"] for d in devices)[:MAX_ITEMS]
    if internet:
        state["internet"] = internet
    state["findings"] = findings(state, raw.get("denied"))
    state["controller"] = {"version": tree.box_firmware or "", "class": CONTROLLER_CLASS, "apis": ["official"],
                           "site": None, "mesh_schema": tree.graph["schema"], "mesh": bool(tree.graph["root"]),
                           "segments": "home_guest",      # the box separates a home and a guest network only: no VLAN
                           "mode": tree.mode, "mode_signals": list(tree.signals), "upstream_ip": tree.upstream_ip,
                           "mesh_role": tree.role if tree.role in ("master", "slave") else None,
                           "seen_only": sum(1 for d in devices if d.get("seen_only"))}
    if igd:
        state["controller"]["upnp"] = igd_summary(igd)
    return state


def _own_uplink_view(tree: _Tree, hosts: list):
    """The uplink of the box in the topology observation. A repeater's own connection: towards the mesh master, as the
    mesh says. Behind another router: towards the device on the box's uplink port as the mesh list names it, else towards
    that router (its hardware address from the host list) - only ``weak``: a controller of the other router's side knows the
    switch port of the box better and wins."""
    up = tree.own_uplink()
    if up:
        return {"mac": up[0], "port": str(up[1]) if up[1] else None, "own_port": str(up[2]) if up[2] else None, "medium": up[3]}
    if tree.mode != "ip_client":
        return None
    own_port = str(tree.uplink_port) if tree.uplink_port else None
    nb = tree.upstream_neighbor()
    if nb:
        return {"mac": nb[0], "port": str(nb[1]) if nb[1] else None, "own_port": own_port, "medium": "wired", "weak": True}
    router = next((h["mac"] for h in hosts if tree.upstream_ip and _ip(h.get("ip")) == tree.upstream_ip), None)
    if router and router != tree.box_mac:
        return {"mac": router, "port": None, "own_port": own_port, "medium": "wired", "weak": True}
    return None


def topology_event(raw: dict, t: float) -> dict:
    """The topology observation for the core: same shape as the generic controller source (so the resolver ranks
    it as ``controller`` and merges it with manual links, LLDP and address tables). Only devices that are active
    now appear as clients. Behind another router the box is an access point (never the network's router, so the resolver
    never takes it for the gateway) and only its own clients appear; a host the box only sees is left out. A client the
    box hangs on itself for want of mesh data is marked ``weak``."""
    raw = raw if isinstance(raw, dict) else {}
    tree = _Tree(raw)
    hosts = _hosts(raw)
    wl = _Wlan(raw)
    guests = _guest_macs(hosts, wl)
    devices, clients = [], []
    box_mac = tree.box_mac
    if box_mac:
        devices.append({"mac": box_mac, "ip": tree.box_ip, "name": name_str(_d(raw.get("info")).get("model"), tree.box_model),
                        "role": "ap" if tree.mode == "ip_client" or tree.own_uplink() else "router", "model": name_str(tree.box_model),
                        "uplink": _own_uplink_view(tree, hosts)})
    eq_macs = (set(tree.graph["nodes"][tree.own]["macs"]) if tree.own else set()) | ({box_mac} if box_mac else set())
    for uid in tree.equipment_uids:
        n = tree.graph["nodes"][uid]
        mac = tree.mac_of(uid)
        eq_macs |= n["macs"] | {mac}
        up = tree.uplink_of(uid)
        parent = (up[0] or box_mac) if up else None
        uplink = None
        if parent:
            uplink = {"mac": parent, "port": str(up[1]) if up[1] else None, "own_port": str(up[2]) if up[2] else None, "medium": up[3]}
            rates = _view_rates(tree.facts_of_mac(mac))
            if rates:
                uplink["link_kbps"] = rates
        dev = {"mac": mac, "ip": n["ip"], "name": name_str(n["name"], n["model"]), "role": "switch" if n["switch"] else "ap",
               "model": name_str(n["model"]), "uplink": uplink}
        alt = sorted(n["macs"] - {mac})
        if alt:
            dev["macs"] = alt[:8]               # the other addresses of the same device (chassis id, interfaces)
        devices.append(dev)
    for h in hosts:
        mac = h["mac"]
        if mac in eq_macs or not h.get("active"):
            continue
        wired, parent, port, band, guessed = _attach(tree, wl, h)
        parent = box_mac if parent is BOX else parent
        if not parent:
            continue
        up = tree.uplink_of_mac(mac)
        band = band or (wl.band_of(wl.clients.get(mac)) if not wired else None)
        row = {"mac": mac, "ip": _ip(h.get("ip")), "name": name_str(h.get("name")), "medium": "wired" if wired else "radio",
               "parent_mac": parent, "port": str(port) if port else None, "band": band if not wired else None,
               "ssid": wl.ssid_for(band, mac in guests) if not wired else None}
        if guessed:
            row["weak"] = True
        facts = tree.facts_of_mac(mac) if up else {}
        if not wired and facts.get("signal") is not None:
            row["signal"] = facts["signal"]     # whole dBm at the access point (W2: memory only, the core keeps no history of it)
        rates = _view_rates(facts)
        if rates:
            row["link_kbps"] = rates
        clients.append(row)
    return {"type": "topology", "source": "controller", "t": t, "devices": _unique(devices, 1000), "clients": _unique(clients, MAX_ITEMS)}


# ---------------------------------------------------------------------------- several connections of one mesh
def _lead_rank(state: dict, index: int) -> tuple:
    """Which connection leads a group: the mesh master first, then a box that is the router of its network, then the one that
    sees the most mesh devices; the first configured one on a tie."""
    ctl = state.get("controller") or {}
    return (ctl.get("mesh_role") == "master", ctl.get("mode") == "router", len(state.get("equipment") or []), -index)


def lead(entries: list) -> list:
    """Several connections of the family that see the same devices (a box and a repeater with a TR-064 interface of its own,
    two boxes coupled in one mesh or one behind the other): one leads, the others show only what the leading one does not.

    ``entries`` are ``{"key", "name", "state"}`` in the order of the connections; the result is the list of states in the same
    order - the leading one and every connection that overlaps none unchanged (the same object), a following one as a new
    dict with ``controller.led_by`` (the leading connection's name) and without the equipment, ports, networks, wireless
    networks, devices and checks the leading one already shows. A device both list stays with the one it really hangs on:
    the leading connection's row when it is attached and not a guess, else the following one's (and the leading one's row is
    dropped then). Connections overlap when they share a network device or one's box is a device of the other. Pure."""
    states = [e.get("state") if isinstance(e, dict) and isinstance(e.get("state"), dict) else None for e in entries or []]
    out = list(states)
    # a network device is also known by the id it has as a host (``host_id``): one connection's box is another one's host
    eqs = [{y for x in s.get("equipment") or [] if isinstance(x, dict) for y in (x.get("id"), x.get("host_id")) if y} if s else set()
           for s in states]
    devs = [{x["id"] for x in s.get("devices") or [] if isinstance(x, dict)} if s else set() for s in states]
    n = len(states)
    group = list(range(n))                                     # union-find over overlapping connections

    def root(i):
        while group[i] != i:
            group[i] = group[group[i]]
            i = group[i]
        return i

    for i in range(n):
        for j in range(i + 1, n):
            if not states[i] or not states[j]:
                continue
            if eqs[i] & eqs[j] or eqs[i] & devs[j] or eqs[j] & devs[i] or devs[i] & devs[j]:
                group[root(j)] = root(i)
    members = {}
    for i in range(n):
        if states[i]:
            members.setdefault(root(i), []).append(i)
    for idx in members.values():
        if len(idx) < 2:
            continue
        lead_i = max(idx, key=lambda i: _lead_rank(states[i], i))
        lead_state = dict(states[lead_i])
        lead_devs = {d["id"]: d for d in lead_state.get("devices") or [] if isinstance(d, dict)}
        taken = set()                                          # device ids a following connection keeps (dropped from the leader)
        for i in idx:
            if i == lead_i:
                continue
            out[i] = _follow(states[i], lead_state, lead_devs, eqs[lead_i], taken, entries[lead_i].get("name"))
        follow_eq = set().union(*(eqs[i] for i in idx if i != lead_i))
        taken |= {d.get("id") for d in lead_state.get("devices") or [] if d.get("id") in follow_eq}   # a following box is equipment
        if taken:
            lead_state["devices"] = [d for d in lead_state.get("devices") or [] if d.get("id") not in taken]
            lead_state["known_hosts"] = sorted(set(lead_state.get("known_hosts") or []) - taken)
            out[lead_i] = lead_state
    return out


def _attached(d: dict) -> bool:
    return bool(d.get("parent")) and not d.get("guessed") and not d.get("seen_only")


def _follow(st: dict, lead_state: dict, lead_devs: dict, lead_eq: set, taken: set, lead_name) -> dict:
    """A following connection's state without what the leading one shows (see ``lead``)."""
    eq = [e for e in st.get("equipment") or [] if e.get("id") not in lead_eq]
    eq_ids = {e["id"] for e in eq}
    devices = []
    for d in st.get("devices") or []:
        other = lead_devs.get(d.get("id"))
        if d.get("id") in lead_eq:
            continue                                           # the leading connection shows it as a network device
        if other is None:
            devices.append(d)
        elif _attached(d) and not _attached(other) and d.get("parent") in eq_ids:
            devices.append(d)
            taken.add(d["id"])
    ports = [p for p in st.get("ports") or [] if p.get("device") in eq_ids]
    lead_nets = {x.get("id") for x in lead_state.get("networks") or []} | {x.get("cidr") for x in lead_state.get("networks") or []}
    nets = [x for x in st.get("networks") or [] if x.get("id") not in lead_nets and x.get("cidr") not in lead_nets]
    lead_ssids = {x.get("id") for x in lead_state.get("ssids") or []}
    ssids = [x for x in st.get("ssids") or [] if x.get("id") not in lead_ssids]
    keep = eq_ids | {p["id"] for p in ports} | {x["id"] for x in nets} | {x["id"] for x in ssids} | \
        {w.get("id") for w in st.get("wans") or []} | set(AREAS_DENIED)
    findings_ = [f for f in st.get("findings") or [] if f.get("subject") in keep]
    ctl = dict(st.get("controller") or {}, led_by=text(lead_name, 64) or "?")
    return dict(st, equipment=eq, devices=devices, ports=ports, networks=nets, ssids=ssids, findings=findings_, controller=ctl,
                known_hosts=sorted(d["id"] for d in devices)[:MAX_ITEMS])
