"""XF3: wireless bands, wireless clients and the guest access of the box as a segment of its own (without a VLAN tag).

Field names come from the box maker's TR-064 paper for the wireless services (see ``fixtures``: version 49, tables 2, 19, 20, 35
and section 2.23). The box is a local stand-in; nothing here was measured on a running box."""
import asyncio
import json

import pytest

from lanloom.firewall import neutral
from lanloom.integrations.fritzbox import model, read, report

from . import fixtures as fx
from .fake_box import FakeBox
from .test_model import raw_of
from .test_reader import calls, reader

NOW = 1_800_000_000.0


@pytest.fixture(autouse=True)
def fresh_ledger():
    read._reset_for_tests()
    yield
    read._reset_for_tests()


@pytest.fixture()
def box():
    srv = FakeBox()
    srv.answers.update(fx.wlan_services())
    srv.hosts_xml = fx.hostlist_xml(fx.HOSTS + fx.GUEST_HOSTS, guests=(fx.GUEST_PHONE, fx.GUEST_LAN))
    yield srv
    srv.stop()


def neutral_of(srv, **kw) -> dict:
    st = model.to_neutral(reader(srv, **kw).collect())
    neutral.validate(st)
    return st


def net_of(st, purpose):
    return next((n for n in st["networks"] if n.get("purpose") == purpose), None)


def dev(st, name):
    return next(d for d in st["devices"] if d["name"] == name)


# ---------------------------------------------------------------------------- bands: from the answers, never from the number
@pytest.mark.parametrize("order,guest_index", [("guest_last", 4), ("guest_third", 3)])
def test_the_band_of_an_index_comes_from_the_box_never_from_its_number(box, order, guest_index):
    box.answers = {k: v for k, v in box.answers.items() if "wlanconfig" not in k[0]}
    box.answers.update(fx.wlan_services(order))
    aps = reader(box).collect()["wlan"]["aps"]
    assert [a["index"] for a in aps] == [1, 2, 3, 4]
    by_index = {a["index"]: a for a in aps}
    assert by_index[1]["band"] == "2.4ghz" and by_index[2]["band"] == "5ghz"
    assert by_index[guest_index]["guest"] is True and by_index[guest_index]["band"] == "2.4ghz"
    six = 3 if guest_index == 4 else 4
    assert by_index[six]["band"] == "6ghz" and by_index[six]["guest"] is False
    assert by_index[1]["channel"] == 6 and by_index[1]["standard"] == "ax" and by_index[1]["security"] == "wpa2_wpa3_personal"


def test_a_box_with_two_radios_has_two_services_and_the_rest_is_simply_absent(box):
    box.answers = {k: v for k, v in box.answers.items() if "wlanconfig" not in k[0]}
    box.answers.update(fx.wlan_services(with_6ghz=False))
    raw = reader(box).collect()
    assert sorted(a["index"] for a in raw["wlan"]["aps"]) == [1, 2, 4]
    assert raw["denied"] == []


def test_a_band_the_box_does_not_name_stays_unknown(box):
    info = dict(box.answers[("/upnp/control/wlanconfig1", "GetInfo")], **{"NewX_AVM-DE_FrequencyBand": "unknown"})
    box.answers[("/upnp/control/wlanconfig1", "GetInfo")] = info
    box.answers[("/upnp/control/wlanconfig1", "X_AVM-DE_GetWLANExtInfo")] = dict(
        box.answers[("/upnp/control/wlanconfig1", "X_AVM-DE_GetWLANExtInfo")], **{"NewX_AVM-DE_FrequencyBand": "unknown"})
    ap = reader(box).collect()["wlan"]["aps"][0]
    assert ap["band"] is None


def test_the_neutral_ssids_merge_a_name_on_two_radios_and_keep_guest_apart(box):
    st = neutral_of(box)
    names = {(s["name"], s["guest"]): s for s in st["ssids"]}
    assert set(names) == {("Home", False), ("Guest", True)}
    assert names[("Home", False)]["bands"] == ["2.4ghz", "5ghz", "6ghz"]
    assert names[("Guest", True)]["bands"] == ["2.4ghz"] and names[("Guest", True)]["isolation"] is True
    assert names[("Home", False)]["network"] == net_of(st, "lan")["id"]
    assert names[("Guest", True)]["network"] == net_of(st, "guest")["id"]
    assert all(s["hidden"] is None for s in st["ssids"]), "whether a name is hidden is not read, so it is not said"


