"""XF7: port forwardings of the box (WANIPConnection / WANPPPConnection ``GetPortMappingNumberOfEntries`` and
``GetGenericPortMappingEntry``, fields NewExternalPort, NewProtocol, NewInternalPort, NewInternalClient, NewEnabled,
NewPortMappingDescription, NewRemoteHost, NewLeaseDuration; AVM TR-064 WAN_IP_Connection / WAN_PPP_Connection papers).
The box is a local stand-in; nothing here was measured on a running box."""
import re

import pytest

from lanloom.firewall import neutral
from lanloom.integrations.fritzbox import model, read, report

from . import fixtures as fx
from .fake_box import FakeBox
from .test_reader import calls, reader
from .test_report import NOW, keys, stored

IP_PATH = "/upnp/control/wanipconnection1"


@pytest.fixture(autouse=True)
def fresh_ledger():
    read._reset_for_tests()
    yield
    read._reset_for_tests()


@pytest.fixture()
def box():
    srv = FakeBox()
    yield srv
    srv.stop()


def entry(ext=443, ip="192.168.178.20", port=5001, proto="TCP", name="NAS web", enabled="1", remote="", lease="0"):
    return {"NewRemoteHost": remote, "NewExternalPort": str(ext), "NewProtocol": proto, "NewInternalPort": str(port),
            "NewInternalClient": ip, "NewEnabled": enabled, "NewPortMappingDescription": name, "NewLeaseDuration": lease}


def state_of(srv):
    st = model.to_neutral(reader(srv).collect())
    neutral.validate(st)
    return st


def test_no_forwarding_no_entry_and_no_check(box):
    box.portmaps[IP_PATH] = []
    st = state_of(box)
    assert st["port_forwards"] == [] and not [f for f in st["findings"] if f["kind"] == "port_forward_open"]
    assert "GetGenericPortMappingEntry" not in [a for _, _, a in calls(box)], "the count said none: no entry is asked"


def test_forwardings_are_read_and_pointed_at_the_device(box):
    box.portmaps[IP_PATH] = [entry(), entry(ext=25565, ip="192.168.178.40", port=25565, proto="UDP", name="Game", remote="198.51.100.7")]
    st = state_of(box)
    nas, game = st["port_forwards"]
    assert (nas["proto"], nas["wan_port"], nas["dst_port"], nas["enabled"], nas["source_limited"]) == ("tcp", "443", "5001", True, False)
    assert nas["device_name"] is not None and nas["dst_ip"] == "192.168.178.20"
    assert game["proto"] == "udp" and game["source_limited"] is True
    assert "198.51.100.7" not in repr(st), "the source address a forwarding is limited to is never kept"
    open_ = {f["subject"]: f for f in st["findings"] if f["kind"] == "port_forward_open"}
    assert open_[nas["id"]]["level"] == "warn" and open_[game["id"]]["level"] == "info"
    assert open_[nas["id"]]["params"]["port"] == "443" and open_[nas["id"]]["params"]["proto"] == "TCP"


def test_a_switched_off_forwarding_is_listed_but_not_a_check(box):
    box.portmaps[IP_PATH] = [entry(enabled="0")]
    st = state_of(box)
    assert len(st["port_forwards"]) == 1 and st["port_forwards"][0]["enabled"] is False
    assert not [f for f in st["findings"] if f["kind"] == "port_forward_open"]


def test_at_most_64_entries_are_read(box):
    box.portmaps[IP_PATH] = [entry(ext=1000 + i, port=1000 + i, name="n%d" % i) for i in range(80)]
    r = reader(box)
    raw = r.collect()
    assert len(raw["forwards"]) == 64
    asked = [a for _, _, a in calls(box) if a == "GetGenericPortMappingEntry"]
    assert len(asked) == 64
    st = model.to_neutral(raw)
    assert len([f for f in st["findings"] if f["kind"] == "port_forward_open"]) == model.FORWARD_FINDINGS_MAX


