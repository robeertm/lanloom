"""What the mesh list tells beyond the tree (XF2): link rates, wireless power as signal, LAN ports of the box and the mesh
devices, switches the box learned over LLDP (no duplicates next to an SNMP reading of the same chassis), radio cells, firmware
offers, every schema version. Field names, units and directions: the vendor's mesh schema v8.7 (see ``fixtures``)."""
import time

import pytest

from lanloom import portfront, topology
from lanloom.firewall import neutral
from lanloom.integrations.fritzbox import model, report

from . import fixtures as fx
from .test_model import raw_of

NOW = 1_800_000_000.0


def raw87(updates=(), ui=None, **kw):
    mesh = fx.mesh_doc_v87(**kw)
    raw = raw_of(mesh=mesh)
    raw["hosts"] = model.parse_hostlist(fx.hostlist_xml_v87(updates))
    if ui is not None:
        raw["ui"] = ui
    return raw


def eq_by_name(st):
    return {e["name"]: e for e in st["equipment"]}


# ---------------------------------------------------------------------------- the readers of single fields
def test_unknown_stays_unknown_never_zero():
    assert model.kbps(0) is None and model.kbps(None) is None and model.kbps("x") is None and model.kbps(-5) is None
    assert model.kbps(866000) == 866000 and model.kbps("1000000") == 1000000 and model.kbps(10 ** 12) is None
    assert model.percent(255) is None and model.percent(None) is None and model.percent(41) == 41 and model.percent(0) == 0
    assert model.rcpi_dbm(255) is None and model.rcpi_dbm(None) is None and model.rcpi_dbm(0) is None, "RCPI 0 = -110 dBm: not a reading"
    assert model.rcpi_dbm(88) == -66 and model.rcpi_dbm(100) == -60 and model.rcpi_dbm(221) is None
    assert model.rcpi_dbm(-62) == -62, "a firmware that already gives dBm"
    assert model.width_mhz("80 MHz") == 80 and model.width_mhz("80+80 MHz") == 160 and model.width_mhz("INVALID") is None and model.width_mhz(None) is None
    assert model.rsni_db(255) is None and model.rsni_db(80) == 30.0


# ---------------------------------------------------------------------------- link rates and signal on the tree
@pytest.mark.parametrize("swap", [False, True])
def test_link_rates_are_oriented_from_the_box_whatever_order_the_ends_come_in(swap):
    g = model.mesh_graph(fx.mesh_doc_v87(swap=swap))
    box = g["root"]
    up = {uid: p for uid, p in g["parent"].items()}
    rep = up["n-rep"]["facts"]
    assert up["n-rep"]["node"] == box
    assert (rep["down"], rep["up"], rep["max_down"], rep["max_up"]) == (866000, 700000, 1200000, 1200000), "tx of node 1 = toward the repeater"
    assert rep["signal"] == -61 and rep["snr"] == 30.0, "the box's own reading of its repeater (RCPI measured at the parent)"
    tab = up["n-tab"]["facts"]
    assert (tab["down"], tab["up"], tab["signal"]) == (130000, 86000, -58)


def test_the_signal_of_a_wireless_client_is_the_readings_of_the_access_point():
    ev = model.topology_event(raw87(), NOW)
    cl = {c["name"]: c for c in ev["clients"]}
    assert cl["Kitchen tablet"]["signal"] == -58 and cl["Phone"]["signal"] == -83
    assert cl["Phone"]["parent_mac"] == fx.REPEATER.lower() and cl["Phone"]["link_kbps"]["down_kbps"] == 65000
    assert "signal" not in cl["NAS"] and "signal" not in cl["Media player"], "a cable has no radio signal"


def test_an_unknown_signal_is_left_out_not_made_zero():
    ev = model.topology_event(raw87(unknown_signal=True), NOW)
    cl = {c["name"]: c for c in ev["clients"]}
    assert "signal" not in cl["Phone"] and "signal" not in cl["Kitchen tablet"]
    assert cl["Phone"]["link_kbps"], "the rate is still there"


def test_the_clients_reading_stands_in_when_the_access_point_gave_none():
    mesh = fx.mesh_doc_v87()
    lk = next(l for n in mesh["nodes"] for i in n["node_interfaces"] for l in i["node_links"] if l["uid"] == "l-phone")
    lk["rx_rcpi"] = 255                                  # measured at node 1 (the repeater): unknown; node 2 (the phone) gave -70
    g = model.mesh_graph(mesh)
    assert g["parent"]["n-phone"]["facts"]["signal"] == -70