# ---------------------------------------------------------------------------- the guest segment
def test_the_guest_access_is_a_network_of_its_own_without_a_vlan_tag(box):
    st = neutral_of(box)
    g, home = net_of(st, "guest"), net_of(st, "lan")
    assert g["vlan"] is None and g["zone"] is None and g["name"] == "Guest network"
    assert g["cidr"] == "192.168.179.0/24" and g["assumed"] is False, "the range is read from the guest devices"
    assert g["isolated"] is True and g["via"] == ["radio", "lan"] and g["management"] is False and g["primary"] is False
    assert home["vlan"] is None and st["controller"]["segments"] == "home_guest"
    assert len(st["networks"]) == 2


def test_guest_devices_sit_in_the_guest_network_not_in_the_home_network(box):
    st = neutral_of(box)
    g, home = net_of(st, "guest"), net_of(st, "lan")
    phone, tv = dev(st, "Guest phone"), dev(st, "Guest TV")
    assert phone["network"] == tv["network"] == g["id"] and phone["guest"] and tv["guest"]
    assert phone["wired"] is False and tv["wired"] is True, "the guest LAN port: a guest host that is wired"
    assert phone["ssid"] == "Guest" and phone["band"] == "2.4ghz"
    assert dev(st, "Kitchen tablet")["network"] == home["id"] and dev(st, "NAS")["network"] == home["id"]


@pytest.mark.parametrize("isolation,expected", [(True, True), (False, False)])
def test_the_client_isolation_is_a_property_of_the_guest_network(box, isolation, expected):
    box.answers = {k: v for k, v in box.answers.items() if "wlanconfig" not in k[0]}
    box.answers.update(fx.wlan_services(isolation=isolation))
    assert net_of(neutral_of(box), "guest")["isolated"] is expected


def test_the_isolation_stays_unknown_when_the_account_may_not_read_the_extended_information(box):
    for n in (1, 2, 3, 4):
        box.faults[("/upnp/control/wlanconfig%d" % n, "X_AVM-DE_GetWLANExtInfo")] = 606
    raw = reader(box).collect()
    assert raw["denied"] == ["guest"]
    st = model.to_neutral(raw)
    assert net_of(st, "guest")["isolated"] is None, "no reading, no claim"
    assert {s["name"] for s in st["ssids"]} == {"Home", "Guest"}
    assert all(s["guest"] is False for s in st["ssids"]), "without the type a name is not called a guest network"
    assert net_of(st, "guest") is not None, "the guest hosts of the host list still make the segment"


def test_the_range_is_only_assumed_when_no_guest_device_shows_one(box):
    box.hosts_xml = fx.hostlist_xml()
    box.wlan_xml = fx.wlan_list_xml([c for c in fx.WLAN_CLIENTS if not c[5]])
    g = net_of(neutral_of(box), "guest")
    assert g["cidr"] == "192.168.179.0/24" and g["assumed"] is True and g["via"] == ["radio"]


def test_no_guest_access_no_guest_network_and_no_note(box):
    box.answers = {k: v for k, v in box.answers.items() if "wlanconfig" not in k[0]}
    only_home = fx.wlan_services()
    only_home = {k: v for k, v in only_home.items() if "wlanconfig4" not in k[0]}
    box.answers.update(only_home)
    box.hosts_xml = fx.hostlist_xml()
    box.wlan_xml = fx.wlan_list_xml([c for c in fx.WLAN_CLIENTS if not c[5]])
    st = neutral_of(box)
    assert net_of(st, "guest") is None and len(st["networks"]) == 1
    assert "no_vlan" not in [f["kind"] for f in st["findings"]]


