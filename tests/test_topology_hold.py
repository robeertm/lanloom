"""A network device's cable that one controller reading leaves out (#45): the last resolved cable stays for a while, so a
switch that a controller only now and then reports below the gateway does not drop to the "behind the gateway" guess and
rebuild the views every few minutes."""
import time

import pytest

from lanloom import config as config_mod
from lanloom import demo, mapmodel, topology
from lanloom.main import App


def _link(child, parent, source="controller", medium="wired", own_port=None, port=None):
    return {"child": child, "parent": parent, "port": port, "own_port": own_port, "medium": medium, "band": None, "ssid": None,
            "source": source, "age_s": 3.0, "reason": None, "vars": {}, "also": [], "conflicts": [], "loop": []}


def _topo(links, infra=()):
    children = {}
    for c, l in links.items():
        children.setdefault(l["parent"], []).append(c)
    return {"links": links, "nodes": {}, "children": children, "trunks": [], "unknown": [], "infra": sorted(infra),
            "signature": topology._signature(links)}


ALL = {"gw", "sw", "ap", "pc", "nas"}.__contains__


def test_a_cable_left_out_by_one_reading_stays_with_the_same_signature():
    mem = {}
    good = _topo({"sw": _link("sw", "gw", own_port="1"), "pc": _link("pc", "sw", port="5")}, infra={"sw"})
    assert topology.hold(good, mem, 1000.0, ALL) is good
    gap = topology.hold(_topo({"pc": _link("pc", "sw", port="5")}), mem, 1030.0, ALL)
    sw = gap["links"]["sw"]
    assert (sw["parent"], sw["own_port"], sw["held"]) == ("gw", "1", True)
    assert sw["age_s"] == 33.0
    assert gap["signature"] == good["signature"]
    assert "sw" in gap["children"]["gw"] and "sw" in gap["infra"]


def test_the_held_cable_ends_after_the_hold_time():
    mem = {}
    topology.hold(_topo({"sw": _link("sw", "gw", own_port="1")}, infra={"sw"}), mem, 1000.0, ALL)
    late = topology.hold(_topo({}), mem, 1000.0 + topology.HOLD_S + 1, ALL)
    assert "sw" not in late["links"] and mem == {}


def test_a_link_the_sources_resolve_differently_wins():
    mem = {}
    topology.hold(_topo({"sw": _link("sw", "gw", own_port="1")}, infra={"sw"}), mem, 1000.0, ALL)
    moved = _topo({"sw": _link("sw", "ap", port="2")}, infra={"sw"})
    out = topology.hold(moved, mem, 1010.0, ALL)
    assert out is moved and out["links"]["sw"]["parent"] == "ap"


@pytest.mark.parametrize("link,infra", [
    (_link("pc", "sw", port="5"), set()),                       # an ordinary device: it may really have left
    (_link("sw", "gw", medium="radio"), {"sw"}),                 # a wireless link
    (_link("sw", "gw", source="manual"), {"sw"}),                # a manual entry: removing it takes effect at once
])
def test_only_wired_cables_of_network_devices_are_held(link, infra):
    mem = {}
    topology.hold(_topo({link["child"]: link}, infra=infra), mem, 1000.0, ALL)
    assert topology.hold(_topo({}), mem, 1010.0, ALL)["links"] == {}


def test_no_cable_is_held_when_an_end_is_gone_or_it_would_close_a_loop():
    mem = {}
    topology.hold(_topo({"sw": _link("sw", "gw", own_port="1")}, infra={"sw"}), mem, 1000.0, ALL)
    assert topology.hold(_topo({}), dict(mem), 1010.0, {"sw"}.__contains__)["links"] == {}
    loop = _topo({"gw": _link("gw", "sw", port="1")}, infra={"gw"})
    assert "sw" not in topology.hold(loop, mem, 1010.0, ALL)["links"]


# ---------------------------------------------------------------------------- in the app
def did(n: int) -> str:
    return "d-" + demo._mac(n).replace(":", "")


SWITCH, GATEWAY = did(demo.SWITCH), did(demo.GATEWAY)


@pytest.fixture()
def core(tmp_path, monkeypatch):
    for k, v in (("LANLOOM_DATA", str(tmp_path)), ("LANLOOM_DEMO", "1"), ("LANLOOM_DEMO_SEED", "1"), ("LANLOOM_UPDATE_CHECK", "0")):
        monkeypatch.setenv(k, v)
    c = App(config_mod.load()).core
    c.store.execute("DELETE FROM phys_manual")
    c._manual_ver += 1
    c._topo_cache = None
    return c


def _feed(core, gateway_client=True, t=None):
    """The demo controller with the switch row naming no uplink; the gateway a wired client of its port 1 (or left out)."""
    ev = demo.controller_event(time.time() if t is None else t)
    for d in ev["devices"]:
        if d["mac"] == demo._mac(demo.SWITCH):
            d["uplink"] = None
    if gateway_client:
        ev["clients"].append({"mac": demo._mac(demo.GATEWAY), "ip": None, "name": None, "medium": "wired",
                              "parent_mac": demo._mac(demo.SWITCH), "port": "1", "band": None, "ssid": None})
    core.on_event("int:4", 4, ev)
    core._topo_cache = None
    core.failure.invalidate()


def test_a_reading_without_the_gateway_client_keeps_the_switch_on_the_gateway(core, caplog):
    _feed(core)
    sig = core.topology()["signature"]
    version = core.structure_version
    caplog.set_level("INFO", logger="lanloom")
    _feed(core, gateway_client=False)
    link = core.topology()["links"][SWITCH]
    assert (link["parent"], link["own_port"], link.get("held")) == (GATEWAY, "1", True)
    assert core.topology()["signature"] == sig and core.structure_version == version      # the views are not rebuilt
    up = core.failure.deps(SWITCH)["up"]
    assert not any(u["why"]["key"] == "gateway" for u in up)
    view = mapmodel.build(core, "network")
    between = [t for t in view["traces"] if {t["a"], t["b"]} == {GATEWAY, SWITCH}]
    assert [t["kind"] for t in between] == ["cable"]
    assert sum("is missing from the latest reading" in r.getMessage() for r in caplog.records) == 1
    _feed(core)                                                                            # the next reading has it again
    assert not core.topology()["links"][SWITCH].get("held")


def test_the_held_switch_cable_ends_when_the_hold_time_is_over(core, monkeypatch):
    _feed(core)
    monkeypatch.setattr(topology, "HOLD_S", 0.0)
    _feed(core, gateway_client=False)
    time.sleep(0.01)
    core._topo_cache = None
    assert SWITCH not in core.topology()["links"]