def test_a_weak_phone_on_the_repeater_is_stuck_in_the_signal_view():
    ev = model.topology_event(raw87(), NOW)
    roam = portfront.RoamWatch()
    wireless = [{"id": c["mac"], "ap": c["parent_mac"], "band": c.get("band"), "signal": c.get("signal"), "name": c["name"]}
                for c in ev["clients"] if c["medium"] == "radio"]
    roam.feed(wireless, NOW)
    roam.feed(wireless, NOW + 700)                      # still there ten minutes later
    view = roam.signal_view(fx.REPEATER.lower(), True, NOW + 700)
    assert [s["name"] for s in view["stuck"]] == ["Phone"] and view["stuck"][0]["signal"] == -83


# ---------------------------------------------------------------------------- the topology edge carries the rate
def test_the_resolved_link_carries_the_line_rate_and_the_signature_ignores_it():
    devices = [{"id": "gw", "ip": "192.168.178.1", "mac": fx.BOX.lower(), "kind": "router", "title": "gw", "hostnames": [], "is_gateway": True,
                "aliases": [], "merged_into": None},
               {"id": "rep", "ip": "192.168.178.2", "mac": fx.REPEATER.lower(), "kind": "ap", "title": "rep", "hostnames": [], "is_gateway": False,
                "aliases": [], "merged_into": None}]
    ev = model.topology_event(raw87(), time.time())
    obs = {"int:1": {"integ": 1, "ev": ev}}
    t = topology.resolve(devices, {}, obs, time.time())
    link = t["links"]["rep"]
    assert link["parent"] == "gw" and link["medium"] == "radio"
    assert link["rate"] == {"down_kbps": 866000, "up_kbps": 700000, "max_down_kbps": 1200000, "max_up_kbps": 1200000}
    again = topology.resolve(devices, {}, {"int:1": {"integ": 1, "ev": dict(ev, devices=[dict(d, uplink=dict(d["uplink"], link_kbps={"down_kbps": 1})
                                                                                        if d.get("uplink") else None) for d in ev["devices"]])}},
                             time.time())
    assert again["signature"] == t["signature"], "a changed rate must not make the views rebuild"
    junk = topology.clean_rate({"down_kbps": 0, "up_kbps": -1, "max_down_kbps": 10 ** 12, "max_up_kbps": "x"})
    assert junk is None and topology.clean_rate({"down_kbps": 5.0}) == {"down_kbps": 5}


# ---------------------------------------------------------------------------- LAN ports
def test_ports_of_the_box_and_the_mesh_devices():
    st = model.to_neutral(raw87())
    neutral.validate(st)
    eq = eq_by_name(st)
    box = eq["FRITZ!Box 7590"]["id"]
    ports = {(p["device"], p["idx"]): p for p in st["ports"]}
    assert ports[(box, 1)]["link"] is True and ports[(box, 1)]["speed"] == 1000 and ports[(box, 1)]["lldp_neighbor"] == eq["Sample switch"]["id"]
    assert ports[(box, 2)]["speed"] == 100 and ports[(box, 2)]["is_uplink"] is False
    assert ports[(box, 3)]["link"] is False and ports[(box, 3)]["speed"] is None, "link_detected false: down, no speed"
    assert ports[(box, 4)]["link"] is None and ports[(box, 4)]["speed"] is None, "link_detected null: not reported, not down"
    sw = eq["Sample switch"]["id"]
    assert ports[(sw, 1)]["is_uplink"] is True and ports[(sw, 2)]["speed"] == 1000
    assert all(p["blocked"] is False for p in st["ports"])
    assert all(len(p["id"]) < 20 and ":" not in p["id"] for p in st["ports"]), "opaque ids, never a hardware address"


def test_a_blocked_port_is_a_finding_and_the_faceplate_marks_it():
    st = model.to_neutral(raw87(blocked=True))
    f = [x for x in st["findings"] if x["kind"] == "loop_blocked"]
    assert len(f) == 1 and f[0]["level"] == "warn" and f[0]["params"] == {"device": "Repeater upstairs", "port": 1}
    fronts = portfront.fronts(st, portfront.PortWatch(), portfront.RoamWatch(), NOW)
    rep = next(x for x in fronts if x["name"] == "Repeater upstairs")
    row = rep["ports"][0]
    assert row["blocked"] is True and row["level"] == "warn" and rep["level"] == "warn"


