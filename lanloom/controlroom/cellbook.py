"""Memory of the signal level and mast sketch of the mobile cards.

Two small things the cellular card needs besides the live figures:

* **History of the signal level** - ``sample(cards, now)`` keeps the last twelve hours of RSRP / RSRQ / SINR of every modem **in memory only**
  (a restart starts a new line; nothing is written to disk). ``history`` answers a thinned line for the plot. Every sample also names the
  mast the modem was on and, where the device tells it, the throughput and the line's ping: ``mast_stats`` turns them into one row per mast
  (measuring time, median SINR / RSRP, median throughput under load, median ping) and names the **best mast** - only from
  ``BEST_MIN_S`` of measuring time per mast and only when at least two masts reach it.
* **Mast sketch** - the only position data that exists, and it exists only when an administrator types it in: a *bearing*
  (compass degrees from the router to the mast) and optionally a *distance*, or the coordinates of both ends from which the
  bearing and the distance are computed **once and then forgotten** - the coordinates are never stored or logged, only the bearing and
  the distance. Without such an entry the card has no position at all. The entries are kept per base station (or, when the device
  does not tell the cell identity, per physical cell id and band) in the setting ``cellular_masts`` and are shown to administrators only.

Lanloom ships no cell data and no map data; a position is whatever the person who owns the router knows.
"""
from __future__ import annotations

import math
import threading
from collections import deque
from typing import Optional

SETTING = "cellular_masts"
SAMPLE_GAP_S = 20.0               # no two samples of one modem closer than this
MAX_SAMPLES = 1440                # 12 hours at one reading every 30 seconds
WINDOW_S = 6 * 3600.0             # what the plot shows
MAX_POINTS = 120                  # points sent to the browser
MAX_MASTS = 24
MIN_DISTANCE_M = 10
MAX_DISTANCE_M = 400000
MEASURES = ("rsrp", "rsrq", "sinr")
BEST_MIN_S = 1800.0               # a mast needs half an hour of measurements before it is compared ("best mast")
SLOT_MAX_S = 90.0                 # one reading stands for at most this long (a hole in the line is no measuring time)
BUSY_BPS = 50_000                 # only a link that carries traffic says something about throughput
EARTH_M = 6371000.0


class MastError(ValueError):
    """The entry is not usable; the text is an i18n key."""


def cell_key(detail: dict) -> Optional[str]:
    """Stable key of the serving cell's mast from a ``cellular/1`` record: ``enb:<n>`` or ``pci:<pci>:<band>``; None when unknown."""
    cell = (detail or {}).get("cell") or {}
    if cell.get("enb") is not None:
        return "enb:%d" % cell["enb"]
    if cell.get("pci") is not None:
        return "pci:%d:%s" % (cell["pci"], cell.get("band") or "-")
    return None


def key_of_change(side: dict) -> Optional[str]:
    """Same key for the ``from``/``to`` part of a cell-change entry."""
    side = side or {}
    if side.get("enb") is not None:
        return "enb:%d" % side["enb"]
    if side.get("eci"):
        return "enb:%d" % (int(side["eci"]) >> 8)
    if side.get("pci") is not None:
        return "pci:%d:%s" % (side["pci"], side.get("band") or "-")
    return None


def bearing_and_distance(origin: tuple, mast: tuple) -> tuple:
    """(compass degrees 0..359.9 from origin to mast, metres) of two (lat, lon) pairs."""
    la1, lo1, la2, lo2 = (math.radians(v) for v in (origin[0], origin[1], mast[0], mast[1]))
    dlo = lo2 - lo1
    a = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dlo / 2) ** 2
    dist = 2 * EARTH_M * math.asin(min(1.0, math.sqrt(a)))
    y = math.sin(dlo) * math.cos(la2)
    x = math.cos(la1) * math.sin(la2) - math.sin(la1) * math.cos(la2) * math.cos(dlo)
    return round(math.degrees(math.atan2(y, x)) % 360.0, 1), dist


def _pair(value, what: str) -> tuple:
    if not isinstance(value, dict):
        raise MastError("cell.err.coords")
    try:
        lat, lon = float(value.get("lat")), float(value.get("lon"))
    except (TypeError, ValueError):
        raise MastError("cell.err.coords") from None
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0) or lat != lat or lon != lon:
        raise MastError("cell.err.coords")
    return lat, lon


