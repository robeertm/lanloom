"""S4: the data of the switch front view - the controller read half's ports, radios and wireless names, the port watch (link drops,
error episodes, rates), roaming, the exact counters of a cable device, and the faceplates themselves."""
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from lanloom import core, portfront
from lanloom.demo_live import live_sample
from lanloom.store import Store



# ---------------------------------------------------------------------- the port watch
def ports(link=True, err=0, tx=0, rx=0):
    return [{"id": "p1", "device": "e1", "idx": 1, "link": link, "rx_errors": err, "tx_errors": 0, "tx_bytes": tx, "rx_bytes": rx}]


def test_levels_follow_the_agreed_thresholds():
    assert [portfront.level_for(n) for n in (0, 1, 2, 3, 9)] == ["ok", "warn", "warn", "bad", "bad"]


def test_a_dropped_link_and_error_episodes_are_counted_for_24_hours():
    w = portfront.PortWatch()
    t = 1_800_000_000
    w.feed(ports(True, 0), t)
    w.feed(ports(False, 0), t + 60)                 # link dropped
    w.feed(ports(True, 0), t + 120)
    w.feed(ports(True, 5), t + 180)                 # errors went up: one episode
    w.feed(ports(True, 5), t + 240)                 # no change: nothing new
    s = w.stats("p1", t + 300)
    assert (s["flaps"], s["errors"], s["events"], s["level"]) == (1, 1, 2, "warn")
    w.feed(ports(False), t + 360); w.feed(ports(True), t + 420)
    assert w.stats("p1", t + 500)["level"] == "bad"
    assert w.stats("p1", t + 25 * 3600)["events"] == 0                      # a day later the events are gone


def test_a_port_that_was_never_up_is_no_flap_and_counters_starting_over_are_no_error():
    w = portfront.PortWatch()
    w.feed(ports(False, 7), 100.0); w.feed(ports(False, 7), 160.0)
    w.feed(ports(True, 2), 220.0)                                          # counter went down: the device restarted
    assert w.stats("p1", 300.0)["events"] == 0


def test_byte_counters_become_deltas_and_rates_and_a_restart_gives_nothing():
    w = portfront.PortWatch()
    assert w.feed(ports(tx=1000, rx=500), 100.0) == []
    assert w.feed(ports(tx=7000, rx=1500), 160.0) == [("p1", 6000, 1000, 60.0)]          # with the time between the readings
    assert w.stats("p1", 160.0)["rate"] == {"tx": 100, "rx": 17}
    assert w.feed(ports(tx=10, rx=10), 220.0) == []                          # counters started over
    assert w.stats("p1", 700.0)["rate"] is None                              # an old rate is not shown as live


def test_events_survive_a_restart():
    store = Store(":memory:")
    w = portfront.PortWatch(store)
    t = time.time()
    w.feed(ports(True), t - 1000); w.feed(ports(False), t - 940)
    w._dirty, w._saved = True, 0
    w._save(t)
    again = portfront.PortWatch(store)
    assert again.stats("p1", t)["flaps"] == 1
    assert again.problems(t) == [("p1", 1, 0)]


def test_garbage_in_a_reading_is_ignored():
    w = portfront.PortWatch()
    w.feed([{"id": 5}, {"id": "p9", "link": "yes", "rx_bytes": "7", "tx_bytes": True}, "x", {}], 1.0)
    w.feed([{"id": "p9", "link": 1, "rx_bytes": None}], 2.0)
    assert w.stats("p9", 3.0)["events"] == 0


# ---------------------------------------------------------------------- roaming
def test_a_client_that_moves_between_access_points_counts_once_for_each_side():
    r = portfront.RoamWatch()
    t = 1_800_000_000
    r.feed([{"id": "c1", "ap": "A", "band": "5ghz"}, {"id": "c2", "ap": "A", "band": "2.4ghz"}], t)
    assert r.bands("A") == {"5ghz": 1, "2.4ghz": 1}
    r.feed([{"id": "c1", "ap": "B", "band": "5ghz"}, {"id": "c2", "ap": "A", "band": "2.4ghz"}], t + 60)
    assert r.counts("A", t + 70) == {"in": 0, "out": 1} and r.counts("B", t + 70) == {"in": 1, "out": 0}
    assert r.total(t + 70) == 1 and r.bands("B") == {"5ghz": 1}
    r.feed([], t + 120)
    r.feed([{"id": "c1", "ap": "A", "band": "5ghz"}], t + 180)           # gone for a poll, back elsewhere: a new start, no roam
    assert r.total(t + 200) == 1
    assert r.total(t + 25 * 3600) == 0


# ---------------------------------------------------------------------- faceplates
def test_the_faceplate_of_a_switch_lists_what_sits_behind_each_port():
    st = live_sample(1_800_000_000)
    w, r = portfront.PortWatch(), portfront.RoamWatch()
    fronts = portfront.fronts(st, w, r, 1_800_000_000)
    sw = next(f for f in fronts if f["name"] == "Switch hall")
    p9 = next(p for p in sw["ports"] if p["idx"] == 9)
    assert [d["name"] for d in p9["devices"]] == ["Storage"] and p9["link"] and p9["speed"] == 1000
    assert next(p for p in sw["ports"] if p["idx"] == 15)["sfp"] is True
    assert next(p for p in sw["ports"] if p["idx"] == 3)["neighbor"] == "Access point living room"
    assert next(p for p in sw["ports"] if p["idx"] == 5)["poe"]["on"] is True
    assert [f["kind"] for f in fronts] == sorted((f["kind"] for f in fronts), key={"router": 0, "switch": 1, "ap": 2}.get)


