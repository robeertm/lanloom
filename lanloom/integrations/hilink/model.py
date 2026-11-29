"""Translation of a HiLink-style router's XML pages into ``cellular/1`` record parts (pure, no network).

The device answers small flat XML documents (``<response><name>value</name>...</response>``); values carry their unit
(``-95dBm``, ``9dB``, ``20MHz``) and an empty or non-numeric text where a figure is not available. A reading that is
only a bound (``<=-110dBm``) is not a reading and becomes unknown. Only the tags named in ``KEEP`` are read out of a
page; the device information page also carries equipment and subscriber identities, and those tags are never picked up.
The network type is a number; its meaning follows the vendor's list, unknown numbers fall back to the radio status text.
"""
import base64
import hashlib
import re
import xml.etree.ElementTree as ET

from .._mobile import schema

PATH_TOKEN = "/api/webserver/SesTokInfo"
PATH_LOGIN = "/api/user/login"
PATH_SIGNAL = "/api/device/signal"
PATH_STATUS = "/api/monitoring/status"
PATH_PLMN = "/api/net/current-plmn"
PATH_TRAFFIC = "/api/monitoring/traffic-statistics"
PATH_INFO = "/api/device/information"
PAGES = (PATH_STATUS, PATH_SIGNAL, PATH_PLMN, PATH_TRAFFIC, PATH_INFO)

# the tags read out of each page (everything else in a reply is dropped while parsing)
KEEP = {
    PATH_TOKEN: ("SesInfo", "TokInfo"),
    PATH_LOGIN: (),
    PATH_SIGNAL: ("pci", "cell_id", "rsrq", "rsrp", "rssi", "sinr", "band", "dlbandwidth", "ulbandwidth", "tac", "plmn", "mode", "earfcn",
                  "nrband", "nrpci", "nrrsrp", "nrrsrq", "nrsinr", "nrdlbandwidth", "nrearfcn"),
    PATH_STATUS: ("CurrentNetworkType", "ConnectionStatus", "SignalIcon", "RoamingStatus"),
    PATH_PLMN: ("FullName", "Numeric"),
    PATH_TRAFFIC: ("CurrentConnectTime", "CurrentDownload", "CurrentUpload", "CurrentDownloadRate", "CurrentUploadRate"),
    PATH_INFO: ("DeviceName", "SoftwareVersion"),
}

NEEDS_LOGIN = ("125002", "125003", "100003")       # sign-in needed / session ended
SESSION_RE = re.compile(r"\ASessionID=[A-Za-z0-9+/=_.-]{1,512}\Z")
TOKEN_RE = re.compile(r"\A[A-Za-z0-9+/=_.-]{1,256}\Z")
MAX_TEXT = 200

NETWORK_TYPES = {}
for _n in (1, 2, 3):
    NETWORK_TYPES[_n] = "2G"
for _n in (4, 5, 6, 7, 8, 9, 17, 18, 29, 30, 31, 32, 41, 42, 43, 44, 45, 46, 64, 65):
    NETWORK_TYPES[_n] = "3G"
for _n in (19, 101):
    NETWORK_TYPES[_n] = "LTE"
NETWORK_TYPES[111] = "5G NSA"
NETWORK_TYPES[112] = "5G SA"

CONNECTED, CONNECTING = 901, 900
NOT_CONNECTED = (902, 903)


class ReplyError(ValueError):
    pass


def parse_reply(data: bytes, keep: tuple = ()) -> tuple:
    """(error code, fields) of one reply. ``fields`` holds only the tags of ``keep`` (plus ``""`` = the root's own text for a
    plain ``<response>OK</response>``). ``<error><code>N</code>...`` gives the code and no fields. Documents with a type
    declaration or entities are refused unread."""
    if not isinstance(data, (bytes, bytearray)) or not data.strip():
        raise ReplyError("empty reply")
    raw = bytes(data)
    up = raw.upper()
    if b"<!DOCTYPE" in up or b"<!ENTITY" in up:
        raise ReplyError("declarations are not accepted")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        raise ReplyError("reply is not XML") from None
    if root.tag == "error":
        code = root.find("code")
        return schema.text(code.text if code is not None else "", 12) or "?", {}
    if root.tag != "response":
        raise ReplyError("unexpected document")
    fields = {"": schema.text(root.text, MAX_TEXT)}
    for child in root:
        if child.tag in keep and len(child) == 0:
            fields[child.tag] = schema.text(child.text, MAX_TEXT)
    return "", fields


