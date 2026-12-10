"""Sectors of a mast, carriers on masts, "router in the wedge" and the one-shot phone calculation (pure functions, no I/O).

The cell list (``cellmap``) knows the cells of a mast: every cell has a position, a range and - for LTE - the number of its sector
(the low eight bits of the cell identity). A mast has one *wedge* per direction its cells point to. All of it is an **estimate** and is
always labelled as one:

* **mast position** - the mean of its cells' positions (``estimated``) or what an administrator typed (``manual``);
* **sector direction** - the bearing from the mast to the mean of the sector's cells (cells closer than ``MIN_DISTANCE_M`` to the mast
  carry no direction); cells whose bearings lie within ``GAP_DEG`` of each other make one wedge (all bands of one sector);
* **opening** - 120 degrees for three wedges, 90 degrees for four or more, 65 degrees otherwise (the usual layouts of a mast);
* **reach** - the largest range the list gives for the sector's cells, at least 1.5 times the largest distance of a cell to the mast,
  capped to ``REACH_MIN_M`` .. ``REACH_MAX_M``;
* **quality** - ``confirmed``: at least two cells of the wedge agree on the direction and have ``CONFIRM_SAMPLES`` measurements;
  ``estimated``: anything less; ``manual``: an administrator set the direction (never overwritten by a new import).

Nothing here stores anything. Positions of masts are the cell list's (public data); a position of the router or of a phone is only
ever computed from and never kept.
"""
from __future__ import annotations

import math
from typing import Optional

EARTH_M = 6371008.8
GAP_DEG = 35.0                  # bearings closer than this belong to one wedge
MIN_DISTANCE_M = 40.0           # a cell this close to the mast says nothing about a direction
CONFIRM_SAMPLES = 5
REACH_MIN_M, REACH_MAX_M, REACH_DEFAULT_M = 250, 6000, 1000
WEIGHT_MAX = 500                # one cell with very many measurements must not pull the mast position alone
EDGE_DEG = 15.0                 # "at the edge": this far beyond the half opening
BAND_REACH_KM = {"low": 12.0, "mid": 8.0, "high": 4.0}      # how far a mast can plausibly be for a carrier of that band class
LOW_BANDS = ("B8", "B12", "B13", "B14", "B17", "B20", "B28", "n8", "n20", "n28", "n71")
HIGH_BANDS = ("B7", "B38", "B40", "B41", "B42", "B43", "n38", "n40", "n41", "n77", "n78", "n79")
MAX_OPENING = 180.0
OVERRIDE_SETTING = "cellmap_overrides"
MAX_OVERRIDES = 40


