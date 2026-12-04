"""The home router behind another router (IP client mode: access point, phone system and DECT base only) and several
connections of one mesh (XF5).

Stand-in profile (made up from the documented field names, documentation ranges, locally administered hardware addresses):
the other router 192.168.178.1 and its switch (managed by a controller source) own the network; the box sits on port 5 of
that switch at 192.168.178.5 with no internet connection of its own and no DHCP, hands out the other router as default
router, and serves a tablet and a phone on its radios and a printer on its LAN 2. A NAS hangs on the switch: the box only
sees it in its host list. Until a recording of a real box in this mode exists (XF8) this is the proof."""
import asyncio
import json
import time

import pytest

from lanloom import topology
from lanloom.firewall import neutral
from lanloom.integrations.fritzbox import model, read
from lanloom.sources._common import SourceError

from . import fixtures as fx
from .fake_box import FakeBox
from .test_model import raw_of

ROUTER, SWITCH = fx.mac(0x70), fx.mac(0x71)
CLIENT_BOX_IP = "192.168.178.5"
UPSTREAM = "192.168.178.1"
# (mac, ip, name, interface, port, active): what the box's host list names behind another router
CLIENT_HOSTS = [
    (ROUTER, UPSTREAM, "Main router", "Ethernet", 1, True),
    (fx.NAS, "192.168.178.20", "NAS", "Ethernet", 1, True),
    (fx.PRINTER, "192.168.178.31", "Office printer", "Ethernet", 2, True),
    (fx.TABLET, "192.168.178.52", "Kitchen tablet", "802.11", 0, True),
    (fx.PHONE, "192.168.178.53", "Phone", "802.11", 0, True),
]
CLIENT_WLAN = [(fx.TABLET, "192.168.178.52", 74, 144, 6, False), (fx.PHONE, "192.168.178.53", 52, 144, 6, False)]


def client_services() -> dict:
    s = fx.services()
    s[("/upnp/control/lanhostconfigmgm", "GetInfo")] = {"NewDHCPServerEnable": "0", "NewMinAddress": "", "NewMaxAddress": "",
                                                        "NewIPRouters": UPSTREAM, "NewSubnetMask": "255.255.255.0",
                                                        "NewDNSServers": UPSTREAM}
    s[("/upnp/control/wanipconnection1", "GetStatusInfo")] = {"NewConnectionStatus": "Unconfigured", "NewUptime": "0",
                                                              "NewLastConnectionError": "ERROR_NONE"}
    s.update(fx.wlan_services(with_6ghz=False))
    return s


def client_mesh(upstream_link: bool = True) -> dict:
    """The box is the master of its own small mesh (no repeater): LAN 1 is its uplink (to the other router's switch, which
    the box learned over LLDP when ``upstream_link``), the printer on LAN 2, the tablet and the phone on its 2.4 GHz radio."""
    lk = fx._link
    lan1 = fx._iface("i-c-lan1", "LAN:1", "LAN", fx.BOX, [lk("l-up", "LAN", "n-c", "n-sw", "i-c-lan1", "i-sw-5")] if upstream_link else [])
    lan1["is_upstream"] = True
    nodes = [
        fx._node("n-c", "fritz.box", fx.BOX, CLIENT_BOX_IP, "master", True, "FRITZ!Box 7590", fx.FIRMWARE, [
            lan1,
            fx._iface("i-c-lan2", "LAN:2", "LAN", fx.BOX, [lk("l-prn", "LAN", "n-c", "n-printer", "i-c-lan2", "i-printer")]),
            fx._iface("i-c-2g", "AP:2G:0", "WLAN", fx.BOX, [lk("l-tab", "WLAN", "n-c", "n-tablet", "i-c-2g", "i-tablet"),
                                                          lk("l-phn", "WLAN", "n-c", "n-phone", "i-c-2g", "i-phone")])]),
        fx._node("n-printer", "Office printer", fx.PRINTER, "192.168.178.31", ifaces=[fx._iface("i-printer", "LAN:1", "LAN", fx.PRINTER)]),
        fx._node("n-tablet", "Kitchen tablet", fx.TABLET, "192.168.178.52", ifaces=[fx._iface("i-tablet", "STA:2G:0", "WLAN", fx.TABLET)]),
        fx._node("n-phone", "Phone", fx.PHONE, "192.168.178.53", ifaces=[fx._iface("i-phone", "STA:2G:0", "WLAN", fx.PHONE)]),
    ]
    if upstream_link:
        sw = fx._node("n-sw", "switch", SWITCH, "192.168.178.2", ifaces=[fx._iface("i-sw-5", "LAN:5", "LAN", SWITCH)])
        sw.update({"device_class": "NETWORK_SWITCH", "device_name_lldp": "switch", "device_capabilities": ["BRIDGE"]})
        nodes.append(sw)
    return {"schema_version": "1.9", "nodes": nodes}


