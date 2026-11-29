"""Translation of the RutOS modem status and device status pages into ``cellular/1`` record parts (pure, no network).

The field names are the ones the manufacturer's API documentation shows for ``/api/modems/status``; firmware versions
differ, so every figure is looked up under a short list of names (``ALIASES``), a value may carry its unit
(``"-90 dBm"``), and a figure the router does not tell stays unknown. Nothing is taken from the fields that identify the
device or a person: IMEI, IMSI, ICCID, the SIM's phone number, serial number and hardware addresses are never read here.
"""
import re

from .._mobile import schema

PLACEHOLDERS = ("", "n/a", "na", "-", "--", "---", "unknown", "none", "null", "undefined")
ALIASES = {
    "id": ("id", "modem_id", "modem"),
    "name": ("name", "modem_name"),
    "state": ("state", "status", "connection_state", "network_state", "registration"),
    "tech": ("conntype", "connection_type", "network_type", "technology", "rat", "access_technology"),
    "operator": ("operator", "operator_name", "provider", "network"),
    "plmn": ("plmn", "operator_code", "operator_id", "mccmnc"),
    "mcc": ("mcc",),
    "mnc": ("mnc",),
    "rsrp": ("rsrp",),
    "rsrq": ("rsrq",),
    "sinr": ("sinr", "snr"),
    "rssi": ("rssi", "signal", "signal_strength"),
    "cqi": ("cqi",),
    "cell": ("cellid", "cell_id", "cid"),
    "tac": ("tac", "tracking_area", "tracking_area_code"),
    "pci": ("pci", "phys_cell_id", "physical_cell_id"),
    "earfcn": ("earfcn", "arfcn", "channel"),
    "band": ("band", "active_band", "bands"),
    "bw_dl": ("bandwidth", "dl_bandwidth", "bandwidth_dl", "downlink_bandwidth"),
    "bw_ul": ("ul_bandwidth", "bandwidth_ul", "uplink_bandwidth"),
}
CA_KEYS = ("ca", "carrier_aggregation", "ca_info", "scc")
NR_KEYS = ("nr", "nr5g", "5g", "endc")
MODEL_KEYS = ("model", "device_name", "product", "product_name")
FIRMWARE_KEYS = ("fw_version", "firmware", "firmware_version", "version", "fwver")
MAX_MODEMS = schema.MAX_RECORDS


def _low(d) -> dict:
    return {str(k).lower(): v for k, v in d.items()} if isinstance(d, dict) else {}


def pick(low: dict, field: str, aliases=ALIASES):
    """The first value of the aliases of ``field`` that is not empty or a placeholder (text or number)."""
    for name in aliases[field] if isinstance(aliases, dict) else aliases:
        v = low.get(name)
        if isinstance(v, bool) or v is None or isinstance(v, (dict, list)):
            continue
        if isinstance(v, str) and v.strip().lower() in PLACEHOLDERS:
            continue
        return v
    return None


def state_of(value):
    """(state, roaming) from the state words (``Connected``, ``Registered (roaming)``, ``Not registered``, ...)."""
    s = str(value or "").strip().lower()
    roaming = True if "roaming" in s else False if re.search(r"\bhome\b", s) else None
    if not s:
        return "unknown", roaming
    if re.search(r"disconnect|disabled|denied|not registered|unregistered|failed|\boff\b|no service|no sim", s):
        return "disconnected", roaming
    if re.search(r"search|connecting|scanning", s):
        return "searching", roaming
    if "connected" in s:
        return "connected", roaming
    if re.search(r"regist|home|roaming", s):
        return "registered", roaming
    return "unknown", roaming


def tech_of(value):
    s = str(value or "").strip().lower()
    if re.search(r"(?<![a-z])(nsa|endc|en-dc)(?![a-z])", s):
        return "5G NSA"
    if re.search(r"(?<![a-z])sa(?![a-z])", s) and re.search(r"5g|nr", s):
        return "5G SA"
    return schema.tech_of(s)


def band_of(value, nr=False):
    """``B20`` / ``n78`` from ``B20``, ``20``, ``LTE BAND 20``, ``n78``, ``5G NR n78`` (last number in the text wins)."""
    b = schema.band_of(value, nr=nr)
    if b:
        return b
    found = re.findall(r"(?i)(?<![a-z0-9])(n|b)?(\d{1,3})(?![a-z0-9])", str(value or ""))
    if not found:
        return None
    prefix, number = found[-1]
    return schema.band_of(number, nr=prefix.lower() == "n" or nr or bool(re.search(r"(?i)5g|nr", str(value))))


