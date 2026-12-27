"""Nightly report section "New since the last report" (LT33), shown first.

Three kinds of news, all read from what Lanloom already has - nothing is scanned for it:

* new devices: the ``dev_new`` events of the journal in the period (a device on a wireless link is listed as a wireless client);
* new wireless clients: the same events, when the device sits on a radio link - with network name, band and access point;
* new open services: the services list compared with the register of the previous report (``keep["news"]``). The first
  report after this feature has no register and takes everything as known (no flood on the first night).

Every line names the vendor (from the hardware-address registry) and where the device sits (network, access point or
switch). These lines are plain notes: the devices section already carries the new devices as points, so the headline
does not count them twice. Nothing new -> one calm sentence. Texts are i18n keys; the names are data.
"""
from __future__ import annotations

from .contrib import Contribution, Ctx, _short, item, register, section

ID = "news"
KEEP_ID = "news"
MAX_SERVICE_KEYS = 2000
NEWS_KEYS = {(False, True): "report.news.device", (False, False): "report.news.device_plain",
             (True, True): "report.news.radio", (True, False): "report.news.radio_plain"}


def _available(ctx: Ctx) -> bool:
    """A source exists: the journal has seen new devices at some time, or services are known."""
    if ctx.journal.any(("dev_new",)):
        return True
    svc = getattr(ctx.core, "services", None)
    try:
        return bool(svc is not None and svc.listing())
    except Exception:
        return False


def _where(ctx: Ctx, did: str, tags: dict, links: dict, names: dict) -> tuple[bool, str]:
    """(on a radio link, "network, wireless network (band), access point"): only the names that are known."""
    link = links.get(did) or {}
    tag = tags.get(did) or {}
    radio = link.get("medium") == "radio"
    parts = []
    if tag.get("net"):
        parts.append(_short(tag["net"], 40))
    if radio and (link.get("ssid") or tag.get("ssid")):
        ssid = _short(link.get("ssid") or tag.get("ssid"), 40)
        band = link.get("band") or tag.get("band")
        parts.append("%s (%s)" % (ssid, band) if band else ssid)
    via = names.get(link.get("parent")) if link.get("parent") else None
    if via:
        parts.append(_short(via, 40))
    return radio, ", ".join(parts)


def _devices(ctx: Ctx) -> list:
    evs = ctx.events("dev_new")
    if not evs:
        return []
    core = ctx.core
    current = {d["id"]: d for d in core.store.devices()}
    names = {i: _short(d.get("user_title") or d["title"] or d["ip"] or "") for i, d in current.items()}
    try:
        tags = core.net_tags()
    except Exception:
        tags = {}
    try:
        links = core.topology()["links"] if core.topo_obs else {}
    except Exception:
        links = {}
    out, seen = [], set()
    for ev in evs:
        d = ev["data"]
        did = d.get("id") or ""
        if did in seen:
            continue
        seen.add(did)
        radio, where = _where(ctx, did, tags, links, names)
        detail = ", ".join(x for x in (_short(d.get("vendor") or "", 40), where) if x)
        key = NEWS_KEYS[(radio, bool(detail))]
        out.append(item("news:dev:%s" % did, key, "info", False,
                        name=names.get(did) or _short(d.get("title")), ip=d.get("ip") or "", detail=detail, kind="radio" if radio else "device"))
    return out


def _services(ctx: Ctx) -> list:
    svc = getattr(ctx.core, "services", None)
    if svc is None:
        return []
    try:
        rows = [r for r in svc.listing() if r.get("state") != "removed"]
    except Exception:
        return []
    now = sorted(r["key"] for r in rows)[:MAX_SERVICE_KEYS]
    prev = ((ctx.prev or {}).get("keep") or {}).get(KEEP_ID)
    ctx.keep[KEEP_ID] = {"svc": now}
    if not isinstance(prev, dict) or not isinstance(prev.get("svc"), list):
        return []                                      # baseline: everything found counts as known
    known = set(prev["svc"])
    out = []
    for r in rows:
        if r["key"] in known or r["key"] not in now:
            continue
        label = _short(r.get("label") or r.get("name") or "", 40) or str(r["port"])
        out.append(item("news:svc:%s" % r["key"], "report.news.service", "info", False, service=label, name=_short(r["title"]),
                        ip=r["ip"], port=r["port"], proto=(r.get("proto") or "tcp").upper(), kind="service"))
    return out


def _build(ctx: Ctx) -> dict:
    items = _devices(ctx) + _services(ctx)
    n = len(items)
    if not n:
        return section(ID, "report.sec.news", "report.news.none", [])
    parts = [{"key": "report.news.part." + k, "vars": {"n": c}} for k, c in
             ((k, sum(1 for i in items if i["vars"]["kind"] == k)) for k in ("device", "radio", "service")) if c]
    return section(ID, "report.sec.news", "report.news.summary", items, parts=parts, n=n)


register(Contribution(ID, 5, "report.sec.news", _available, _build))