def test_a_guest_range_inside_the_home_network_is_not_a_segment_of_its_own(box):
    box.hosts_xml = fx.hostlist_xml(fx.HOSTS + [(fx.GUEST_PHONE, "192.168.178.99", "Guest phone", "802.11", 0, True)], guests=(fx.GUEST_PHONE,))
    box.wlan_xml = fx.wlan_list_xml([(fx.GUEST_PHONE, "192.168.178.99", 81, 144, 6, True)])
    box.answers = {k: v for k, v in box.answers.items() if "wlanconfig" not in k[0]}
    st = neutral_of(box)
    assert net_of(st, "guest") is None
    assert dev(st, "Guest phone")["network"] == net_of(st, "lan")["id"] and dev(st, "Guest phone")["guest"] is True


def test_the_range_holds_every_guest_address():
    wl = model._Wlan({})
    assert model._guest_cidr(["192.168.179.20", "192.168.179.200"]) == "192.168.179.0/24"
    assert model._guest_cidr(["192.168.179.20", "192.168.180.5"]) == "192.168.176.0/21"
    assert model._guest_cidr(["fd00::1"]) is None and model._guest_cidr([]) is None
    assert wl.aps == [] and wl.clients == {}


# ---------------------------------------------------------------------------- honest about VLANs, timed guest access
def test_the_findings_say_what_the_box_cannot_do_and_that_the_guest_access_is_timed(box):
    box.answers = {k: v for k, v in box.answers.items() if "wlanconfig" not in k[0]}
    box.answers.update(fx.wlan_services(timed=True))
    kinds = [f["kind"] for f in neutral_of(box)["findings"]]
    assert "no_vlan" in kinds and "guest_timed" in kinds
    plain = [f["kind"] for f in neutral_of(box)["findings"]]
    assert plain.count("no_vlan") == 1


def test_there_is_no_invented_vlan_zone_or_tag_anywhere(box):
    st = neutral_of(box)
    blob = json.dumps(st)
    assert all(n["vlan"] is None and n["zone"] is None for n in st["networks"])
    assert st["zones"] == [] and st["policies"] == []
    assert "vlan\": 1" not in blob


def test_the_night_report_says_the_box_separates_only_home_and_guest(box):
    st = neutral_of(box)
    sec = report.night_section(None, st, NOW, "Home router")
    assert "fwr.finding.no_vlan" in [i["key"] for i in sec["items"]]
    assert sec["look"] == 0, "a note, not a warning"


# ---------------------------------------------------------------------------- clients
def test_clients_carry_signal_rate_channel_and_the_guest_flag(box):
    raw = reader(box).collect()
    rows = {c["mac"]: c for c in raw["wlan"]["clients"]}
    tab = rows[fx.TABLET.lower()]
    assert (tab["signal"], tab["rate"], tab["channel"], tab["guest"]) == (74, 144, 6, False)
    assert rows[fx.GUEST_PHONE.lower()]["guest"] is True
    st = model.to_neutral(raw)
    d = dev(st, "Kitchen tablet")
    assert (d["signal_pct"], d["rate_mbit"], d["channel"]) == (74, 144, 6)
    assert dev(st, "NAS")["signal_pct"] is None


def test_a_client_on_channel_zero_is_not_listed():
    xml = fx.wlan_list_xml([(fx.TABLET, "192.168.178.52", 74, 144, 0, False), (fx.PHONE, "192.168.178.53", 52, 433, 100, False)])
    assert [c["mac"] for c in model.parse_wlan_devicelist(xml)] == [fx.PHONE.lower()]


@pytest.mark.parametrize("channel,bands,expected", [(6, {"2.4ghz", "5ghz"}, "2.4ghz"), (100, {"2.4ghz", "5ghz"}, "5ghz"),
                                                     (1, {"2.4ghz", "5ghz", "6ghz"}, None), (37, {"2.4ghz", "5ghz", "6ghz"}, "6ghz"),
                                                     (36, {"2.4ghz", "5ghz", "6ghz"}, "5ghz"), (0, {"2.4ghz"}, None), (200, {"5ghz"}, None)])
