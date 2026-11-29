"""lanloom#31: a reused IP address. A replaced device whose successor got the same fixed address (or a phone with a new
private hardware address) must not keep the address, nor look alive because the new device answers under it. A
decommissioned entry stays decommissioned. Addresses are sample data only."""
import asyncio
import datetime
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from lanloom import adapter_inventory as adapter_inv
from lanloom import core
from lanloom.crypto import KEY_BYTES, Vault
from lanloom.store import Store

DAY = 86400.0
NOW = datetime.datetime(2026, 11, 17, 12, 0, tzinfo=datetime.timezone.utc).timestamp()
TODAY = datetime.date(2026, 11, 17)
MAC_A, MAC_B = "02:aa:bb:cc:dd:01", "02:aa:bb:ee:dd:02"          # two devices: not the own addresses of one repeater
ID_A, ID_B = "d-02aabbccdd01", "d-02aabbeedd02"


@pytest.fixture()
def c(tmp_path):
    st = Store(":memory:")
    cfg = SimpleNamespace(data_dir=Path(tmp_path), host="127.0.0.1", port=0, update_check=False, demo=False, probe=True,
                          release_feed="", image_repo="", cookie_secure="never", trusted_origins=(), trusted_proxies=())
    out = core.Core(cfg, st, Vault(st, b"k" * KEY_BYTES))
    out.inventory.clock = lambda: NOW
    return out


def _host(ip, mac, ports=(), sources=("arp",)):
    return {"ip": ip, "mac": mac, "hostnames": [], "sources": list(sources), "mdns": [], "ssdp": [],
            "ports": [{"port": p, "proto": "tcp", "service": "", "banner": None} for p in ports]}


def _scan(c, *hosts):
    sid = c.store.execute("INSERT INTO scans(started, finished, mode, cidrs, status, hosts) VALUES(?,?,?,?,?,?)",
                          (NOW - 60, NOW, "gentle", "[]", "done", len(hosts))).lastrowid
    c.ingest({"hosts": list(hosts)}, sid)
    return sid


def _row(c, device_id):
    row = c.store.one("SELECT * FROM devices WHERE id=?", (device_id,))
    return None if row is None else dict(row, data=json.loads(row["data"]))


def _alive_saved(c, device_id):
    return c.store.one("SELECT t FROM device_alive WHERE device_id=?", (device_id,))


def _put(c, did, ip, mac):
    """A stored row as an older release left it: two entries may carry the same address."""
    c.store.upsert_device({"id": did, "ip": ip, "mac": mac, "data": {"ports": [], "sources": ["arp"]}, "kind": "unknown",
                           "confidence": 0.1, "title": did}, None)


# ---------------------------------------------------------------------- the rule
def test_a_takeover_needs_two_known_different_hardware_addresses():
    assert core.address_taken_over(MAC_A, MAC_B) is True
    assert core.address_taken_over(MAC_A, MAC_A.upper()) is False
    assert core.address_taken_over(MAC_A, None) is False and core.address_taken_over("", MAC_B) is False
    assert core.address_taken_over(None, None) is False
    assert core.address_taken_over("02:aa:bb:cc:dd:ee", "4c:4c:00:cc:dd:ee") is False     # a repeater rewrote it


# ---------------------------------------------------------------------- presence check
def test_presence_check_counts_no_answer_from_another_device(c, monkeypatch):
    _put(c, ID_A, "192.168.50.10", MAC_A)                  # the replaced device, still holding the address
    _put(c, ID_B, "192.168.50.10", MAC_B)                  # the new device under the same address
    monkeypatch.setattr(core.neighbors_mod, "read_arp", lambda *a: {"192.168.50.10": {"mac": MAC_B, "iface": "eth0"}})
    c.presence.clear()
    asyncio.run(c._presence_round())
    assert ID_B in c.presence and ID_A not in c.presence


def test_presence_check_without_a_neighbour_entry_or_table_is_unchanged(c, monkeypatch):
    _put(c, ID_A, "192.168.50.10", MAC_A)
    monkeypatch.setattr(core.neighbors_mod, "read_arp", lambda *a: {"192.168.50.10": {"mac": MAC_A, "iface": "eth0"}})
    asyncio.run(c._presence_round())
    assert ID_A in c.presence                              # its own hardware address: alive as before
    c.presence.clear()
    monkeypatch.setattr(core.neighbors_mod, "read_arp", lambda *a: None)   # no table (no /proc): nothing to compare
    asyncio.run(c._presence_round())
    assert ID_A not in c.presence                          # no port, no neighbour entry: no sign of life, no error