def client_raw(mesh=True, upstream_link=True, **kw) -> dict:
    raw = {"info": {"model": "FRITZ!Box 7590", "firmware": fx.FIRMWARE, "uptime_s": 864000},
           "lan": {"ip": UPSTREAM, "routers": [UPSTREAM], "mask": "255.255.255.0", "dhcp": False, "first": None, "last": None},
           "lan_mac": fx.BOX, "wans": [{"kind": "ip", "status": "Unconfigured"}, {"kind": "ppp", "status": "Unconfigured"}],
           "hosts": model.parse_hostlist(fx.hostlist_xml(CLIENT_HOSTS)),
           "wlan": {"aps": [model.wlan_ap(1, {"NewSSID": "Home", "NewChannel": "6", "NewEnable": "1"}, {"NewX_AVM-DE_FrequencyBand": "2400",
                                                                                                          "NewX_AVM-DE_APType": "normal"})],
                    "clients": [model.wlan_client(m, ip, sig, rate, ch, 20, g) for m, ip, sig, rate, ch, g in CLIENT_WLAN]}}
    if mesh:
        raw["mesh"] = client_mesh(upstream_link)
    raw.update(kw)
    return raw


@pytest.fixture()
def client_box():
    read._reset_for_tests()
    b = FakeBox()
    b.answers = client_services()
    b.hosts_xml = fx.hostlist_xml(CLIENT_HOSTS)
    b.mesh_json = json.dumps(client_mesh()).encode()
    b.wlan_xml = fx.wlan_list_xml(CLIENT_WLAN)
    yield b
    b.stop()
    read._reset_for_tests()


def reader(box, **kw):
    return read.FritzboxReader(url=kw.pop("url", box.url), username=fx.USER, password=kw.pop("password", fx.PASSWORD), **kw)


# ---------------------------------------------------------------------------- the mode
def test_behind_another_router_the_box_is_an_access_point_without_a_network_or_an_internet_line(client_box):
    ev = asyncio.run(reader(client_box).poll(light=False))
    st = ev[1]["state"]
    neutral.validate(st)
    ctl = st["controller"]
    assert ctl["mode"] == "ip_client" and {"router_elsewhere", "no_wan", "dhcp_off"} <= set(ctl["mode_signals"])
    assert ctl["upstream_ip"] == UPSTREAM
    assert not [n for n in st["networks"] if n["purpose"] == "lan"], "the network belongs to the other router's source"
    assert st["wans"] == [] and not [f for f in st["findings"] if f["kind"] == "wan_down"]
    box = st["equipment"][0]
    assert box["kind"] == "ap" and box["function"] == "ap_phone" and box["mgmt_ip"] == CLIENT_BOX_IP
    assert box["mgmt_ip"] != UPSTREAM, "the first default router is the other router, never the box"


