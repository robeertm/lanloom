"""The translation module: collected Open API replies -> neutral model v2 and the topology observation."""
import json

import pytest

from lanloom.firewall import neutral
from lanloom.integrations.omada import model

from . import fixtures as fx


def raw_of() -> dict:
    d = fx.site_data()
    return {"info": fx.INFO, "site": fx.SITES[0], "devices": d["devices"], "clients": d["clients"], "networks": d["networks"],
            "profiles": d["profiles"], "ssids": [dict(s, wlan="Default") for s in d["ssids"]["wl-default"]],
            "acl_gateway": d["acl_gateway"], "acl_switch": d["acl_switch"], "acl_eap": d["acl_eap"],
            "wans": [dict(w, gateway=fx.GW.lower().replace("-", ":")) for w in d["wans"]],
            "switch_info": {fx.CORE: d["switch_info"][fx.CORE]}, "switch_stat": {fx.CORE: d["switch_stat"][fx.CORE]}}


@pytest.fixture()
def st():
    return model.to_neutral(raw_of())


def by_name(rows, name):
    return next(r for r in rows if r["name"] == name)


def test_state_is_valid_neutral_v2_and_has_every_area(st):
    neutral.validate(st)
    assert st["v"] == 2 and st["zones"] == [] and st["policies"] == [] and st["allow"] == []
    assert {k: len(st[k]) for k in ("equipment", "devices", "networks", "ssids", "wans", "ports", "raw", "dhcp_reservations")} == {
        "equipment": 5, "devices": 7, "networks": 3, "ssids": 4, "wans": 1, "ports": 8, "raw": 3, "dhcp_reservations": 1}
    assert st["controller"] == {"version": fx.VERSION, "class": "access_controller", "apis": ["official"], "site": "Default"}


def test_no_hardware_address_serial_or_secret_leaves_the_model(st):
    text = json.dumps(st).lower()
    for needle in ("02-00-5e", "02:00:5e", "3c-00-5e", "3c:00:5e", "sn-never-copied", fx.CLIENT_SECRET):
        assert needle not in text


def test_wireless_passphrase_of_a_detail_reply_is_never_copied():
    raw = raw_of()
    raw["ssids"][0]["pskSetting"] = {"securityKey": "correct-horse-battery"}
    raw["ssids"][0]["securityKey"] = "correct-horse-battery"
    assert "correct-horse" not in json.dumps(model.to_neutral(raw))


def test_equipment_kinds_status_and_uplinks(st):
    eq = {e["name"]: e for e in st["equipment"]}
    assert [eq[n]["kind"] for n in ("Edge gateway", "Core switch", "Hall AP")] == ["router", "switch", "ap"]
    assert eq["Edge gateway"]["online"] and eq["Edge gateway"]["uplink"] is None
    assert eq["Desk switch"]["online"] is False and eq["Desk switch"]["pending"] is False
    assert eq["New AP"]["online"] is False and eq["New AP"]["pending"] is True and eq["New AP"]["uplink"] is None
    assert eq["Core switch"]["uplink"] == {"device": eq["Edge gateway"]["id"], "port": 5, "medium": None}
    assert eq["Core switch"]["stats"] == {"cpu": 4, "mem": 41, "uptime_s": 10 * 86400 + 3 * 3600 + 4 * 60 + 5, "clients": 3}
    assert eq["Hall AP"]["stats"]["clients"] == 3 and eq["Hall AP"]["model"] == "AP-650" and eq["Hall AP"]["firmware"] == "1.3.1"


def test_switch_ports_link_speed_poe_profile_neighbour_and_uplink(st):
    core = by_name(st["equipment"], "Core switch")["id"]
    ports = {p["idx"]: p for p in st["ports"] if p["device"] == core}
    assert sorted(ports) == list(range(1, 9))
    assert ports[3]["link"] and ports[3]["speed"] == 1000 and ports[3]["poe"] == {"capable": True, "on": True, "watts": None}
    assert ports[3]["lldp_neighbor"] == by_name(st["equipment"], "Hall AP")["id"] and ports[3]["infra"] is True
    assert ports[6]["speed"] == 100 and ports[6]["profile_name"] == "IoT ports"
    assert ports[6]["native_network"] == by_name(st["networks"], "IoT")["id"] and ports[6]["native_vlan"] == 20
    assert ports[1]["link"] is False and ports[1]["speed"] is None
    assert [i for i, p in ports.items() if p["is_uplink"]] == [5]
    assert ports[1]["profile_name"] == "All" and ports[1]["native_vlan"] is None          # VLAN 1 is the default


