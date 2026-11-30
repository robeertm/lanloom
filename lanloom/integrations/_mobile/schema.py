"""The normalised record ``cellular/1`` of one mobile modem and its translation into the neutral model.

Every adapter of this class turns what its device tells into **one record per modem**; this module cleans it
(ranges, placeholders, text lengths) and derives what follows from it. A figure the device does not tell is ``None`` -
never a made-up number. Record (all keys always present, values ``None`` or empty when unknown)::

    {"schema": "cellular/1", "id", "name", "state": connected|registered|searching|disconnected|unknown,
     "tech": "LTE"|"5G NSA"|"5G SA"|"3G"|"2G"|None, "roaming": bool|None,
     "operator": {"name", "mcc", "mnc", "plmn"},
     "cell":    {"eci", "enb", "sector", "tac", "pci", "earfcn", "band", "bw_dl_mhz", "bw_ul_mhz"},    # the serving (primary) cell
     "signal":  {"rsrp", "rsrq", "sinr", "rssi", "cqi"},                                              # dBm / dB / index
     "carriers": [{"role": PCC|SCC|NR, "band", "earfcn", "pci", "rsrp", "rsrq", "sinr", "rssi", "bw_dl_mhz", "bw_ul_mhz", "cqi"}],
     "nr":      {"band", "earfcn", "pci", "rsrp", "rsrq", "sinr", "rssi", "bw_dl_mhz"} | None,       # 5G anchor of a non-standalone link
     "traffic": {"rx_bytes", "tx_bytes", "rx_bps", "tx_bps", "uptime_s"},
     "device":  {"model", "firmware"}, "changes": [{"t", "kind", ...}]}

``eci`` is the 28-bit E-UTRAN cell identity: the base station number is ``eci >> 8``, the sector ``eci & 255``.
Cell identity, tracking area, physical cell id and channel number locate a router; the card shows them to an
administrator only (see ``public``).
"""
import hashlib
import re

SCHEMA = "cellular/1"
STATES = ("connected", "registered", "searching", "disconnected", "unknown")
TECHS = ("LTE", "5G NSA", "5G SA", "3G", "2G")
ROLES = ("PCC", "SCC", "NR")
# measure -> (lowest, highest) value that is a real reading; anything outside is a placeholder and becomes None
RANGES = {"rsrp": (-156.0, -30.0), "rsrq": (-43.0, 20.0), "sinr": (-23.0, 40.0), "rssi": (-125.0, 0.0), "cqi": (0.0, 15.0)}
MAX_CARRIERS = 12
MAX_CHANGES = 50
MAX_RECORDS = 8
BAND_RE = re.compile(r"\A\s*(?:(?:band|b|eutran-?)\s*)?(\d{1,3})\s*\Z", re.I)
NR_BAND_RE = re.compile(r"\A\s*(?:nr-?|n)\s*(\d{1,3})\s*\Z", re.I)
NR_WORD_RE = re.compile(r"\A\s*(?:ngran-?|nr5g-?)(?:band\s*)?(\d{1,3})\s*\Z", re.I)
TECH_WORDS = (("nr5g-sa", "5G SA"), ("5g sa", "5G SA"), ("nr sa", "5G SA"), ("nr5g-nsa", "5G NSA"), ("5g nsa", "5G NSA"),
              ("nr nsa", "5G NSA"), ("endc", "5G NSA"), ("5gnr", "5G SA"), ("nr5g", "5G SA"), ("5g", "5G SA"), ("lte-a", "LTE"),
              ("lte", "LTE"), ("eutran", "LTE"), ("4g", "LTE"), ("wcdma", "3G"), ("umts", "3G"), ("hspa", "3G"), ("hsdpa", "3G"),
              ("3g", "3G"), ("edge", "2G"), ("gprs", "2G"), ("gsm", "2G"), ("2g", "2G"))