def test_an_access_point_shows_live_clients_per_band_and_its_roams():
    st = live_sample(1_800_000_000)
    w, r = portfront.PortWatch(), portfront.RoamWatch()
    r.feed([{"id": "c%d" % i, "ap": "MAC-AP1", "band": "5ghz"} for i in range(4)], 100.0)
    r.feed([{"id": "c%d" % i, "ap": "MAC-AP1" if i else "MAC-AP2", "band": "5ghz"} for i in range(4)], 160.0)
    ap = next(f for f in portfront.fronts(st, w, r, 200.0, ap_keys={"e_ap1": "MAC-AP1", "e_ap2": "MAC-AP2"}) if f["name"] == "Access point living room")
    assert ap["roams"] == {"in": 0, "out": 1}
    assert {x["band"]: x["clients"] for x in ap["radios"]} == {"5ghz": 3, "2.4ghz": 5}      # live count for 5 GHz, stored one for 2.4


def test_port_health_shows_on_the_faceplate_and_the_worst_port_sets_the_level():
    st = live_sample(1_800_000_000)
    w, r = portfront.PortWatch(), portfront.RoamWatch()
    pid = next(p["id"] for p in st["ports"] if p["device"] == "e_sw1" and p["idx"] == 12)
    w.events[pid] = [[1_800_000_000 - 60, "flap"]] * 3
    sw = next(f for f in portfront.fronts(st, w, r, 1_800_000_000) if f["name"] == "Switch hall")
    assert sw["level"] == "bad" and next(p for p in sw["ports"] if p["idx"] == 12)["flaps"] == 3
    assert all(p["level"] == "ok" for p in sw["ports"] if p["idx"] != 12)


def test_nothing_private_is_in_a_faceplate():
    st = live_sample(1_800_000_000)
    text = json.dumps(portfront.fronts(st, portfront.PortWatch(), portfront.RoamWatch(), 1_800_000_000))
    assert "mac" not in text.lower().replace("machine", "")


# ---------------------------------------------------------------------- the core
@pytest.fixture()
def bare_core(monkeypatch):
    c = core.Core(SimpleNamespace(data_dir=Path("/nonexistent/lanloom-test"), probe=True, demo=False), Store(":memory:"), None)
    topo = {"nodes": {}, "links": {"d-office": {"parent": "d-sw", "child": "d-office", "port": "2", "own_port": None, "medium": "wired", "band": None, "ssid": None, "source": "controller"},
                                   "d-lab1": {"parent": "d-sw", "child": "d-lab1", "port": "4", "own_port": None, "medium": "wired", "band": None, "ssid": None, "source": "controller"},
                                   "d-lab2": {"parent": "d-sw", "child": "d-lab2", "port": "4", "own_port": None, "medium": "wired", "band": None, "ssid": None, "source": "controller"}}}
    monkeypatch.setattr(c, "topology", lambda: topo)
    c.ip_to_device = {"192.168.50.2": "d-sw"}
    return c


def test_a_cable_device_alone_on_its_port_gets_its_exact_bytes_from_the_port_counters(bare_core):
    eq = [{"id": "e1", "ip": "192.168.50.2", "mac": "02:00:00:00:00:01"}]
    base = [{"id": "pa", "device": "e1", "idx": 2, "link": True, "tx_bytes": 1000, "rx_bytes": 100},
            {"id": "pb", "device": "e1", "idx": 4, "link": True, "tx_bytes": 5000, "rx_bytes": 500}]
    bare_core.book_ports(base, eq, 100.0)
    later = [dict(base[0], tx_bytes=7000, rx_bytes=1100), dict(base[1], tx_bytes=9000, rx_bytes=900)]
    bare_core.book_ports(later, eq, 160.0)
    assert bare_core.spread["p:d-sw:d-office"] == [6000, 1000, 60]            # a = switch: what the switch sent is a -> b
    assert "p:d-sw:d-lab1" not in bare_core.spread                             # two devices share port 4: not exact, no booking
    assert "p:d-sw:d-office" in bare_core.port_exact


def test_a_delta_is_spread_over_the_measured_time_between_the_readings(bare_core):
    eq = [{"id": "e1", "ip": "192.168.50.2", "mac": "02:00:00:00:00:01"}]
    base = [{"id": "pa", "device": "e1", "idx": 2, "link": True, "tx_bytes": 1000, "rx_bytes": 100}]
    bare_core.book_ports(base, eq, 100.0)
    bare_core.book_ports([dict(base[0], tx_bytes=2000, rx_bytes=200)], eq, 110.0)
    assert bare_core.spread["p:d-sw:d-office"] == [1000, 100, 10]               # 10 s apart: 10 s wide, not a fixed minute (#21)
    bare_core.spread.clear()
    bare_core.book_ports([dict(base[0], tx_bytes=9000, rx_bytes=900)], eq, 410.0)
    assert bare_core.spread["p:d-sw:d-office"][2] == 300                        # the five-minute full poll: five minutes wide
    bare_core.spread.clear()
    bare_core.book_ports([dict(base[0], tx_bytes=9500, rx_bytes=950)], eq, 410.0 + 7200)
    assert bare_core.spread["p:d-sw:d-office"][2] == 900                        # a long gap is bounded


@pytest.fixture()
def uplink_core(monkeypatch):
    c = core.Core(SimpleNamespace(data_dir=Path("/nonexistent/lanloom-test"), probe=True, demo=False), Store(":memory:"), None)
    topo = {"nodes": {}, "links": {"d-sw": {"parent": "d-gw", "child": "d-sw", "port": "3", "own_port": "9", "medium": "wired", "band": None, "ssid": None, "source": "controller"},
                                   "d-office": {"parent": "d-sw", "child": "d-office", "port": "2", "own_port": None, "medium": "wired", "band": None, "ssid": None, "source": "controller"}}}
    monkeypatch.setattr(c, "topology", lambda: topo)
    c.ip_to_device = {"192.168.50.1": "d-gw", "192.168.50.2": "d-sw"}
    return c