def test_clients_wired_wireless_parents_and_flags(st):
    eq = {e["name"]: e["id"] for e in st["equipment"]}
    nas, printer, camera = (by_name(st["devices"], n) for n in ("NAS", "Printer", "Camera"))
    assert nas["wired"] and nas["parent"] == eq["Core switch"] and nas["port"] == "4" and nas["alone_on_port"] is True
    assert nas["fixed"] and nas["fixed_ip"] == "192.168.10.20" and nas["network"] == by_name(st["networks"], "LAN")["id"]
    assert printer["alone_on_port"] is False and camera["alone_on_port"] is False            # two clients behind port 6
    assert camera["network"] == by_name(st["networks"], "IoT")["id"]
    gw = by_name(st["devices"], "Wired at gateway")
    assert gw["parent"] == eq["Edge gateway"] and gw["wired"]
    phone, guest, tablet = (by_name(st["devices"], n) for n in ("Phone", "Guest laptop", "Blocked tablet"))
    assert not phone["wired"] and phone["parent"] == eq["Hall AP"] and phone["ssid"] == "Home" and phone["band"] == "5ghz"
    assert phone["private_address"] is True and phone["port"] is None
    assert guest["guest"] and guest["band"] == "2.4ghz" and guest["network"] == by_name(st["networks"], "Guest")["id"]
    assert tablet["blocked"] and tablet["band"] == "6ghz"
    assert st["dhcp_reservations"][0]["client"] == nas["id"] and st["dhcp_reservations"][0]["ip"] == "192.168.10.20"


def test_networks_cidr_vlan_dhcp_and_management(st):
    lan, iot, guest = (by_name(st["networks"], n) for n in ("LAN", "IoT", "Guest"))
    assert (lan["cidr"], lan["vlan"], lan["gateway_ip"]) == ("192.168.10.0/24", None, "192.168.10.1")
    assert lan["dhcp"] == {"on": True, "range": ["192.168.10.100", "192.168.10.199"]} and lan["management"] is True
    assert (iot["cidr"], iot["vlan"]) == ("192.168.20.0/24", 20) and iot["management"] is False
    assert guest["cidr"] == "192.168.30.0/24" and guest["vlan"] == 30 and guest["dhcp"] == {"on": False, "range": None}


def test_ssids_bands_security_vlan_and_visibility(st):
    home, iot, guests, lab = (by_name(st["ssids"], n) for n in ("Home", "IoT", "Guests", "Lab"))
    assert home["bands"] == ["2.4ghz", "5ghz"] and home["security"] == "wpa_personal" and home["network"] is None
    assert iot["bands"] == ["2.4ghz"] and iot["network"] == by_name(st["networks"], "IoT")["id"] and iot["vlan"] == 20
    assert guests["security"] == "open" and guests["guest"] and guests["bands"] == ["2.4ghz", "5ghz", "6ghz"]
    assert lab["hidden"] is True and lab["security"] == "wpa_enterprise"


def test_only_wan_mode_ports_become_internet_connections(st):
    assert [(w["name"], w["type"], w["up"]) for w in st["wans"]] == [("WAN1", "dhcp", True)]
    assert st["wans"][0]["device"] == by_name(st["equipment"], "Edge gateway")["id"]


def test_access_rules_are_shown_never_editable_and_digested(st):
    assert all(r["area"] == "acl" and r["editable"] is False for r in st["raw"])
    names = {d["name"]: d for d in st["acl_digest"]}
    assert set(names) == {"Block IoT to LAN", "Allow all", "#1"}                              # a rule without a description: its number
    assert names["Block IoT to LAN"]["allow"] is False and names["Block IoT to LAN"]["enabled"] is True
    assert names["Allow all"]["allow"] is True and names["Allow all"]["enabled"] is False
    assert {d["scope"] for d in st["acl_digest"]} == {"gateway", "switch"}
    assert len({d["sig"] for d in st["acl_digest"]}) == 3


def test_digest_signature_changes_with_what_the_rule_does_not_with_its_name():
    a, b = raw_of(), raw_of()
    b["acl_gateway"][0]["description"] = "Renamed"
    c = raw_of()
    c["acl_gateway"][0]["destinationIds"] = [fx.NET_GUEST]
    sig = lambda r: model.to_neutral(r)["acl_digest"][0]["sig"]
    assert sig(a) == sig(b) and sig(a) != sig(c)


def test_findings_are_plain_and_ordered(st):
    kinds = [(f["kind"], f["level"]) for f in st["findings"]]
    assert kinds == [("device_offline", "warn"), ("ssid_open", "info"), ("acls_off", "info")]
    assert st["findings"][0]["params"] == {"device": "Desk switch"} and st["findings"][2]["params"] == {"n": 1}


