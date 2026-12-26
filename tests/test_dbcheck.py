"""Database check (dbcheck.py): orphans, duplicate identities, growth, switch-off. Sample addresses 192.168.50.0/24."""
from lanloom import dbcheck
from lanloom.store import Store


def dev(s, i, ip, mac):
    s.execute("INSERT INTO devices (id, ip, mac, data, kind, confidence, title, first_seen, last_seen) "
              "VALUES (?,?,?,?,?,?,?,?,?)", (i, ip, mac, "{}", "pc", 1.0, i, 1.0, 1.0))


def test_report_finds_orphans_and_duplicates():
    s = Store(":memory:")
    dev(s, "a", "192.168.50.2", "02:4c:4c:00:00:01")
    dev(s, "b", "192.168.50.3", "02:4C:4C:00:00:01")
    dev(s, "c", "192.168.50.9", None)
    dev(s, "d", "192.168.50.9", None)
    s.execute("INSERT INTO phys_manual (device_id, parent_id, medium, updated) VALUES ('a','gone','cable',1)")
    s.execute("INSERT INTO device_alive (device_id, t) VALUES ('gone', 1)")
    r = dbcheck.run(s, 100.0)
    assert r["orphans"] == {"phys_manual": 1, "device_alive": 1}
    assert r["duplicate_macs"] == 1 and r["duplicate_ips"] == 1 and not r["ok"]
    h = dbcheck.health(s)
    assert h["orphans"] == 2 and h["duplicates"] == 2 and h["ok"] is False


def test_clean_database_is_ok_and_growth_flagged():
    s = Store(":memory:")
    dev(s, "a", "192.168.50.2", "02:4c:4c:00:00:01")
    assert dbcheck.run(s)["ok"]
    for i in range(1500):
        s.execute("INSERT INTO events (t, kind, data) VALUES (?, 'x', '{}')", (float(i),))
    r = dbcheck.run(s)
    assert r["grown"] == {"events": {"was": 0, "now": 1500}} and not r["ok"]


def test_switch_off(monkeypatch):
    s = Store(":memory:")
    assert dbcheck.health(s) == {"enabled": True, "checked": None}
    monkeypatch.setenv("LANLOOM_DBCHECK", "0")
    assert dbcheck.health(s) == {"enabled": False}
