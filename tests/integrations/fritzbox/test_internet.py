"""XF4: the internet line of the box - kind of access, DSL and optical figures, throughput, IPv6 - and what must never be kept.

Field names come from the box maker's TR-064 papers (see ``fixtures``: WANCommonInterfaceConfig v22, WANDSLInterfaceConfig v9,
X_AVM-DE_WANFiber v2, WANIPConnection v7). The box is a local stand-in; nothing here was measured on a running box."""
import json

import pytest

from lanloom.firewall import neutral
from lanloom.integrations.fritzbox import model, read

from . import fixtures as fx
from .fake_box import FakeBox
from .test_reader import calls, reader

T0 = 1_800_000_000.0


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


def profile(srv, services):
    srv.answers.update(services)
    return srv


def state_of(srv, **kw) -> dict:
    st = model.to_neutral(reader(srv, **kw).collect())
    neutral.validate(st)
    return st


def asked(srv):
    return [(p, a) for _, p, a in calls(srv)]


# ---------------------------------------------------------------------------- DSL
def test_a_dsl_line_is_read_in_units_the_papers_give(box):
    st = state_of(profile(box, fx.dsl_services()))
    inet = st["internet"]
    assert inet["access"] == "dsl" and inet["fiber"] is None
    assert inet["link"]["sync_down_bps"] == 108_000_000 and inet["link"]["tariff_up_bps"] == 40_000_000 and inet["link"]["status"] == "Up"
    dsl = inet["dsl"]
    assert dsl["snr_down_db"] == 7.1 and dsl["snr_up_db"] == 6.2, "tenths of a dB"
    assert dsl["atten_down_db"] == 13.4 and dsl["rate_down_kbit"] == 108000 and dsl["max_down_kbit"] == 120000
    assert (dsl["crc"], dsl["fec"], dsl["resyncs"], dsl["errored_s"], dsl["severe_s"]) == (17, 5000, 3, 30, 2)
    assert (dsl["modulation"], dsl["profile"], dsl["state"], dsl["path"]) == ("VDSL", "35b", "Up", "Fast")
    assert inet["ipv6"] == {"status": "Connected", "uptime_s": 3500}
    assert not [f for f in st["findings"] if f["kind"].startswith("line_")]


def test_throughput_comes_from_the_monitor_as_bits_per_second(box):
    st = state_of(profile(box, fx.dsl_services()))
    flow = st["internet"]["flow"]
    assert flow["source"] == "monitor"
    assert flow["down_bps"] == 880_000 and flow["up_bps"] == 160_000, "the mean of the last readings, bytes per second times 8"
    assert flow["max_down_bps"] == 108_000_000 and flow["prio"]["default"] == 120_000
    wan = st["wans"][0]
    assert wan["rx_bps"] == 880_000 and wan["tx_bps"] == 160_000 and wan["up"] is True
    mon = [r for r in box.requests if r["action"] == "X_AVM-DE_GetOnlineMonitor"]
    assert mon and b"<NewSyncGroupIndex>0</NewSyncGroupIndex>" in mon[0]["body"], "sync group 0"


@pytest.mark.parametrize("snr,level", [(71, None), (59, "warn"), (30, "warn"), (29, "alert"), (10, "alert")])
def test_a_low_noise_margin_is_a_check(box, snr, level):
    st = state_of(profile(box, fx.dsl_services(snr_down=snr, snr_up=90)))
    found = [f for f in st["findings"] if f["kind"] == "line_snr_low"]
    assert [f["level"] for f in found] == ([level] if level else [])


def test_the_line_checks_are_not_made_while_the_line_is_down(box):
    svc = fx.dsl_services(snr_down=0, snr_up=0)
    svc[(fx.DSL, "X_AVM-DE_GetDSLInfo")]["NewLinkStatus"] = "Down"
    svc[(fx.DSL, "GetInfo")]["NewStatus"] = "Down"
    st = state_of(profile(box, svc))
    assert not [f for f in st["findings"] if f["kind"] == "line_snr_low"], "a line without sync has no margin to judge"


