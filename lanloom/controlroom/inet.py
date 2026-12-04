"""The internet line in the control room: what the gateway tells about the line itself (kind of access, DSL or optical figures,
throughput) with a ring of readings, so a dip is seen against the line's own past.

**Source:** the ``internet`` part of a controller family's state (a home-router family's translation module: ``access``, ``link``,
``dsl``, ``fiber``, ``flow``, ``ipv6``). Without such a part there is no card: a gateway that tells nothing of its line shows nothing here.
Nothing identifying is in that part (no external address, no serial numbers, no PON or ONU ids) and none is kept.

**Ring:** one row per five-minute slot for seven days (``inet_ring``, the same kind of ring as the internet history of ``wan.py``): throughput
down and up, noise margin down and up, line rate down and up, optical level and the retrain counter of the line. A new row comes only
with a new full reading of the gateway (it is read every five minutes), never twice for one reading.

**Levels** (limits are the ones named below, one table): noise margin at or above ``SNR_WARN_DB`` is ``ok``, below it ``warn``, below
``SNR_ALERT_DB`` ``danger``; the margin against its own median of the last days (a *dip*, ``SNR_DIP_*``); the line rate against its
best of the last days (a *drop*, ``RATE_DROP_*``); resyncs inside 24 hours (``RESYNC_WARN``/``RESYNC_ALERT``); the optical level against
the nearer one of its two thresholds (``FIBER_MARGIN_DB``). A cable line has the kind of access only: the paper documents no levels for it.
"""
from __future__ import annotations

import statistics
import threading
import time
from typing import Optional

from .levels import freshness, item, num, worst

SLOT_S = 300
KEEP_DAYS = 7
PLOT_HOURS = 24
FRESH_S = 1200.0                     # a reading younger than this feeds the ring (the gateway is read every five minutes)
LATE_S = 660.0
MIN_BASELINE = 12                    # rows older than an hour needed before a dip or a drop is judged
BASELINE_GAP_S = 3600
SNR_WARN_DB = 6.0                    # mirrors the gateway adapter's check: below this margin the line has little room left
SNR_ALERT_DB = 3.0
SNR_DIP_WARN_DB = 3.0                # the margin fell this far below its own median
SNR_DIP_ALERT_DB = 6.0
RATE_DROP_WARN = 0.15                # the line rate fell this far below its best of the last days
RATE_DROP_ALERT = 0.40
RESYNC_WARN = 2                      # resyncs in 24 hours
RESYNC_ALERT = 6
FIBER_MARGIN_DB = 2.0
SCHEMA = """
CREATE TABLE IF NOT EXISTS inet_ring (slot INTEGER PRIMARY KEY, access TEXT, rx REAL, tx REAL, snr_d REAL, snr_u REAL,
  rate_d REAL, rate_u REAL, level REAL, retrain INTEGER);
"""
COLUMNS = ("access", "rx", "tx", "snr_d", "snr_u", "rate_d", "rate_u", "level", "retrain")


def snr_level(v) -> str:
    v = num(v)
    return "unknown" if v is None else "danger" if v < SNR_ALERT_DB else "warn" if v < SNR_WARN_DB else "ok"


def resync_level(n) -> str:
    return "danger" if n >= RESYNC_ALERT else "warn" if n >= RESYNC_WARN else "ok"


def fiber_margin(level, low, high) -> Optional[float]:
    """Distance (dB) of the optical level to the nearer threshold, negative beyond one; None without level and thresholds."""
    level, low, high = num(level), num(low), num(high)
    if level is None:
        return None
    gaps = [g for g in ((level - low) if low is not None else None, (high - level) if high is not None else None) if g is not None]
    return min(gaps) if gaps else None