def proof(username: str, password: str, token: str) -> str:
    """The sign-in value of the device's own web page ("type 4"): Base64 of the hex SHA-256 of the user name, the Base64
    of the hex SHA-256 of the password and the session token."""
    def b64hex(text):
        return base64.b64encode(hashlib.sha256(text.encode("utf-8")).hexdigest().encode("ascii")).decode("ascii")
    return b64hex(username + b64hex(password) + token)


def _count(value):
    return schema.whole(value, 0, 10 ** 15)


def _cell_id(value):
    """Cell identity: digits are decimal, a value with hex letters (or ``0x``) is hexadecimal."""
    s = str(value or "").strip()
    try:
        if re.fullmatch(r"\d{1,10}", s):
            return int(s)
        if re.fullmatch(r"(?:0[xX])?[0-9A-Fa-f]{1,8}", s):
            return int(s, 16)
    except ValueError:
        pass
    return None


def _first_number(value):
    m = re.search(r"\d{1,8}", str(value or ""))
    return int(m.group(0)) if m else None


def _flag(value):
    s = str(value or "").strip()
    return True if s == "1" else False if s == "0" else None


def tech_of_type(value):
    n = schema.whole(value, 0, 10 ** 6)
    return NETWORK_TYPES.get(n) if n is not None else None


def _state(status):
    n = schema.whole(status, 0, 10 ** 6)
    if n == CONNECTED:
        return "connected"
    if n == CONNECTING:
        return "searching"
    if n in NOT_CONNECTED:
        return "disconnected"
    return "unknown"


def to_raw(pages: dict) -> dict:
    """One modem's record parts from the parsed pages ``{path: fields}``. Raises ValueError when the status page is missing."""
    st = pages.get(PATH_STATUS)
    if not isinstance(st, dict) or not any(st.get(k) for k in KEEP[PATH_STATUS]):
        raise ValueError("no connection status")
    sg = pages.get(PATH_SIGNAL) or {}
    pl = pages.get(PATH_PLMN) or {}
    tr = pages.get(PATH_TRAFFIC) or {}
    info = pages.get(PATH_INFO) or {}
    tech = tech_of_type(st.get("CurrentNetworkType")) or schema.tech_of(sg.get("mode"))
    nr = None
    if sg.get("nrband") and schema.band_of(sg.get("nrband"), nr=True):
        nr = {"role": "NR", "band": sg.get("nrband"), "earfcn": _first_number(sg.get("nrearfcn")), "pci": sg.get("nrpci"),
              "rsrp": sg.get("nrrsrp"), "rsrq": sg.get("nrrsrq"), "sinr": sg.get("nrsinr"), "bw_dl_mhz": sg.get("nrdlbandwidth")}
        if tech in (None, "LTE", "5G NSA"):
            tech = "5G NSA"
    band = sg.get("band") or ""
    standalone = tech == "5G SA"
    prim = {"role": "PCC", "band": band, "earfcn": _first_number(sg.get("earfcn")), "pci": sg.get("pci"), "rsrp": sg.get("rsrp"),
            "rsrq": sg.get("rsrq"), "sinr": sg.get("sinr"), "rssi": sg.get("rssi"), "bw_dl_mhz": sg.get("dlbandwidth"),
            "bw_ul_mhz": sg.get("ulbandwidth")}
    cell = {"eci": None if standalone else _cell_id(sg.get("cell_id")), "tac": _cell_id(sg.get("tac")), "pci": sg.get("pci"),
            "earfcn": prim["earfcn"], "band": band, "bw_dl_mhz": sg.get("dlbandwidth"), "bw_ul_mhz": sg.get("ulbandwidth")}
    rx_rate, tx_rate = _count(tr.get("CurrentDownloadRate")), _count(tr.get("CurrentUploadRate"))
    traffic = {"rx_bytes": _count(tr.get("CurrentDownload")), "tx_bytes": _count(tr.get("CurrentUpload")),
               "rx_bps": None if rx_rate is None else rx_rate * 8, "tx_bps": None if tx_rate is None else tx_rate * 8,
               "uptime_s": _count(tr.get("CurrentConnectTime"))}
    return {"key": "0", "name": "", "state": _state(st.get("ConnectionStatus")), "tech": tech, "roaming": _flag(st.get("RoamingStatus")),
            "operator": {"name": pl.get("FullName") or "", "plmn": pl.get("Numeric") or sg.get("plmn") or ""},
            "cell": cell, "signal": {k: prim[k] for k in ("rsrp", "rsrq", "sinr", "rssi")},
            "carriers": [prim] if band else [], "nr": nr, "traffic": traffic,
            "device": {"model": info.get("DeviceName"), "firmware": info.get("SoftwareVersion")}}