def test_the_extra_dsl_information_wins_over_the_basic_one(box):
    svc = fx.dsl_services()
    svc[(fx.DSL, "X_AVM-DE_GetDSLInfo")]["NewDownstreamCurrRate"] = "95000"
    st = state_of(profile(box, svc))
    assert st["internet"]["dsl"]["rate_down_kbit"] == 95000


# ---------------------------------------------------------------------------- optical line
def test_an_optical_line_is_read_from_the_service_the_box_describes(box):
    path = "/upnp/control/x_fibercfg"
    box.desc_xml = fx.tr64desc_xml(path)
    st = state_of(profile(box, fx.fiber_services("AON", fiber_path=path)))
    inet = st["internet"]
    assert inet["access"] == "fiber" and inet["dsl"] is None
    f = inet["fiber"]
    assert f["mode"] == "AON" and f["level_dbm"] == -19.5 and f["level_low_dbm"] == -28.0 and f["level_high_dbm"] == -8.0
    assert (f["tx_dbm"], f["resyncs"], f["showtime_min"], f["errors_rx"]) == (2.0, 1, 5000, 4)
    got = asked(box)
    assert (path, "GetInfo") in got and (path, "GetStatistics") in got
    assert (path, "GetInfoGPON") not in got, "the GPON reply only for a GPON line (anything else answers 401)"
    assert [r["path"] for r in box.requests if r["method"] == "GET" and "lua" not in r["path"]] == ["/tr64desc.xml"]


def test_a_gpon_line_adds_its_details_and_keeps_none_of_its_identifiers(box):
    st = state_of(profile(box, fx.fiber_services("GPON")))
    assert (fx.FIBER_PATH, "GetInfoGPON") in asked(box)
    f = st["internet"]["fiber"]
    assert f["mode"] == "GPON" and f["uni"] == "VEIP" and f["gem_ports"] == 3
    text = json.dumps(st) + repr(read.FritzboxReader(url=box.url, username=fx.USER, password=fx.PASSWORD).__dict__)
    for secret in fx.SECRETS:
        assert secret not in text
    assert "ONU" not in text and "77" not in json.dumps(st["internet"]["fiber"])


def test_the_path_of_the_optical_service_falls_back_to_the_usual_one(box):
    box.desc_xml = b"<root/>"
    profile(box, fx.fiber_services("AON", fiber_path=read.FIBER_DEFAULT_PATH))
    assert state_of(box)["internet"]["fiber"]["level_dbm"] == -19.5


@pytest.mark.parametrize("bad", ["/upnp/control/../deviceconfig", "/etc/passwd", "/upnp/control/a b", "http://198.51.100.1/upnp/control/x"])
def test_a_control_path_from_the_description_that_is_no_plain_path_is_never_used(box, bad):
    box.desc_xml = fx.tr64desc_xml(bad)
    profile(box, fx.fiber_services("AON", fiber_path=read.FIBER_DEFAULT_PATH))
    st = state_of(box)
    assert st["internet"]["fiber"]["level_dbm"] == -19.5
    assert all(bad not in p for p, _ in asked(box))


@pytest.mark.parametrize("level,kind,sev", [(-19500, None, None), (-26500, "fiber_level_low", "warn"), (-29000, "fiber_level_low", "alert"),
                                            (-9500, "fiber_level_high", "warn"), (-7000, "fiber_level_high", "alert")])
def test_an_optical_level_near_a_threshold_is_a_check(box, level, kind, sev):
    st = state_of(profile(box, fx.fiber_services("AON", level=level)))
    found = [(f["kind"], f["level"]) for f in st["findings"] if f["kind"].startswith("fiber_level")]
    assert found == ([(kind, sev)] if kind else [])


# ---------------------------------------------------------------------------- cable, IP client
def test_a_cable_line_has_its_kind_and_nothing_else(box):
    st = state_of(profile(box, fx.cable_services()))
    assert st["internet"]["access"] == "cable" and st["internet"]["dsl"] is None and st["internet"]["fiber"] is None
    assert st["wans"][0]["kind"] == "cable" and st["wans"][0]["rx_bps"] == 880_000
    paths = {p for p, _ in asked(box)}
    assert fx.DSL not in paths and fx.FIBER_PATH not in paths and not [r for r in box.requests if r["path"] == "/tr64desc.xml"]


