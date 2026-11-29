"""A gateway that a switch controller lists as a wired client of the switch port facing it (#36): the board draws one
measured cable between switch and gateway, no dashed "behind the gateway" guess, and the failure chain names the port."""
import time

import pytest

from lanloom import config as config_mod
from lanloom import demo, mapmodel
from lanloom.main import App


def did(n: int) -> str:
    return "d-" + demo._mac(n).replace(":", "")


SWITCH, GATEWAY, STORAGE = did(demo.SWITCH), did(demo.GATEWAY), did(10)


@pytest.fixture()
def core(tmp_path, monkeypatch):
    for k, v in (("LANLOOM_DATA", str(tmp_path)), ("LANLOOM_DEMO", "1"), ("LANLOOM_DEMO_SEED", "1"), ("LANLOOM_UPDATE_CHECK", "0")):
        monkeypatch.setenv(k, v)
    return App(config_mod.load()).core


def _feed_gateway_as_client(core):
    """The demo controller, but the switch row names no uplink and the gateway is a wired client on its port 1."""
    now = time.time()
    ev = demo.controller_event(now)
    for d in ev["devices"]:
        if d["mac"] == demo._mac(demo.SWITCH):
            d["uplink"] = None
    ev["clients"].append({"mac": demo._mac(demo.GATEWAY), "ip": None, "name": None, "medium": "wired",
                          "parent_mac": demo._mac(demo.SWITCH), "port": "1", "band": None, "ssid": None})
    core.on_event("int:4", 4, ev)
    core.failure.invalidate()


def test_topology_hangs_the_switch_on_the_gateway(core):
    _feed_gateway_as_client(core)
    links = core.topology()["links"]
    assert GATEWAY not in links
    assert (links[SWITCH]["parent"], links[SWITCH]["own_port"]) == (GATEWAY, "1")
    assert links[STORAGE]["parent"] == SWITCH


def test_one_cable_and_no_lan_guess_between_switch_and_gateway(core):
    _feed_gateway_as_client(core)
    view = mapmodel.build(core, "network")
    pair = {GATEWAY, SWITCH}
    between = [t for t in view["traces"] if {t["a"], t["b"]} == pair]
    assert [(t["id"], t["kind"]) for t in between] == [("p:%s:%s" % (GATEWAY, SWITCH), "cable")]


def test_depends_on_names_the_switch_port_instead_of_behind_the_gateway(core):
    _feed_gateway_as_client(core)
    up = core.failure.deps(SWITCH)["up"]
    gw = [u for u in up if u["id"] == GATEWAY]
    assert len(gw) == 1
    assert gw[0]["why"]["key"] == "port" and gw[0]["why"]["vars"]["port"] == "1"
    assert not any(u["why"]["key"] == "gateway" for u in up)


def test_hand_set_gateway_link_gives_no_guess_back_in_the_failure_chain(core):
    core.store.execute("DELETE FROM phys_manual")
    core._manual_ver += 1
    core._topo_cache = None
    core.set_manual_link(GATEWAY, {"parent": SWITCH, "port": "1"})
    core.failure.invalidate()
    up = core.failure.deps(SWITCH)["up"]
    assert not any(u["id"] == GATEWAY and u["why"]["key"] == "gateway" for u in up)


def test_the_switch_port_facing_the_gateway_still_measures_the_cable(core):
    _feed_gateway_as_client(core)
    eq = [{"id": "esw", "ip": demo._host(demo.SWITCH)["ip"], "mac": demo._mac(demo.SWITCH)}]
    port = {"id": "p1", "device": "esw", "idx": 1, "link": True, "is_uplink": True, "tx_bytes": 1000, "rx_bytes": 100}
    t = time.time()
    core.book_ports([port], eq, t)
    core.book_ports([dict(port, tx_bytes=1600, rx_bytes=8100)], eq, t + 60)
    trace = "p:%s:%s" % (GATEWAY, SWITCH)
    assert trace in core.port_exact
    b0, b1, _window = core.spread[trace]
    assert (b0, b1) == (8000, 600)       # what the switch receives on its uplink came down from the gateway
