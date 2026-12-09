"""Data paths of the whole network from a router's packet capture, and the honest list of sources: which source tells the
whole network, per device and destinations - and that without a router source the map says "only this computer"."""
import ipaddress
import json
import time
from types import SimpleNamespace

import pytest

from lanloom.core import Core
from lanloom.store import Store
from lanloom import integrations

# the home router family that offers the packet capture, found by its way of reading (no product names in tests outside its folder)
BOX = next(m.family for m in integrations.BUILTIN if m.guide == "tr064" and "capture" in (m.config_fields or ()))


def ip(x):
    return ipaddress.ip_address(x)


@pytest.fixture()
def core(tmp_path):
    c = Core(SimpleNamespace(data_dir=tmp_path, demo=False, probe=False), Store(":memory:"), None)
    c.geo.start(background=False)
    c.ip_to_device = {"192.168.178.20": "dev-tv", "192.168.178.21": "dev-phone", "192.168.178.30": "dev-laptop",
                      "192.168.178.5": "dev-self"}
    c.self_ip = "192.168.178.5"
    c._nf_lan = (time.time(), [ipaddress.ip_network("192.168.178.0/24")])
    return c


def add_box(c, capture=True):
    c.store.execute("INSERT INTO integrations(kind, name, config, enabled, created) VALUES(?,?,?,1,?)",
                    (BOX, "Home router", json.dumps({"url": "http://192.168.178.1", "username": "lanloom", "capture": capture}),
                     time.time()))
    return c.store.one("SELECT id FROM integrations ORDER BY id DESC LIMIT 1")["id"]


def flows_event(flows, state="running"):
    return {"type": "router_flows", "source": "family", "family": BOX, "t": time.time(), "flows": flows,
            "capture": {"state": state, "since": time.time() - 60, "packets": 100, "bytes": 1000}}


def test_only_this_computer_without_a_router_source(core):
    src = core.paths_source()
    assert src["kind"] == "host" and src["whole"] is False
    assert src["sources"] == [{"kind": "host", "whole": False, "per_device": "self", "destinations": True, "state": "ok"}]


def test_router_capture_books_every_device_and_skips_this_host(core):
    iid = add_box(core)
    core.on_event("int:%d" % iid, iid, flows_event([
        (ip("192.168.178.20"), ip("8.8.8.8"), 5_000_000),          # the TV streams
        (ip("8.8.8.8"), ip("192.168.178.20"), 40_000_000),
        (ip("192.168.178.21"), ip("9.9.9.9"), 700_000),             # the phone
        (ip("2001:4860:4860::8888"), ip("192.168.178.30"), 1_200),   # not an address pair of one family: still the laptop's
        (ip("192.168.178.30"), ip("1.0.0.1"), 3_000),
        (ip("192.168.178.5"), ip("8.8.8.8"), 9_999),                # this host: the host source books it exactly, never twice
        (ip("192.168.178.20"), ip("192.168.178.21"), 50_000),       # a conversation inside the home network
        ("192.168.178.21", ip("8.8.8.8"), 1),                       # malformed rows are ignored
    ]))
    d = core.paths_summary("24h")
    devs = {x["id"]: x for x in d["devices"]}
    assert devs["dev-tv"]["tx"] == 5_000_000 and devs["dev-tv"]["rx"] == 40_000_000
    assert devs["dev-phone"]["tx"] == 700_000
    assert "dev-laptop" in devs and "dev-self" not in devs
    assert d["totals"]["devices"] >= 3
    pairs = {frozenset((p["a"], p["b"])) for p in core.paths.pairs("24h")}
    assert frozenset(("dev-tv", "dev-phone")) in pairs                     # who talks to whom inside the home network
    src = d["source"]
    assert src["kind"] == "router" and src["whole"] is True and src["router"]["name"] == "Home router"
    capture = next(s for s in src["sources"] if s["kind"] == "capture")
    assert capture == dict(capture, whole=True, per_device=True, destinations=True, state="running", name="Home router")
    assert core.router_capture[iid]["booked_bytes"] == 5_000_000 + 40_000_000 + 700_000 + 1_200 + 3_000
    integ = next(i for i in core.integrations() if i["id"] == iid)
    assert integ["capture"]["state"] == "running"


def test_capture_that_does_not_run_is_named_and_does_not_count_as_whole(core):
    iid = add_box(core)
    core.on_event("int:%d" % iid, iid, flows_event([], state="no_right"))
    src = core.paths_source()
    assert src["kind"] == "host" and src["whole"] is False
    assert next(s for s in src["sources"] if s["kind"] == "capture")["state"] == "no_right"
    core.on_event("int:%d" % iid, iid, flows_event([], state="nonsense"))
    assert core.router_capture[iid]["state"] == "starting"               # an unknown state never reaches the page


def test_a_removed_connection_or_a_silent_capture_drops_out(core):
    iid = add_box(core)
    core.on_event("int:%d" % iid, iid, flows_event([]))
    core.router_capture[iid]["t"] -= 600                                  # nothing heard for ten minutes
    assert not any(s["kind"] == "capture" for s in core.paths_source()["sources"])
    core.router_capture[999] = dict(core.router_capture[iid], t=time.time())   # a connection that no longer exists
    assert not any(s["kind"] == "capture" for s in core.paths_source()["sources"])


def test_router_counter_is_the_whole_network_in_total_only(core):
    iid = add_box(core, capture=False)
    core.live_cfg[iid] = {"family": BOX, "t": time.time(), "caps": {},
                          "state": {"wans": [{"id": "w1", "up": True, "rx_bps": 48_000_000, "tx_bps": 9_000_000}]}}
    src = core.paths_source()
    counter = next(s for s in src["sources"] if s["kind"] == "counter")
    assert counter["whole"] is True and counter["per_device"] is False and counter["destinations"] is False
    assert counter["down_bps"] == 48_000_000 and counter["up_bps"] == 9_000_000
    assert src["whole"] is False                                          # a total alone does not fill the map


def test_netflow_and_capture_share_the_booking_rules(core):
    n = core.netflow.book_flows([(ip("192.168.178.20"), ip("8.8.8.8"), 10), (ip("192.168.178.20"), ip("192.168.178.21"), 5),
                                 (ip("10.9.9.9"), ip("192.168.178.20"), 0)], time.time())
    assert n["booked"] == 1 and n["bytes"] == 10 and n["pairs"] == 1
    assert core.netflow.stats()["booked"] == 0                            # the receiver's own counters stay untouched
