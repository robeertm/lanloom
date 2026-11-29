"""Translation of the status script's JSON document (``mmcli -J`` output of one modem) into ``cellular/1`` record parts
(pure, no network).

The document is ``{"info": <mmcli -m N -J>, "signal": <--signal-get -J or null>, "location": <--location-get -J or null>}``.
Only the fields named here are read: the modem state, access technologies, current bands, model and revision, the 3GPP
operator and registration state, the signal figures (``mmcli`` writes them as text, ``"--"`` for none) and the 3GPP cell
location (cell id and tracking area as hexadecimal text). Equipment and subscriber identities, SIM data, phone numbers
and everything else in the output are never touched. The modem does not tell a physical cell id, channel number or
bandwidth, so those stay unknown.

``current-bands`` lists the bands the modem reports as in use; depending on the driver this can be the configured set
rather than the serving carriers, so the first band is taken as the primary carrier and the rest as secondary ones.
"""
import re

from .._mobile import schema

STATES = {"connected": "connected", "registered": "registered", "connecting": "registered", "disconnecting": "registered",
          "searching": "searching", "enabled": "searching", "enabling": "searching", "initializing": "searching",
          "disabled": "disconnected", "disabling": "disconnected", "locked": "disconnected", "failed": "disconnected"}
MAX_BANDS = 24


def _d(value) -> dict:
    return value if isinstance(value, dict) else {}


def _s(value):
    """Text of a value, None for ``--`` and empty text."""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    s = str(value).strip()
    return None if s in ("", "--") else s


def _list(value) -> list:
    if isinstance(value, str):
        return [value] if _s(value) else []
    return [v for v in value if isinstance(v, str) and _s(v)] if isinstance(value, list) else []


def hexint(value, digits: int):
    """Integer of hexadecimal text of at most ``digits`` digits (``00ABCD12``, ``0x1234``), else None."""
    s = _s(value)
    if s is None:
        return None
    if s.lower().startswith("0x"):
        s = s[2:]
    return int(s, 16) if re.fullmatch(r"[0-9A-Fa-f]{1,%d}" % digits, s) else None


def state_of(value) -> str:
    return STATES.get(str(value or "").strip().lower(), "unknown")


def tech_of(words) -> str:
    """The technology from ModemManager's access-technology words: LTE and NR together are a non-standalone link."""
    techs = {schema.tech_of(w) for w in words}
    if "5G SA" in techs and "LTE" in techs:
        return "5G NSA"
    for name in ("5G SA", "LTE", "3G", "2G"):
        if name in techs:
            return name
    return None


def _bands(words, prefix):
    out = []
    for w in words:
        if str(w).lower().startswith(prefix) and schema.band_of(w, nr=prefix == "ngran") and w not in out:
            out.append(w)
    return out[:MAX_BANDS]


def _figures(sig) -> dict:
    sig = _d(sig)
    return {"rsrp": sig.get("rsrp"), "rsrq": sig.get("rsrq"), "sinr": sig.get("snr"), "rssi": sig.get("rssi")}


def to_raw(doc: dict) -> dict:
    """One modem's record parts from the script's document. Raises ValueError when there is no modem in it."""
    doc = _d(doc)
    modem = _d(_d(doc.get("info")).get("modem"))
    gen = _d(modem.get("generic"))
    if not gen:
        raise ValueError("no modem")
    g3 = _d(modem.get("3gpp"))
    sig = _d(_d(_d(doc.get("signal")).get("modem")).get("signal"))
    loc = _d(_d(_d(_d(doc.get("location")).get("modem")).get("location")).get("3gpp"))
    words = _list(gen.get("access-technologies"))
    tech = tech_of(words)
    reg = str(_s(g3.get("registration-state")) or "").lower()
    roaming = True if reg.startswith("roaming") else False if reg.startswith("home") else None
    plmn = _s(g3.get("operator-code")) or ((_s(loc.get("mcc")) or "") + (_s(loc.get("mnc")) or ""))
    bands = _list(gen.get("current-bands"))
    lte, nr_bands = _bands(bands, "eutran"), _bands(bands, "ngran")
    carriers, nr = [], None
    key = "5g" if tech == "5G SA" else "lte" if tech in ("LTE", "5G NSA") else "umts" if tech == "3G" else "gsm" if tech == "2G" else ""
    figs = _figures(sig.get(key))
    primary = nr_bands if tech == "5G SA" else lte if tech in ("LTE", "5G NSA") else []
    carriers = [dict(figs, role="PCC", band=b) if i == 0 else {"role": "SCC", "band": b} for i, b in enumerate(primary)]
    if tech == "5G NSA" and nr_bands:
        nr = dict(_figures(sig.get("5g")), band=nr_bands[0])
        carriers += [{"role": "NR", "band": b} for b in nr_bands[1:]]
    cell = {"eci": None if tech == "5G SA" else hexint(loc.get("cid"), 9), "tac": hexint(loc.get("tac"), 6),
            "band": carriers[0]["band"] if carriers else None}
    return {"key": "0", "name": "", "state": state_of(gen.get("state")), "tech": tech, "roaming": roaming,
            "operator": {"name": _s(g3.get("operator-name")) or "", "plmn": plmn}, "cell": cell, "signal": figs,
            "carriers": carriers, "nr": nr, "traffic": {},
            "device": {"model": _s(gen.get("model")), "firmware": _s(gen.get("revision"))}}