def test_gateway_offline_is_an_alert_and_a_down_internet_connection_too():
    raw = raw_of()
    raw["devices"][0]["status"] = 0
    raw["wans"][0]["internetState"] = 0
    kinds = [(f["kind"], f["level"]) for f in model.to_neutral(raw)["findings"]]
    assert kinds[:2] == [("wan_down", "alert"), ("device_offline", "alert")]


def test_open_non_guest_wireless_network_is_a_warning():
    raw = raw_of()
    raw["ssids"][0]["security"] = 0
    f = [f for f in model.to_neutral(raw)["findings"] if f["kind"] == "ssid_open"]
    assert {(x["params"]["ssid"], x["level"]) for x in f} == {("Home", "warn"), ("Guests", "info")}


def test_empty_and_odd_input_never_raises():
    for raw in (None, {}, {"devices": "x", "clients": [None, 3, {}], "networks": [{"id": "n"}], "ssids": [[]]}):
        st = model.to_neutral(raw)
        neutral.validate(st)
        assert st["controller"]["version"] == ""


def test_repeated_rows_keep_ids_unique():
    raw = raw_of()
    raw["devices"].append(dict(raw["devices"][0]))
    raw["clients"].append(dict(raw["clients"][0]))
    raw["networks"].append(dict(raw["networks"][0]))
    neutral.validate(model.to_neutral(raw))


@pytest.mark.parametrize("value,expected", [("1day(s) 2h 3m 4s", 93784), ("3h 5m", 11100), ("12s", 12), (3600, 3600), ("", None), (None, None)])
def test_uptime_text(value, expected):
    assert model.uptime_s(value) == expected


def test_topology_event_has_the_controller_shape():
    ev = model.topology_event(raw_of(), 1700.0)
    assert ev["type"] == "topology" and ev["source"] == "controller" and ev["t"] == 1700.0
    roles = {d["name"]: d["role"] for d in ev["devices"]}
    assert roles == {"Edge gateway": "router", "Core switch": "switch", "Desk switch": "switch", "Hall AP": "ap", "New AP": "ap"}
    core = next(d for d in ev["devices"] if d["name"] == "Core switch")
    assert core["mac"] == "02:00:5e:20:00:02" and core["uplink"] == {"mac": "02:00:5e:20:00:01", "port": "5", "own_port": None, "medium": None}
    wired = next(c for c in ev["clients"] if c["name"] == "NAS")
    assert wired == {"mac": "3c:00:5e:30:00:01", "ip": "192.168.10.20", "name": "NAS", "medium": "wired",
                     "parent_mac": "02:00:5e:20:00:02", "port": "4", "band": None, "ssid": None}
    radio = next(c for c in ev["clients"] if c["name"] == "Phone")
    assert radio["medium"] == "radio" and radio["band"] == "5ghz" and radio["ssid"] == "Home" and radio["port"] is None
    assert len(ev["clients"]) == 7


def test_topology_skips_clients_without_a_parent_and_unknown_uplinks():
    raw = raw_of()
    raw["clients"].append({"mac": "3C-00-5E-30-00-99", "name": "Orphan", "ip": "192.168.10.99", "wireless": True})
    raw["devices"][2]["uplinkDeviceMac"] = "02-00-5E-99-99-99"                 # an uplink the site does not list (Desk switch)
    ev = model.topology_event(raw, 1.0)
    assert all(c["name"] != "Orphan" for c in ev["clients"])
    assert next(d for d in ev["devices"] if d["name"] == "Desk switch")["uplink"] is None       # no port behind it either


def hall_up(ev):
    return next(d for d in ev["devices"] if d["name"] == "Hall AP")["uplink"]


def test_an_access_point_without_a_listed_uplink_takes_the_switch_port_behind_it():
    raw = raw_of()
    raw["devices"][3]["uplinkDeviceMac"] = ""                                  # the list row names no uplink
    ev = model.topology_event(raw, 1.0)
    assert hall_up(ev) == {"mac": "02:00:5e:20:00:02", "port": "3", "own_port": None, "medium": "wired"}
    st = model.to_neutral(raw)
    neutral.validate(st)
    up = next(e for e in st["equipment"] if e["name"] == "Hall AP")["uplink"]
    assert up["device"] == next(e for e in st["equipment"] if e["name"] == "Core switch")["id"] and up["port"] == 3
    raw["devices"][3]["uplinkDeviceMac"] = "02-00-5E-99-99-99"                 # an unknown uplink MAC counts as none
    assert hall_up(model.topology_event(raw, 1.0))["port"] == "3"