def test_the_faceplate_of_the_box_shows_links_speed_and_radio_cells():
    st = model.to_neutral(raw87())
    fronts = portfront.fronts(st, portfront.PortWatch(), portfront.RoamWatch(), NOW)
    box = next(x for x in fronts if x["kind"] == "router")
    assert [(p["idx"], p["link"], p["speed"]) for p in box["ports"]] == [(1, True, 1000), (2, True, 100), (3, False, None), (4, None, None)]
    assert box["ports"][0]["neighbor"] == "Sample switch"


# ---------------------------------------------------------------------------- switches learned over LLDP
def test_an_lldp_switch_is_equipment_of_kind_switch_with_its_clients_behind_it():
    st = model.to_neutral(raw87())
    eq = eq_by_name(st)
    sw = eq["Sample switch"]
    assert sw["kind"] == "switch" and sw["radios"] == [] and sw["uplink"]["device"] == eq["FRITZ!Box 7590"]["id"] and sw["uplink"]["port"] == 1
    assert sw["uplink"]["rate_down"] == 1000000
    media = next(d for d in st["devices"] if d["name"] == "Media player")
    assert media["parent"] == sw["id"] and media["port"] == "2" and media["wired"] is True
    assert "Sample switch" not in {d["name"] for d in st["devices"]}, "the switch is equipment, not an end device"
    assert len(st["equipment"]) == 3


def test_a_node_that_only_speaks_lldp_is_not_taken_for_a_switch():
    st = model.to_neutral(raw87(switch_class="COMPUTER"))
    sw = [e for e in st["equipment"] if e["name"] == "Sample switch"]
    assert sw and sw[0]["kind"] == "switch", "the bridge capability over LLDP is proof enough"
    mesh = fx.mesh_doc_v87(switch_class="COMPUTER")
    node = next(n for n in mesh["nodes"] if n["uid"] == "n-sw")
    node["device_capabilities"] = ["STATION_ONLY"]
    raw = raw87()
    raw["mesh"] = mesh
    st = model.to_neutral(raw)
    assert "Sample switch" not in {e["name"] for e in st["equipment"]}
    assert "Sample switch" in {d["name"] for d in st["devices"]}, "an ordinary device"


def test_the_switch_is_one_node_when_an_snmp_reading_knows_it_by_its_chassis_id():
    ev = model.topology_event(raw87(), NOW)
    sw = next(d for d in ev["devices"] if d["name"] == "Sample switch")
    assert sw["mac"] == fx.SWITCH_CHASSIS.lower() and sw["role"] == "switch" and fx.SWITCH.lower() in sw["macs"]
    assert fx.SWITCH.lower() not in {c["mac"] for c in ev["clients"]}, "no second entry for the same device from the host list"
    media = next(c for c in ev["clients"] if c["name"] == "Media player")
    assert media["parent_mac"] == fx.SWITCH_CHASSIS.lower() and media["port"] == "2"
    # inventory: the switch is known by its base address; an SNMP reading of the box lists it by the chassis id over LLDP
    devices = [{"id": "gw", "ip": "192.168.178.1", "mac": fx.BOX.lower(), "kind": "router", "title": "gw", "hostnames": [], "is_gateway": True,
                "aliases": [], "merged_into": None},
               {"id": "sw", "ip": "192.168.178.3", "mac": fx.SWITCH.lower(), "kind": "switch", "title": "sw", "hostnames": [], "is_gateway": False,
                "aliases": [], "merged_into": None},
               {"id": "media", "ip": "192.168.178.40", "mac": fx.MEDIA.lower(), "kind": "unknown", "title": "media", "hostnames": [],
                "is_gateway": False, "aliases": [], "merged_into": None}]
    snmp = {"type": "topology", "source": "snmp", "host": "192.168.178.1", "t": NOW,
            "agent": {"ip": "192.168.178.1", "mac": fx.BOX.lower(), "name": "agent"}, "fdb": [],
            "lldp": [{"local_port": "lan1", "local_port_num": None, "chassis_mac": fx.SWITCH_CHASSIS.lower(), "chassis_ip": None,
                      "chassis_text": None, "port_id": "1", "port_mac": None, "port_desc": None, "sys_name": "sample-switch", "caps": ["bridge"],
                      "mgmt_ip": None}]}
    t = topology.resolve(devices, {}, {"int:1": {"integ": 1, "ev": ev}, "int:2": {"integ": 2, "ev": snmp}}, NOW)
    assert not [n for n in t["nodes"].values() if n["mac"] in (fx.SWITCH.lower(), fx.SWITCH_CHASSIS.lower())], \
        "no second node for the switch: the controller reading and the LLDP reading found the same device"
    assert t["links"]["sw"]["parent"] == "gw" and t["links"]["media"]["parent"] == "sw" and t["links"]["media"]["port"] == "2"