def test_the_uplink_port_of_a_switch_lights_the_cable_up_to_its_parent(uplink_core):
    eq = [{"id": "e1", "ip": "192.168.50.2"}]
    base = [{"id": "up", "device": "e1", "idx": 9, "link": True, "is_uplink": True, "tx_bytes": 1000, "rx_bytes": 100},
            {"id": "pa", "device": "e1", "idx": 2, "link": True, "tx_bytes": 0, "rx_bytes": 0}]
    uplink_core.book_ports(base, eq, 100.0)
    uplink_core.book_ports([dict(base[0], tx_bytes=1500, rx_bytes=8100), dict(base[1], tx_bytes=10, rx_bytes=20)], eq, 160.0)
    assert uplink_core.spread["p:d-gw:d-sw"] == [8000, 500, 60]       # swapped: what the uplink port receives came down from the parent
    assert "p:d-gw:d-sw" in uplink_core.port_exact
    assert uplink_core.spread["p:d-sw:d-office"] == [10, 20, 60]       # the device ports keep booking downwards


def test_the_uplink_port_is_found_by_the_topology_alone_and_a_bundle_books_nothing(uplink_core):
    eq = [{"id": "e1", "ip": "192.168.50.2"}]
    base = [{"id": "up", "device": "e1", "idx": 9, "link": True, "tx_bytes": 0, "rx_bytes": 0}]
    uplink_core.book_ports(base, eq, 100.0)
    uplink_core.book_ports([dict(base[0], tx_bytes=5, rx_bytes=50)], eq, 160.0)
    assert uplink_core.spread["p:d-gw:d-sw"] == [50, 5, 60]             # own port 9 of the topology, no flag from the controller
    uplink_core.spread.clear()
    bundle = [{"id": "u1", "device": "e1", "idx": 7, "link": True, "is_uplink": True, "tx_bytes": 0, "rx_bytes": 0},
              {"id": "u2", "device": "e1", "idx": 8, "link": True, "is_uplink": True, "tx_bytes": 0, "rx_bytes": 0}]
    uplink_core.book_ports(bundle, eq, 200.0)
    uplink_core.book_ports([dict(p, tx_bytes=5, rx_bytes=5) for p in bundle], eq, 260.0)
    assert "p:d-gw:d-sw" not in uplink_core.spread                       # two flagged ports, none is the topology's own port: ambiguous


def test_the_parents_port_wins_over_the_childs_uplink_port(uplink_core):
    eq = [{"id": "e0", "ip": "192.168.50.1"}, {"id": "e1", "ip": "192.168.50.2"}]
    base = [{"id": "gw3", "device": "e0", "idx": 3, "link": True, "tx_bytes": 0, "rx_bytes": 0},
            {"id": "up", "device": "e1", "idx": 9, "link": True, "is_uplink": True, "tx_bytes": 0, "rx_bytes": 0}]
    uplink_core.book_ports(base, eq, 100.0)
    uplink_core.book_ports([dict(base[0], tx_bytes=700, rx_bytes=70), dict(base[1], tx_bytes=71, rx_bytes=701)], eq, 160.0)
    assert uplink_core.spread["p:d-gw:d-sw"] == [700, 70, 60]          # one booking per cable: the parent's port counts it
    uplink_core.spread.clear()
    uplink_core.book_ports([dict(base[1], tx_bytes=80, rx_bytes=800)], eq, 220.0)
    assert "p:d-gw:d-sw" not in uplink_core.spread                       # the parent's port counted it a minute ago: no second source


def test_host_flows_do_not_count_twice_on_a_link_the_port_counters_cover(bare_core, monkeypatch):
    monkeypatch.setattr(bare_core, "phys_path", lambda a, b: [("p:d-sw:d-office", 1)])
    bare_core.port_exact["p:d-sw:d-office"] = time.time()
    bare_core._book_path("self", "d-office", 100, 50)
    assert bare_core.pending_bytes == {}
    bare_core.port_exact["p:d-sw:d-office"] = time.time() - 600                  # the counters went quiet: the host's flows count again
    bare_core._book_path("self", "d-office", 100, 50)
    assert bare_core.pending_bytes == {"p:d-sw:d-office": [100, 50]}


def test_a_full_poll_feeds_the_watch_only_when_no_light_poll_carries_ports(bare_core):
    st = live_sample(time.time())
    bare_core.hitlog.feed("k", [], 1.0)
    bare_core.live_cfg  # noqa: B018 - the booking path is exercised through book_ports directly
    bare_core.book_ports(st["ports"], [], time.time())
    assert bare_core.portwatch.last
    n = len(bare_core.portwatch.last)
    bare_core.book_ports(st["ports"], [], time.time() + 1)
    assert len(bare_core.portwatch.last) == n


def test_the_roaming_booking_ignores_wired_clients(bare_core):
    bare_core.book_roaming({"clients": [{"mac": "m1", "medium": "wired", "parent_mac": "sw"}, {"mac": "m2", "medium": "radio", "parent_mac": "ap1", "band": "5ghz"}]}, 10.0)
    assert bare_core.roamwatch.bands("ap1") == {"5ghz": 1} and bare_core.roamwatch.bands("sw") == {}
    bare_core.book_roaming({"clients": [{"mac": "m2", "medium": "radio", "parent_mac": "ap2", "band": "5ghz"}]}, 70.0)
    assert bare_core.roamwatch.total(80.0) == 1