# ---------------------------------------------------------------------- a scan hands the address over
def test_the_older_entry_gives_the_address_up_and_keeps_the_rest(c):
    _scan(c, _host("192.168.50.10", MAC_A, ports=[80]))
    first = _row(c, ID_A)["first_seen"]
    c.inventory.set_fields(ID_A, {"room": "Hall"})
    c.presence[ID_A] = NOW - 100            # the fixed clock of the inventory: a sign of life just before NOW
    c.inventory.flush_alive()
    assert _alive_saved(c, ID_A)
    _scan(c, _host("192.168.50.10", MAC_B, ports=[443]))
    a = _row(c, ID_A)
    assert a["ip"] == "" and a["mac"] == MAC_A and a["first_seen"] == first
    assert c.inventory.record(ID_A)["room"] == "Hall"
    assert c.ip_to_device["192.168.50.10"] == ID_B
    assert ID_A not in c.presence and _alive_saved(c, ID_A) is None
    assert c.device_status(c.store.device(ID_A)) == "down"


def test_only_a_neighbour_table_entry_hands_the_address_over(c):
    _scan(c, _host("192.168.50.10", MAC_A))
    c.ingest({"hosts": [_host("192.168.50.10", MAC_B, sources=("adapter",))]}, None)   # hearsay, not the table
    assert _row(c, ID_A)["ip"] == "192.168.50.10"


def test_a_repeater_pair_keeps_its_address(c):
    _scan(c, _host("192.168.50.11", "02:aa:bb:cc:dd:ee"))
    _scan(c, _host("192.168.50.11", "4c:4c:00:cc:dd:ee"))
    assert _row(c, "d-02aabbccddee")["ip"] == "192.168.50.11"


def test_a_controller_does_not_hand_the_address_back(c):
    _scan(c, _host("192.168.50.10", MAC_A))
    _scan(c, _host("192.168.50.10", MAC_B))
    recs = adapter_inv.records({"int:1": {"integ": 1, "ev": {"type": "topology", "source": "controller",
                                                            "clients": [{"mac": MAC_A, "ip": "192.168.50.10", "name": "Old"}]}}})
    c.ingest_adapter(recs)
    assert _row(c, ID_A)["ip"] == "" and _row(c, ID_B)["ip"] == "192.168.50.10"


# ---------------------------------------------------------------------- the life cycle
def test_a_decommissioned_entry_stays_decommissioned_and_is_not_seen_again(c):
    _scan(c, _host("192.168.50.12", MAC_A))
    c.store.execute("UPDATE devices SET last_seen=? WHERE id=?", (NOW - 10 * DAY, ID_A))
    c.inventory.lifecycle(ID_A, "decommission", at=(TODAY - datetime.timedelta(days=5)).isoformat())
    c.presence[ID_A] = NOW - DAY            # what the old check booked: the new device answered under the address
    c.inventory.flush_alive()
    assert c.inventory.get(ID_A, NOW)["decommissioned"]["seen_again"] is True       # the reported symptom
    _scan(c, _host("192.168.50.12", MAC_B))
    item = c.inventory.get(ID_A, NOW)
    assert item["state"] == "decommissioned" and item["decommissioned"]["seen_again"] is False


# ---------------------------------------------------------------------- own addresses of a repeater (lanloom#35)
SIB_A, SIB_B = "02:aa:bb:cc:dd:01", "02:aa:bb:cc:dd:02"
SID_A, SID_B = "d-02aabbccdd01", "d-02aabbccdd02"


def test_own_addresses_of_a_repeater_are_no_takeover():
    assert core.address_taken_over(SIB_A, SIB_B) is False
    assert core.address_taken_over("02:aa:bb:cc:dd:01", "02:aa:bb:cc:ee:01") is True     # another fifth byte
    assert core.address_taken_over("4c:4c:00:cc:dd:01", "4c:4c:00:cc:dd:02") is True     # registered: two devices


def test_a_scan_does_not_move_the_address_between_siblings(c):
    _scan(c, _host("192.168.50.20", SIB_A, ports=[80]))
    _scan(c, _host("192.168.50.20", SIB_B, ports=[80]))      # the repeater answers with its other address now
    assert _row(c, SID_A)["ip"] == "192.168.50.20" and _row(c, SID_B)["ip"] == "192.168.50.20"
    assert SID_A in c.presence


def test_presence_counts_the_answer_of_a_sibling(c, monkeypatch):
    _put(c, SID_A, "192.168.50.20", SIB_A)
    _put(c, SID_B, "192.168.50.20", SIB_B)
    monkeypatch.setattr(core.neighbors_mod, "read_arp", lambda *a: {"192.168.50.20": {"mac": SIB_B, "iface": "eth0"}})
    c.presence.clear()
    asyncio.run(c._presence_round())
    assert SID_A in c.presence and SID_B in c.presence


def test_a_controller_may_hand_the_address_to_a_sibling(c):
    _scan(c, _host("192.168.50.20", SIB_B))
    _put(c, SID_A, "", SIB_A)
    recs = adapter_inv.records({"int:1": {"integ": 1, "ev": {"type": "topology", "source": "controller",
                                                            "clients": [{"mac": SIB_A, "ip": "192.168.50.20", "name": "Rep"}]}}})
    c.ingest_adapter(recs)
    assert _row(c, SID_A)["ip"] == "192.168.50.20"
