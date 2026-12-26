"""Background database check, part of the nightly clean-up (storage.py): orphaned rows, duplicate device identities and
growth per table. It only reads and reports; nothing is deleted or changed.

* orphans: rows whose device no longer exists (manual cable, inventory, liveness), sessions and passkeys of removed users
* duplicates: several devices with the same MAC address, or several MAC-less devices on the same IP address
* growth: row count per table now against the last run, flagged when a table grew by half and by at least 1000 rows

The report goes into the log (one line) and into the health query as the field ``dbcheck`` (counts only, no identifiers).
Switch off with LANLOOM_DBCHECK=0 or the setting ``dbcheck_off``.
"""
import logging
import os
import time
from typing import Optional

log = logging.getLogger("lanloom")

GROW_FACTOR = 1.5
GROW_MIN_ROWS = 1000
ORPHANS = (
    ("phys_manual", "SELECT COUNT(*) AS n FROM phys_manual WHERE device_id NOT IN (SELECT id FROM devices) "
                    "OR parent_id NOT IN (SELECT id FROM devices)"),
    ("inventory", "SELECT COUNT(*) AS n FROM inventory WHERE device_id NOT IN (SELECT id FROM devices)"),
    ("device_alive", "SELECT COUNT(*) AS n FROM device_alive WHERE device_id NOT IN (SELECT id FROM devices)"),
    ("sessions", "SELECT COUNT(*) AS n FROM sessions WHERE user_id NOT IN (SELECT id FROM users)"),
    ("passkeys", "SELECT COUNT(*) AS n FROM passkeys WHERE user_id NOT IN (SELECT id FROM users)"),
)


def enabled(store) -> bool:
    if os.environ.get("LANLOOM_DBCHECK", "").strip().lower() in ("0", "false", "no", "off"):
        return False
    return not store.get_setting("dbcheck_off", False)


def _tables(store) -> list:
    return [r["name"] for r in store.query("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]


def run(store, now: Optional[float] = None) -> dict:
    """Check once and remember the result (setting ``dbcheck_state``). Returns the report."""
    now = time.time() if now is None else now
    orphans = {}
    for name, sql in ORPHANS:
        try:
            n = int(store.one(sql)["n"])
        except Exception:
            continue                                     # table of an older schema
        if n:
            orphans[name] = n
    dup_mac = store.query("SELECT COUNT(*) AS c FROM devices WHERE mac IS NOT NULL AND mac != '' "
                          "GROUP BY lower(mac) HAVING COUNT(*) > 1")
    dup_ip = store.query("SELECT COUNT(*) AS c FROM devices WHERE (mac IS NULL OR mac = '') "
                         "GROUP BY ip HAVING COUNT(*) > 1")
    rows = {}
    for t in _tables(store):
        try:
            rows[t] = int(store.one('SELECT COUNT(*) AS n FROM "%s"' % t.replace('"', ""))["n"])
        except Exception:
            pass
    prev = (store.get_setting("dbcheck_state", None) or {}).get("rows") or {}
    grown = {}
    for t, n in rows.items():
        old = prev.get(t)
        if isinstance(old, int) and n - old >= GROW_MIN_ROWS and n >= old * GROW_FACTOR:
            grown[t] = {"was": old, "now": n}
    report = {"t": now, "orphans": orphans, "duplicate_macs": len(dup_mac), "duplicate_ips": len(dup_ip),
              "grown": grown, "rows": rows}
    report["ok"] = not (orphans or dup_mac or dup_ip or grown)
    store.set_setting("dbcheck_state", report)
    if report["ok"]:
        log.info("database check: ok (%d tables)", len(rows))
    else:
        log.warning("database check: orphans %s, duplicate MACs %d, duplicate IPs %d, fast-growing tables %s",
                    orphans, len(dup_mac), len(dup_ip), sorted(grown))
    return report


def health(store) -> dict:
    """The field of the health query: counts only."""
    if not enabled(store):
        return {"enabled": False}
    st = store.get_setting("dbcheck_state", None)
    if not st:
        return {"enabled": True, "checked": None}
    return {"enabled": True, "checked": st.get("t"), "ok": bool(st.get("ok")),
            "orphans": sum((st.get("orphans") or {}).values()), "duplicates": int(st.get("duplicate_macs", 0)) + int(st.get("duplicate_ips", 0)),
            "grown": sorted((st.get("grown") or {}))}