# ---------------------------------------------------------------------- the network view: noise, tags, quiet devices
def test_the_common_floor_of_a_network_is_taken_out_when_asked(bare_core):
    bare_core.devices = lambda: [{"id": "d-office", "ip": "192.168.50.20"}, {"id": "d-b", "ip": "192.168.50.21"}, {"id": "d-c", "ip": "192.168.50.22"},
                                 {"id": "d-lone", "ip": "192.168.70.5"}]
    bare_core.live_configs = lambda: [{"state": {"networks": [{"id": "n1", "cidr": "192.168.50.0/24"}, {"id": "n2", "cidr": "192.168.70.0/24"}]}}]
    exact = [("sw", "d-office", 1000, 10), ("sw", "d-b", 400, 10), ("sw", "d-c", 700, 10), ("sw", "d-lone", 50, 10)]
    out = bare_core._without_noise(exact)
    assert [o[2] for o in out] == [600, 0, 300, 50]                # n1 has three ports: floor 400 comes off; n2 has one port: untouched
    assert [o[3] for o in out] == [10, 10, 10, 10]                 # what the devices send is never reduced
    assert bare_core._without_noise(exact[:2]) == exact[:2]        # two ports are no floor


def test_noise_is_off_by_default_and_can_be_switched_on_in_the_settings(bare_core):
    assert bare_core.settings()["port_noise"] is False
    assert bare_core.update_settings({"port_noise": True})["port_noise"] is True
    assert bare_core.update_settings({"port_noise": "yes"})["port_noise"] is True        # a wrong type changes nothing


def test_device_tags_name_the_network_and_the_wireless_network(bare_core, monkeypatch):
    bare_core.devices = lambda: [{"id": "d1", "ip": "192.168.50.20"}, {"id": "d2", "ip": "192.168.70.9"}, {"id": "d3", "ip": "10.9.9.9"}]
    bare_core.live_configs = lambda: [{"state": {"networks": [{"id": "n1", "name": "Main", "vlan": 1, "cidr": "192.168.50.0/24"},
                                                              {"id": "n2", "name": "Cameras", "vlan": 70, "cidr": "192.168.70.0/24"}]}}]
    bare_core.topo_obs = {"x": {}}
    monkeypatch.setattr(bare_core, "topology", lambda: {"links": {"d1": {"medium": "radio", "ssid": "Home", "band": "5ghz"}, "d2": {"medium": "wired"}}})
    tags = bare_core.net_tags()
    assert tags["d1"] == {"vlan": 1, "net": "Main", "ssid": "Home", "band": "5ghz"}
    assert tags["d2"] == {"vlan": 70, "net": "Cameras", "ssid": None, "band": None}
    assert "d3" not in tags


def comp(i, kind="iot", zone="net:192.168.50.0/24", **kw):
    return dict({"id": "d%d" % i, "zone": zone, "kind": kind, "status": "up", "grade": "unknown"}, **kw)


def test_a_large_network_folds_its_quiet_devices_into_one_tile():
    from lanloom import mapmodel
    comps = [comp(i, "computer") for i in range(8)] + [comp(10 + i, "iot") for i in range(10)]
    mapmodel.collapse_quiet(comps)
    folded = [c for c in comps if c.get("fold")]
    more = next(c for c in comps if c["id"].startswith("qm:"))
    assert len(comps) - len(folded) <= mapmodel.MAX_ZONE + 1                      # what stays visible, plus the tile itself
    assert all(c["kind"] == "iot" for c in folded) and {c["fold"] for c in folded} == {more["fold_key"]} == {"quiet:net:192.168.50.0/24"}
    assert more["vars"]["n"] == len(folded) and more["title_key"] == "comp.quiet.more" and more["quiet_more"] == more["zone"]


def test_nothing_folds_in_a_small_network_or_for_busy_kinds_and_a_device_with_a_problem_stays():
    from lanloom import mapmodel
    small = [comp(i) for i in range(10)]
    mapmodel.collapse_quiet(small)
    assert len(small) == 10
    busy = [comp(i, "computer") for i in range(16)]
    mapmodel.collapse_quiet(busy)
    assert len(busy) == 16
    mixed = [comp(i, "computer") for i in range(12)] + [comp(30, "iot", status="down"), comp(31, "iot", grade="interrupted"), comp(32, "iot"), comp(33, "iot"), comp(34, "printer")]
    mapmodel.collapse_quiet(mixed)
    assert {c["id"] for c in mixed if c.get("fold")} == {"d32", "d33", "d34"}        # a device that is down or interrupted stays on the board


# ---------------------------------------------------------------------- the live rate of a client (#34)
@pytest.fixture()
def client_core(monkeypatch):
    c = core.Core(SimpleNamespace(data_dir=Path("/nonexistent/lanloom-test"), probe=True, demo=False), Store(":memory:"), None)
    lnk = lambda parent, child, medium="wired": {"parent": parent, "child": child, "port": None, "own_port": None, "medium": medium,
                                                  "band": None, "ssid": None, "source": "controller"}
    topo = {"nodes": {}, "links": {"d-ap": lnk("d-sw", "d-ap"), "d-sw": lnk("d-gw", "d-sw"),
                                   "d-3c005e300005": lnk("d-ap", "d-3c005e300005", "radio"),
                                   "d-3c005e300001": lnk("d-sw", "d-3c005e300001")}}
    monkeypatch.setattr(c, "topology", lambda: topo)
    c.ip_to_device = {"192.168.50.1": "d-gw"}
    c.gateway_ip = "192.168.50.1"
    return c


