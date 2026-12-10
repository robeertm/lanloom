"""Sample data of the control room (S9-S12): two internet lines with a mobile reserve, a UPS, backup chains and a week of history.

Only the sample network's addresses (documentation ranges); nothing is contacted - the internet probe is replaced by a
synthetic one. The history is written once (a short outage two days ago, a night on the reserve line with the UPS carrying the load
for seven minutes, one overdue and one unreported backup, one backup running)."""
from __future__ import annotations

import math
import time

from .controlroom import wan as wan_mod

LINE_MAIN, LINE_RESERVE = "n-demo-fibre", "n-demo-mobile"
UPS_HOST = "192.168.50.10"
PROBE = {"enabled": True, "dns": "", "tcp": ["192.0.2.53:53"]}


def wans(now: float) -> list:
    wave = 0.5 + 0.5 * math.sin(now / 41.0)
    return [{"id": LINE_MAIN, "name": "Fibre", "type": "dhcp", "failover": "failover-only", "enabled": True, "kind": "cable", "role": "primary",
             "up": True, "active": True, "rx_bps": 18e6 + 30e6 * wave, "tx_bps": 4e6 + 3e6 * wave, "latency_ms": 9.0 + 3 * wave},
            {"id": LINE_RESERVE, "name": "Mobile backup", "type": "lte", "failover": "failover-only", "enabled": True, "kind": "cellular", "role": "backup",
             "up": True, "active": False, "rx_bps": 0.0, "tx_bps": 0.0, "latency_ms": 38.0}]


_T0 = time.time()                    # the sample modem's change list is anchored here: it stays put while the demo runs
CELL_ID = "cell-demo-1"
CELL_GATEWAY_IP = "192.168.50.1"
ENB_NOW, ENB_BEFORE = 48151, 48152     # invented base station numbers
MASTS = {"enb:%d" % ENB_NOW: {"bearing": 62.0, "distance_m": 3200, "enb": ENB_NOW, "pci": 312, "band": "B20"},
         "enb:%d" % ENB_BEFORE: {"bearing": 138.0, "distance_m": 5400, "enb": ENB_BEFORE, "pci": 118, "band": "B3"}}


def _rsrp_at(t: float) -> float:
    """Sample signal: weak on the far mast until two hours ago, better on the near one, a slow swell on top."""
    base = -92.0 if t >= _T0 - 2 * 3600 else -104.0
    return round(base + 3.0 * math.sin(t / 1700.0) + 1.2 * math.sin(t / 211.0), 1)


def cell_record(now: float) -> dict:
    from .integrations._mobile import schema
    wave = math.sin(now / 90.0)
    raw = {"state": "connected", "tech": "5G NSA", "roaming": False, "operator": {"name": "Sample Mobile", "plmn": "00101"},
           "cell": {"eci": ENB_NOW * 256 + 2, "tac": 0x4F2A, "pci": 312, "earfcn": 6400, "band": "B20", "bw_dl_mhz": 10, "bw_ul_mhz": 10},
           "signal": {"rsrp": round(-96 + 3 * wave), "rsrq": round(-12 + wave), "sinr": round(11 + 3 * wave), "rssi": round(-68 + 2 * wave), "cqi": 11},
           "carriers": [{"role": "PCC", "band": "B20", "earfcn": 6400, "pci": 312, "rsrp": round(-96 + 3 * wave), "rsrq": -12, "sinr": round(11 + 3 * wave), "bw_dl_mhz": 10},
                        {"role": "SCC", "band": "B1", "earfcn": 300, "pci": 312, "rsrp": round(-101 + 2 * wave), "rsrq": -14, "sinr": round(6 + 2 * wave), "bw_dl_mhz": 20},
                        {"role": "SCC", "band": "B3", "earfcn": 1650, "pci": 205, "rsrp": round(-108 + 2 * wave), "rsrq": -17, "sinr": round(-1 + 2 * wave), "bw_dl_mhz": 15}],
           "nr": {"band": "n78", "earfcn": 632628, "pci": 77, "rsrp": round(-98 + 2 * wave), "rsrq": -11, "sinr": round(9 + 2 * wave), "bw_dl_mhz": 90},
           "traffic": {"rx_bytes": 38_400_000_000, "tx_bytes": 3_100_000_000, "rx_bps": 0, "tx_bps": 0, "uptime_s": 9 * 86400},
           "device": {"model": "Sample 5G router", "firmware": "1.0"}}
    rec = schema.normalise(raw, "demo", "1", "5G router")
    rec["id"] = CELL_ID
    far = {"eci": ENB_BEFORE * 256 + 1, "enb": ENB_BEFORE, "sector": 1, "pci": 118, "band": "B3"}
    near = {"eci": ENB_NOW * 256 + 2, "enb": ENB_NOW, "sector": 2, "pci": 312, "band": "B20"}
    rec["changes"] = [
        {"t": _T0 - 5.4 * 3600, "kind": "tech", "from": {"tech": "LTE"}, "to": {"tech": "5G NSA"}},
        {"t": _T0 - 3.7 * 3600, "kind": "carriers", "from": {"bands": ["B1", "B20"]}, "to": {"bands": ["B1", "B20", "B3"]}},
        {"t": _T0 - 2.0 * 3600, "kind": "cell", "from": far, "to": near},
        {"t": _T0 - 0.6 * 3600, "kind": "band", "from": {"band": "B3"}, "to": {"band": "B20"}},
    ]
    return rec