def test_the_old_reading_made_a_second_home_network_and_could_raise_a_wrong_wan_alarm():
    """What the reader did before XF5 with the same replies: a home network with internet and the other router's address as the
    box. Now: neither, also when the internet service says it is disconnected."""
    raw = client_raw(wans=[{"kind": "ip", "status": "Disconnected"}])
    raw["lan"]["dhcp"] = False
    st = model.to_neutral(raw)
    assert st["controller"]["mode"] == "ip_client"
    assert st["networks"] == [] and st["wans"] == [] and not any(f["kind"] == "wan_down" for f in st["findings"])


def test_without_a_mesh_list_the_mode_comes_from_the_router_it_hands_out(client_box):
    client_box.faults[("/upnp/control/hosts", "X_AVM-DE_GetMeshListPath")] = 401
    ev = asyncio.run(reader(client_box).poll(light=False))
    st = ev[1]["state"]
    assert st["controller"]["mode"] == "ip_client" and st["controller"]["mesh"] is False
    by = {d["name"]: d for d in st["devices"]}
    box_id = st["equipment"][0]["id"]
    assert by["Kitchen tablet"]["parent"] == box_id and by["Kitchen tablet"]["wired"] is False
    assert by["Office printer"]["parent"] == box_id and by["Office printer"]["port"] == "2"
    assert by["NAS"]["parent"] is None and by["NAS"]["seen_only"] is True, "seen through the uplink port: only visible here"
    assert by["Main router"]["parent"] is None and by["Main router"]["seen_only"] is True
    assert st["controller"]["seen_only"] == 2


@pytest.mark.parametrize("signals,mode", [
    ({"dhcp": False, "wans": "Unconfigured", "routers": [fx.BOX_IP]}, "ip_client"),     # no internet line and no DHCP
    ({"dhcp": True, "wans": "Unconfigured", "routers": [fx.BOX_IP]}, "router"),         # one signal alone is not enough
    ({"dhcp": False, "wans": "Connected", "routers": [fx.BOX_IP]}, "router"),
    ({"dhcp": True, "wans": "Connected", "routers": ["192.168.178.254"]}, "ip_client"),  # the router it hands out is another one
])
def test_the_mode_needs_the_router_elsewhere_or_two_signals(signals, mode):
    raw = raw_of(mesh=None)
    raw["lan"].update(dhcp=signals["dhcp"], routers=signals["routers"], ip=signals["routers"][0])
    raw["wans"] = [{"kind": "ip", "status": signals["wans"]}]
    raw["addr"] = fx.BOX_IP
    assert model.to_neutral(raw)["controller"]["mode"] == mode


def test_the_internet_line_naming_another_router_is_a_signal_of_its_own():
    """The line properties (XF4) say ``IP-Client`` as the kind of access: the box reaches the internet through another router."""
    raw = raw_of(mesh=None)
    raw["addr"] = fx.BOX_IP
    raw["internet"] = {"link": {"access": "ip_client"}}
    st = model.to_neutral(raw)
    assert st["controller"]["mode"] == "ip_client" and "access_ip_client" in st["controller"]["mode_signals"]
    assert not [n for n in st["networks"] if n["purpose"] == "lan"] and st["wans"] == []
    raw["internet"] = {"link": {"access": "dsl"}}
    assert model.to_neutral(raw)["controller"]["mode"] == "router"


def test_only_the_line_read_still_tells_the_mode():
    raw = raw_of()
    for k in ("lan", "wans", "lan_mac"):
        raw.pop(k)
    raw["denied"] = ["lan", "wan"]
    raw["internet"] = {"link": {"access": "dsl"}}
    assert model.to_neutral(raw)["controller"]["mode"] == "router"


def test_the_box_as_router_stays_what_it_was():
    st = model.to_neutral(raw_of())
    assert st["controller"]["mode"] == "router" and st["controller"]["mode_signals"] == []
    assert st["equipment"][0]["kind"] == "router" and st["equipment"][0]["function"] == "router"
    assert [n["purpose"] for n in st["networks"]] == ["lan"] and len(st["wans"]) == 1