T = 1_800_000_000.0


def topo_ev(rate=None, down=None, up=None, mac="3c:00:5e:30:00:05", medium="radio"):
    row = {"mac": mac, "ip": "192.168.50.50", "name": "x", "medium": medium, "parent_mac": "02:00:00:00:00:02"}
    row.update({k: v for k, v in (("rate", rate), ("down", down), ("up", up)) if v is not None})
    return {"type": "topology", "source": "controller", "t": 1.0, "devices": [], "clients": [row]}


def test_a_wireless_client_lights_its_line_and_every_cable_up_to_the_router(client_core):
    client_core.book_client_rates("k", topo_ev(rate=1000), T)
    assert client_core.spread["p:d-ap:d-3c005e300005"] == [90_000, 0, 90]       # first reading: the whole bounded window, all download
    assert client_core.spread["p:d-sw:d-ap"] == [90_000, 0, 90] and client_core.spread["p:d-gw:d-sw"] == [90_000, 0, 90]
    assert "p:d-sw:d-3c005e300001" not in client_core.spread                    # another client's cable stays dark


def test_the_window_follows_the_gap_and_the_rate_is_the_download_and_the_upload_counter_the_upload(client_core):
    client_core.book_client_rates("k", topo_ev(rate=1000, down=1000, up=1000), T)
    assert client_core.spread["p:d-ap:d-3c005e300005"] == [90_000, 0, 90]               # first reading: no upload counter to compare yet
    client_core.spread.clear()
    client_core.book_client_rates("k", topo_ev(rate=1000, down=1000, up=61_000), T + 60)     # the upload counter grew 1000 bytes/s
    assert client_core.spread["p:d-ap:d-3c005e300005"] == [60_000, 60_000, 60]
    client_core.spread.clear()
    client_core.book_client_rates("k", topo_ev(rate=1000, down=2000, up=66_000), T + 70)     # a gap of 10 s: 500 bytes/s upload
    assert client_core.spread["p:d-ap:d-3c005e300005"] == [10_000, 5000, 10]
    client_core.spread.clear()
    client_core.book_client_rates("k", topo_ev(rate=1000, down=0, up=0), T + 100)            # a counter that started over: no upload
    assert client_core.spread["p:d-ap:d-3c005e300005"] == [30_000, 0, 30]


def test_an_upload_only_client_shows_its_upload_although_the_rate_holds_only_the_acks(client_core):
    # the controller's rate is the download only; during a 94 Mbit/s upload it carries just the returning acknowledgements
    client_core.book_client_rates("k", topo_ev(rate=90_000, down=10_000_000, up=1_000_000_000), T)
    client_core.spread.clear()
    client_core.book_client_rates("k", topo_ev(rate=90_000, down=15_400_000, up=1_705_000_000), T + 60)
    b0, b1, left = client_core.spread["p:d-ap:d-3c005e300005"]
    assert left == 60 and b0 == 90_000 * 60 and b1 == 705_000_000                     # 11.75 MB/s up, the whole growth of the counter
    assert client_core.spread["p:d-gw:d-sw"] == [b0, b1, 60]                          # and on every cable up to the router


def test_a_client_without_a_live_rate_is_booked_from_its_counters(client_core):
    client_core.book_client_rates("k", topo_ev(rate=0, up=5000), T)
    assert client_core.spread == {}
    client_core.book_client_rates("k", topo_ev(rate=0, up=605_000), T + 60)            # no download rate, but the upload grew
    assert client_core.spread["p:d-ap:d-3c005e300005"] == [0, 600_000, 60]
    client_core.spread.clear()
    client_core.book_client_rates("j", topo_ev(down=1000, up=0), T)                    # no rate field at all: the download counter stands in
    client_core.book_client_rates("j", topo_ev(down=31_000, up=0), T + 30)
    assert client_core.spread["p:d-ap:d-3c005e300005"] == [30_000, 0, 30]


def test_a_counter_refreshed_every_other_reading_gives_the_mean_and_nonsense_gives_nothing(client_core):
    client_core.book_client_rates("k", topo_ev(rate=0, up=0), T)
    client_core.book_client_rates("k", topo_ev(rate=0, up=0), T + 60)                  # the controller has not refreshed the counter
    assert client_core.spread == {}
    client_core.book_client_rates("k", topo_ev(rate=0, up=120_000), T + 120)           # two minutes of growth at once: 1000 bytes/s
    assert client_core.spread["p:d-ap:d-3c005e300005"] == [0, 60_000, 60]
    client_core.spread.clear()
    client_core.book_client_rates("k", topo_ev(rate=0, up=120_000 + 10 ** 15), T + 180)  # a jump no link can carry is not a reading
    assert client_core.spread == {}
    client_core.book_client_rates("k", topo_ev(rate=0, up=True), T + 240)
    client_core.book_client_rates("k", topo_ev(rate=0, up=-5), T + 300)
    assert client_core.spread == {}


def test_a_cable_the_port_counters_cover_is_skipped_and_no_rate_books_nothing(client_core):
    client_core.port_exact["p:d-sw:d-3c005e300001"] = time.time()
    client_core.port_exact["p:d-gw:d-sw"] = time.time()
    client_core.book_client_rates("k", topo_ev(rate=500, mac="3c:00:5e:30:00:01", medium="wired"), time.time())
    assert client_core.spread == {}                                              # the switch port counts both cables itself
    client_core.book_client_rates("k", topo_ev(rate=0), T)
    client_core.book_client_rates("k", topo_ev(), T)
    client_core.book_client_rates("k", topo_ev(rate=True), T)
    assert client_core.spread == {}