def test_a_box_used_as_an_ip_client_has_no_internet_line_of_its_own(box):
    st = state_of(profile(box, fx.client_services()))
    assert st["internet"]["access"] == "ip_client" and st["internet"]["flow"] is None
    assert st["wans"] == [] and not [f for f in st["findings"] if f["kind"] == "wan_down"]


# ---------------------------------------------------------------------------- rights, releases without an action
def test_an_account_that_may_not_read_the_monitor_or_counters_still_shows_the_line(box):
    profile(box, fx.dsl_services())
    for action in ("X_AVM-DE_GetOnlineMonitor", "GetTotalBytesSent", "GetTotalBytesReceived"):
        box.faults[(fx.COMMON, action)] = 606
    r = reader(box)
    raw = r.collect()
    assert "flow" not in raw["internet"] and raw["internet"]["dsl"]["snr_down_db"] == 7.1
    assert "internet" in r.denied_areas and "internet" in raw["denied"]
    st = model.to_neutral(raw)
    assert [f["kind"] for f in st["findings"] if f["kind"] == "denied_internet"] == ["denied_internet"]
    assert "rx_bps" not in st["wans"][0]


def test_a_release_without_the_addon_information_reads_the_rest(box):
    svc = fx.dsl_services()
    del svc[(fx.COMMON, "X_AVM-DE_GetAddonInfos")]
    r = reader(profile(box, svc))
    raw = r.collect()
    assert raw["internet"]["link"]["access"] == "dsl" and raw["internet"]["link"]["sync_down_bps"] is None
    assert raw["internet"]["link"]["max_down_bps"] == 115_000_000
    assert "internet" not in r.denied_areas, "not offered is no refusal"


def test_a_box_that_offers_no_wan_service_at_all_gives_no_internet_part(box):
    raw = reader(box).collect()
    assert "internet" not in raw
    assert "internet" not in model.to_neutral(raw)


# ---------------------------------------------------------------------------- byte counters (32 bit, reset)
def counters(sent, recv, uptime=None, t=T0):
    return {"t": t, "sent": sent, "recv": recv, "uptime_s": uptime}


def test_counters_give_a_rate_from_two_readings():
    f = model.counter_flow(counters(1_000_000, 2_000_000, 100), counters(1_000_000 + 37_500_000, 2_000_000 + 375_000_000, 400, T0 + 300))
    assert f["up_bps"] == 1_000_000 and f["down_bps"] == 10_000_000 and f["source"] == "counters"


def test_the_32_bit_counter_overflow_is_counted_not_dropped():
    prev = counters(4_294_000_000, 4_290_000_000, 5000)
    cur = counters(4_000_000, 10_000_000, 5300, T0 + 300)       # both ran over 2**32 in between
    f = model.counter_flow(prev, cur)
    assert f["up_bps"] == round((4_000_000 + 2 ** 32 - 4_294_000_000) * 8 / 300) and f["down_bps"] == round((10_000_000 + 2 ** 32 - 4_290_000_000) * 8 / 300)


def test_a_new_connection_restarts_the_counter_at_zero():
    prev = counters(900_000_000, 3_000_000_000, 5000)
    cur = counters(6_000_000, 30_000_000, 100, T0 + 300)        # the connection is 100 s old: the counters hold 100 s of traffic
    f = model.counter_flow(prev, cur)
    assert f["up_bps"] == 480_000 and f["down_bps"] == 2_400_000


def test_a_lower_counter_without_a_new_connection_or_overflow_is_not_claimed():
    assert model.counter_flow(counters(100_000, 100_000, 500), counters(5_000, 5_000, 800, T0 + 300)) is None


def test_counters_that_stay_zero_mean_the_status_over_upnp_is_off():
    assert model.counter_flow(counters(0, 0, 100), counters(0, 0, 400, T0 + 300)) is None


