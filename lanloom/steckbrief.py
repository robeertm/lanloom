"""The one-sentence summary on top of a device card (LG33): what the device is, where it sits, since when Lanloom knows it and
whom it was seen talking to. Only facts Lanloom already has - no new requests, nothing is written."""
import ipaddress

TALK_WINDOW = "24h"


def _address(text):
    try:
        return ipaddress.ip_address(text or "")
    except ValueError:
        return None


def _network(core, dev: dict, link: dict):
    """(network name, guest?) from the fresh readings of the controller integrations; (None, False) when none knows it."""
    addr, mac = _address(dev.get("ip")), (dev.get("mac") or "").lower()
    name, best, guest = None, -1, False
    for entry in core.live_configs():
        state = entry.get("state") or {}
        for net in state.get("networks") or []:
            try:
                cidr = ipaddress.ip_network(net.get("cidr") or "", strict=False)
            except ValueError:
                continue
            if addr is not None and addr in cidr and cidr.prefixlen > best:
                best, name, guest = cidr.prefixlen, net.get("name"), net.get("purpose") == "guest"
        if mac and any(d.get("guest") and (d.get("mac") or "").lower() == mac for d in state.get("devices") or []):
            guest = True
        ssid = (link or {}).get("ssid")
        if ssid and any(s.get("guest") and s.get("name") == ssid for s in state.get("ssids") or []):
            guest = True
    return name if name and name != "?" else None, guest


def _talk(core, device_id: str):
    """Who the device was seen talking to in the last day (the measured data paths), or None when nothing was measured."""
    view = core.paths_device(device_id, TALK_WINDOW)
    internet = bool(view.get("countries") or view.get("own") or view.get("anycast") or view.get("unassigned"))
    partners = [p for p in view.get("lan") or [] if p.get("id") != device_id]
    if not internet and not partners:
        return None
    only = None
    if not internet and len(partners) == 1:
        p = partners[0]
        only = {"kind": p.get("kind") or "", "title": p.get("title") or "", "self": bool(p.get("self"))}
    return {"internet": internet, "n": len(partners), "only": only}


def facts(core, dev: dict, link: dict = None) -> dict:
    """``dev``: the device view of the card, ``link``: its physical link (for the wireless network name)."""
    net, guest = _network(core, dev, link)
    return {"kind": "self" if dev.get("is_self") else dev.get("kind") or "unknown", "vendor": dev.get("vendor") or None,
            "net": net, "guest": guest, "first_seen": dev.get("first_seen") or None, "talk": _talk(core, dev["id"])}