class InternetBook:
    def __init__(self, core, clock=time.time):
        self.core = core
        self.store = core.store
        self.clock = clock
        self._lock = threading.RLock()
        for stmt in SCHEMA.strip().split(";"):
            if stmt.strip():
                self.store.execute(stmt)
        self._last_t = None

    # ------------------------------------------------------------------ the reading
    def reading(self, max_age_s: float = 86400.0):
        """(internet part, age_s, t) of the newest full reading of a gateway that tells about its line; (None, None, None) without one."""
        try:
            entries = self.core.live_configs(max_age_s)
        except Exception:
            return None, None, None
        best = None
        for e in entries:
            inet = (e.get("state") or {}).get("internet")
            t = e.get("t")
            t = float(t) if t is not None else self.clock() - float(e.get("age_s") or 0)
            if isinstance(inet, dict) and (best is None or t > best[2]):
                best = (inet, float(e.get("age_s") or 0), t)
        return best or (None, None, None)

    @staticmethod
    def _row(inet: dict) -> dict:
        d = inet.get("dsl") or {}
        f = inet.get("fiber") or {}
        flow = inet.get("flow") or {}
        link = inet.get("link") or {}
        rate_d = num(d.get("rate_down_kbit"))
        rate_u = num(d.get("rate_up_kbit"))
        retrain = num(d.get("resyncs"))
        if retrain is None:
            retrain = num(f.get("resyncs"))
        return {"access": inet.get("access") or "", "rx": num(flow.get("down_bps")), "tx": num(flow.get("up_bps")),
                "snr_d": num(d.get("snr_down_db")), "snr_u": num(d.get("snr_up_db")),
                "rate_d": rate_d * 1000 if rate_d is not None else num(link.get("sync_down_bps")),
                "rate_u": rate_u * 1000 if rate_u is not None else num(link.get("sync_up_bps")),
                "level": num(f.get("level_dbm")),
                "retrain": None if retrain is None else int(retrain)}

    def sample(self, now: Optional[float] = None) -> bool:
        """Book the newest full reading once. True when a row was written."""
        now = self.clock() if now is None else now
        inet, age, t = self.reading(FRESH_S)
        if inet is None or t == self._last_t:
            return False
        with self._lock:
            self._last_t = t
            row = self._row(inet)
            slot = int(t // SLOT_S)
            self.store.execute("INSERT OR REPLACE INTO inet_ring(slot, %s) VALUES (?,%s)" % (", ".join(COLUMNS), ",".join("?" * len(COLUMNS))),
                               (slot,) + tuple(row[c] for c in COLUMNS))
            self.store.execute("DELETE FROM inet_ring WHERE slot < ?", (slot - KEEP_DAYS * 86400 // SLOT_S,))
        return True

    # ------------------------------------------------------------------ the ring
    def rows(self, since: float, until: float) -> list:
        return [dict(r) for r in self.store.query(
            "SELECT slot, %s FROM inet_ring WHERE slot >= ? AND slot <= ? ORDER BY slot" % ", ".join(COLUMNS),
            (int(since // SLOT_S), int(until // SLOT_S)))]

    @staticmethod
    def resyncs_in(rows: list) -> int:
        """Retrains of the line between the rows: the rise of the counter; a counter that fell means the gateway restarted (one)."""
        n, prev = 0, None
        for r in rows:
            c = r["retrain"]
            if c is None:
                continue
            if prev is not None:
                n += (c - prev) if c >= prev else 1
            prev = c
        return n

    @staticmethod
    def _baseline(rows: list, key: str, before_slot: int):
        vals = [r[key] for r in rows if r[key] is not None and r["slot"] < before_slot]
        return vals

    # ------------------------------------------------------------------ the view
    def view(self, now: Optional[float] = None) -> Optional[dict]:
        now = self.clock() if now is None else now
        inet, age, t = self.reading()
        if inet is None:
            return None
        with self._lock:
            return self._view(now, inet, age, t)

    def _view(self, now: float, inet: dict, age: float, t: float) -> dict:
        access = inet.get("access")
        dsl, fiber, flow, link = (inet.get(k) or {} for k in ("dsl", "fiber", "flow", "link"))
        rows = self.rows(now - KEEP_DAYS * 86400, now)
        last = rows[-1] if rows else {}
        old_slot = int((now - BASELINE_GAP_S) // SLOT_S)
        checks, values = [], []

        def val(vid, value, fmt, level=None, **extra):
            if value is not None:
                values.append(dict({"id": vid, "value": value, "fmt": fmt, "level": level or "none"}, **extra))

        # snapshot levels
        snr = [num(dsl.get("snr_down_db")), num(dsl.get("snr_up_db"))]
        if dsl:
            rate_d, rate_u = num(dsl.get("rate_down_kbit")), num(dsl.get("rate_up_kbit"))
            val("rate_down", rate_d * 1000 if rate_d is not None else None, "bps")
            val("rate_up", rate_u * 1000 if rate_u is not None else None, "bps")
            val("snr_down", snr[0], "db", snr_level(snr[0]))
            val("snr_up", snr[1], "db", snr_level(snr[1]))
            val("atten_down", num(dsl.get("atten_down_db")), "db")
            val("atten_up", num(dsl.get("atten_up_db")), "db")
            val("crc", num(dsl.get("crc")), "count")
            val("fec", num(dsl.get("fec")), "count")
            if dsl.get("state") in (None, "Up"):
                low = min((v for v in snr if v is not None), default=None)
                if low is not None and snr_level(low) != "ok":
                    checks.append(item("cr.inet.snr_low", snr_level(low), snr=round(low, 1)))
        elif link.get("sync_down_bps") is not None or link.get("sync_up_bps") is not None:
            val("rate_down", num(link.get("sync_down_bps")), "bps")
            val("rate_up", num(link.get("sync_up_bps")), "bps")
        if fiber:
            margin = fiber_margin(fiber.get("level_dbm"), fiber.get("level_low_dbm"), fiber.get("level_high_dbm"))
            lv = "unknown" if margin is None else "danger" if margin < 0 else "warn" if margin < FIBER_MARGIN_DB else "ok"
            val("level", num(fiber.get("level_dbm")), "dbm", lv, low=num(fiber.get("level_low_dbm")), high=num(fiber.get("level_high_dbm")))
            val("tx_level", num(fiber.get("tx_dbm")), "dbm")
            val("errors_rx", num(fiber.get("errors_rx")), "count")
            if lv in ("warn", "danger"):
                low_side = num(fiber.get("level_high_dbm")) is None or (num(fiber.get("level_dbm")) - (num(fiber.get("level_low_dbm")) or -1e9)) <= \
                    (num(fiber.get("level_high_dbm")) - num(fiber.get("level_dbm")))
                checks.append(item("cr.inet.fiber_low" if low_side else "cr.inet.fiber_high", lv, dbm=num(fiber.get("level_dbm")),
                                   limit=num(fiber.get("level_low_dbm") if low_side else fiber.get("level_high_dbm"))))
        if link.get("tariff_down_bps") is not None:
            val("tariff_down", num(link.get("tariff_down_bps")), "bps")
            val("tariff_up", num(link.get("tariff_up_bps")), "bps")

        # history levels
        r24 = [r for r in rows if r["slot"] >= int((now - 86400) // SLOT_S)]
        resyncs = self.resyncs_in(r24)
        has_counter = any(r["retrain"] is not None for r in r24)
        if has_counter:
            val("resyncs_24h", resyncs, "count", resync_level(resyncs))
            if resync_level(resyncs) != "ok":
                checks.append(item("cr.inet.resyncs", resync_level(resyncs), n=resyncs))
        base = self._baseline(rows, "snr_d", old_slot)
        cur = snr[0] if snr[0] is not None else last.get("snr_d")
        if len(base) >= MIN_BASELINE and cur is not None:
            drop = statistics.median(base) - cur
            if drop >= SNR_DIP_WARN_DB:
                checks.append(item("cr.inet.snr_dip", "danger" if drop >= SNR_DIP_ALERT_DB else "warn", drop=round(drop, 1), now=round(cur, 1)))
        best = self._baseline(rows, "rate_d", old_slot)
        cur_rate = last.get("rate_d")
        if len(best) >= MIN_BASELINE and cur_rate is not None and max(best) > 0:
            fall = 1 - cur_rate / max(best)
            if fall >= RATE_DROP_WARN:
                checks.append(item("cr.inet.rate_drop", "danger" if fall >= RATE_DROP_ALERT else "warn", pct=round(fall * 100)))

        level = worst([c["level"] for c in checks] + [v["level"] for v in values if v["level"] != "none"]) if (checks or values) else "ok"
        fresh = freshness(age, LATE_S, 900.0)
        if fresh == "stale":
            level = "unknown"
        pl = [r for r in rows if r["slot"] >= int((now - PLOT_HOURS * 3600) // SLOT_S)]
        plot = {"t0": pl[0]["slot"] * SLOT_S if pl else None, "step_s": SLOT_S, "hours": PLOT_HOURS,
                "rx": [r["rx"] for r in pl], "tx": [r["tx"] for r in pl], "slots": [r["slot"] for r in pl],
                "max_rx": num(flow.get("max_down_bps")), "max_tx": num(flow.get("max_up_bps"))}
        has_flow = any(v is not None for r in pl for v in (r["rx"], r["tx"]))
        return {"t": now, "access": access, "level": level, "fresh": fresh, "age_s": round(age, 1), "values": values, "checks": checks,
                "detail": {"modulation": dsl.get("modulation"), "profile": dsl.get("profile"), "mode": fiber.get("mode"),
                           "status": link.get("status"), "ipv6": (inet.get("ipv6") or {}).get("status")},
                "flow": {"down_bps": num(flow.get("down_bps")), "up_bps": num(flow.get("up_bps")), "source": flow.get("source"),
                         "prio": flow.get("prio")} if flow else None,
                "plot": plot if has_flow else None, "rows": len(rows)}

    # ------------------------------------------------------------------ the night
    def night(self, since: float, until: float) -> list:
        """What the line did inside [since, until]: ``[{kind: resyncs|snr_dip|rate_drop, level, point, ...}]``, worst first.
        Judged against the rows before the window (a dip or a drop needs ``MIN_BASELINE`` of them); a quiet line is an empty list."""
        rows = self.rows(since - KEEP_DAYS * 86400, until)
        win = [r for r in rows if r["slot"] >= int(since // SLOT_S)]
        before = [r for r in rows if r["slot"] < int(since // SLOT_S)]
        out = []
        if not win:
            return out
        n = self.resyncs_in(([before[-1]] if before else []) + win)
        if n:
            out.append({"kind": "resyncs", "level": resync_level(n) if n >= RESYNC_WARN else "info", "point": n >= RESYNC_WARN, "n": n})
        snr_base = [r["snr_d"] for r in before if r["snr_d"] is not None]
        snr_win = [r["snr_d"] for r in win if r["snr_d"] is not None]
        if len(snr_base) >= MIN_BASELINE and snr_win:
            drop = statistics.median(snr_base) - min(snr_win)
            if drop >= SNR_DIP_WARN_DB:
                out.append({"kind": "snr_dip", "level": "danger" if drop >= SNR_DIP_ALERT_DB else "warn", "point": True,
                            "drop": round(drop, 1), "low": round(min(snr_win), 1)})
        rate_base = [r["rate_d"] for r in before if r["rate_d"] is not None]
        rate_win = [r["rate_d"] for r in win if r["rate_d"] is not None]
        if len(rate_base) >= MIN_BASELINE and rate_win and max(rate_base) > 0:
            fall = 1 - min(rate_win) / max(rate_base)
            if fall >= RATE_DROP_WARN:
                out.append({"kind": "rate_drop", "level": "danger" if fall >= RATE_DROP_ALERT else "warn", "point": True, "pct": round(fall * 100)})
        order = {"danger": 0, "warn": 1, "info": 2}
        return sorted(out, key=lambda e: order[e["level"]])