def test_the_device_list_wins_over_the_switch_port():
    raw = raw_of()
    raw["devices"][3]["uplinkDeviceMac"], raw["devices"][3]["uplinkDevicePort"] = fx.GW, "7"
    assert hall_up(model.topology_event(raw, 1.0)) == {"mac": "02:00:5e:20:00:01", "port": "7", "own_port": None, "medium": None}


def test_no_downlink_on_a_port_leaves_the_uplink_empty():
    raw = raw_of()
    raw["devices"][3]["uplinkDeviceMac"] = ""
    for p in raw["switch_stat"][fx.CORE]["ports"]:
        p.pop("downlink", None)
    assert hall_up(model.topology_event(raw, 1.0)) is None
    assert model.port_uplinks(raw) == {}


def test_a_device_behind_two_ports_or_the_uplink_port_is_not_guessed():
    raw = raw_of()
    ports = raw["switch_stat"][fx.CORE]["ports"]
    ports[3]["downlink"] = dict(ports[2]["downlink"])                          # the same AP behind port 4 as well
    assert model.port_uplinks(raw) == {}
    ports[3].pop("downlink")
    assert list(model.port_uplinks(raw)) == ["02:00:5e:20:00:04"]
    ports[2].pop("downlink")
    ports[4]["downlink"] = {"mac": fx.HALL}                                    # port 5 is the switch's own uplink port
    assert model.port_uplinks(raw) == {}


def test_hints_from_a_full_poll_stand_in_for_a_light_poll_without_switch_statistics():
    raw = raw_of()
    raw["devices"][3]["uplinkDeviceMac"] = ""
    hints = model.port_uplinks(raw)
    light = {k: v for k, v in raw.items() if k not in ("switch_stat", "switch_info")}
    assert hall_up(model.topology_event(light, 1.0)) is None
    assert hall_up(model.topology_event(light, 1.0, hints)) == hall_up(model.topology_event(raw, 1.0))
    assert hall_up(model.topology_event(light, 1.0, {"zz": 1, fx.HALL.lower().replace("-", ":"): "x"})) is None


CORE_MAC, HALL_MAC = fx.CORE.lower().replace("-", ":"), fx.HALL.lower().replace("-", ":")


def no_port_state(raw):
    """The reply of a controller whose port statistics did not arrive (#32): port list only, no states, no downlinks."""
    raw.pop("switch_stat")
    raw["devices"][3]["uplinkDeviceMac"] = ""
    return raw


def test_the_access_points_own_wired_uplink_gives_the_cable_without_switch_statistics():
    raw = no_port_state(raw_of())
    assert hall_up(model.topology_event(raw, 1.0)) is None
    raw["ap_uplinks"] = {fx.HALL: {"wiredUplink": {"uplinkMac": fx.CORE, "uplinkPort": "3", "linkStatus": 1, "linkSpeed": 3}}}
    assert hall_up(model.topology_event(raw, 1.0)) == {"mac": CORE_MAC, "port": "3", "own_port": None, "medium": "wired"}
    st = model.to_neutral(raw)
    neutral.validate(st)
    up = by_name(st["equipment"], "Hall AP")["uplink"]
    assert up["device"] == by_name(st["equipment"], "Core switch")["id"] and up["port"] == 3


@pytest.mark.parametrize("uplink", [{"uplinkMac": fx.CORE, "uplinkPort": "3", "linkStatus": 0},        # meshed: wire is down
                                    {"uplinkMac": "02-00-5E-99-99-99", "uplinkPort": "3"},            # not a device of the site
                                    {"uplinkMac": fx.HALL, "uplinkPort": "3"},                        # itself
                                    {"uplinkPort": "3"}, "nonsense"])
def test_a_wired_uplink_that_names_no_known_device_or_a_down_wire_is_left_out(uplink):
    raw = no_port_state(raw_of())
    raw["ap_uplinks"] = {fx.HALL: {"wiredUplink": uplink} if isinstance(uplink, dict) else uplink}
    assert model.ap_uplinks(raw) == {} and hall_up(model.topology_event(raw, 1.0)) is None


@pytest.mark.parametrize("value, expected", [(4, 4), ("4", 4), ("Port 4", 4), ("1/0/4", 4), (" 12 ", 12), (0, None), ("", None),
                                             (None, None), (True, None), ("Port", None), (-3, None), ("1/0/0", None)])
def test_port_numbers_from_replies(value, expected):
    assert model.port_no(value) == expected