def test_an_account_that_reads_neither_lan_nor_internet_leaves_the_mode_unknown():
    raw = raw_of()
    for k in ("lan", "wans", "lan_mac"):
        raw.pop(k)
    raw["denied"] = ["lan", "wan"]
    st = model.to_neutral(raw)
    assert st["controller"]["mode"] == "unknown" and st["equipment"][0]["kind"] == "router"


def test_hosts_on_the_other_routers_side_never_hang_below_the_box():
    st = model.to_neutral(client_raw())
    by = {d["name"]: d for d in st["devices"]}
    box_id = st["equipment"][0]["id"]
    assert {by[n]["parent"] for n in ("Kitchen tablet", "Phone", "Office printer")} == {box_id}
    assert by["Kitchen tablet"]["band"] == "2.4ghz" and by["Office printer"]["port"] == "2"
    assert by["NAS"]["parent"] is None and by["NAS"]["network"] is None
    assert SWITCH not in json.dumps(st).lower() and not [e for e in st["equipment"] if e["kind"] == "switch"], \
        "the other router's switch is not equipment of the box"
    up = [p for p in st["ports"] if p["device"] == box_id and p["idx"] == 1]
    assert up and up[0]["is_uplink"] is True


# ---------------------------------------------------------------------------- merged with a controller source
def inventory():
    return [{"id": "gw", "ip": UPSTREAM, "mac": ROUTER, "kind": "router", "title": "Main router", "is_gateway": True},
            {"id": "sw", "ip": "192.168.178.2", "mac": SWITCH, "kind": "switch", "title": "Switch"},
            {"id": "box", "ip": CLIENT_BOX_IP, "mac": fx.BOX, "kind": "router", "title": "Box"},
            {"id": "tab", "ip": "192.168.178.52", "mac": fx.TABLET, "kind": "other", "title": "Tablet"},
            {"id": "phn", "ip": "192.168.178.53", "mac": fx.PHONE, "kind": "other", "title": "Phone"},
            {"id": "prn", "ip": "192.168.178.31", "mac": fx.PRINTER, "kind": "other", "title": "Printer"},
            {"id": "nas", "ip": "192.168.178.20", "mac": fx.NAS, "kind": "other", "title": "NAS"}]


def controller_event(t):
    """A controller of the other router's side: its switch on the router, the box on port 5 - and everything behind the box
    as wired clients of that port (that is all a switch sees of them), the NAS on port 3."""
    clients = [{"mac": m, "medium": "wired", "parent_mac": SWITCH, "port": "5"} for m in (fx.BOX, fx.TABLET, fx.PHONE, fx.PRINTER)]
    clients.append({"mac": fx.NAS, "medium": "wired", "parent_mac": SWITCH, "port": "3"})
    return {"type": "topology", "source": "controller", "t": t,
            "devices": [{"mac": SWITCH, "ip": "192.168.178.2", "role": "switch", "uplink": {"mac": ROUTER, "port": "1", "medium": "wired"}}],
            "clients": clients}


@pytest.mark.parametrize("box_newer", [True, False])
@pytest.mark.parametrize("mesh", [True, False])
def test_with_a_controller_the_box_hangs_on_its_switch_port_and_its_clients_below_it(box_newer, mesh):
    now = time.time()
    t_box, t_ctl = (now, now - 30) if box_newer else (now - 30, now)
    obs = {"int:1": {"integ": 1, "ev": controller_event(t_ctl)},
           "int:2": {"integ": 2, "ev": model.topology_event(client_raw(mesh=mesh), t_box)}}
    topo = topology.resolve(inventory(), observations=obs, now=now)
    links = topo["links"]
    assert links["box"]["parent"] == "sw" and links["box"]["port"] == "5", "the controller decides the box's port"
    assert links["tab"]["parent"] == "box" and links["tab"]["medium"] == "radio" and links["tab"]["band"] == "2.4ghz"
    assert links["phn"]["parent"] == "box" and links["prn"]["parent"] == "box"
    assert links["nas"]["parent"] == "sw" and links["nas"]["port"] == "3"
    assert "gw" not in links, "the other router stays the root: the box is never taken for the gateway"
    assert not any(n.startswith("ctl:") for n in topo["nodes"]), "no second device for the box or its switch"