def test_the_tile_of_a_wireless_client_and_its_line_show_the_rate_in_the_live_frame(client_core):
    client_core.ip_to_device["192.168.50.50"] = "d-3c005e300005"
    start = time.time()                                                                  # one clock: a slow machine must not stretch the seconds
    client_core.book_client_rates("k", topo_ev(rate=2_500_000), start)                   # 20 Mbit/s
    frame = {}
    for second in range(12):
        frame = client_core.tick(start + second)
    assert frame["rates"]["p:d-ap:d-3c005e300005"][0] > 1_000_000            # dots run on the line, toward the client
    assert frame["metrics"]["d-3c005e300005"].startswith("2.5")                        # and the tile names the rate


# ---------------------------------------------------------------------- traffic that stays inside a switch (#41)
def two_ev(radio: dict, wired: dict) -> dict:
    """One reading with the wireless client behind the access point and the wired client on the switch."""
    rows = [dict({"mac": "3c:00:5e:30:00:05", "ip": "192.168.50.50", "medium": "radio", "parent_mac": "02:00:00:00:00:03"}, **radio),
            dict({"mac": "3c:00:5e:30:00:01", "ip": "192.168.50.51", "medium": "wired", "parent_mac": "02:00:00:00:00:02",
                  "port": 11}, **wired)]
    return {"type": "topology", "source": "controller", "t": 1.0, "devices": [], "clients": rows}


def book_pair(c, radio_up_per_s: int, wired_rate: int, radio_rate: int = 0) -> None:
    c.book_client_rates("k", two_ev({"rate": radio_rate, "up": 0}, {"rate": wired_rate, "up": 0}), T)
    c.spread.clear()
    c.book_client_rates("k", two_ev({"rate": radio_rate, "up": 60 * radio_up_per_s}, {"rate": wired_rate, "up": 0}), T + 60)


def test_a_copy_between_two_devices_on_one_switch_stays_off_the_cable_to_the_router(client_core):
    book_pair(client_core, radio_up_per_s=1_000_000, wired_rate=1_000_000)       # wireless -> wired, 8 Mbit/s, all inside the switch
    assert client_core.spread["p:d-ap:d-3c005e300005"] == [0, 60_000_000, 60]    # the sender's own line
    assert client_core.spread["p:d-sw:d-ap"] == [0, 60_000_000, 60]               # the access point's uplink carries it
    assert client_core.spread["p:d-sw:d-3c005e300001"] == [60_000_000, 0, 60]     # the receiver's cable
    assert "p:d-gw:d-sw" not in client_core.spread                               # the switch's uplink to the router stays dark


def test_what_cannot_have_stayed_inside_still_runs_up_to_the_router(client_core):
    book_pair(client_core, radio_up_per_s=1_000_000, wired_rate=3_000_000)       # the wired device receives three times as much
    assert client_core.spread["p:d-gw:d-sw"] == [120_000_000, 0, 60]              # the rest came from beyond the switch
    assert client_core.spread["p:d-sw:d-3c005e300001"] == [180_000_000, 0, 60]
    client_core.spread.clear()
    client_core.client_seen.clear()
    book_pair(client_core, radio_up_per_s=2_000_000, wired_rate=500_000, radio_rate=250_000)
    assert client_core.spread["p:d-gw:d-sw"] == [15_000_000, 90_000_000, 60]      # 1.5 MB/s up and 0.25 MB/s down left the switch


def test_a_client_never_pairs_with_itself():
    from lanloom.core import Core
    assert Core._beyond_cable([(5000, 7000)]) == (5000, 7000)                    # alone: its whole cable
    assert Core._beyond_cable([(5000, 7000), (0, 0)]) == (5000, 7000)            # an idle neighbour takes nothing away
    assert Core._beyond_cable([(10, 0), (0, 10), (10, 10)]) == (0, 0)            # everything can have stayed inside
    assert Core._beyond_cable([(10, 10), (10, 10)]) == (0, 0)                    # two devices swapping files
    assert Core._beyond_cable([(30, 0), (0, 10), (0, 5)]) == (15, 0)


# ---------------------------------------------------------------------- devices behind one switch port (#40)
@pytest.fixture()
def guest_core(monkeypatch):
    """A switch port with a hypervisor node behind it, two guests on the node (this host and a DNS server) and a
    cable client alone on another port of the same switch."""
    c = core.Core(SimpleNamespace(data_dir=Path("/nonexistent/lanloom-test"), probe=True, demo=False), Store(":memory:"), None)
    lnk = lambda parent, child, medium="wired", source="controller": {"parent": parent, "child": child, "port": None, "own_port": None,
                                                                        "medium": medium, "band": None, "ssid": None, "source": source}
    topo = {"nodes": {}, "links": {"d-sw": lnk("d-gw", "d-sw"),
                                   "d-3c005e300010": lnk("d-sw", "d-3c005e300010"),                              # the node
                                   "d-bc2411000108": lnk("d-3c005e300010", "d-bc2411000108", "virtual", "hypervisor"),  # this host
                                   "d-bc2411000101": lnk("d-3c005e300010", "d-bc2411000101", "virtual", "hypervisor"),  # the DNS guest
                                   "d-3c005e300020": lnk("d-sw", "d-3c005e300020")}}                             # alone on port 5
    monkeypatch.setattr(c, "topology", lambda: topo)
    monkeypatch.setattr(c, "_own_id", lambda: "d-bc2411000108")
    c.ip_to_device = {"192.168.50.1": "d-gw"}
    c.gateway_ip = "192.168.50.1"
    return c


