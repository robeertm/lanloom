"""Translation of the Zyxel fixed-wireless router's data-layer pages into ``cellular/1`` record parts (pure, no network).

The router reports ``-128`` where a level is not available and ``0`` for a missing quality index; both become
unknown. It tells the serving cell identity (``INTF_Cell_ID``, the 28-bit LTE identity), the tracking area, the
physical cell id, the channel number and band, the bandwidth, the secondary carriers and the 5G anchor of a
non-standalone link (no 5G cell identity). Fields that identify a person or a SIM are never read here.
"""
import re

from .._mobile import schema

PLACEHOLDER = -128
OIDS = ("cellwan_status", "cardpage_status", "Traffic_Status")
NETWORK_RE = re.compile(r"\A(?:Current_)?(.+?)_[A-Z0-9-]+_(\d{5,6})\Z")


def _first(page):
    return page[0] if isinstance(page, list) and page and isinstance(page[0], dict) else {}


def _level(value):
    v = schema.num(value)
    return None if v is None or v == PLACEHOLDER else v


def _index(value):
    v = schema.num(value)
    return None if v is None or v == 0 else v


def _quality(value, cqi):
    """The router sends 0 for a missing signal-to-noise ratio, together with a zero quality index."""
    v = schema.num(value)
    return None if v is None or v == PLACEHOLDER or (v == 0 and not _index(cqi)) else v


def _carrier(role, band, earfcn, pci, rsrp, rsrq, sinr, rssi, dl, ul, cqi):
    return {"role": role, "band": band, "earfcn": earfcn, "pci": pci, "rsrp": _level(rsrp), "rsrq": _level(rsrq),
            "sinr": _quality(sinr, cqi), "rssi": _level(rssi), "bw_dl_mhz": schema.num(dl), "bw_ul_mhz": schema.num(ul),
            "cqi": _index(cqi)}


def network_of(value):
    """(operator name, network code) from ``Current_<operator>_<technology>_<code>``."""
    m = NETWORK_RE.match(str(value or ""))
    return (m.group(1), m.group(2)) if m else (str(value or ""), "")


def to_raw(pages: dict) -> dict:
    """One modem's record parts from the pages ``{oid: object list}``. Raises ValueError when there is no cellular page."""
    cs = _first(pages.get("cellwan_status"))
    if not cs:
        raise ValueError("no cellular status")
    cp = _first(pages.get("cardpage_status"))
    di = cp.get("DeviceInfo") if isinstance(cp.get("DeviceInfo"), dict) else {}
    name, plmn = network_of(cs.get("INTF_Network_In_Use"))
    tech = schema.tech_of(cs.get("INTF_Current_Access_Technology"))
    status = str(cs.get("INTF_Status") or "")
    state = "connected" if status == "Up" else "disconnected" if status else "unknown"
    pband = str(cs.get("INTF_Current_Band") or "")
    cqi = cs.get("INTF_CQI")
    prim = _carrier("PCC", pband, cs.get("INTF_RFCN"), cs.get("INTF_PhyCell_ID"), cs.get("INTF_RSRP"), cs.get("INTF_RSRQ"),
                    cs.get("INTF_SINR"), cs.get("INTF_RSSI"), cs.get("INTF_Downlink_Bandwidth"), cs.get("INTF_Uplink_Bandwidth"), cqi)
    carriers = [prim] if pband else []
    for s in cs.get("SCC_Info") or []:
        if isinstance(s, dict) and s.get("Enable") and s.get("Band"):
            carriers.append(_carrier("SCC", str(s.get("Band")), s.get("RFCN"), s.get("PhysicalCellID"), s.get("RSRP"), s.get("RSRQ"),
                                     s.get("SINR"), s.get("RSSI"), s.get("DownlinkBandwidth"), s.get("UplinkBandwidth"), s.get("CQI")))
    nr = None
    if cs.get("NSA_Enable") and cs.get("NSA_Band"):
        nr = _carrier("NR", str(cs.get("NSA_Band")), cs.get("NSA_RFCN"), cs.get("NSA_PhyCellID"), cs.get("NSA_RSRP"), cs.get("NSA_RSRQ"),
                      cs.get("NSA_SINR"), cs.get("NSA_RSSI"), cs.get("NSA_DownlinkBandwidth"), None, cs.get("NSA_CQI"))
    standalone = bool(pband) and pband.lower().startswith("n")
    if standalone:
        tech = tech or "5G SA"
    elif nr is not None and tech in (None, "LTE", "5G NSA"):
        tech = "5G NSA"
    cell = {"eci": cs.get("INTF_Cell_ID"), "tac": cs.get("INTF_TAC"), "pci": prim["pci"], "earfcn": prim["earfcn"], "band": pband,
            "bw_dl_mhz": prim["bw_dl_mhz"], "bw_ul_mhz": prim["bw_ul_mhz"]}
    if standalone:
        cell["eci"] = None                      # a 5G cell identity is 36 bits wide: the LTE split would be wrong
    signal = {k: prim[k] for k in ("rsrp", "rsrq", "sinr", "rssi", "cqi")}
    wan = next((w for w in cp.get("WanLanInfo") or [] if isinstance(w, dict) and w.get("LinkType") == "CELL" and w.get("Status") == "Up"), {})
    traffic = _traffic(pages.get("Traffic_Status"), wan.get("X_ZYXEL_IfName"))
    return {"key": "0", "name": "", "state": state, "tech": tech, "operator": {"name": name, "plmn": plmn}, "cell": cell,
            "signal": signal, "carriers": carriers, "nr": nr, "traffic": traffic,
            "device": {"model": di.get("ModelName"), "firmware": di.get("SoftwareVersion")}}


def _traffic(page, ifname):
    ts = _first(page)
    out = {}
    ifs, sts = ts.get("ipIface") or [], ts.get("ipIfaceSt") or []
    for i, f in enumerate(ifs):
        if ifname and isinstance(f, dict) and f.get("X_ZYXEL_IfName") == ifname and i < len(sts) and isinstance(sts[i], dict):
            out = {"rx_bytes": sts[i].get("BytesReceived"), "tx_bytes": sts[i].get("BytesSent"), "uptime_s": f.get("X_ZYXEL_UpTime")}
    return out