def test_the_lldp_neighbour_on_a_switch_port_gives_the_cable():
    raw = no_port_state(raw_of())
    raw["switch_lldp"] = {fx.CORE: [{"portId": 3, "standardPort": "1/0/3", "deviceId": fx.HALL, "neighborPortId": fx.HALL, "systemName": "Hall AP"},
                                    {"portId": 5, "standardPort": "1/0/5", "deviceId": fx.GW, "systemName": "Edge gateway"},
                                    {"portId": 7, "deviceId": "not a hardware address"}]}
    assert hall_up(model.topology_event(raw, 1.0)) == {"mac": CORE_MAC, "port": "3", "own_port": None, "medium": "wired"}
    assert model.port_uplinks(raw) == {HALL_MAC: {"mac": CORE_MAC, "port": "3"}}           # the gateway is never hung below a switch
    raw["switch_lldp"][fx.CORE][0] = {"standardPort": "1/0/3", "deviceId": fx.HALL}       # without portId the standard port counts
    assert model.port_uplinks(raw) == {HALL_MAC: {"mac": CORE_MAC, "port": "3"}}


def test_two_devices_on_one_lldp_port_or_one_device_on_two_ports_are_not_guessed():
    raw = no_port_state(raw_of())
    raw["switch_lldp"] = {fx.CORE: [{"portId": 3, "deviceId": fx.HALL}, {"portId": 3, "deviceId": fx.NEWAP}]}
    assert model.port_uplinks(raw) == {}
    raw["switch_lldp"] = {fx.CORE: [{"portId": 3, "deviceId": fx.HALL}, {"portId": 4, "deviceId": fx.HALL}]}
    assert model.port_uplinks(raw) == {}


def test_the_wired_uplink_wins_over_switch_statistics_and_lldp():
    raw = raw_of()
    raw["devices"][3]["uplinkDeviceMac"] = ""
    raw["switch_lldp"] = {fx.CORE: [{"portId": 2, "deviceId": fx.HALL}]}                  # disagrees with the statistics (port 3)
    assert model.port_uplinks(raw) == {}                                                  # two ports: no guess
    raw["ap_uplinks"] = {fx.HALL: {"wiredUplink": {"uplinkMac": fx.CORE, "uplinkPort": 3}}}
    assert model.port_uplinks(raw) == {HALL_MAC: {"mac": CORE_MAC, "port": "3"}}


def test_two_switches_that_see_each_other_are_left_alone():
    raw = no_port_state(raw_of())
    raw["devices"][1]["uplinkDeviceMac"] = ""                                             # the core switch names no uplink either
    raw["devices"][2]["status"] = 1                                                       # the desk switch is online and names none
    raw["devices"][2]["uplinkDeviceMac"] = ""
    raw["switch_lldp"] = {fx.CORE: [{"portId": 8, "deviceId": fx.DESK}], fx.DESK: [{"portId": 1, "deviceId": fx.CORE}]}
    assert model.port_uplinks(raw) == {}
    raw["switch_lldp"].pop(fx.DESK)
    assert model.port_uplinks(raw) == {fx.DESK.lower().replace("-", ":"): {"mac": CORE_MAC, "port": "8"}}


def test_without_port_statistics_a_port_is_unknown_unless_something_shows_it_in_use():
    raw = no_port_state(raw_of())
    raw["ap_uplinks"] = {fx.HALL: {"wiredUplink": {"uplinkMac": fx.CORE, "uplinkPort": "3", "linkStatus": 1}}}
    raw["switch_info"][fx.CORE]["portList"][6]["status"] = 0                              # port 7 switched off
    st = model.to_neutral(raw)
    neutral.validate(st)
    ports = {p["idx"]: p for p in st["ports"]}
    hall = by_name(st["equipment"], "Hall AP")["id"]
    assert ports[3]["link"] is True and ports[3]["lldp_neighbor"] == hall and ports[3]["infra"]          # the access point's cable
    assert ports[4]["link"] is True and ports[6]["link"] is True                                         # wired clients on the port
    assert ports[1]["link"] is None and ports[2]["link"] is None and ports[8]["link"] is None            # nothing known: not "down"
    assert ports[7]["link"] is False                                                                     # switched off is known
    assert all(p["speed"] is None for p in ports.values() if p["link"] is None)


def test_with_port_statistics_the_states_are_taken_as_reported(st):
    assert {p["idx"]: p["link"] for p in st["ports"]} == {1: False, 2: False, 3: True, 4: True, 5: True, 6: True, 7: False, 8: False}


@pytest.mark.parametrize("row, expected", [({"status": 1}, 1), ({"status": 0}, 0), ({"status": 2}, 2), ({"status": 14}, 1),
                                           ({"status": 14, "statusCategory": 1}, 1), ({"status": 1, "statusCategory": 0}, 0),
                                           ({"status": 20}, 2), ({"status": 30}, 3), ({"status": 40}, 4), ({"status": 99}, None),
                                           ({"status": "1"}, 1), ({}, None), ({"statusCategory": 7, "status": 1}, 1)])
