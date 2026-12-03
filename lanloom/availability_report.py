"""Nightly report section "Availability": how steady the devices and connections were over the last seven days.

It names the wobbly ones (three or more gaps in 7 days, see availability.py) as points to look at and gives the typical
repair time; a calm week is one line. The single outages of the night are in the "Devices" section already, this one is
the trend behind them. A device a person marked "often switched off" is left out, with its services: its off times are no
outages, also the gaps from before the mark (lanloom#28, #47). A wobbly line a person ticked off stays quiet in the next reports until a new gap
starts after the report it was ticked in; then it is a point again, with the gaps since the tick (lanloom#46). The 7-day
window and the sums stay as they are. Texts are i18n keys."""
from .nightly.contrib import Contribution, _short, item, register, section
from .web_history import subject_names

SEEN_NAMES = 3          # names in the quiet "ticked off, nothing new" line


def _subject_device(key: str) -> str:
    """The device a subject belongs to: ``dev:<id>`` and ``svc:<id>|<port>`` name one, a connection (``src:``) none."""
    if key.startswith("dev:"):
        return key[4:]
    if key.startswith("svc:"):
        return key[4:].rpartition("|")[0]
    return ""


def _stability(ctx) -> dict:
    core = ctx.core
    names = subject_names(core)
    naps = core.sleepy_marks() if hasattr(core, "sleepy_marks") else {}
    return core.availability.stability({k: v for k, v in names.items() if _subject_device(k) not in naps}, ctx.until)


def _available(ctx) -> bool:
    a = getattr(ctx.core, "availability", None)
    return a is not None and a.has_data() and bool(_stability(ctx)["rows"])


def _gaps_since(ctx, row: dict, t0: float) -> int:
    """Gaps of one subject that started after ``t0`` (the end of the report its line was ticked off in). A gap that was
    already going on then is the one the person saw, also when it ended later."""
    try:
        gaps = ctx.core.availability.detail(row["id"], ctx.until)["list"]
    except Exception:
        return row["incidents7"]            # cannot tell: better a point too many than a quiet line that hides news
    return min(row["incidents7"], sum(1 for g in gaps if g["from"] >= t0))


def _build(ctx) -> dict:
    stab = _stability(ctx)
    rows, sm = stab["rows"], stab["summary"]
    ticked = getattr(ctx, "ticked", None) or {}
    items, seen = [], []
    for r in rows:
        if not r["wobbly"]:
            continue
        iid = "av-wob:" + r["id"]
        t0 = ticked.get(iid)
        if t0 is None:
            items.append(item(iid, "avail.report.wobbly", "warn", point=True, name=r["title"], n=r["incidents7"],
                              mttr_dur=r["mttr_s"] or 0))
            continue
        more = _gaps_since(ctx, r, t0)
        if not more:
            seen.append(r["title"])
            continue
        items.append(item(iid, "avail.report.wobbly_more", "warn", point=True, name=r["title"], more=more, n=r["incidents7"]))
    if seen:
        names = [_short(n, 40) for n in seen]
        items.append(item("av-seen", "avail.report.seen", "info", False, n=len(seen),
                          names=", ".join(names[:SEEN_NAMES]) + (" …" if len(names) > SEEN_NAMES else "")))
    total = len(rows)
    if not sm["incidents7"]:
        return section("availability", "avail.report.title", "avail.report.summary_calm", items, total=total)
    if sm["mttr_s"]:
        return section("availability", "avail.report.title", "avail.report.summary", items, total=total, stable=sm["stable"],
                       n=sm["incidents7"], mttr_dur=sm["mttr_s"])
    return section("availability", "avail.report.title", "avail.report.summary_open", items, total=total, stable=sm["stable"], n=sm["incidents7"])


register(Contribution("availability", 25, "avail.report.title", _available, _build))