def test_without_a_chassis_id_the_switch_is_known_by_its_base_address():
    st = model.to_neutral(raw87(with_switch_chassis=False))
    assert [e["name"] for e in st["equipment"] if e["kind"] == "switch"] == ["Sample switch"]
    ev = model.topology_event(raw87(with_switch_chassis=False), NOW)
    assert next(d for d in ev["devices"] if d["name"] == "Sample switch")["mac"] == fx.SWITCH.lower()


# ---------------------------------------------------------------------------- radio cells
def test_radio_cells_of_the_box_and_the_repeater():
    st = model.to_neutral(raw87())
    eq = eq_by_name(st)
    box = {r["band"]: r for r in eq["FRITZ!Box 7590"]["radios"]}
    assert set(box) == {"5ghz", "2.4ghz"}, "the guest network is no radio cell"
    # the repeater on the 5 GHz cell is a mesh device, not a client
    assert box["5ghz"] == {"band": "5ghz", "channel": 100, "clients": 0, "ssid": "Home", "width": 80, "util": 18, "noise": -92}
    assert box["2.4ghz"]["channel"] == 6 and box["2.4ghz"]["width"] == 20 and box["2.4ghz"]["util"] == 41 and box["2.4ghz"]["noise"] == -88
    assert box["2.4ghz"]["clients"] == 1
    rep = {r["band"]: r for r in eq["Repeater upstairs"]["radios"]}
    assert set(rep) == {"2.4ghz"} and rep["2.4ghz"]["clients"] == 1 and rep["2.4ghz"]["noise"] is None, "anpi 255 = unknown"


def test_the_radio_view_carries_the_cell_details():
    st = model.to_neutral(raw87())
    fronts = portfront.fronts(st, portfront.PortWatch(), portfront.RoamWatch(), NOW)
    box = next(x for x in fronts if x["kind"] == "router")
    five = next(r for r in box["radios"] if r["band"] == "5ghz")
    assert (five["ssid"], five["channel"], five["width"], five["util"], five["noise"]) == ("Home", 100, 80, 18, -92)


# ---------------------------------------------------------------------------- firmware offers
def test_firmware_offers_of_the_box_and_a_repeater_reach_the_findings_and_the_report():
    st = model.to_neutral(raw87(updates=[fx.REPEATER], ui={"update": True, "version": "7.58"}))
    eq = eq_by_name(st)
    assert eq["FRITZ!Box 7590"]["update_available"] is True and eq["FRITZ!Box 7590"]["update_version"] == "7.58"
    assert eq["Repeater upstairs"]["update_available"] is True and eq["Repeater upstairs"]["update_version"] is None
    assert eq["Sample switch"]["update_available"] is False, "the host list says: nothing offered"
    kinds = sorted(f["params"]["device"] for f in st["findings"] if f["kind"] == "update_available")
    assert kinds == ["FRITZ!Box 7590", "Repeater upstairs"]
    sec = report.night_section(None, st, NOW, "Home")
    keys = [i["key"] for i in sec["items"]]
    assert keys.count("fwr.finding.update_available") == 2 and sec["summary"] == "night.home.summary_calm", "a note, not an alarm"


def test_no_offer_no_finding():
    st = model.to_neutral(raw87(ui={"update": False, "version": None}))
    assert not [f for f in st["findings"] if f["kind"] == "update_available"]
    assert eq_by_name(st)["FRITZ!Box 7590"]["update_available"] is False