def test_without_a_controller_the_box_hangs_below_the_other_router():
    now = time.time()
    obs = {"int:2": {"integ": 2, "ev": model.topology_event(client_raw(mesh=False), now)}}
    links = topology.resolve(inventory(), observations=obs, now=now)["links"]
    assert links["box"]["parent"] == "gw" and links["box"]["own_port"] == "1"
    assert links["tab"]["parent"] == "box" and "nas" not in links


def test_the_box_behind_another_router_is_reported_as_an_access_point():
    ev = model.topology_event(client_raw(), time.time())
    box = next(d for d in ev["devices"] if d["mac"] == fx.BOX.lower())
    assert box["role"] == "ap" and box["ip"] == CLIENT_BOX_IP
    assert box["uplink"]["weak"] is True and box["uplink"]["mac"] == SWITCH.lower() and box["uplink"]["port"] == "5"
    assert {c["mac"] for c in ev["clients"]} == {fx.TABLET.lower(), fx.PHONE.lower(), fx.PRINTER.lower()}


def test_a_guess_of_a_router_without_mesh_data_gives_way_to_a_controller():
    now = time.time()
    raw = raw_of(mesh=None)
    ev = model.topology_event(raw, now)
    assert all(c.get("weak") is True for c in ev["clients"])
    ctl = {"type": "topology", "source": "controller", "t": now - 60, "devices": [{"mac": SWITCH, "role": "switch"}],
           "clients": [{"mac": fx.NAS, "medium": "wired", "parent_mac": SWITCH, "port": "7"}]}
    inv = [{"id": "box", "ip": fx.BOX_IP, "mac": fx.BOX, "kind": "router", "title": "Box", "is_gateway": True},
           {"id": "sw", "mac": SWITCH, "kind": "switch", "title": "Switch"},
           {"id": "nas", "ip": "192.168.178.20", "mac": fx.NAS, "kind": "other", "title": "NAS"}]
    links = topology.resolve(inv, observations={"int:1": {"integ": 1, "ev": ctl}, "int:2": {"integ": 2, "ev": ev}}, now=now)["links"]
    assert links["nas"]["parent"] == "sw" and links["nas"]["port"] == "7"


# ---------------------------------------------------------------------------- several connections
def repeater_raw() -> dict:
    """The repeater of the sample mesh with a TR-064 interface of its own: the same mesh list, its own LAN address, no
    internet line, no DHCP, the box as default router."""
    return {"info": {"model": "FRITZ!Repeater 6000", "firmware": "7.57", "uptime_s": 1000},
            "lan": {"ip": fx.BOX_IP, "routers": [fx.BOX_IP], "mask": "255.255.255.0", "dhcp": False},
            "lan_mac": fx.REPEATER, "addr": "192.168.178.2", "wans": [],
            "hosts": model.parse_hostlist(fx.hostlist_xml()), "mesh": fx.mesh_doc()}


def test_a_repeater_with_an_interface_of_its_own_is_the_box_of_its_connection():
    st = model.to_neutral(repeater_raw())
    ctl = st["controller"]
    assert ctl["mode"] == "ip_client" and ctl["mesh_role"] == "slave" and "mesh_repeater" in ctl["mode_signals"]
    box = st["equipment"][0]
    assert box["name"] == "FRITZ!Repeater 6000" and box["kind"] == "ap" and box["mgmt_ip"] == "192.168.178.2"
    master = next(e for e in st["equipment"] if e["function"] == "mesh_master")
    assert box["uplink"]["device"] == master["id"]
    phone = next(d for d in st["devices"] if d["name"] == "Phone")
    assert phone["parent"] == box["id"]