def test_a_band_is_taken_from_a_channel_only_when_it_is_the_one_possibility(channel, bands, expected):
    wl = model._Wlan({"wlan": {"aps": [{"index": i, "band": b, "enabled": True} for i, b in enumerate(sorted(bands), 1)], "clients": []}})
    assert wl.band_of({"channel": channel}) == expected


def test_numbers_out_of_their_range_are_dropped_not_guessed():
    row = model.wlan_client("02:4c:4c:00:00:99", "192.168.178.9", 250, -5, 5000, 99999, None)
    assert row["signal"] is None and row["rate"] is None and row["channel"] is None and row["width"] is None
    assert model.wlan_client("not a mac", "192.168.178.9", 1, 1, 1, 1, None) is None


def test_the_ssid_of_a_client_is_named_only_when_the_band_has_exactly_one(box):
    st = neutral_of(box)
    assert dev(st, "Kitchen tablet")["ssid"] == "Home" and dev(st, "Phone")["ssid"] == "Home"
    box.answers[("/upnp/control/wlanconfig3", "GetInfo")] = dict(box.answers[("/upnp/control/wlanconfig3", "GetInfo")],
                                                                 NewSSID="Home 6", **{"NewX_AVM-DE_FrequencyBand": "2400"})
    box.answers[("/upnp/control/wlanconfig3", "X_AVM-DE_GetWLANExtInfo")] = dict(
        box.answers[("/upnp/control/wlanconfig3", "X_AVM-DE_GetWLANExtInfo")], **{"NewX_AVM-DE_FrequencyBand": "2400"})
    assert dev(neutral_of(box), "Kitchen tablet")["ssid"] is None, "two names on the band: not guessed"


def test_the_topology_observation_names_the_ssid_of_wireless_clients(box):
    raw = reader(box).collect()
    raw.pop("mesh")                                  # without a mesh list every active host hangs on the box (the guests are not in the sample mesh)
    ev = model.topology_event(raw, NOW)
    by = {c["name"]: c for c in ev["clients"]}
    assert by["Guest phone"]["ssid"] == "Guest" and by["Guest phone"]["medium"] == "radio"
    assert by["Guest TV"]["medium"] == "wired" and by["Guest TV"]["ssid"] is None
    assert "signal" not in by["Guest phone"], "a percentage is not dBm and is not passed on as such"


# ---------------------------------------------------------------------------- clients without the list document
def test_a_release_without_the_device_list_is_read_client_by_client(box):
    box.wlan_list = False
    box.assoc["/upnp/control/wlanconfig1"] = [(fx.TABLET, "192.168.178.52", 74, 144, False)]
    box.assoc["/upnp/control/wlanconfig4"] = [(fx.GUEST_PHONE, "192.168.179.20", 81, 144, True)]
    raw = reader(box).collect()
    rows = {c["mac"]: c for c in raw["wlan"]["clients"]}
    assert set(rows) == {fx.TABLET.lower(), fx.GUEST_PHONE.lower()}
    assert rows[fx.GUEST_PHONE.lower()]["guest"] is True and rows[fx.TABLET.lower()]["band"] == "2.4ghz"
    actions = [a for _, _, a in calls(box)]
    assert actions.count("GetGenericAssociatedDeviceInfo") == 2 and actions.count("GetTotalAssociations") == 4


def test_the_per_client_read_stops_at_64(box):
    box.wlan_list = False
    box.assoc["/upnp/control/wlanconfig1"] = [(fx.mac(0x80 + i % 100), "192.168.178.%d" % (100 + i % 100), 50, 100, False) for i in range(70)]
    raw = reader(box).collect()
    assert len(raw["wlan"]["clients"]) == 64
    assert [a for _, _, a in calls(box)].count("GetGenericAssociatedDeviceInfo") == 64


def test_a_list_path_that_does_not_match_is_never_fetched(box):
    r = reader(box)
    for path in ("/data.lua?sid=0123456789abcdef", "/wlankeys.lua?sid=0123456789abcdef", "http://198.51.100.1/wlandevicelist.lua?sid=0123456789abcdef"):
        assert r._document(path, "text/xml", read.WLAN_LIST_PATH_RE) is None
    assert not [x for x in box.requests if x["method"] == "GET"]