def parse_entry(data: dict) -> dict:
    """``{"bearing", "distance_m"}`` from the typed data: either ``bearing`` (+ ``distance_m``) or ``from``/``mast`` coordinate pairs."""
    if not isinstance(data, dict):
        raise MastError("cell.err.bearing")
    if data.get("mast") is not None or data.get("router") is not None:
        bearing, dist = bearing_and_distance(_pair(data.get("router"), "router"), _pair(data.get("mast"), "mast"))
        if dist < MIN_DISTANCE_M:
            raise MastError("cell.err.same_place")
        return {"bearing": bearing, "distance_m": int(round(min(dist, MAX_DISTANCE_M)))}
    try:
        bearing = float(data.get("bearing"))
    except (TypeError, ValueError):
        raise MastError("cell.err.bearing") from None
    if not (0.0 <= bearing <= 360.0) or bearing != bearing:
        raise MastError("cell.err.bearing")
    dist = data.get("distance_m")
    if dist in (None, ""):
        return {"bearing": round(bearing % 360.0, 1), "distance_m": None}
    try:
        d = float(dist)
    except (TypeError, ValueError):
        raise MastError("cell.err.distance") from None
    if not (MIN_DISTANCE_M <= d <= MAX_DISTANCE_M) or d != d:
        raise MastError("cell.err.distance")
    return {"bearing": round(bearing % 360.0, 1), "distance_m": int(round(d))}