def ids(state, area):
    return [x["id"] for x in state[area]]


def test_two_connections_of_one_mesh_show_no_device_twice_and_the_master_leads():
    master, rep = model.to_neutral(raw_of()), model.to_neutral(repeater_raw())
    out = model.lead([{"key": "int:2", "name": "Repeater", "state": rep}, {"key": "int:1", "name": "Box", "state": master}])
    rep2, master2 = out
    assert master2 is master, "the leading connection stays unchanged"
    assert rep2["controller"]["led_by"] == "Box"
    for area in ("equipment", "devices", "ports", "networks", "ssids"):
        assert not set(ids(rep2, area)) & set(ids(master2, area)), area
    assert not set(ids(rep2, "devices")) & set(ids(master2, "equipment"))
    neutral.validate(rep2)


def test_a_box_behind_a_router_box_keeps_its_own_clients_and_the_guess_gives_way():
    """Two boxes, one behind the other, not in one mesh: the router box (no mesh data) hangs every host on itself as a guess; the
    box behind it knows its own wireless clients - they stay with it, and the router box no longer lists them."""
    front = model.to_neutral(raw_of(mesh=None, lan_mac=ROUTER, hosts=CLIENT_HOSTS[1:] + [(fx.BOX, CLIENT_BOX_IP, "Box", "Ethernet", 1, True)],
                                    lan={"ip": UPSTREAM, "mask": "255.255.255.0", "dhcp": True}, addr=UPSTREAM))
    behind = model.to_neutral(client_raw(mesh=False))
    out = model.lead([{"key": "int:1", "name": "Front box", "state": front}, {"key": "int:2", "name": "Box behind", "state": behind}])
    front2, behind2 = out
    assert behind2["controller"]["led_by"] == "Front box" and "led_by" not in front2["controller"]
    tab = model.oid("c", fx.TABLET.lower())
    assert tab in ids(behind2, "devices") and tab not in ids(front2, "devices")
    assert not set(ids(front2, "devices")) & set(ids(behind2, "devices"))


def test_connections_that_share_nothing_stay_as_they_are():
    a = model.to_neutral(raw_of())
    other = raw_of(mesh=None, lan_mac=fx.mac(0x90), hosts=[(fx.mac(0x91), "192.168.178.9", "Other", "Ethernet", 1, True)])
    b = model.to_neutral(other)
    out = model.lead([{"key": "int:1", "name": "A", "state": a}, {"key": "int:2", "name": "B", "state": b}])
    assert out[0] is a and out[1] is b


def test_the_core_shows_every_device_once_across_two_connections(tmp_path, monkeypatch):
    from lanloom import config as config_mod
    from lanloom import core
    from lanloom.store import Store
    monkeypatch.setenv("LANLOOM_DATA", str(tmp_path))
    store = Store(":memory:")
    c = core.Core(config_mod.load(), store, None)
    for i, name in ((1, "Box"), (2, "Repeater")):
        store.execute("INSERT INTO integrations(id, kind, name, config, enabled, created) VALUES(?,?,?,?,1,?)",
                      (i, "fritzbox", name, "{}", time.time()))
    r = read.FritzboxReader(url="http://192.0.2.1", username=fx.USER, password=fx.PASSWORD)
    c.on_event("int:1", 1, r.config_event(raw_of()))
    c.on_event("int:2", 2, r.config_event(repeater_raw()))
    live = c.live_configs()
    seen = [d["id"] for e in live for d in e["state"]["devices"]] + [x["id"] for e in live for x in e["state"]["equipment"]]
    assert len(seen) == len(set(seen)), "no device twice"
    assert live[1]["state"]["controller"]["led_by"] == "Box"
    assert c.live_configs()[1]["state"] is live[1]["state"], "remembered while the readings stay the same"