# ------------------------------------------------------------------ geometry
def bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compass degrees 0..360 from point 1 to point 2."""
    p1, p2, dl = math.radians(lat1), math.radians(lat2), math.radians(lon2 - lon1)
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return round(math.degrees(math.atan2(y, x)) % 360.0, 1)


def distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dl / 2) ** 2
    return 2 * EARTH_M * math.asin(min(1.0, math.sqrt(a)))


def angle_gap(a: float, b: float) -> float:
    """Smallest angle between two compass directions, 0..180."""
    d = abs((a - b) % 360.0)
    return d if d <= 180.0 else 360.0 - d


def circular_mean(angles: list, weights: Optional[list] = None) -> float:
    ws = weights or [1.0] * len(angles)
    x = sum(w * math.sin(math.radians(a)) for a, w in zip(angles, ws))
    y = sum(w * math.cos(math.radians(a)) for a, w in zip(angles, ws))
    return round(math.degrees(math.atan2(x, y)) % 360.0, 1)


def weighted_centre(points: list) -> tuple:
    """(lat, lon) of (lat, lon, weight) points; fine for the few kilometres around one mast."""
    tw = sum(w for _, _, w in points) or 1.0
    return sum(p[0] * p[2] for p in points) / tw, sum(p[1] * p[2] for p in points) / tw


def clusters(items: list) -> list:
    """Group (key, bearing) pairs whose bearings follow each other with gaps of at most ``GAP_DEG`` (a circle, so the first and the last
    can join). Returns a list of lists of pairs."""
    if not items:
        return []
    ordered = sorted(items, key=lambda i: i[1])
    if len(ordered) == 1:
        return [ordered]
    groups, cur = [], [ordered[0]]
    for it in ordered[1:]:
        if it[1] - cur[-1][1] <= GAP_DEG:
            cur.append(it)
        else:
            groups.append(cur)
            cur = [it]
    groups.append(cur)
    if len(groups) > 1 and (ordered[0][1] + 360.0) - ordered[-1][1] <= GAP_DEG:        # the circle closes
        groups[0] = groups.pop() + groups[0]
    return groups


def opening_for(n_wedges: int) -> float:
    return 90.0 if n_wedges >= 4 else 120.0 if n_wedges == 3 else 65.0


def reach_for(range_m, farthest_m: float = 0.0) -> int:
    r = max(float(range_m or 0), 1.5 * float(farthest_m or 0))
    if r <= 0:
        return REACH_DEFAULT_M
    return int(min(REACH_MAX_M, max(REACH_MIN_M, r)))


# ------------------------------------------------------------------ overrides (administrators)
class OverrideError(ValueError):
    """The entry is not usable; the text is an i18n key."""


def parse_override(data: dict) -> dict:
    """``{"enb", "lat"?, "lon"?, "sector"?, "azimuth"?, "opening"?}`` from the typed data. A mast position needs both coordinates, a sector
    needs an azimuth. Raises ``OverrideError``."""
    if not isinstance(data, dict):
        raise OverrideError("cmap.err.override")
    try:
        enb = int(data.get("enb"))
    except (TypeError, ValueError):
        raise OverrideError("cmap.err.override") from None
    if not (0 <= enb < (1 << 20)):
        raise OverrideError("cmap.err.override")
    out: dict = {"enb": enb}
    lat, lon = data.get("lat"), data.get("lon")
    if lat not in (None, "") or lon not in (None, ""):
        try:
            la, lo = float(lat), float(lon)
        except (TypeError, ValueError):
            raise OverrideError("cmap.err.coords") from None
        if not (-90.0 <= la <= 90.0 and -180.0 <= lo <= 180.0) or la != la or lo != lo:
            raise OverrideError("cmap.err.coords")
        out["lat"], out["lon"] = round(la, 6), round(lo, 6)
    if data.get("sector") not in (None, ""):
        try:
            sector = int(data["sector"])
            az = float(data.get("azimuth"))
        except (TypeError, ValueError):
            raise OverrideError("cmap.err.azimuth") from None
        if not (0 <= sector <= 255) or not (0.0 <= az <= 360.0) or az != az:
            raise OverrideError("cmap.err.azimuth")
        out["sector"], out["azimuth"] = sector, round(az % 360.0, 1)
        if data.get("opening") not in (None, ""):
            try:
                op = float(data["opening"])
            except (TypeError, ValueError):
                raise OverrideError("cmap.err.azimuth") from None
            if not (10.0 <= op <= MAX_OPENING):
                raise OverrideError("cmap.err.azimuth")
            out["opening"] = round(op, 0)
    if "lat" not in out and "sector" not in out:
        raise OverrideError("cmap.err.override")
    return out


def store_override(book: dict, entry: dict) -> dict:
    """The overrides with ``entry`` merged in (a new dict). Key ``enb:<n>``; sectors by number."""
    book = {k: dict(v) for k, v in (book or {}).items() if isinstance(v, dict)}
    key = "enb:%d" % entry["enb"]
    if key not in book and len(book) >= MAX_OVERRIDES:
        raise OverrideError("cmap.err.too_many")
    cur = book.setdefault(key, {})
    if "lat" in entry:
        cur["lat"], cur["lon"] = entry["lat"], entry["lon"]
    if "sector" in entry:
        sec = dict(cur.get("sectors") or {})
        sec[str(entry["sector"])] = {k: entry[k] for k in ("azimuth", "opening") if k in entry}
        cur["sectors"] = sec
    return book


def drop_override(book: dict, key: str, what: str = "all", sector: Optional[int] = None) -> tuple:
    """(new book, changed). ``what``: ``all`` (whole mast), ``position`` or ``sector`` (with ``sector``)."""
    book = {k: dict(v) for k, v in (book or {}).items() if isinstance(v, dict)}
    cur = book.get(key)
    if cur is None:
        return book, False
    if what == "position":
        changed = cur.pop("lat", None) is not None
        cur.pop("lon", None)
    elif what == "sector" and sector is not None:
        sec = dict(cur.get("sectors") or {})
        changed = sec.pop(str(sector), None) is not None
        cur["sectors"] = sec
    else:
        book.pop(key)
        return book, True
    if not cur.get("sectors") and "lat" not in cur:
        book.pop(key, None)
    return book, changed


# ------------------------------------------------------------------ one mast
def build_wedges(site: dict, cells: list, override: Optional[dict] = None) -> list:
    """Wedges of one LTE mast.

    ``site`` carries ``lat``/``lon`` (the estimate); ``cells`` are ``{"cell", "lat", "lon", "range", "samples", "pci"}`` dicts. The override
    (``{"lat", "lon", "sectors": {"<n>": {"azimuth", "opening"}}}``) replaces the mast position and wedge directions."""
    ov = override or {}
    lat, lon = (ov["lat"], ov["lon"]) if ov.get("lat") is not None else (site["lat"], site["lon"])
    pointing, silent = [], []
    for c in cells:
        d = distance(lat, lon, c["lat"], c["lon"])
        (pointing if d >= MIN_DISTANCE_M else silent).append((c, d))
    groups = clusters([(i, bearing(lat, lon, pointing[i][0]["lat"], pointing[i][0]["lon"])) for i in range(len(pointing))])
    opening = opening_for(len(groups))
    wedges = []
    for g in groups:
        members = [pointing[i] for i, _ in g]
        weights = [min(WEIGHT_MAX, max(1, m[0].get("samples") or 1)) for m in members]
        az = circular_mean([b for _, b in g], weights)
        numbers = sorted({m[0]["cell"] & 255 for m in members})
        samples = sum(m[0].get("samples") or 0 for m in members)
        confirmed = len(members) >= 2 and all((m[0].get("samples") or 0) >= CONFIRM_SAMPLES for m in members)
        wedges.append({"id": numbers[0], "numbers": numbers, "azimuth": az, "opening": opening, "quality": "confirmed" if confirmed else "estimated",
                       "reach_m": reach_for(max(m[0].get("range") or 0 for m in members), max(m[1] for m in members)), "samples": samples,
                       "cells": [{"cell": m[0]["cell"], "pci": m[0].get("pci"), "number": m[0]["cell"] & 255} for m in members]})
    for c, _ in silent:                                          # a cell on the mast itself: it belongs to a wedge only by number
        n = c["cell"] & 255
        for w in wedges:
            if n in w["numbers"]:
                w["cells"].append({"cell": c["cell"], "pci": c.get("pci"), "number": n})
    wedges.sort(key=lambda w: w["azimuth"])
    for number, spec in sorted((ov.get("sectors") or {}).items(), key=lambda kv: int(kv[0])):
        n = int(number)
        hit = next((w for w in wedges if n in w["numbers"]), None)
        if hit is None:                                          # a sector only the administrator knows
            hit = {"id": n, "numbers": [n], "opening": opening, "reach_m": REACH_DEFAULT_M, "samples": 0, "cells": []}
            wedges.append(hit)
        hit["azimuth"] = round(float(spec["azimuth"]) % 360.0, 1)
        if spec.get("opening") is not None:
            hit["opening"] = float(spec["opening"])
        hit["quality"] = "manual"
    wedges.sort(key=lambda w: w["azimuth"])
    return wedges


def state_in_wedge(wedge: dict, direction: float) -> tuple:
    """(``inside`` | ``edge`` | ``outside``, deviation in degrees) of a compass direction seen from the mast."""
    dev = angle_gap(direction, wedge["azimuth"])
    half = wedge["opening"] / 2.0
    return ("inside" if dev <= half else "edge" if dev <= half + EDGE_DEG else "outside"), round(dev, 1)


def wedge_of_cell(wedges: list, number: Optional[int], pci: Optional[int] = None) -> Optional[dict]:
    """The wedge a serving cell belongs to: by its sector number, else by the physical cell id."""
    for w in wedges:
        if number is not None and number in w["numbers"]:
            return w
    if pci is not None:
        for w in wedges:
            if any(c.get("pci") == pci for c in w["cells"]):
                return w
    return None


# ------------------------------------------------------------------ carriers on masts
def band_class(band: Optional[str]) -> str:
    return "low" if band in LOW_BANDS else "high" if band in HIGH_BANDS else "mid"


def match_carrier(carrier: dict, sites: list, serving_key: Optional[str], ref: Optional[tuple]) -> dict:
    """Which mast and sector a carrier (band + physical cell id, no cell identity) belongs to.

    1. A cell of the serving mast has that PCI: ``same`` mast - quality ``sure`` when exactly one sector has it, else ``likely``.
    2. Otherwise masts within the reach plausible for the band (low bands carry further) with a cell of that PCI: ``other`` mast - ``likely``
       when only one such sector exists, else ``possible`` (the nearest one, a sector whose wedge points at the reference place first).
    Without a PCI, or without a hit: ``unknown``. A 5G anchor (band ``nXX``) is only looked for among 5G cells.
    ``ref`` is where the router is (placed by an administrator) or, failing that, the serving mast."""
    out = {"kind": "unknown", "quality": None, "site": None, "sector": None, "distance_m": None, "candidates": 0}
    pci, band = carrier.get("pci"), carrier.get("band")
    if pci is None:
        return out
    nr = str(band or "").startswith("n")
    hits = []
    for s in sites:
        if (s.get("radio") == "NR") != nr:
            continue
        for w in s.get("wedges") or []:
            if any(c.get("pci") == pci for c in w["cells"]):
                hits.append((s, w))
        if not (s.get("wedges")):
            for c in s.get("members") or []:
                if c.get("pci") == pci:
                    hits.append((s, None))
                    break
    if not hits:
        return out
    same = [h for h in hits if h[0]["key"] == serving_key]
    if same:
        s, w = same[0]
        return dict(out, kind="same", quality="sure" if len(same) == 1 else "likely", site=s["key"], sector=(w or {}).get("id"), candidates=len(same))
    limit = BAND_REACH_KM[band_class(band)] * 1000.0
    ranked = []
    for s, w in hits:
        d = distance(ref[0], ref[1], s["lat"], s["lon"]) if ref else None
        if d is not None and d > limit:
            continue
        ranked.append((d if d is not None else 0.0, s, w))
    if not ranked:
        return out
    ranked.sort(key=lambda r: r[0])
    d, s, w = ranked[0]
    return dict(out, kind="other", quality="likely" if len(ranked) == 1 else "possible", site=s["key"], sector=(w or {}).get("id"),
                distance_m=int(round(d)) if ref else None, candidates=len(ranked))


# ------------------------------------------------------------------ the phone (one calculation, nothing kept)
def phone_check(sites: list, lat: float, lon: float, enb: Optional[int] = None, sector: Optional[int] = None, limit: int = 12) -> dict:
    """Masts around a place and the probable sector as an ESTIMATE. ``sites`` are the masts of the cell list (with wedges) around the place.
    ``enb``/``sector`` (from the phone's own field test) name the cell the phone is on."""
    rows = []
    for s in sites:
        if not s.get("wedges"):
            continue
        d = distance(lat, lon, s["lat"], s["lon"])
        direction = bearing(s["lat"], s["lon"], lat, lon)
        secs = []
        for w in s["wedges"]:
            st, dev = state_in_wedge(w, direction)
            secs.append({"id": w["id"], "azimuth": w["azimuth"], "opening": w["opening"], "reach_m": w["reach_m"], "quality": w["quality"],
                         "state": st, "deviation": dev})
        rows.append({"key": s["key"], "enb": s.get("enb"), "lat": s["lat"], "lon": s["lon"], "distance_m": int(round(d)), "bearing": direction,
                     "sectors": secs, "faces": any(x["state"] == "inside" for x in secs)})
    rows.sort(key=lambda r: r["distance_m"])
    rows = rows[:limit]
    likely = None
    for r in rows:                                               # the nearest mast whose wedge points at the place, else the nearest mast
        inside = [x for x in r["sectors"] if x["state"] == "inside"]
        if inside:
            x = min(inside, key=lambda i: i["deviation"])
            likely = {"key": r["key"], "sector": x["id"], "distance_m": r["distance_m"], "basis": "wedge",
                      "within_reach": r["distance_m"] <= x["reach_m"]}
            break
    if likely is None and rows:
        r = rows[0]
        x = min(r["sectors"], key=lambda i: i["deviation"]) if r["sectors"] else None
        likely = {"key": r["key"], "sector": x["id"] if x else None, "distance_m": r["distance_m"], "basis": "nearest", "within_reach": False}
    from_input = None
    if enb is not None:
        r = next((i for i in rows if i["enb"] == enb), None)
        from_input = {"enb": enb, "sector": sector, "known": r is not None, "key": r["key"] if r else None, "distance_m": r["distance_m"] if r else None}
    return {"estimate": True, "masts": rows, "likely": likely, "from_input": from_input}