class CellBook:
    def __init__(self, core, clock=None):
        self.core = core
        self.clock = clock
        self._lock = threading.Lock()
        self._samples: dict = {}          # card id -> deque of (t, rsrp, rsrq, sinr, mast key, rx+tx bps, ping ms)

    # ------------------------------------------------------------------ signal history
    def sample(self, cards: list, now: float, pings: Optional[dict] = None) -> None:
        """Book the figures of every card whose reading is not stale. ``cards`` are the cards of ``controlroom.cellular.cards`` (made for an
        administrator: the mast key comes from the cell identity); ``pings`` maps a line id to the ping of that line's probe."""
        with self._lock:
            for c in cards:
                if c.get("fresh") not in ("fresh", "late") or c.get("age_s") is None:
                    continue
                sig = c.get("signal") or {}
                vals = tuple(sig.get(m) for m in MEASURES)
                if all(v is None for v in vals):
                    continue
                t = now - float(c["age_s"])
                dq = self._samples.setdefault(c["id"], deque(maxlen=MAX_SAMPLES))
                if dq and t - dq[-1][0] < SAMPLE_GAP_S:
                    continue
                rec = c.get("cell") or {}
                key = cell_key(rec)
                tr = rec.get("traffic") or {}
                bps = (tr.get("rx_bps") or 0) + (tr.get("tx_bps") or 0) if tr.get("rx_bps") is not None or tr.get("tx_bps") is not None else None
                ping = (pings or {}).get(c.get("line")) if c.get("active") is not False else None
                dq.append((round(t, 1),) + vals + (key, bps, ping))
            if len(self._samples) > 32:                       # a modem that is gone for good does not keep its line forever
                for gone in sorted(self._samples, key=lambda k: self._samples[k][-1][0] if self._samples[k] else 0)[:len(self._samples) - 32]:
                    self._samples.pop(gone, None)

    def history(self, card_id: str, now: float, window_s: float = WINDOW_S) -> dict:
        """``{"t0", "t1", "n", "points": [[t, rsrp, rsrq, sinr], ...]}`` thinned to at most ``MAX_POINTS`` (newest kept)."""
        with self._lock:
            rows = [r for r in self._samples.get(card_id, ()) if r[0] >= now - window_s]
        n = len(rows)
        if n > MAX_POINTS:
            step = n / float(MAX_POINTS)
            rows = [rows[min(n - 1, int(i * step))] for i in range(MAX_POINTS - 1)] + [rows[-1]]
        return {"t0": now - window_s, "t1": now, "n": n, "points": [list(r[:4]) for r in rows]}

    def mast_stats(self, card_id: str, now: float) -> dict:
        """``{"masts": [{key, seconds, enough, sinr, rsrp, bps, ping}], "best": key|None, "min_s": BEST_MIN_S}`` over everything remembered.
        Median figures are of the readings on that mast; ``bps`` only of readings with traffic, ``ping`` only where a probe told it."""
        with self._lock:
            rows = list(self._samples.get(card_id, ()))
        per: dict = {}
        for i, r in enumerate(rows):
            key = r[4] if len(r) > 4 else None
            if key is None:
                continue
            p = per.setdefault(key, {"s": 0.0, "sinr": [], "rsrp": [], "bps": [], "ping": [], "last": r[0]})
            nxt = rows[i + 1][0] if i + 1 < len(rows) else r[0] + SAMPLE_GAP_S
            p["s"] += max(0.0, min(SLOT_MAX_S, nxt - r[0]))
            p["last"] = r[0]
            if r[3] is not None:
                p["sinr"].append(r[3])
            if r[1] is not None:
                p["rsrp"].append(r[1])
            if len(r) > 5 and r[5] is not None and r[5] >= BUSY_BPS:
                p["bps"].append(r[5])
            if len(r) > 6 and r[6] is not None:
                p["ping"].append(r[6])
        out = []
        for key, p in sorted(per.items(), key=lambda kv: -kv[1]["last"]):
            out.append({"key": key, "seconds": int(p["s"]), "enough": p["s"] >= BEST_MIN_S, "sinr": _median(p["sinr"]), "rsrp": _median(p["rsrp"]),
                        "bps": _median(p["bps"]), "ping": _median(p["ping"])})
        ready = [m for m in out if m["enough"] and m["sinr"] is not None]
        best = max(ready, key=lambda m: m["sinr"])["key"] if len(ready) >= 2 else None
        return {"masts": out, "best": best, "min_s": int(BEST_MIN_S)}

    def strips(self, card_id: str, now: float, window_s: float = WINDOW_S) -> dict:
        """Where the modem was, as runs: ``{"t0", "t1", "masts": [key...], "runs": [[mast index, from, to], ...]}`` for the strips per mast."""
        with self._lock:
            rows = [r for r in self._samples.get(card_id, ()) if r[0] >= now - window_s]
        keys, runs = [], []
        for i, r in enumerate(rows):
            key = r[4] if len(r) > 4 else None
            if key is None:
                continue
            if key not in keys:
                keys.append(key)
            idx = keys.index(key)
            end = min(rows[i + 1][0], r[0] + 240.0) if i + 1 < len(rows) else r[0] + SAMPLE_GAP_S
            if runs and runs[-1][0] == idx and r[0] - runs[-1][2] <= 240.0:
                runs[-1][2] = end
            else:
                runs.append([idx, r[0], end])
        return {"t0": now - window_s, "t1": now, "masts": keys, "runs": [[a, round(b, 1), round(c, 1)] for a, b, c in runs]}

    def seed(self, card_id: str, rows: list) -> None:
        """Demo only: fill a modem's line with ready-made samples (oldest first)."""
        with self._lock:
            dq = self._samples.setdefault(card_id, deque(maxlen=MAX_SAMPLES))
            dq.clear()
            dq.extend(tuple(r) + (None,) * max(0, 7 - len(r)) for r in rows)

    # ------------------------------------------------------------------ mast sketch (administrators)
    def masts(self) -> dict:
        data = self.core.store.get_setting(SETTING, {})
        return data if isinstance(data, dict) else {}

    def polar(self, detail: dict) -> dict:
        """The sketch of one modem: placed masts (``serving`` marks the one the modem is on) and the key of the serving cell."""
        placed = self.masts()
        serving = cell_key(detail)
        cells = {}
        for ch in (detail or {}).get("changes") or []:
            if ch.get("kind") == "cell":
                for side in (ch.get("from"), ch.get("to")):
                    k = key_of_change(side)
                    if k and k not in cells:
                        cells[k] = side
        out = []
        for key, m in sorted(placed.items()):
            if not isinstance(m, dict) or m.get("bearing") is None:
                continue
            out.append({"key": key, "enb": m.get("enb"), "pci": m.get("pci"), "band": m.get("band"), "bearing": m["bearing"],
                        "distance_m": m.get("distance_m"), "serving": key == serving})
        return {"serving": serving, "placed": serving in placed if serving else False, "masts": out,
                "known_cells": len([k for k in cells if k not in placed])}

    def set_mast(self, detail: dict, data: dict) -> dict:
        """Place the serving cell's mast. Raises ``MastError`` (an i18n key). Returns the stored entry."""
        key = cell_key(detail)
        if key is None:
            raise MastError("cell.err.no_cell")
        entry = parse_entry(data)
        cell = (detail or {}).get("cell") or {}
        entry.update({"enb": cell.get("enb"), "pci": cell.get("pci"), "band": cell.get("band")})
        masts = dict(self.masts())
        if key not in masts and len(masts) >= MAX_MASTS:
            raise MastError("cell.err.too_many")
        masts[key] = entry
        self.core.store.set_setting(SETTING, masts)
        return entry

    def remove_mast(self, key: str) -> bool:
        masts = dict(self.masts())
        if key not in masts:
            return False
        masts.pop(key)
        self.core.store.set_setting(SETTING, masts)
        return True


def _median(values: list) -> Optional[float]:
    v = sorted(x for x in values if x is not None)
    if not v:
        return None
    m = len(v) // 2
    return round(v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2.0, 1)