def num(value, lo=None, hi=None):
    """Float from a number or a numeric text (a unit suffix is tolerated), else None; bool and nan are not numbers."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, str):
        m = re.match(r"\A\s*(-?\d+(?:\.\d+)?)\s*[A-Za-z%/]*\s*\Z", value)
        if not m:
            return None
        value = m.group(1)
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if v != v or v in (float("inf"), float("-inf")):
        return None
    if lo is not None and v < lo:
        return None
    if hi is not None and v > hi:
        return None
    return v


def whole(value, lo=0, hi=None):
    v = num(value, lo, hi)
    return None if v is None else int(round(v))


def text(value, limit=48):
    if not isinstance(value, str):
        return ""
    return "".join(c for c in value if c.isprintable()).strip()[:limit]


def measure(name, value):
    lo, hi = RANGES[name]
    v = num(value, lo, hi)
    return None if v is None else round(v, 1)


def tech_of(value):
    """The canonical technology of a vendor word (``NR5G-NSA``, ``LTE-A``, ``UMTS``), or None."""
    s = str(value or "").strip().lower()
    if not s:
        return None
    for word, name in TECH_WORDS:
        if word in s:
            return name
    return None


def band_of(value, nr=False):
    """``B20`` / ``n78`` from ``20``, ``B20``, ``band 20``, ``n78``, ``NGRAN-78`` (a bare number is LTE unless ``nr``)."""
    if isinstance(value, bool) or value is None:
        return None
    s = str(value).strip()
    m = NR_BAND_RE.match(s) or NR_WORD_RE.match(s)
    if m:
        return "n%d" % int(m.group(1))
    m = BAND_RE.match(s)
    if m and 0 < int(m.group(1)) < 300:
        return ("n%d" if nr else "B%d") % int(m.group(1))
    return None


def split_plmn(value):
    """(mcc, mnc) from ``26202``, ``262-02`` or ``310260``; ("", "") when it is no network code."""
    s = re.sub(r"[^0-9]", "", str(value or ""))
    if len(s) in (5, 6):
        return s[:3], s[3:]
    return "", ""


def split_eci(eci):
    """(base station number, sector) of a 28-bit LTE cell identity; (None, None) for none or a value out of range."""
    v = whole(eci, 1, (1 << 28) - 1)
    return (None, None) if v is None else (v >> 8, v & 0xFF)


def opaque_id(*parts) -> str:
    """A stable opaque id (never a hardware address or serial number in the clear)."""
    return "cm_" + hashlib.sha256("\0".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:16]


def _carrier(raw, role=None):
    if not isinstance(raw, dict):
        return None
    nr = (role or raw.get("role")) == "NR"
    band = band_of(raw.get("band"), nr=nr)
    if band is None:
        return None
    return {"role": role if role in ROLES else raw.get("role") if raw.get("role") in ROLES else "SCC", "band": band,
            "earfcn": whole(raw.get("earfcn"), 0, 3300000), "pci": whole(raw.get("pci"), 0, 1007),
            "rsrp": measure("rsrp", raw.get("rsrp")), "rsrq": measure("rsrq", raw.get("rsrq")),
            "sinr": measure("sinr", raw.get("sinr")), "rssi": measure("rssi", raw.get("rssi")),
            "bw_dl_mhz": num(raw.get("bw_dl_mhz"), 1, 1000), "bw_ul_mhz": num(raw.get("bw_ul_mhz"), 1, 1000),
            "cqi": measure("cqi", raw.get("cqi"))}


def normalise(raw: dict, family: str, key: str, name: str = "") -> dict:
    """Clean record of one modem from what an adapter collected (``raw`` follows the record, every part optional)."""
    raw = raw if isinstance(raw, dict) else {}
    op = raw.get("operator") if isinstance(raw.get("operator"), dict) else {}
    mcc, mnc = split_plmn(op.get("plmn") or ((op.get("mcc") or "") + (op.get("mnc") or "")))
    cell_in = raw.get("cell") if isinstance(raw.get("cell"), dict) else {}
    sig_in = raw.get("signal") if isinstance(raw.get("signal"), dict) else {}
    tech = raw.get("tech") if raw.get("tech") in TECHS else tech_of(raw.get("tech"))
    eci = whole(cell_in.get("eci"), 1, (1 << 28) - 1)
    enb, sector = split_eci(eci)
    carriers = [c for c in (_carrier(c) for c in (raw.get("carriers") or [])[:MAX_CARRIERS]) if c]
    nr_in = raw.get("nr") if isinstance(raw.get("nr"), dict) else None
    nr = _carrier(dict(nr_in, role="NR"), "NR") if nr_in else None
    if nr is not None:
        nr = {k: nr[k] for k in ("band", "earfcn", "pci", "rsrp", "rsrq", "sinr", "rssi", "bw_dl_mhz")}
    cell = {"eci": eci, "enb": enb, "sector": sector, "tac": whole(cell_in.get("tac"), 0, (1 << 24) - 1),
            "pci": whole(cell_in.get("pci"), 0, 1007), "earfcn": whole(cell_in.get("earfcn"), 0, 3300000),
            "band": band_of(cell_in.get("band"), nr=tech == "5G SA"), "bw_dl_mhz": num(cell_in.get("bw_dl_mhz"), 1, 1000),
            "bw_ul_mhz": num(cell_in.get("bw_ul_mhz"), 1, 1000)}
    signal = {m: measure(m, sig_in.get(m)) for m in ("rsrp", "rsrq", "sinr", "rssi", "cqi")}
    if all(v is None for v in signal.values()) and carriers:       # a device that tells carriers only: the first one is the link
        signal = {m: carriers[0].get(m) for m in signal}
    tr_in = raw.get("traffic") if isinstance(raw.get("traffic"), dict) else {}
    dev_in = raw.get("device") if isinstance(raw.get("device"), dict) else {}
    state = raw.get("state") if raw.get("state") in STATES else "unknown"
    return {"schema": SCHEMA, "id": opaque_id(family, key), "name": text(name or raw.get("name"), 64), "state": state, "tech": tech,
            "roaming": raw.get("roaming") if isinstance(raw.get("roaming"), bool) else None,
            "operator": {"name": text(op.get("name"), 48), "mcc": mcc, "mnc": mnc, "plmn": mcc + mnc},
            "cell": cell, "signal": signal, "carriers": carriers, "nr": nr,
            "traffic": {"rx_bytes": whole(tr_in.get("rx_bytes"), 0, 10 ** 15), "tx_bytes": whole(tr_in.get("tx_bytes"), 0, 10 ** 15),
                        "rx_bps": whole(tr_in.get("rx_bps"), 0, 10 ** 11), "tx_bps": whole(tr_in.get("tx_bps"), 0, 10 ** 11),
                        "uptime_s": whole(tr_in.get("uptime_s"), 0, 10 ** 9)},
            "device": {"model": text(dev_in.get("model"), 48), "firmware": text(dev_in.get("firmware"), 48)}, "changes": []}


def band_list(rec: dict) -> str:
    """Bands in use as one text for the card (``B20 B1 B3 n78``), serving cell first."""
    seen = []
    for b in [rec["cell"]["band"]] + [c["band"] for c in rec["carriers"]] + [(rec["nr"] or {}).get("band")]:
        if b and b not in seen:
            seen.append(b)
    return " ".join(seen)


def neutral_entry(rec: dict, line: str = "", host: str = "") -> dict:
    """The entry of the neutral ``cellular`` list (flat figures the control-room card reads) plus the full record."""
    sig, cell = rec["signal"], rec["cell"]
    entry = {"id": rec["id"], "line": line, "name": rec["name"], "tech": rec["tech"] or "", "bands": band_list(rec),
             "carrier": rec["operator"]["name"], "rsrp": sig["rsrp"], "rsrq": sig["rsrq"], "sinr": sig["sinr"], "rssi": sig["rssi"],
             "active": True if rec["state"] == "connected" else False if rec["state"] in ("disconnected", "searching") else None,
             "detail": rec}
    if host:
        entry["host"] = text(host, 64)                       # address the device was read from: ties the card to its device on the map
    if cell["eci"] is not None:
        entry["cell_id"] = str(cell["eci"])
    if cell["tac"] is not None:
        entry["tac"] = str(cell["tac"])
    return entry


def to_neutral(records: list, name: str = "", version: str = "", host: str = "") -> dict:
    """Neutral model v2 with the ``cellular`` list (and nothing else: a mobile modem is no switch, no firewall)."""
    entries = [neutral_entry(r, host=host) for r in records[:MAX_RECORDS]]
    return {"v": 2, "zones": [], "networks": [], "devices": [], "equipment": [], "ports": [], "policies": [], "ssids": [],
            "dhcp_reservations": [], "port_forwards": [], "wans": [], "vpn": [], "raw": [], "allow": [], "known_hosts": [],
            "findings": [], "cellular": entries, "controller": {"version": text(version, 32), "class": "mobile", "apis": ["official"],
                                                                   "site": text(name, 48)}}


def public(rec: dict, admin: bool) -> dict:
    """The record for the browser: an administrator gets everything; others get no cell identity, tracking area, physical
    cell id, channel number or position-revealing change detail."""
    if admin:
        return rec
    out = dict(rec)
    out["cell"] = {k: rec["cell"][k] for k in ("band", "bw_dl_mhz", "bw_ul_mhz")}
    out["carriers"] = [{k: v for k, v in c.items() if k not in ("pci", "earfcn")} for c in rec["carriers"]]
    if rec["nr"]:
        out["nr"] = {k: v for k, v in rec["nr"].items() if k not in ("pci", "earfcn")}
    out["changes"] = [{"t": c["t"], "kind": c["kind"]} for c in rec["changes"]]
    return out