def port_ev(rows):
    return {"type": "topology", "source": "controller", "t": 1.0, "devices": [],
            "clients": [{"mac": mac, "ip": None, "name": "x", "medium": "wired", "parent_mac": "02:00:00:00:00:02", "port": port,
                         "rate": rate} for mac, port, rate in rows]}


def test_the_port_rate_of_a_hypervisor_is_not_booked_on_its_guests_or_its_node(guest_core):
    # a download in this host: the controller reports the port's 21 MB/s for every hardware address it learned there
    rate = 21_000_000
    guest_core.book_client_rates("k", port_ev([("3c:00:5e:30:00:10", "4", rate), ("bc:24:11:00:01:08", "4", rate),
                                               ("bc:24:11:00:01:01", "4", rate)]), T)
    assert guest_core.spread == {}                       # the DNS guest stays dark, and the node's cable is not counted twice


def test_a_guest_gets_nothing_even_when_the_controller_lists_it_alone_on_the_port(guest_core):
    guest_core.book_client_rates("k", port_ev([("bc:24:11:00:01:01", "4", 21_000_000)]), T)
    assert guest_core.spread == {}


def test_a_cable_client_alone_on_its_port_still_gets_its_rate(guest_core):
    guest_core.book_client_rates("k", port_ev([("3c:00:5e:30:00:10", "4", 5000), ("bc:24:11:00:01:01", "4", 5000),
                                               ("3c:00:5e:30:00:20", "5", 1000)]), T)
    assert guest_core.spread["p:d-sw:d-3c005e300020"] == [90_000, 0, 90]
    assert guest_core.spread["p:d-gw:d-sw"] == [90_000, 0, 90]           # only the lone client's share reaches the switch's cable
    assert set(guest_core.spread) == {"p:d-sw:d-3c005e300020", "p:d-gw:d-sw"}


def test_a_port_without_a_reported_state_stays_unknown_on_the_faceplate():
    # a controller that sent the port list but no port state (#32): "not reported", never "no link"
    st = live_sample(1_800_000_000)
    sw = next(e for e in st["equipment"] if e["name"] == "Switch hall")
    mine = [p for p in st["ports"] if p["device"] == sw["id"]]
    mine[0]["link"], mine[1]["link"], mine[2]["link"] = None, False, True
    plate = next(f for f in portfront.fronts(st, portfront.PortWatch(), portfront.RoamWatch(), 1_800_000_000) if f["name"] == "Switch hall")
    got = {p["id"]: p["link"] for p in plate["ports"]}
    assert got[mine[0]["id"]] is None and got[mine[1]["id"]] is False and got[mine[2]["id"]] is True


# ---------------------------------------------------------------------- SNMP fills the ports a controller leaves open (#48)
def test_snmp_port_links_are_read_by_interface_name():
    rows = [{"index": 49156, "name": "gigabitEthernet 1/0/4 : copper", "oper": "up"},
            {"index": 49157, "name": "gigabitEthernet 1/0/5", "oper": "down"},
            {"index": 7, "name": "GigabitEthernet1/0/7", "oper": 1},
            {"index": 8, "name": "GigabitEthernet1/0/8", "oper": 2},
            {"index": 1, "name": "Vlan-interface1", "oper": "up"},
            {"index": 2, "name": "loopback0", "oper": "up"},
            {"index": 3, "name": "gigabitEthernet 2/0/1", "oper": "up"},        # a second unit of a stack
            {"index": 4, "name": "TenGigabitEthernet1/1/1", "oper": "up"},      # an uplink module, not port 1
            {"index": 5, "name": "gigabitEthernet 1/0/6", "oper": "dormant"},
            {"index": 6, "oper": "up"}, {"index": 9, "name": None, "oper": "up"}, "rubbish", None]
    assert portfront.snmp_port_links(rows) == {4: True, 5: False, 7: True, 8: False}
    assert portfront.snmp_port_links(None) == {} and portfront.snmp_port_links([]) == {}


def test_a_combo_port_is_up_when_one_medium_is_and_two_kinds_on_one_number_are_left_out():
    combo = [{"name": "gigabitEthernet 1/0/25 : copper", "oper": "down"}, {"name": "gigabitEthernet 1/0/25 : fiber", "oper": "up"},
             {"name": "gigabitEthernet 1/0/26 : copper", "oper": "down"}, {"name": "gigabitEthernet 1/0/26 : fiber", "oper": "down"}]
    assert portfront.snmp_port_links(combo) == {25: True, 26: False}
    clash = [{"name": "GigabitEthernet1/0/1", "oper": "up"}, {"name": "TenGigabitEthernet1/0/1", "oper": "down"},
             {"name": "GigabitEthernet1/0/2", "oper": "up"}]
    assert portfront.snmp_port_links(clash) == {2: True}


def hall_with_open_ports():
    st = live_sample(1_800_000_000)
    sw = next(e for e in st["equipment"] if e["name"] == "Switch hall")
    mine = sorted((p for p in st["ports"] if p["device"] == sw["id"]), key=lambda p: p["idx"])
    mine[0]["link"], mine[1]["link"], mine[2]["link"] = None, False, True
    return st, sw, mine