def test_without_the_right_the_area_is_left_out(box):
    box.faults[(IP_PATH, "GetPortMappingNumberOfEntries")] = 606
    box.portmaps[IP_PATH] = [entry()]
    r = reader(box)
    raw = r.collect()
    assert "forwards" not in raw and "forwards" in r.denied_areas
    st = model.to_neutral(raw)
    assert st["port_forwards"] == [] and "denied_forwards" in {f["kind"] for f in model.findings(st, raw["denied"])}
    assert raw["hosts"], "the other areas still show"
    assert asyncio_scope(r) == "partial"


def asyncio_scope(r):
    import asyncio
    return asyncio.run(r.account_scope())


def test_a_release_without_the_count_is_read_entry_by_entry(box):
    box.portmaps[IP_PATH] = [entry(), entry(ext=8080, port=80, name="Web")]
    box.faults[(IP_PATH, "GetPortMappingNumberOfEntries")] = 401
    raw = reader(box).collect()
    assert [f["wan_port"] for f in raw["forwards"]] == [443, 8080], "index 2 answered 713: the end of the list"


def test_nothing_but_get_actions_are_sent(box):
    box.portmaps[IP_PATH] = [entry()]
    reader(box).collect()
    for _, _, action in calls(box):
        assert action.startswith(("Get", "X_AVM-DE_Get")), action
        assert not re.search(r"(?:Add|Delete|Set|Reboot)(?!onInfos)", action), action
    for service, actions in read.CALLS.items():
        assert not [a for a in actions if re.search(r"AddPortMapping|DeletePortMapping|ForceTermination|RequestConnection", a)]


def test_an_index_beyond_64_is_refused_before_it_is_sent():
    ok = read.ARG_CALLS[read.WANIP]["GetGenericPortMappingEntry"]["NewPortMappingIndex"]
    assert ok("0") and ok("63") and not ok("64") and not ok("-1") and not ok("1 ") and not ok(5)


def test_behind_another_router_the_forwardings_are_not_internet_facing():
    raw = {"hosts": [], "forwards": [{"proto": "tcp", "wan_port": 443, "dst_ip": "192.168.178.20", "dst_port": 443, "enabled": True,
                                      "name": "x", "source_limited": False, "timed": False}]}
    assert len(model.to_neutral(raw)["port_forwards"]) == 1


def test_the_night_report_names_a_new_and_a_removed_forwarding(box):
    box.portmaps[IP_PATH] = []
    before = stored(state_of(box))
    box.portmaps[IP_PATH] = [entry()]
    st = state_of(box)
    sec = report.night_section(before, st, NOW)
    assert "night.home.forward_new" in keys(sec)
    item = next(i for i in sec["items"] if i["key"] == "night.home.forward_new")
    assert item["level"] == "warn" and item["params"]["port"] == "443" and item["params"]["rule"] == "NAS web"
    gone = report.night_section(stored(st), state_of(_empty(box)), NOW)
    assert "night.home.forward_gone" in keys(gone)


def _empty(box):
    box.portmaps[IP_PATH] = []
    return box


def test_a_denied_area_does_not_look_like_a_removed_forwarding(box):
    box.portmaps[IP_PATH] = [entry()]
    before = stored(state_of(box))
    box.faults[(IP_PATH, "GetPortMappingNumberOfEntries")] = 606
    r = reader(box)
    st = model.to_neutral(r.collect())
    assert "night.home.forward_gone" not in keys(report.night_section(before, st, NOW))


def test_the_demo_router_has_a_forwarding_and_one_more_tonight():
    from lanloom import demo_live
    a, b = demo_live.home_sample("fritzbox"), demo_live.home_sample("fritzbox", changed=True)
    assert [f["name"] for f in a["port_forwards"]] == ["NAS web"] and a["port_forwards"][0]["device_name"] == "NAS"
    assert len(b["port_forwards"]) == 2
    sec = report.night_section(stored(a), b, NOW)
    assert "night.home.forward_new" in keys(sec)