def test_a_rate_above_what_the_line_can_carry_is_not_claimed():
    prev, cur = counters(0, 0, 100), counters(0, 4_000_000_000, 400, T0 + 300)       # 106 Mbit/s on a 50 Mbit/s line: it ran over more than once
    assert model.counter_flow(prev, cur, max_down_bps=50_000_000) is None
    assert model.counter_flow(prev, cur, max_down_bps=200_000_000)["down_bps"] > 0


def test_the_reader_falls_back_to_counters_and_needs_two_polls(box, monkeypatch):
    svc = fx.dsl_services()
    del svc[(fx.COMMON, "X_AVM-DE_GetOnlineMonitor")]
    svc[(fx.COMMON, "GetTotalBytesSent")] = {"NewTotalBytesSent": "1000000"}
    svc[(fx.COMMON, "GetTotalBytesReceived")] = {"NewTotalBytesReceived": "5000000"}
    r = reader(profile(box, svc))
    clock = [T0]
    monkeypatch.setattr(read, "now", lambda: clock[0])
    assert "flow" not in r.collect()["internet"], "one reading is no rate"
    clock[0] = T0 + 300
    box.answers[(fx.COMMON, "GetTotalBytesSent")] = {"NewTotalBytesSent": "38500000"}
    box.answers[(fx.COMMON, "GetTotalBytesReceived")] = {"NewTotalBytesReceived": "380000000"}
    flow = r.collect()["internet"]["flow"]
    assert flow["source"] == "counters" and flow["up_bps"] == 1_000_000 and flow["down_bps"] == 10_000_000


# ---------------------------------------------------------------------------- what is never kept
@pytest.mark.parametrize("services", [fx.dsl_services(), fx.fiber_services("GPON"), fx.fiber_services("AON"), fx.cable_services(), fx.client_services()],
                         ids=["dsl", "fiber-gpon", "fiber-aon", "cable", "client"])
def test_no_external_address_and_no_serial_number_in_anything_that_is_kept(box, services):
    r = reader(profile(box, services))
    raw = r.collect()
    st = model.to_neutral(raw)
    ev = model.topology_event(raw, T0)
    kept = json.dumps([raw, st, ev, repr(r._static), r._counters is None])
    for secret in fx.SECRETS:
        assert secret not in kept
    assert fx.EXTERNAL_IP.rsplit(".", 1)[0] not in kept


def test_only_get_actions_were_sent_for_the_internet_line(box):
    for services in (fx.dsl_services(), fx.fiber_services("GPON")):
        reader(profile(box, services)).collect()
    sent = {a for _, _, a in calls(box)}
    assert sent and all(a.startswith(("Get", "X_AVM-DE_Get")) for a in sent)
    assert not {a for a in sent if a.startswith(("Set", "X_AVM-DE_Set", "Add", "Delete", "Force", "Request", "Reboot"))}


def test_the_wan_entry_of_a_cable_line_is_a_cable_line_for_the_control_room(box):
    st = state_of(profile(box, fx.cable_services()))
    wan = st["wans"][0]
    assert wan["kind"] == "cable"


def test_the_line_part_is_picked_by_name_nothing_unknown_gets_through():
    raw = {"internet": {"link": {"access": "dsl", "external_ip": "203.0.113.5", "sync_down_bps": 5}, "dsl": {"snr_down_db": 7.0, "serial": "x"}}}
    inet = model.to_neutral(dict(raw, hosts=[]))["internet"]
    assert "external_ip" not in inet["link"] and "serial" not in inet["dsl"] and inet["dsl"]["snr_down_db"] == 7.0


def test_the_description_is_parsed_without_expanding_anything():
    assert model.parse_desc_control(fx.tr64desc_xml(), read.FIBER_STYPE) == fx.FIBER_PATH
    assert model.parse_desc_control(b'<!DOCTYPE x [<!ENTITY a "b">]><root/>', read.FIBER_STYPE) is None
    assert model.parse_desc_control(fx.tr64desc_xml(), "urn:dslforum-org:service:Nope:1") is None
    assert model.parse_desc_control(b"not xml", read.FIBER_STYPE) is None