def cellular(now: float) -> list:
    wave = math.sin(now / 90.0)
    rec = cell_record(now)
    return [{"id": CELL_ID, "line": LINE_RESERVE, "name": "5G router", "tech": "5G NSA", "bands": "B20+B1+B3+n78", "carrier": "Sample Mobile",
             "rsrp": round(-96 + 3 * wave), "rsrq": round(-12 + wave), "sinr": round(11 + 3 * wave), "rssi": round(-68 + 2 * wave),
             "data_used": 38.4e9, "data_limit": 100e9, "period_end_t": now + 9 * 86400, "cell_id": "0x1A2B3C4", "tac": "4F2A", "location": "Sample hill",
             "host": CELL_GATEWAY_IP, "detail": rec}]


def extend_gateway(st: dict, now: float) -> dict:
    """The sample gateway state with the internet lines, the mobile router and the intrusion detection counters."""
    st["wans"], st["cellular"], st["ids"] = wans(now), cellular(now), {"enabled": True, "blocked_24h": 214}
    return st


def nut_event(now: float, el: float) -> dict:
    wave = 0.5 + 0.5 * math.sin(el / 53.0)
    return {"type": "nut", "source": "nut", "host": UPS_HOST, "t": now, "units": [
        {"name": "office", "description": "Rack UPS", "status": "OL", "charge": 100.0, "charge_low": 20.0, "runtime_s": 2280.0 - 60 * wave,
         "runtime_low_s": 300.0, "load": round(31 + 8 * wave, 1), "input_v": round(231 + 2 * wave, 1), "output_v": 230.0, "battery_v": 27.3,
         "temp": 29.0, "power_w": round(210 + 40 * wave), "test": "Done and passed", "model": "UPS-1500"}]}


async def synthetic_probe() -> dict:
    wave = 0.5 + 0.5 * math.sin(time.time() / 30.0)
    return {"ok": True, "ms": round(11 + 6 * wave, 1), "dns_ok": None, "tcp_ok": True}