def ident(value, digits: int):
    """An identity number from a decimal number or text, or hexadecimal text (``0x00ABCD12``, ``ABCD12``)."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return int(value) if value == value and value >= 0 else None
    s = str(value).strip()
    if s.lower() in PLACEHOLDERS:
        return None
    if re.fullmatch(r"\d{1,12}", s):
        return int(s)
    s = s[2:] if s.lower().startswith("0x") else s
    return int(s, 16) if re.fullmatch(r"[0-9A-Fa-f]{1,%d}" % digits, s) else None


def _code(value, width):
    s = re.sub(r"\D", "", str(value if value is not None else ""))
    return s.zfill(width) if s else ""


def _carrier(low: dict, role: str, nr=False) -> dict:
    return {"role": role, "band": band_of(pick(low, "band"), nr), "earfcn": pick(low, "earfcn"), "pci": pick(low, "pci"),
            "rsrp": pick(low, "rsrp"), "rsrq": pick(low, "rsrq"), "sinr": pick(low, "sinr"), "rssi": pick(low, "rssi"),
            "bw_dl_mhz": pick(low, "bw_dl"), "bw_ul_mhz": pick(low, "bw_ul"), "cqi": pick(low, "cqi")}


def _extra_carriers(low: dict) -> list:
    out = []
    for name in CA_KEYS:
        items = low.get(name)
        for item in (items if isinstance(items, list) else [])[:schema.MAX_CARRIERS]:
            if isinstance(item, dict):
                c = _carrier(_low(item), "SCC")
            elif isinstance(item, str):
                c = {"role": "SCC", "band": band_of(item)}
            else:
                continue
            if c["band"]:
                out.append(c)
        if out:
            break
    return out


def modem_raw(item: dict, index: int = 0) -> dict:
    """One modem's record parts from one entry of the status list."""
    low = _low(item)
    state, roaming = state_of(pick(low, "state"))
    if isinstance(low.get("roaming"), bool):
        roaming = low["roaming"]
    tech = tech_of(pick(low, "tech"))
    mcc, mnc = _code(pick(low, "mcc"), 3), _code(pick(low, "mnc"), 2)
    plmn = _code(pick(low, "plmn"), 5) or mcc + mnc
    main = _carrier(low, "PCC", nr=tech == "5G SA")
    carriers = ([main] if main["band"] else []) + (_extra_carriers(low) if main["band"] else [])
    nr = None
    for name in NR_KEYS:
        if isinstance(low.get(name), dict):
            part = _carrier(_low(low[name]), "NR", nr=True)
            nr = part if part["band"] and tech != "5G SA" else None
            break
    cell = {"eci": None if tech == "5G SA" else ident(pick(low, "cell"), 9), "tac": ident(pick(low, "tac"), 6),
            "pci": main["pci"], "earfcn": main["earfcn"], "band": main["band"], "bw_dl_mhz": main["bw_dl_mhz"],
            "bw_ul_mhz": main["bw_ul_mhz"]}
    signal = {k: main[k] for k in ("rsrp", "rsrq", "sinr", "rssi", "cqi")}
    mid = pick(low, "id")
    return {"key": schema.text(str(mid if mid is not None else index), 32) or str(index), "name": pick(low, "name") or "",
            "state": state, "tech": tech, "roaming": roaming,
            "operator": {"name": pick(low, "operator") or "", "plmn": plmn, "mcc": mcc, "mnc": mnc},
            "cell": cell, "signal": signal, "carriers": carriers, "nr": nr, "traffic": {}, "device": {}}


def modem_items(body) -> list:
    """The modem entries of the reply (a list of modems, a single modem, or a document that holds the list)."""
    data = body.get("data") if isinstance(body, dict) and "data" in body else body
    if isinstance(data, dict):
        inner = [data[k] for k in ("modems", "modem", "items", "list") if isinstance(data.get(k), list)]
        data = inner[0] if inner else [data]
    return [x for x in data if isinstance(x, dict) and x][:MAX_MODEMS] if isinstance(data, list) else []


def device_of(body) -> dict:
    """{"model", "firmware"} from the device status page (empty when it holds neither)."""
    data = body.get("data") if isinstance(body, dict) and isinstance(body.get("data"), dict) else {}
    parts = [_low(data.get(k)) for k in ("static", "board")] + [_low(data)]       # never "mnfinfo": it holds the serial number
    found = {}
    for key, names in (("model", MODEL_KEYS), ("firmware", FIRMWARE_KEYS)):
        for low in parts:
            v = pick(low, key, {key: names})
            if v is not None:
                found[key] = str(v)
                break
    return found


def to_raw_list(modems_body, device=None) -> list:
    """Record parts of every modem (``device``: what ``device_of`` found). Raises ValueError when the reply holds no modem."""
    items = modem_items(modems_body)
    if not items:
        raise ValueError("no modem")
    dev = device or {}
    out, seen = [], set()
    for i, item in enumerate(items):
        raw = modem_raw(item, i)
        if raw["key"] in seen:
            raw["key"] = "%s-%d" % (raw["key"], i)
        seen.add(raw["key"])
        raw["device"] = dict(dev)
        out.append(raw)
    return out