# ---------------------------------------------------------------------------- rights, cadence, nothing secret
def test_an_account_that_may_not_read_the_wireless_services_leaves_that_area_out_after_one_try(box):
    box.faults[("/upnp/control/wlanconfig1", "GetInfo")] = 606
    r = reader(box)
    raw = r.collect()
    assert "wlan" not in raw and raw["hosts"] and "wlan" in raw["denied"]
    assert [p for m, p, a in calls(box) if "wlanconfig" in p] == ["/upnp/control/wlanconfig1"], "the other services would be refused the same way"
    assert asyncio.run(r.account_scope()) == "partial"
    st = model.to_neutral(raw)
    assert st["ssids"] == [] and "denied_wlan" in [f["kind"] for f in st["findings"]]


def test_the_status_names_the_wireless_areas_when_they_are_missing(box):
    for n in (1, 2, 3, 4):
        box.faults[("/upnp/control/wlanconfig%d" % n, "X_AVM-DE_GetWLANExtInfo")] = 403
    r = reader(box)
    r.collect()
    assert r.denied_areas == ("guest",)


def test_the_light_poll_does_not_ask_the_wireless_services_again(box):
    r = reader(box)
    r.collect(light=True)
    box.requests.clear()
    raw = r.collect(light=True)
    assert not [x for x in box.requests if "wlan" in x["path"]]
    assert raw["wlan"]["aps"], "the last full reading is reused"


def test_the_network_key_is_never_asked_and_nothing_secret_is_kept(box):
    for key in [k for k in box.answers if "wlanconfig" in k[0] and k[1] == "GetInfo"]:
        box.answers[key] = dict(box.answers[key], NewKeyPassphrase="KEY-DO-NOT-KEEP", NewPreSharedKey="PSK-DO-NOT-KEEP")
    r = reader(box)
    raw = r.collect()
    st = model.to_neutral(raw)
    ev = model.topology_event(raw, NOW)
    blob = repr(raw) + json.dumps(st) + json.dumps(ev)
    assert "DO-NOT-KEEP" not in blob
    assert not [1 for x in box.requests if b"SecurityKeys" in x["body"] or b"GetSSID" in x["body"]]
    asked = {a for _, _, a in calls(box)}
    assert asked <= {"GetInfo", "GetStatusInfo", "X_AVM-DE_GetHostListPath", "X_AVM-DE_GetMeshListPath", "X_AVM-DE_GetWLANExtInfo",
                     "X_AVM-DE_GetWLANDeviceListPath", "GetTotalAssociations", "GetGenericAssociatedDeviceInfo",
                     # XF4: the internet line, all read-only
                     "GetCommonLinkProperties", "X_AVM-DE_GetAddonInfos", "X_AVM-DE_GetOnlineMonitor", "GetTotalBytesSent", "GetTotalBytesReceived",
                     # XF7: port forwardings, read-only
                     "GetPortMappingNumberOfEntries", "GetGenericPortMappingEntry"}


def test_the_key_call_is_refused_before_a_byte_is_sent(box):
    from lanloom.integrations.transport import Forbidden, Transport
    t = Transport(box.url, read.ALLOW, digest=lambda: (fx.USER, fx.PASSWORD))
    for action in ("GetSecurityKeys", "GetSSID", "X_AVM-DE_GetWLANKeys"):
        with pytest.raises(Forbidden):
            t.request("POST", "/upnp/control/wlanconfig1",
                      {"service": "urn:dslforum-org:service:WLANConfiguration:1", "action": action, "args": {}})
    assert box.requests == []


def test_the_read_is_a_get_only_table_for_every_wireless_service():
    for svc in read.WLANS:
        assert all(a.startswith(("Get", "X_AVM-DE_Get")) for a in read.CALLS[svc])
        assert set(read.ARG_CALLS[svc]) == {"GetGenericAssociatedDeviceInfo"}
    assert not any("Key" in a or "SSID" in a for svc in read.WLANS for a in read.CALLS[svc])