# ---------------------------------------------------------------------------- every schema version
def test_an_old_schema_gives_the_tree_and_unknown_for_the_rest():
    raw = raw_of(mesh=fx.mesh_doc_v10())
    st = model.to_neutral(raw)
    neutral.validate(st)
    assert st["controller"]["mesh_schema"] == "1.0" and st["controller"]["mesh"] is True
    eq = eq_by_name(st)
    assert eq["Repeater upstairs"]["uplink"] == {"device": eq["FRITZ!Box 7590"]["id"], "port": None, "medium": "radio"}, "no rate keys, not zero"
    assert eq["FRITZ!Box 7590"]["radios"] == [] or all(r["util"] is None and r["width"] is None for r in eq["FRITZ!Box 7590"]["radios"])
    ev = model.topology_event(raw, NOW)
    assert all("signal" not in c and "link_kbps" not in c for c in ev["clients"])
    assert all("link_kbps" not in (d["uplink"] or {}) for d in ev["devices"])
    assert [p["idx"] for p in st["ports"] if p["device"] == eq["FRITZ!Box 7590"]["id"]] == [2], "the one LAN interface it lists"
    assert all(p["link"] is True for p in st["ports"] if p["device"] == eq["FRITZ!Box 7590"]["id"]), "a cable on it: up"
    assert all(p["speed"] is None for p in st["ports"])


def test_the_schema_version_is_carried_and_a_broken_document_does_not_raise():
    assert model.to_neutral(raw87())["controller"]["mesh_schema"] == "8.7"
    for junk in ({"nodes": "x"}, {"nodes": [None, 5, {"uid": 3}]}, {"schema_version": 8.7, "nodes": [{"uid": "a", "node_interfaces": "no"}]},
                 {"nodes": [{"uid": "a", "mesh_role": "master", "node_interfaces": [{"uid": "i", "type": "LAN", "node_links": [None, {"uid": "l"}]}]}]}):
        neutral.validate(model.to_neutral(raw_of(mesh=junk)))
        model.topology_event(raw_of(mesh=junk), NOW)


# ---------------------------------------------------------------------------- budget (B4: 250 hosts, 12 mesh nodes)
def test_a_large_home_is_read_within_the_budget():
    nodes = []
    hosts = []
    iface = lambda uid, name, typ, m, links=(): {"uid": uid, "name": name, "type": typ, "mac_address": m, "node_links": list(links)}
    box = "02:4c:4c:01:00:01"
    box_links = []
    for r in range(11):
        m = "02:4c:4c:01:01:%02x" % r
        box_links.append(fx.v87_link("lr%d" % r, "WLAN", "n-box", "n-r%d" % r, "b-5g", "r%d-s" % r, rcpi_1=rcpi_ok(r)))
        nodes.append(fx.v87_node("n-r%d" % r, "Repeater %d" % r, m, "192.168.1.%d" % (2 + r), "slave", "R", "154.07.57", [
            fx.v87_wlan("r%d-s" % r, "STA:5G:0", m, opmode="STATION"),
            fx.v87_wlan("r%d-2g" % r, "AP:2G:0", m, [fx.v87_link("lc%d_%d" % (r, c), "WLAN", "n-r%d" % r, "n-c%d" % (r * 25 + c), "r%d-2g" % r, "c%d-i" % (r * 25 + c),
                                                                    rcpi_1=rcpi_ok(c)) for c in range(20)])]))
        for c in range(20):
            i = r * 25 + c
            cm = "02:4c:4c:01:02:%02x" % i if i < 256 else "02:4c:4c:01:03:%02x" % (i - 256)
            nodes.append(fx.v87_node("n-c%d" % i, "Client %d" % i, cm, "192.168.1.%d" % (60 + i % 190), ifaces=[fx.v87_wlan("c%d-i" % i, "STA:2G:0", cm, opmode="STATION")]))
            hosts.append((cm, "192.168.1.%d" % (60 + i % 190), "Client %d" % i, "802.11", 0, True))
    nodes.insert(0, fx.v87_node("n-box", "box", box, "192.168.1.1", "master", "Box", "154.07.57", [
        fx.v87_wlan("b-5g", "AP:5G:0", box, box_links)] + [fx.v87_lan("b-l%d" % k, "LAN:%d" % k, box) for k in range(1, 5)]))
    hosts = hosts[:250]
    raw = raw_of(mesh={"schema_version": "8.7", "nodes": nodes}, hosts=hosts)
    t0 = time.perf_counter()
    st = model.to_neutral(raw)
    ev = model.topology_event(raw, NOW)
    took = time.perf_counter() - t0
    assert len(st["devices"]) >= 200 and len(st["equipment"]) == 12 and len(ev["clients"]) >= 200
    assert took < 1.5, "a light poll must not eat the loop: %.2f s" % took


def rcpi_ok(i):
    return fx.rcpi(-55 - (i % 30))