def test_status_category_from_short_or_detailed_codes(row, expected):
    assert model.status_of(row) == expected


def test_detailed_status_codes_count_as_connected():
    raw = raw_of()
    for d in raw["devices"]:
        d["status"], d["statusCategory"] = {1: (14, 1), 0: (0, 0), 2: (20, 2)}[d["status"]]
    st = model.to_neutral(raw)
    assert by_name(st["equipment"], "Core switch")["online"] and not by_name(st["equipment"], "Desk switch")["online"]
    assert by_name(st["equipment"], "New AP")["pending"]


def test_signal_of_wireless_clients_comes_from_the_client_list_in_whole_dbm():
    ev = model.topology_event(raw_of(), 1.0)
    by = {c["name"]: c for c in ev["clients"]}
    assert by["Phone"]["signal"] == -58                       # ``rssi`` in dBm; the percentage ``signalLevel`` is never used
    assert by["Guest laptop"]["signal"] is None                # -104 is no plausible reading and is dropped
    assert "signal" not in by["NAS"]                           # a wired client has none


def test_clients_carry_their_live_rate_and_byte_counters_when_the_controller_names_them():
    raw = raw_of()
    phone = next(c for c in raw["clients"] if c.get("name") == "Phone")
    nas = next(c for c in raw["clients"] if c.get("name") == "NAS")
    phone.update(activity=22_120_000, trafficDown=900, trafficUp=100)          # bytes per second; bytes toward / from the client
    nas.update(activity="1500", trafficDown=7)
    by = {c["name"]: c for c in model.topology_event(raw, 1.0)["clients"]}
    assert (by["Phone"]["rate"], by["Phone"]["down"], by["Phone"]["up"]) == (22_120_000, 900, 100)      # wireless
    assert by["NAS"]["rate"] == 1500 and by["NAS"]["down"] == 7 and "up" not in by["NAS"]                # wired, text number
    assert all("rate" not in c for c in model.topology_event(raw_of(), 1.0)["clients"])                  # no field, no key


@pytest.mark.parametrize("value", [-5, "fast", True, None, [], {}, float("nan")])
def test_a_senseless_rate_is_left_out(value):
    raw = raw_of()
    next(c for c in raw["clients"] if c.get("name") == "Phone").update(activity=value, trafficDown=value, trafficUp=value)
    row = next(c for c in model.topology_event(raw, 1.0)["clients"] if c["name"] == "Phone")
    assert not {"rate", "down", "up"} & set(row)


def test_a_rate_beyond_any_link_is_left_out_but_a_big_byte_counter_is_kept():
    raw = raw_of()
    next(c for c in raw["clients"] if c.get("name") == "Phone").update(activity=1e12, trafficDown=3_000_000_000_000)
    row = next(c for c in model.topology_event(raw, 1.0)["clients"] if c["name"] == "Phone")
    assert "rate" not in row and row["down"] == 3_000_000_000_000


# ---------------------------------------------------------------------------- #32: the site-wide port overview
def overview_only(raw, linked=None, chassis=None, rate=None):
    """A controller whose switch statistics did not arrive and whose access point names its switch but no port (#32), with
    the port state from the site-wide port overview."""
    raw = no_port_state(raw)
    up = {"uplinkMac": fx.CORE, "linkStatus": 1, "linkSpeed": 3}
    if rate:
        up["rate"] = rate
    raw["ap_uplinks"] = {fx.HALL: {"wiredUplink": up}}
    raw["switch_ports"] = {fx.CORE: fx.port_overview({3: 3, 4: 3, 5: 3, 6: 2} if linked is None else linked, chassis)}
    return raw


def test_the_port_overview_gives_link_speed_poe_and_names_without_switch_statistics():
    raw = overview_only(raw_of(), chassis={3: fx.HALL})
    st = model.to_neutral(raw)
    neutral.validate(st)
    ports = {p["idx"]: p for p in st["ports"]}
    assert {i: p["link"] for i, p in ports.items()} == {1: False, 2: False, 3: True, 4: True, 5: True, 6: True, 7: False, 8: False}
    assert ports[3]["speed"] == 1000 and ports[6]["speed"] == 100 and ports[1]["speed"] is None
    assert ports[3]["poe"] == {"capable": True, "on": True, "watts": None} and ports[3]["name"] == "Port 3"
    assert ports[3]["lldp_neighbor"] == by_name(st["equipment"], "Hall AP")["id"]