def seed(core, now: float) -> None:
    """History of a week and the declared backup chains; only when the control room is empty."""
    cr = core.controlroom
    before = _T0 - 2 * 3600                       # the sample modem was on the far mast until two hours ago, then on the near one
    cr.cells.seed(CELL_ID, [(t, _rsrp_at(t), round(-12 + 2.0 * math.sin(t / 900.0) - (3 if t < before else 0), 1),
                             round(11 + 3.0 * math.sin(t / 1100.0) - (6 if t < before else 0), 1),
                             "enb:%d" % (ENB_BEFORE if t < before else ENB_NOW), None, 52.0 if t < before else 38.0)
                            for t in [now - 6 * 3600 + 60 * i for i in range(6 * 60 - 1)]])     # six hours of invented signal, a weaker stretch before the cell change
    core.store.set_setting("cellular_masts", MASTS)
    _seed_line(core, now)
    if core.store.get_setting("demo_controlroom_seeded", False):
        return
    core.store.set_setting("demo_controlroom_seeded", True)
    cr.wan.set_probe(PROBE)
    cr.wan.probe_once = synthetic_probe                      # the demo never opens a connection
    cur = int(now // wan_mod.SLOT_S)
    day = 86400
    out_from, out_to = now - 2 * day - 3 * 3600, now - 2 * day - 3 * 3600 + 14 * 60
    res_from, res_to = now - 9 * 3600, now - 9 * 3600 + 14 * 60
    rows = []
    for s in range(cur - 7 * day // wan_mod.SLOT_S, cur + 1):
        t = s * wan_mod.SLOT_S
        state = "u"
        if out_from - wan_mod.SLOT_S < t <= out_to:
            state = "d"
        elif res_from - wan_mod.SLOT_S < t <= res_to:
            state = "r"
        rows.append((s, state))
    for r in rows:
        core.store.execute("INSERT OR REPLACE INTO wan_slots(slot, state) VALUES (?,?)", r)
    for t, kind, line, basis in ((out_from, "down", "", "measured"), (out_to, "up", "", "measured"), (res_from, "failover", "Mobile backup", "gateway"),
                                 (res_to, "failback", "Fibre", "gateway")):
        cr.wan._log(t, kind, line, basis, "")
    cr.wan.confirmed, cr.wan.since = "up", now - 3600
    for t, state, charge, runtime in ((res_from, "battery", 96.0, 2200.0), (res_from + 7 * 60, "online", 88.0, 2000.0)):
        core.store.execute("INSERT INTO ups_log(t, unit, state, charge, runtime_s) VALUES (?,?,?,?,?)", (t, "nut:demo:office", state, charge, runtime))
    bk = cr.backups
    bk.save_chain("offsite-copy", {"name": "Off-site copy", "source": "Storage box", "target": "Remote vault", "expect_hours": 24}, now)
    bk.save_chain("photo-archive", {"name": "Photo archive", "source": "Storage box", "target": "Cold storage", "expect_hours": 168}, now)
    bk.save_chain("laptop-image", {"name": "Laptop image", "source": "Office laptop", "target": "Storage box", "expect_hours": 72}, now)
    bk.save_chain("nightly-sync", {"name": "Nightly sync", "source": "Home server", "target": "Backup server", "expect_hours": 24}, now)
    for n in range(1, 5):                                        # a few finished runs: the learned throughput
        bk.report_run("offsite-copy", True, size=(41 + n) * 2 ** 30, duration_s=3300 + 120 * n, now=now - (n + 0.25) * day)
        bk.report_run("nightly-sync", True, size=(6 + n % 2) * 2 ** 30, duration_s=900 + 40 * n, now=now - (n + 0.1) * day)
    bk.report_run("offsite-copy", True, size=43 * 2 ** 30, duration_s=3500, now=now - 6 * 3600)
    bk.report_run("photo-archive", True, size=380 * 2 ** 30, duration_s=26000, now=now - 12 * day)
    bk.report_progress("nightly-sync", 62.0, now=now - 600)
    bk.set_restore_checked("offsite-copy", now - 40 * day, now)


def _seed_line(core, now: float) -> None:
    """A week of the sample home router's line (XF4, only when the ring is empty): throughput with a day rhythm, a steady margin,
    one resync two days ago."""
    from .controlroom import inet as inet_mod
    if core.store.one("SELECT slot FROM inet_ring LIMIT 1"):
        return
    cur = int(now // inet_mod.SLOT_S)
    for s in range(cur - 7 * 86400 // inet_mod.SLOT_S, cur):
        t = s * inet_mod.SLOT_S
        day = 0.5 + 0.5 * math.sin((t % 86400) / 86400 * 2 * math.pi - 2.2)
        jitter = math.sin(t / 611.0) * 0.5 + math.sin(t / 97.0) * 0.5
        retrain = 2 if t < now - 2 * 86400 else 3
        core.store.execute(
            "INSERT OR REPLACE INTO inet_ring(slot, access, rx, tx, snr_d, snr_u, rate_d, rate_u, level, retrain) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (s, "dsl", round(4e6 + 38e6 * day * (0.8 + 0.2 * jitter)), round(0.8e6 + 4.5e6 * day * (0.8 + 0.2 * jitter)),
             round(7.1 + 0.25 * jitter, 1), round(6.2 + 0.2 * jitter, 1), 108e6, 38e6, None, retrain))


def tick(core, now: float, el: float) -> None:
    """Every 10 s: a reading of the UPS and of the probe, and one evaluation of the internet watch."""
    cr = core.controlroom
    ids = {row["kind"]: row["id"] for row in core.store.query("SELECT id, kind FROM integrations")}
    if "nut" in ids:
        core.on_event("int:%d" % ids["nut"], ids["nut"], nut_event(now, el))
    from .controlroom import cellular as cell_mod
    cr.cells.sample(cell_mod.cards(core, now, False), now)
    wv = cr.wan
    wv.feed_probe({"ok": True, "ms": round(11 + 6 * (0.5 + 0.5 * math.sin(now / 30.0)), 1), "dns_ok": None, "tcp_ok": True}, now)
    wv.step(now)