# ---------------------------------------------------------------------------- link-local address, the connection test
@pytest.mark.parametrize("url", ["http://169.254.1.1", "https://169.254.1.1:49443", "http://169.254.7.9"])
def test_the_shared_link_local_address_is_refused(url):
    with pytest.raises(SourceError) as e:
        read.FritzboxReader(url=url, username=fx.USER, password=fx.PASSWORD)
    assert e.value.key == "source.family.link_local"


def test_a_link_local_address_is_never_taken_as_anyones_address():
    raw = client_raw()
    raw["lan"]["routers"] = ["169.254.1.1"]
    raw["lan"]["ip"] = "169.254.1.1"
    for n in raw["mesh"]["nodes"]:
        if n["uid"] == "n-c":
            n["ip_address"] = "169.254.1.1"
    raw["addr"] = CLIENT_BOX_IP
    st = model.to_neutral(raw)
    assert "169.254.1.1" not in json.dumps(st)
    assert st["equipment"][0]["mgmt_ip"] == CLIENT_BOX_IP


def test_the_connection_test_says_the_mode_in_plain_words(client_box):
    ok, key, details = asyncio.run(reader(client_box).test())
    assert ok and details["operating_mode"] == "ip_client" and details["upstream"] == UPSTREAM


def test_the_allow_list_stays_get_actions_only():
    for (_, _), actions in read.CALLS.items():
        assert all(a.startswith(("Get", "X_AVM-DE_Get")) for a in actions)
    for svc, table in read.ARG_CALLS.items():
        assert all(a.startswith(("Get", "X_AVM-DE_Get")) for a in table)


# ---------------------------------------------------------------------------- night report, demo
def test_the_night_report_says_once_when_the_box_changed_how_it_runs():
    from lanloom.integrations.fritzbox import report
    before, now = model.to_neutral(raw_of()), model.to_neutral(client_raw())
    sec = report.night_section(before, now, 1_800_000_000.0, "Box")
    assert "night.home.now_ip_client" in [i["key"] for i in sec["items"]]
    back = report.night_section(now, before, 1_800_000_000.0, "Box")
    assert "night.home.now_router" in [i["key"] for i in back["items"]]
    calm = report.night_section(now, now, 1_800_000_000.0, "Box")
    assert not [i for i in calm["items"] if i["key"].startswith("night.home.now_")]


def test_the_demo_has_a_box_behind_its_router_without_product_names():
    from lanloom import demo, demo_live
    st = demo_live.home_client_sample(demo._demo_home())
    neutral.validate(st)
    assert st["controller"]["mode"] == "ip_client" and st["controller"]["upstream_ip"] == "192.168.50.1"
    assert st["networks"] == [] and st["wans"] == [] and st["equipment"][0]["function"] == "ap_phone"
    assert "fritz" not in json.dumps(st).lower()
    assert {d["name"] for d in st["devices"] if d.get("seen_only")} == {"Router", "Storage"}


def test_every_new_text_is_there_in_every_language():
    from pathlib import Path
    keys = ["source.family.link_local", "source.family.mode.router", "source.family.mode.ip_client", "source.family.mode.unknown",
            "integ.detail.operating_mode", "integ.detail.upstream", "fw.eq.mode_ip_client", "fw.eq.mode_ip_client_noip",
            "fw.eq.led_by", "fw.eq.seen_only", "night.home.now_ip_client", "night.home.now_router"]
    root = Path(__file__).resolve().parents[3] / "lanloom" / "i18n"
    for lang in ("en", "de", "fr", "es", "it", "nl"):
        texts = json.loads((root / ("%s.json" % lang)).read_text(encoding="utf-8"))
        assert all(texts.get(k) for k in keys), lang