def test_the_port_of_an_access_point_whose_wired_uplink_names_no_port_comes_from_the_lldp_neighbour_of_the_overview():
    raw = overview_only(raw_of(), chassis={3: fx.HALL})
    assert model.ap_uplinks(raw) == {HALL_MAC: {"mac": CORE_MAC, "port": None}}
    assert model.port_uplinks(raw) == {HALL_MAC: {"mac": CORE_MAC, "port": "3"}}
    assert hall_up(model.topology_event(raw, 1.0)) == {"mac": CORE_MAC, "port": "3", "own_port": None, "medium": "wired"}
    up = by_name(model.to_neutral(raw)["equipment"], "Hall AP")["uplink"]
    assert up["port"] == 3


def test_an_lldp_neighbour_on_another_switch_never_moves_the_access_point():
    raw = overview_only(raw_of(), linked={4: 3, 6: 2})
    raw["switch_lldp"] = {fx.DESK: [{"portId": 2, "deviceId": fx.HALL}]}
    assert model.port_uplinks(raw)[HALL_MAC] == {"mac": CORE_MAC, "port": None}


def test_a_chassis_id_that_is_no_hardware_address_or_sits_on_a_down_port_is_no_neighbour():
    raw = overview_only(raw_of(), linked={4: 3, 6: 2, 5: 3}, chassis={3: "Hall AP", 7: fx.HALL})
    assert model.lldp_map(raw) == {}


def test_the_only_free_linked_port_of_the_switch_is_the_access_points_port():
    # ports 4 and 6 carry wired clients, port 5 shows the gateway as its LLDP neighbour, port 8 is the offline desk switch's
    raw = overview_only(raw_of(), linked={3: 3, 4: 3, 5: 3, 6: 2}, chassis={5: fx.GW}, rate=1000)
    assert model.port_uplinks(raw)[HALL_MAC] == {"mac": CORE_MAC, "port": "3"}
    assert hall_up(model.topology_event(raw, 1.0))["port"] == "3"


def test_the_free_port_is_not_guessed_when_two_ports_are_free_or_a_state_is_unknown():
    raw = overview_only(raw_of(), linked={3: 3, 4: 3, 5: 3, 6: 2})                     # port 5 (the switch's own uplink) unexplained
    assert model.port_uplinks(raw)[HALL_MAC]["port"] is None
    raw = overview_only(raw_of(), linked={3: 3, 4: 3, 5: 3, 6: 2}, chassis={5: fx.GW})
    raw["switch_ports"][fx.CORE][0]["portStatus"].pop("linkStatus")                   # port 1 tells nothing
    assert model.port_uplinks(raw)[HALL_MAC]["port"] is None


def test_the_free_port_needs_the_access_points_speed_and_no_second_unplaced_device():
    raw = overview_only(raw_of(), linked={3: 2, 4: 3, 5: 3, 6: 2}, chassis={5: fx.GW}, rate=1000)   # 100 Mbit/s on port 3
    assert model.port_uplinks(raw)[HALL_MAC]["port"] is None
    raw = overview_only(raw_of(), linked={3: 3, 4: 3, 5: 3, 6: 2}, chassis={5: fx.GW})
    raw["devices"][2]["uplinkDevicePort"] = ""                                         # the desk switch hangs on it at an unknown port
    assert model.port_uplinks(raw)[HALL_MAC]["port"] is None


def test_a_switched_off_port_is_down_and_never_the_free_port():
    raw = overview_only(raw_of(), linked={3: 3, 4: 3, 5: 3, 6: 2, 7: 3}, chassis={5: fx.GW})
    raw["switch_ports"][fx.CORE][6]["disable"] = True
    assert model.port_uplinks(raw)[HALL_MAC]["port"] == "3"
    assert {p["idx"]: p["link"] for p in model.to_neutral(raw)["ports"]}[7] is False


def test_the_switch_statistics_win_over_the_overview():
    raw = raw_of()
    raw["switch_ports"] = {fx.CORE: fx.port_overview({1: 3})}
    assert {p["idx"]: p["link"] for p in model.to_neutral(raw)["ports"]} == {1: False, 2: False, 3: True, 4: True, 5: True, 6: True,
                                                                               7: False, 8: False}


def test_a_poll_with_only_the_overview_is_a_full_poll():
    raw = overview_only(raw_of(), chassis={3: fx.HALL})
    raw.pop("switch_info")
    raw.pop("ap_uplinks")
    assert hall_up(model.topology_event(raw, 1.0, {"zz": 1}))["port"] == "3"               # its own picture, not the hints
# ---------------------------------------------------------------------- power over Ethernet only where the hardware has it (#42)
def poe_of(raw):
    st = model.to_neutral(raw)
    core = by_name(st["equipment"], "Core switch")["id"]
    return {p["idx"]: p["poe"] for p in st["ports"] if p["device"] == core}