def test_snmp_fills_only_the_ports_the_controller_leaves_open():
    st, sw, mine = hall_with_open_ports()
    w, r = portfront.PortWatch(), portfront.RoamWatch()
    snmp = {sw["id"]: {mine[0]["idx"]: True, mine[1]["idx"]: True, mine[2]["idx"]: False}}
    plate = next(f for f in portfront.fronts(st, w, r, 1_800_000_000, snmp_links=snmp) if f["name"] == "Switch hall")
    got = {p["id"]: p["link"] for p in plate["ports"]}
    assert got[mine[0]["id"]] is True                                   # the gap is filled
    assert got[mine[1]["id"]] is False and got[mine[2]["id"]] is True   # the controller's word wins both ways
    plate = next(f for f in portfront.fronts(st, w, r, 1_800_000_000, snmp_links={sw["id"]: {mine[0]["idx"]: False}})
                 if f["name"] == "Switch hall")
    assert next(p for p in plate["ports"] if p["id"] == mine[0]["id"])["link"] is False      # "no link", not "not reported"
    plate = next(f for f in portfront.fronts(st, w, r, 1_800_000_000, snmp_links={"e_other": {mine[0]["idx"]: True}})
                 if f["name"] == "Switch hall")
    assert next(p for p in plate["ports"] if p["id"] == mine[0]["id"])["link"] is None       # another device's reading


def snmp_core(host, age_s, name_of=lambda idx: "gigabitEthernet 1/0/%d : copper" % idx, oper="up"):
    k = front_core({})
    st = k.live_cfg[5]["state"]
    sw = next(e for e in st["equipment"] if e["name"] == "Switch hall")
    port = min((p for p in st["ports"] if p["device"] == sw["id"]), key=lambda p: p["idx"])
    port["link"] = None
    k.snmp[7] = {"type": "snmp", "host": host, "t": time.time() - age_s,
                 "ifaces": [{"index": 49152 + port["idx"], "name": name_of(port["idx"]), "oper": oper, "in": 10, "out": 20}]}
    return k, port


def snmp_link(k, port):
    sw = next(f for f in k.port_fronts() if f["name"] == "Switch hall")
    return next(p for p in sw["ports"] if p["id"] == port["id"])["link"]


def test_the_core_gives_fresh_snmp_readings_of_the_same_switch_to_the_faceplate():
    k, port = snmp_core("192.168.10.2", 5)
    assert snmp_link(k, port) is True
    k, port = snmp_core("192.168.10.2", 5, oper="down")
    assert snmp_link(k, port) is False


def test_the_core_matches_the_snmp_reading_over_the_inventory_device_too():
    k, port = snmp_core("192.168.10.77", 5)
    k.ip_to_device["192.168.10.77"] = "d-sw"         # a second address of the same switch
    assert snmp_link(k, port) is True


@pytest.mark.parametrize("host, age_s", [("192.168.10.2", 600), ("192.168.10.99", 5), ("", 5)])
def test_a_stale_or_foreign_snmp_reading_leaves_the_port_not_reported(host, age_s):
    k, port = snmp_core(host, age_s)
    assert snmp_link(k, port) is None


def test_an_snmp_table_without_port_names_leaves_the_port_not_reported():
    k, port = snmp_core("192.168.10.2", 5, name_of=lambda idx: "Port%d" % idx)
    assert snmp_link(k, port) is None


# ---------------------------------------------------------------------- the uplink port from the topology (#42)
def without_uplink_flags(st):
    for p in st["ports"]:
        p["is_uplink"] = False
    return st


def test_the_topologys_own_port_marks_the_uplink_when_the_controller_names_none():
    st = without_uplink_flags(live_sample(1_800_000_000))
    w, r = portfront.PortWatch(), portfront.RoamWatch()
    sw = next(f for f in portfront.fronts(st, w, r, 1_800_000_000) if f["name"] == "Switch hall")
    assert not any(p["uplink"] for p in sw["ports"])
    sw = next(f for f in portfront.fronts(st, w, r, 1_800_000_000, uplink_ports={"e_sw1": 2}) if f["name"] == "Switch hall")
    assert [p["idx"] for p in sw["ports"] if p["uplink"]] == [2]


def test_the_controllers_uplink_port_wins_over_the_topology():
    st = live_sample(1_800_000_000)                       # the controller flags port 1 of the hall switch
    sw = next(f for f in portfront.fronts(st, portfront.PortWatch(), portfront.RoamWatch(), 1_800_000_000, uplink_ports={"e_sw1": 2})
              if f["name"] == "Switch hall")
    assert [p["idx"] for p in sw["ports"] if p["uplink"]] == [1]


def front_core(link):
    k = core.Core(SimpleNamespace(data_dir=Path("/nonexistent/lanloom-test"), probe=True, demo=False), Store(":memory:"), None)
    k.live_cfg[5] = {"state": without_uplink_flags(live_sample(time.time())), "caps": {}, "family": "x", "t": time.time()}
    k.integrations = lambda: [{"id": 5, "name": "Sample", "kind": "controller", "enabled": True}]
    links = {"d-sw": dict({"parent": "d-fw", "child": "d-sw", "port": None, "own_port": "1", "medium": "wired", "band": None, "ssid": None,
                           "source": "lldp"}, **link)}
    k.topology = lambda: {"nodes": {}, "links": links}
    k.ip_to_device = {"192.168.10.2": "d-sw"}
    return k


@pytest.mark.parametrize("link, want", [({}, [1]), ({"own_port": "3"}, [3]), ({"medium": "radio"}, []), ({"own_port": None}, []),
                                        ({"own_port": "eth0"}, [])])
def test_the_core_hands_the_cable_upwards_of_a_switch_to_its_faceplate(link, want):
    # a switch hanging off a device no controller manages: the card says "own port 1", the faceplate marks port 1 (#42)
    fronts = front_core(link).port_fronts()
    sw = next(f for f in fronts if f["name"] == "Switch hall")
    assert [p["idx"] for p in sw["ports"] if p["uplink"]] == want
    assert not any(p["uplink"] for p in next(f for f in fronts if f["name"] == "Switch office")["ports"])