def without_port_statistics():
    raw = raw_of()
    del raw["switch_stat"]                    # a controller that sends no port statistics; every port keeps its stored PoE mode
    assert all(p["poeMode"] == 1 for p in raw["switch_info"][fx.CORE]["portList"])
    return raw


def test_a_stored_poe_mode_alone_is_no_power_over_ethernet():
    assert set(poe_of(without_port_statistics()).values()) == {None}
    raw = raw_of()
    del raw["switch_stat"][fx.CORE]["supportPoe"]
    assert set(poe_of(raw).values()) == {None}


@pytest.mark.parametrize("reply", [
    [{"mac": fx.CORE, "name": "Core switch", "poePort": {"poePortIds": [], "portNum": 8}}],
    [{"switchMac": fx.CORE.lower(), "poePortIds": []}],
    {"data": [{"deviceMac": fx.CORE, "poePortIds": []}], "totalRows": 1},
    {"poePortIds": [], "portNum": 8},                                   # one row without an address, one switch in the site
])
def test_an_empty_poe_port_list_means_no_port_has_power(reply):
    raw = without_port_statistics()
    raw["poe_ports"] = reply
    assert set(poe_of(raw).values()) == {None}
    raw = raw_of()                                                     # the list wins over a switch flag that says yes
    raw["poe_ports"] = reply
    assert set(poe_of(raw).values()) == {None}


def test_the_poe_port_list_names_the_ports_that_have_power():
    raw = without_port_statistics()
    raw["poe_ports"] = [{"mac": fx.CORE, "poePort": {"poePortIds": [3, "4", {"port": 5}, "x", None, -1]}}]
    poe = poe_of(raw)
    assert {i for i, p in poe.items() if p} == {3, 4, 5}
    assert poe[3] == {"capable": True, "on": True, "watts": None}      # on: the stored mode, the only word without statistics


def test_a_poe_row_that_fits_no_switch_or_has_no_list_is_ignored():
    raw = raw_of()                                                      # the switch flag (supportPoe) stays the source
    raw["poe_ports"] = [{"mac": "02-00-5E-20-00-99", "poePortIds": []}, {"mac": fx.CORE, "poePort": "garbage"}, "garbage", 7]
    assert poe_of(raw)[3] == {"capable": True, "on": True, "watts": None}
    raw["poe_ports"] = "garbage"
    assert poe_of(raw)[3] == {"capable": True, "on": True, "watts": None}


def test_a_poe_row_without_an_address_is_no_guess_when_the_site_has_two_switches():
    raw = raw_of()
    raw["switch_info"]["02-00-5E-20-00-03"] = {"portList": []}          # the desk switch, now with an info reply too
    raw["poe_ports"] = {"poePortIds": []}
    assert poe_of(raw)[3] == {"capable": True, "on": True, "watts": None}
    assert model.poe_port_ids(raw) == {}


def test_the_poe_port_list_leaves_no_hardware_address_in_the_model():
    raw = raw_of()
    raw["poe_ports"] = [{"mac": fx.CORE, "poePortIds": [3]}]
    assert "02-00-5e" not in json.dumps(model.to_neutral(raw)).lower() and "02:00:5e" not in json.dumps(model.to_neutral(raw)).lower()


def test_without_statistics_the_port_overview_tells_power_per_port_and_the_poe_list_still_wins():
    raw = without_port_statistics()
    raw["switch_ports"] = {fx.CORE: fx.port_overview({3: 3})}
    poe = poe_of(raw)
    assert poe[3] == {"capable": True, "on": True, "watts": None} and poe[4] == {"capable": True, "on": False, "watts": None}
    for r in raw["switch_ports"][fx.CORE]:
        r["supportPoe"] = False                                         # a switch without PoE in the overview
    assert set(poe_of(raw).values()) == {None}
    for r in raw["switch_ports"][fx.CORE]:
        del r["supportPoe"]
    assert set(poe_of(raw).values()) == {None}                         # no flag at all: no guess from the stored mode
    raw["switch_ports"] = {fx.CORE: fx.port_overview({3: 3})}
    raw["poe_ports"] = [{"switchMac": fx.CORE, "poePortIds": []}]
    assert set(poe_of(raw).values()) == {None}


def test_a_poe_row_without_an_address_counts_for_the_one_switch_known_only_from_the_overview():
    raw = without_port_statistics()
    del raw["switch_info"]
    raw["switch_ports"] = {fx.CORE: fx.port_overview({3: 3})}
    raw["poe_ports"] = {"poePortIds": [5]}
    assert model.poe_port_ids(raw) == {fx.CORE.lower().replace("-", ":"): {5}}
