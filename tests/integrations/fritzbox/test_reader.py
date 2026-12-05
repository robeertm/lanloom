"""The read half against a local fake of the box's TR-064 interface: what is sent, what is refused, digest sign-in and
its pauses, error reasons, fallbacks, the poll cadence."""
import asyncio
import json
import re

import pytest

from lanloom.integrations import capabilities
from lanloom.integrations.fritzbox import read
from lanloom.integrations.transport import Forbidden, Transport
from lanloom.sources._common import SourceError

from . import fixtures as fx
from .fake_box import FakeBox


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


def reader(srv, **kw):
    args = {"url": srv.url, "username": fx.USER, "password": fx.PASSWORD}
    args.update(kw)
    return read.FritzboxReader(**args)


def calls(srv):
    return [(r["method"], r["path"], r["action"]) for r in srv.requests if r["method"] == "POST" and r["auth"] == "Digest"]


# ---------------------------------------------------------------------------- constructor
@pytest.mark.parametrize("kw", [{"url": ""}, {"url": None}, {"url": "ftp://x"}, {"url": "https://user:pw@x"}, {"url": "http://a b"},
                                {"url": "http://x:0"}, {"url": "http://x:99999"}, {"password": ""}, {"password": None},
                                {"username": ""}, {"username": 'a"b'}, {"username": "a\nb"}])
def test_bad_settings_are_refused(kw):
    args = {"url": "http://192.0.2.1", "username": fx.USER, "password": fx.PASSWORD}
    args.update(kw)
    with pytest.raises(SourceError) as e:
        read.FritzboxReader(**args)
    assert e.value.key == "source.family.config"


@pytest.mark.parametrize("url,base", [("http://192.0.2.1", "http://192.0.2.1:49000"), ("https://192.0.2.1/", "https://192.0.2.1:49443"),
                                      ("http://fritz.box", "http://fritz.box:49000"), ("http://192.0.2.1:8080", "http://192.0.2.1:8080"),
                                      ("http://[2001:db8::1]", "http://[2001:db8::1]:49000")])
def test_the_port_defaults_to_the_one_of_the_scheme(url, base):
    assert read.FritzboxReader(url=url, username="u", password="p")._base == base


def test_repr_str_and_state_hide_the_password(box):
    r = reader(box)
    r.collect()
    for text in (repr(r), str(r), repr(r._t), repr(read._LEDGER)):
        assert fx.PASSWORD not in text


# ---------------------------------------------------------------------------- the allow-list
def test_read_allow_list_holds_soap_rows_and_two_documents_only():
    assert read.ALLOW.write is False
    posts = [r for r in read.ALLOW.rules if r.method == "POST"]
    assert posts and all(r.soap is not None for r in posts)
    rows = {(r.path.pattern, k) for r in posts for k in r.soap}
    # hosts 2, device 1, lan 2, wan 3 (ip, ppp), user interface 1 (XF2), wireless 5 each, internet line (XF4): common 5, dsl 3, fibre 3
    assert len(rows) == 8 + 1 + 5 * len(read.WLANS) + 5 + 3 + 3 + 4
    assert all(re.fullmatch(r"(?:X_AVM-DE_)?Get\w*", action) for _, (_, action) in rows)
    with_args = {action: sorted(args) for r in posts for (_, action), args in r.soap.items() if args}
    assert with_args == {"GetGenericAssociatedDeviceInfo": ["NewAssociatedDeviceIndex"], "X_AVM-DE_GetOnlineMonitor": ["NewSyncGroupIndex"],
                         "GetGenericPortMappingEntry": ["NewPortMappingIndex"]}, \
        "three calls carry an argument: the index of a client, the sync group of the monitor and the index of a port forwarding"
    assert [r.method for r in read.ALLOW.rules if r.method != "POST"] == ["GET", "GET"]     # the two list documents, the box's public description


def body(service, action, **args):
    return {"service": service, "action": action, "args": args}


HOSTS = read.HOSTS
WANIP = read.WANIP


@pytest.mark.parametrize("method,path,payload", [
    # actions that change something, on the right path, with the right service
    ("POST", HOSTS[0], body(HOSTS[1], "SetHostName")),
    ("POST", HOSTS[0], body(HOSTS[1], "X_AVM-DE_SetHostNameByMACAddress")),
    ("POST", HOSTS[0], body(HOSTS[1], "X_AVM-DE_WakeOnLANByMACAddress")),
    ("POST", WANIP[0], body(WANIP[1], "ForceTermination")),
    ("POST", WANIP[0], body(WANIP[1], "RequestConnection")),
    ("POST", "/upnp/control/deviceconfig", body("urn:dslforum-org:service:DeviceConfig:1", "Reboot")),
    ("POST", "/upnp/control/deviceconfig", body("urn:dslforum-org:service:DeviceConfig:1", "GetInfo")),
    ("POST", "/upnp/control/wlanconfig1", body("urn:dslforum-org:service:WLANConfiguration:1", "SetEnable")),
    ("POST", "/upnp/control/x_contact", body("urn:dslforum-org:service:X_AVM-DE_OnTel:1", "GetCallList")),
    ("POST", "/upnp/control/x_auth", body("urn:dslforum-org:service:X_AVM-DE_Auth:1", "GetInfo")),
    ("POST", "/upnp/control/x_myfritz", body("urn:dslforum-org:service:X_AVM-DE_MyFritz:1", "GetInfo")),
    # what is forbidden for good (XF1): keys and passwords, call lists, the system log, smart home, the undocumented pages
    ("POST", "/upnp/control/wlanconfig1", body("urn:dslforum-org:service:WLANConfiguration:1", "GetSecurityKeys")),
    ("POST", "/upnp/control/wlanconfig1", body("urn:dslforum-org:service:WLANConfiguration:1", "GetSSID")),
    ("POST", "/upnp/control/wlanconfig1", body("urn:dslforum-org:service:WLANConfiguration:1", "GetSpecificAssociatedDeviceInfo")),
    ("POST", "/upnp/control/wlanconfig1", body("urn:dslforum-org:service:WLANConfiguration:1", "X_AVM-DE_GetWLANHybridMode")),
    ("POST", "/upnp/control/wlanconfig1", body("urn:dslforum-org:service:WLANConfiguration:1", "GetBeaconAdvertisement")),
    ("POST", "/upnp/control/wlanconfig1", body("urn:dslforum-org:service:WLANConfiguration:1", "SetSecurityKeys", NewKeyPassphrase="x")),
    ("POST", "/upnp/control/wlanconfig1", body("urn:dslforum-org:service:WLANConfiguration:1", "X_AVM-DE_SetWLANGlobalEnable", NewX_AVM_DE_WLANGlobalEnable="0")),
    ("POST", "/upnp/control/wlanconfig5", body("urn:dslforum-org:service:WLANConfiguration:5", "GetInfo")),
    ("POST", "/upnp/control/wlanconfig2", body("urn:dslforum-org:service:WLANConfiguration:1", "GetInfo")),
    ("POST", "/upnp/control/wlanconfig1", body("urn:dslforum-org:service:WLANConfiguration:1", "GetInfo", NewX="1")),
    # the one call with an argument: the index must be a number below 64, and it must be there
    ("POST", "/upnp/control/wlanconfig1", body("urn:dslforum-org:service:WLANConfiguration:1", "GetGenericAssociatedDeviceInfo")),
    ("POST", "/upnp/control/wlanconfig1", body("urn:dslforum-org:service:WLANConfiguration:1", "GetGenericAssociatedDeviceInfo", NewAssociatedDeviceIndex="64")),
    ("POST", "/upnp/control/wlanconfig1", body("urn:dslforum-org:service:WLANConfiguration:1", "GetGenericAssociatedDeviceInfo", NewAssociatedDeviceIndex="-1")),
    ("POST", "/upnp/control/wlanconfig1", body("urn:dslforum-org:service:WLANConfiguration:1", "GetGenericAssociatedDeviceInfo", NewAssociatedDeviceIndex="1; reboot")),
    ("POST", "/upnp/control/wlanconfig1", body("urn:dslforum-org:service:WLANConfiguration:1", "GetGenericAssociatedDeviceInfo", NewAssociatedDeviceIndex=1)),
    ("POST", "/upnp/control/wlanconfig1", body("urn:dslforum-org:service:WLANConfiguration:1", "GetGenericAssociatedDeviceInfo", NewAssociatedDeviceIndex="1", NewX="2")),
    ("GET", "/wlandevicelist.lua", None), ("GET", "/wlandevicelist.lua?sid=0123", None), ("GET", "/wlandevicelist.lua?sid=0123456789abcdef&x=1", None),
    ("GET", "/wlankeys.lua?sid=0123456789abcdef", None), ("GET", "/a/b/wlandevicelist.lua?sid=0123456789abcdef", None),
    # the internet line (XF4): reads only, by name; no setter, no reconnect, no packet counters, nothing with another argument
    # port forwardings (XF7): read by index only; never add, delete or look up one by its external port; the index stays below 64
    ("POST", WANIP[0], body(WANIP[1], "AddPortMapping", NewExternalPort="22")),
    ("POST", WANIP[0], body(WANIP[1], "DeletePortMapping", NewExternalPort="22", NewProtocol="TCP")),
    ("POST", WANIP[0], body(WANIP[1], "GetSpecificPortMappingEntry", NewExternalPort="22", NewProtocol="TCP")),
    ("POST", WANIP[0], body(WANIP[1], "GetGenericPortMappingEntry")),
    ("POST", WANIP[0], body(WANIP[1], "GetGenericPortMappingEntry", NewPortMappingIndex="64")),
    ("POST", read.WANPPP[0], body(read.WANPPP[1], "AddPortMapping", NewExternalPort="22")),
    ("POST", read.WANPPP[0], body(read.WANPPP[1], "GetGenericPortMappingEntry", NewPortMappingIndex="-1")),
    ("POST", read.WANCOMMON[0], body(read.WANCOMMON[1], "X_AVM-DE_SetWANAccessType", NewAccessType="DSL")),
    ("POST", read.WANCOMMON[0], body(read.WANCOMMON[1], "X_AVM-DE_GetActiveProvider")),
    ("POST", read.WANCOMMON[0], body(read.WANCOMMON[1], "GetCommonLinkProperties", NewX="1")),
    ("POST", read.WANCOMMON[0], body(read.WANCOMMON[1], "X_AVM-DE_GetOnlineMonitor")),
    ("POST", read.WANCOMMON[0], body(read.WANCOMMON[1], "X_AVM-DE_GetOnlineMonitor", NewSyncGroupIndex="1")),
    ("POST", read.WANCOMMON[0], body(read.WANCOMMON[1], "X_AVM-DE_GetOnlineMonitor", NewSyncGroupIndex="0; reboot")),
    ("POST", read.WANDSL[0], body(read.WANDSL[1], "X_AVM-DE_GetDSLDiagnoseInfo")),
    ("POST", read.WANDSL[0], body(read.WANDSL[1], "SetEnable", NewEnable="0")),
    ("POST", read.WANIP[0], body(read.WANIP[1], "X_AVM-DE_SetIPv6Config")),
    ("POST", read.WANDSL[0], body(read.WANCOMMON[1], "GetCommonLinkProperties")),
    ("POST", "/upnp/control/wanfiber", body(read.FIBER_STYPE, "SetInfo")),
    ("POST", "/upnp/control/wanfiber", body(read.FIBER_STYPE, "GetInfoGPON", NewX="1")),
    ("POST", "/upnp/control/wan fiber", body(read.FIBER_STYPE, "GetInfo")),
    ("POST", "/upnp/control/wanfiber/../deviceconfig", body(read.FIBER_STYPE, "GetInfo")),
    ("POST", "/upnp/control/wanfiber", body("urn:dslforum-org:service:DeviceConfig:1", "Reboot")),
    ("POST", read.USERIF[0], body(read.USERIF[1], "X_AVM-DE_DoUpdate")),               # starts a firmware update: never
    ("POST", read.USERIF[0], body(read.USERIF[1], "X_AVM-DE_CheckUpdate")),            # asks the box to look for one: never (a change of state)
    ("POST", read.USERIF[0], body(read.USERIF[1], "SetDefaultPassword")),
    ("POST", "/upnp/control/deviceinfo", body(read.DEVICEINFO[1], "GetDeviceLog")),
    ("POST", "/upnp/control/deviceinfo", body(read.DEVICEINFO[1], "X_AVM-DE_GetDeviceLogPath")),
    ("POST", "/upnp/control/deviceinfo", body(read.DEVICEINFO[1], "GetSecurityPort")),
    ("POST", "/upnp/control/x_contact", body("urn:dslforum-org:service:X_AVM-DE_OnTel:1", "X_AVM-DE_GetCallList")),
    ("POST", "/upnp/control/x_contact", body("urn:dslforum-org:service:X_AVM-DE_OnTel:1", "GetPhonebook")),
    ("POST", "/upnp/control/x_homeauto", body("urn:dslforum-org:service:X_AVM-DE_Homeauto:1", "GetInfo")),
    ("POST", "/upnp/control/deviceconfig", body("urn:dslforum-org:service:DeviceConfig:1", "X_AVM-DE_GetConfigFile")),
    ("GET", "/webservices/homeautoswitch.lua?sid=0123456789abcdef&switchcmd=getdevicelistinfos", None),
    ("GET", "/calllist.lua?sid=0123456789abcdef&max=10", None),
    # a read action, but with another service type, with an argument, or without the three fields
    ("POST", HOSTS[0], body(WANIP[1], "X_AVM-DE_GetHostListPath")),
    ("POST", HOSTS[0], body(HOSTS[1], "X_AVM-DE_GetHostListPath", NewIndex="1")),
    ("POST", HOSTS[0], body(HOSTS[1], "GetGenericHostEntry", NewIndex="1")),
    ("POST", HOSTS[0], {"service": HOSTS[1], "action": "X_AVM-DE_GetHostListPath"}),
    ("POST", HOSTS[0], {"service": HOSTS[1], "action": "X_AVM-DE_GetHostListPath", "args": {}, "extra": 1}),
    ("POST", HOSTS[0], {"service": 1, "action": 2, "args": {}}),
    ("POST", HOSTS[0], {"service": HOSTS[1], "action": "X_AVM-DE_GetHostListPath", "args": []}),
    ("POST", HOSTS[0], None), ("POST", HOSTS[0], "<xml/>"), ("POST", HOSTS[0], b"<xml/>"),
    ("PUT", HOSTS[0], body(HOSTS[1], "X_AVM-DE_GetHostListPath")), ("DELETE", HOSTS[0], None), ("PATCH", HOSTS[0], {}),
    # paths
    ("POST", "/upnp/control/hosts/../deviceconfig", body(HOSTS[1], "X_AVM-DE_GetHostListPath")),
    ("POST", "/upnp/control/hosts?x=1", body(HOSTS[1], "X_AVM-DE_GetHostListPath")),
    ("GET", "/tr64desc.xml?x=1", None), ("GET", "/igddesc.xml", None), ("GET", "/", None), ("GET", "/login_sid.lua", None),
    ("GET", "/hostlist.lua", None), ("GET", "/hostlist.lua?sid=0123", None), ("GET", "/hostlist.lua?sid=0123456789abcdef&x=1", None),
    ("GET", "/hostlist.lua?sid=0123456789ABCDEF", None), ("GET", "/calllist.lua?sid=0123456789abcdef", None),
    ("GET", "/../hostlist.lua?sid=0123456789abcdef", None), ("GET", "/a/b/hostlist.lua?sid=0123456789abcdef", None),
    ("GET", "/hostlist.lua?sid=0123456789abcdef", {"a": 1}),
    ("GET", "/data.lua?sid=0123456789abcdef", None),
])
def test_everything_but_the_table_is_refused_before_a_byte_is_sent(box, method, path, payload):
    t = Transport(box.url, read.ALLOW, digest=lambda: (fx.USER, fx.PASSWORD))
    with pytest.raises(Forbidden):
        t.request(method, path, payload)
    assert box.requests == [] and t.refused == 1 and t.sent == 0


def test_the_allowed_rows_are_sent_as_checked_envelopes(box):
    t = Transport(box.url, read.ALLOW, digest=lambda: (fx.USER, fx.PASSWORD))
    status, _, data = t.request("POST", HOSTS[0], body(HOSTS[1], "X_AVM-DE_GetHostListPath"))
    assert status == 200 and b"hostlist.lua?sid=" in data
    rec = [r for r in box.requests if r["auth"] == "Digest"][0]
    assert rec["headers"]["SOAPACTION"] == '"%s#X_AVM-DE_GetHostListPath"' % HOSTS[1]
    assert rec["headers"]["Content-Type"].startswith("text/xml")
    assert rec["body"].count(b"<u:X_AVM-DE_GetHostListPath ") == 1 and b"<s:Body>" in rec["body"]


def test_a_forbidden_request_in_the_reader_is_a_reason_key(box):
    r = reader(box)
    with pytest.raises(SourceError) as e:
        r._send("POST", "/upnp/control/deviceconfig", body("urn:dslforum-org:service:DeviceConfig:1", "Reboot"))
    assert e.value.key == "source.family.refused" and box.requests == []


def test_a_list_path_that_does_not_match_is_never_fetched(box):
    r = reader(box)
    for path in (None, "", "http://198.51.100.1/hostlist.lua?sid=0123456789abcdef", "/data.lua?sid=0123456789abcdef", "/hostlist.lua?sid=x"):
        assert r._document(path, "text/xml") is None
    assert box.requests == []


# ---------------------------------------------------------------------------- one full read
def test_collect_reads_hosts_mesh_and_the_box_with_get_calls_only(box):
    raw = reader(box).collect()
    assert [h["name"] for h in raw["hosts"]][:2] == ["Repeater upstairs", "NAS"]
    assert raw["mesh"]["nodes"][0]["uid"] == "n-box"
    assert raw["info"] == {"model": "FRITZ!Box 7590", "firmware": "7.57", "uptime_s": 864000}
    assert raw["lan"]["ip"] == fx.BOX_IP and raw["lan"]["dhcp"] is True and raw["lan_mac"] == fx.BOX
    assert [(w["kind"], w["status"]) for w in raw["wans"]] == [("ip", "Connected"), ("ppp", "Unconfigured")]
    assert {(m, p) for m, p, _ in calls(box)} == {("POST", p) for p in (HOSTS[0], read.DEVICEINFO[0], read.LAN[0], read.LANIF[0], read.WANIP[0], read.WANPPP[0], read.USERIF[0], read.WANCOMMON[0]) + tuple(w[0] for w in read.WLANS)}
    assert all(a.startswith(("Get", "X_AVM-DE_Get")) for _, _, a in calls(box))
    assert {r["method"] for r in box.requests} == {"GET", "POST"}
    assert raw["ui"] == {"update": True, "version": "7.58"}, "the offered firmware: yes or no and which one, nothing else"
    assert "SERIAL-DO-NOT-KEEP" not in repr(raw) and "log line" not in repr(raw) and "do-not-keep" not in repr(raw)


def test_the_digest_challenge_is_answered_once_and_reused(box):
    r = reader(box)
    r.collect()
    first = [x for x in box.requests if x["method"] == "POST"]
    assert first[0]["auth"] == "" and all(x["auth"] == "Digest" for x in first[1:]), "one challenge, then every call carries the answer"
    assert r._t.challenges == 1 and box.bad_attempts == 0 and box.good_calls == 8 + 1 + 5 + 2 + len(read.WLANS), "8 calls, 2 for the port forwardings (XF7: count and first entry, both unknown to this box), 1 for the user interface (XF2), 5 for the internet line (a box without the service answers none) and one try per wireless service"


def test_a_stale_nonce_is_answered_again_without_a_refusal(box):
    r = reader(box)
    r.collect(light=True)
    box.stale_next = True
    r.collect(light=True)
    assert r._t.challenges == 2 and box.bad_attempts == 0
    assert read._LEDGER[r._lkey][1] == 0.0, "no pause: the box only wanted a fresh nonce"


def test_the_light_poll_asks_only_hosts_and_mesh_after_the_first_full_one(box):
    r = reader(box)
    r.collect(light=True)                        # nothing static yet: reads everything once
    box.requests.clear()
    raw = r.collect(light=True)
    paths = {x["path"].split("?")[0] for x in box.requests}
    assert paths == {HOSTS[0], "/hostlist.lua", "/meshlist.lua"}
    assert raw["info"]["model"] == "FRITZ!Box 7590" and raw["lan_mac"] == fx.BOX, "the static part comes from the last full poll"
    box.requests.clear()
    r.collect(light=False)
    assert read.DEVICEINFO[0] in {x["path"] for x in box.requests}


# ---------------------------------------------------------------------------- sign-in problems
def test_a_wrong_password_is_one_refused_sign_in_then_a_pause(box):
    r = reader(box, password="wrong")
    with pytest.raises(SourceError) as e:
        r.collect()
    assert e.value.key == "source.family.auth_failed"
    sent = len(box.requests)
    assert box.bad_attempts == 1
    for _ in range(3):
        with pytest.raises(SourceError) as e:
            r.collect()
        assert e.value.key == "source.family.paused"
    assert len(box.requests) == sent, "paused: not one more request, so the box never starts delaying logins"
    assert box.bad_attempts == 1


def test_the_pause_is_shared_by_every_reader_of_the_same_account_and_ends(box, monkeypatch):
    with pytest.raises(SourceError):
        reader(box, password="wrong").collect()
    other = reader(box, password="wrong")
    with pytest.raises(SourceError) as e:
        other.collect()
    assert e.value.key == "source.family.paused"
    ok = reader(box)                              # another password = another account key: not paused
    assert ok.collect()["hosts"]
    t0 = __import__("time").time()
    monkeypatch.setattr(read.time, "time", lambda: t0 + read.PAUSE_AFTER_REFUSAL_S + 5)
    with pytest.raises(SourceError) as e:
        other.collect()
    assert e.value.key == "source.family.auth_failed"


def test_fresh_sign_ins_are_capped_per_hour(box, monkeypatch):
    monkeypatch.setattr(read, "LOGINS_PER_HOUR", 2)
    r = reader(box)
    r.collect(light=True)
    for _ in range(2):
        box.stale_next = True
        try:
            r.collect(light=True)
        except SourceError as exc:
            assert exc.key == "source.family.paused"
    with pytest.raises(SourceError) as e:
        r.collect(light=True)
    assert e.value.key == "source.family.paused"


# ---------------------------------------------------------------------------- reasons and fallbacks
def test_the_interface_switched_off_is_not_an_answer_the_reader_understands(box):
    box.mode = "tr064_off"
    with pytest.raises(SourceError) as e:
        reader(box).collect()
    assert e.value.key == "source.family.protocol"


def test_an_unreachable_box_is_a_reason_key():
    with pytest.raises(SourceError) as e:
        read.FritzboxReader(url="http://127.0.0.1:9", username="u", password="p", timeout=1).collect()
    assert e.value.key == "source.family.unreachable"


def test_a_box_that_answers_html_is_a_protocol_problem(box):
    box.mode = "http"
    with pytest.raises(SourceError) as e:
        reader(box).collect()
    assert e.value.key == "source.family.protocol"


# ---------------------------------------------------------------------------- reading by rights (XF1)
# Sources of the rights used below: AVM "TR-064 - First Steps" v60 (2026-03-26) section 6.1 - Hosts:X_AVM-DE_GetHostListPath
# and X_AVM-DE_GetMeshListPath need "C or A or P"; DeviceInfo:GetInfo, LANHostConfigManagement:GetInfo,
# LANEthernetInterfaceConfig:GetInfo and WANIPConnection/WANPPPConnection:GetStatusInfo need "C" (the right *FRITZ!Box
# settings*) - and "TR-064_Hosts.pdf" v32 sections 2.14/2.15 ("Required rights: App or Phone"); an authenticated user
# without the right gets UPnP error 606 (First Steps 6.1), HTTP 503 can replace 401 when too many unauthenticated requests
# come from one client (First Steps 4.1.1). The mesh fields (device_model, device_firmware_version, ip_addresses,
# mesh_role, node_interfaces ...) were checked against AVM's Mesh-Topology_Schema_v8.7.json.
SETTINGS_ONLY = [(read.DEVICEINFO[0], "GetInfo"), (read.LAN[0], "GetInfo"), (read.LANIF[0], "GetInfo"),
                 (read.WANIP[0], "GetStatusInfo"), (read.WANPPP[0], "GetStatusInfo")]


def app_phone_profile(srv, code=606):
    """A user with the right for apps/phone only: the five actions that need the settings right answer 606."""
    for key in SETTINGS_ONLY:
        srv.faults[key] = code


def test_an_account_without_the_right_for_the_host_list_is_denied(box):
    box.faults[(HOSTS[0], "X_AVM-DE_GetHostListPath")] = 606
    with pytest.raises(SourceError) as e:
        reader(box).collect()
    assert e.value.key == "source.family.forbidden"
    box.faults[(HOSTS[0], "X_AVM-DE_GetHostListPath")] = 403          # a plain HTTP 403 means the same
    with pytest.raises(SourceError) as e:
        reader(box).collect()
    assert e.value.key == "source.family.forbidden"


def test_the_full_right_reads_everything_and_the_scope_is_full(box):
    r = reader(box)
    assert asyncio.run(r.account_scope()) == "unknown", "nothing is tried extra: before the first poll the rights are not known"
    assert box.requests == []
    raw = r.collect()
    assert r.denied_areas == () and r.unusable_areas == ()
    assert {"hosts", "mesh", "info", "lan", "lan_mac", "wans"} <= set(raw)
    assert asyncio.run(r.account_scope()) == "full"
    assert [x for x in calls(box) if x[2] == "GetInfo"], "the settings actions were asked in the same poll"


def test_the_right_for_apps_only_shows_the_topology_and_names_what_is_missing(box):
    app_phone_profile(box)
    r = reader(box)
    raw = r.collect()
    assert r.denied_areas == ("device", "lan", "wan")
    assert raw["hosts"] and raw["mesh"]["nodes"] and "info" not in raw and "lan" not in raw and raw["wans"] == []
    assert asyncio.run(r.account_scope()) == "partial" and raw["denied"] == ["device", "lan", "wan"]
    ev = asyncio.run(r.poll(light=False))
    assert [e["type"] for e in ev] == ["topology", "config"]
    top, cfg = ev
    assert [f["kind"] for f in cfg["state"]["findings"]] == ["update_available", "denied_device", "denied_lan", "denied_wan"]
    assert len(top["clients"]) == 4 and {d["name"] for d in top["devices"]} >= {"FRITZ!Box 7590", "Repeater upstairs"}
    box_row = next(e for e in cfg["state"]["equipment"] if e["kind"] == "router")
    assert box_row["model"] == "FRITZ!Box 7590" and box_row["firmware"] == "7.57" and box_row["stats"]["uptime_s"] is None
    assert cfg["state"]["controller"]["version"] == "7.57" and cfg["state"]["wans"] == []
    assert "wans" not in cfg["capabilities"]["read"]


def test_the_mesh_master_gives_model_and_firmware_in_the_current_schema(box):
    """Schema v8.7: the address list is ``ip_addresses`` (value with prefix) and the firmware carries a build number."""
    app_phone_profile(box)
    doc = json.loads(fx.mesh_json())
    for n in doc["nodes"]:
        n["ip_addresses"] = [{"version": "V6", "value": "fe80::1/64", "attributes": ["LINK_LOCAL"]},
                             {"version": "V4", "value": n.pop("ip_address") + "/24", "attributes": ["DHCP"]}]
        if n["device_firmware_version"]:
            n["device_firmware_version"] = "154.07.57-12345"
    box.mesh_json = json.dumps(doc).encode()
    ev = asyncio.run(reader(box).poll(light=False))
    box_row = next(e for e in ev[1]["state"]["equipment"] if e["kind"] == "router")
    assert box_row["firmware"] == "7.57" and ev[1]["state"]["controller"]["version"] == "7.57"
    assert box_row["mgmt_ip"] is None, "no home network settings: the box address is not guessed"
    assert {d["name"]: d["ip"] for d in ev[0]["devices"]}["Repeater upstairs"] == "192.168.178.2"


def test_every_action_is_read_on_its_own(box):
    box.faults[(read.LAN[0], "GetInfo")] = 606
    r = reader(box)
    raw = r.collect()
    assert r.denied_areas == ("lan",) and "lan" not in raw and raw["lan_mac"] == fx.BOX, "the LAN interface is another action"
    assert raw["info"]["model"] == "FRITZ!Box 7590" and [w["kind"] for w in raw["wans"]] == ["ip", "ppp"]
    assert asyncio.run(r.account_scope()) == "partial"


def test_an_http_403_on_a_settings_action_leaves_only_that_area_out(box):
    box.faults[(read.DEVICEINFO[0], "GetInfo")] = 403
    r = reader(box)
    raw = r.collect()
    assert r.denied_areas == ("device",) and "info" not in raw and raw["hosts"]


def test_a_denied_mesh_list_is_asked_again_only_on_a_full_poll(box):
    box.faults[(HOSTS[0], "X_AVM-DE_GetMeshListPath")] = 606
    r = reader(box)
    raw = r.collect(light=True)
    assert "mesh" not in raw and r.denied_areas == ("mesh",)
    box.requests.clear()
    r.collect(light=True)
    assert [a for _, _, a in calls(box)] == ["X_AVM-DE_GetHostListPath"], "the rights do not change in a minute"
    box.faults.clear()
    box.requests.clear()
    assert "mesh" in r.collect(light=False) and r.denied_areas == ()
    assert asyncio.run(r.account_scope()) == "full"


def test_the_status_says_running_but_limited_and_names_the_areas(box):
    app_phone_profile(box)
    events = []

    async def go():
        r = reader(box, interval=5.0)
        task = asyncio.create_task(r.run(events.append))
        for _ in range(100):
            await asyncio.sleep(0.1)
            if any(e["type"] == "status" for e in events):
                break
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    asyncio.run(go())
    st = [e for e in events if e["type"] == "status"]
    assert st and st[0]["ok"] is True and st[0]["key"] == "source.family.limited"
    assert st[0]["params"] == {"areas": "device,lan,wan"}


def test_the_status_is_plain_ok_with_the_full_right(box):
    events = []

    async def go():
        r = reader(box, interval=5.0)
        task = asyncio.create_task(r.run(events.append))
        for _ in range(100):
            await asyncio.sleep(0.1)
            if any(e["type"] == "status" for e in events):
                break
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    asyncio.run(go())
    st = [e for e in events if e["type"] == "status"]
    assert st and st[0]["ok"] is True and st[0]["key"] == "source.family.ok" and "params" not in st[0]


def test_the_connection_test_names_the_missing_areas_but_succeeds(box):
    app_phone_profile(box)
    ok, key, details = asyncio.run(reader(box).test())
    assert ok and key == "source.family.ok"
    assert details["denied"] == ["device", "lan", "wan"] and details["model"] == "FRITZ!Box 7590" and details["version"] == "7.57"


def test_a_user_with_no_right_at_all_is_denied_on_the_host_list(box):
    box.faults[(HOSTS[0], "X_AVM-DE_GetHostListPath")] = 606
    app_phone_profile(box)
    r = reader(box)
    with pytest.raises(SourceError) as e:
        r.collect()
    assert e.value.key == "source.family.forbidden"
    assert asyncio.run(r.account_scope()) == "unknown", "no poll finished"


def test_the_old_all_or_nothing_behaviour_is_gone(box):
    """The first version threw ``forbidden`` as soon as the device information was refused and showed nothing."""
    box.faults[(read.DEVICEINFO[0], "GetInfo")] = 606
    assert reader(box).collect()["hosts"]


# ---------------------------------------------------------------------------- the brake of the box (HTTP 503)
def test_a_503_pauses_with_growing_steps_and_is_never_a_refused_sign_in(box, monkeypatch):
    t0 = __import__("time").time()
    now = [t0]
    monkeypatch.setattr(read.time, "time", lambda: now[0])
    r = reader(box)
    waits = []
    for _ in range(4):
        box.busy_next = 1
        with pytest.raises(SourceError) as e:
            r.collect(light=True)
        assert e.value.key == "source.family.busy"
        waits.append(read._BRAKE[r._lkey][1] - now[0])
        sent = len(box.requests)
        with pytest.raises(SourceError) as e:                      # inside the pause: not one request, whatever the poller does
            r.collect(light=True)
        assert e.value.key == "source.family.busy" and len(box.requests) == sent
        now[0] += waits[-1] + 1
    assert waits == [60.0, 300.0, 900.0, 900.0]
    assert box.bad_attempts == 0
    assert read._LEDGER[r._lkey][1] == 0.0, "no sign-in pause: the box is busy, the password is not wrong"
    assert r.collect(light=True)["hosts"], "after the pause the box is asked again"
    assert read._BRAKE[r._lkey][0] == 0, "an answer starts the steps over"
    box.busy_next = 1
    with pytest.raises(SourceError):
        r.collect(light=True)
    assert read._BRAKE[r._lkey][1] - now[0] == 60.0


def test_a_503_on_the_list_document_brakes_as_well(box):
    r = reader(box)
    r.collect(light=True)
    orig = box._handle

    def handle(h, method, raw):                       # the call answers, the document behind it is the box's 503
        if method == "GET":
            box.busy_next = 1
        return orig(h, method, raw)

    box._handle = handle
    with pytest.raises(SourceError) as e:
        r.collect(light=True)
    box._handle = orig
    assert e.value.key == "source.family.busy"
    assert read._BRAKE[r._lkey][0] == 1 and box.bad_attempts == 0


def test_a_503_is_neither_a_protocol_error_nor_an_unreachable_box_in_the_test(box):
    box.busy_next = 1
    ok, key, _ = asyncio.run(reader(box).test())
    assert not ok and key == "source.family.busy"


# ---------------------------------------------------------------------------- answers that are not usable (714, 820 ...)
@pytest.mark.parametrize("code", [714, 820, 866, 867, 868])
def test_an_answer_that_is_not_usable_leaves_the_area_out_and_goes_on(box, code):
    box.faults[(read.WANIP[0], "GetStatusInfo")] = code
    box.faults[(read.DEVICEINFO[0], "GetInfo")] = code
    r = reader(box)
    raw = r.collect()
    assert raw["hosts"] and raw["mesh"] and "info" not in raw
    assert [w["kind"] for w in raw["wans"]] == ["ppp"], "the other WAN action still answered"
    assert r.unusable_areas == ("device", "wan") and r.denied_areas == ()
    assert asyncio.run(r.account_scope()) == "full", "not usable is not a missing right"
    assert read._LEDGER.get(r._lkey, ([], 0.0))[1] == 0.0 and read._BRAKE.get(r._lkey, [0, 0.0])[1] == 0.0


def test_the_host_list_answered_unusable_is_a_protocol_problem_not_a_missing_right(box):
    box.faults[(HOSTS[0], "X_AVM-DE_GetHostListPath")] = 820
    with pytest.raises(SourceError) as e:
        reader(box).collect()
    assert e.value.key == "source.family.protocol"


def test_the_table_of_calls_is_only_get_actions_of_known_services():
    forbidden = ("Security", "SSID", "Key", "Password", "Call", "Phonebook", "Log", "Homeauto", "Config", "Set", "Delete")   # "Add" as a verb is checked below: GetAddonInfos only reads
    for service, actions in read.CALLS.items():
        for action in actions:
            assert re.fullmatch(r"(?:X_AVM-DE_)?Get(?:Info|StatusInfo|HostListPath|MeshListPath|WLANExtInfo|WLANDeviceListPath|TotalAssociations|CommonLinkProperties|AddonInfos|OnlineMonitor|TotalBytesSent|TotalBytesReceived|StatisticsTotal|DSLInfo|Statistics|InfoGPON|PortMappingNumberOfEntries|GenericPortMappingEntry)", action), action
            assert not any(w in action for w in forbidden), action
            assert not re.search(r"(?:Get|Set)?Add[A-Z]", action.replace("GetAddonInfos", "")), action
    assert "(?:hostlist|meshlist)" in read.LIST_PATH_RE and "data" not in read.LIST_PATH_RE


def test_a_release_without_the_mesh_list_still_shows_the_hosts(box):
    box.faults[(HOSTS[0], "X_AVM-DE_GetMeshListPath")] = 401
    r = reader(box)
    raw = r.collect()
    assert "mesh" not in raw and raw["hosts"] and "mesh" not in r.last_areas
    ev = asyncio.run(r.poll(light=False))
    assert [e["type"] for e in ev] == ["topology", "config"] and ev[1]["state"]["controller"]["mesh"] is False


def test_a_mesh_list_that_is_not_json_or_has_no_nodes_is_left_out(box):
    for doc in (b"<html/>", b"[]", b'{"nodes": 3}', b"{}"):
        box.mesh_json = doc
        assert "mesh" not in reader(box).collect()


def test_a_missing_wan_service_leaves_the_internet_state_out(box):
    box.answers.pop(("/upnp/control/wanipconnection1", "GetStatusInfo"))
    box.answers.pop(("/upnp/control/wanpppconn1", "GetStatusInfo"))
    r = reader(box)
    ev = asyncio.run(r.poll())
    cfg = ev[1]
    assert cfg["state"]["wans"] == [] and "wans" not in cfg["capabilities"]["read"]


def test_a_host_list_that_is_not_a_list_is_a_protocol_problem(box):
    box.hosts_xml = b"<html><body>nope</body></html>"
    with pytest.raises(SourceError) as e:
        reader(box).collect()
    assert e.value.key == "source.family.protocol"


def test_a_host_list_with_an_entity_bomb_is_refused(box):
    box.hosts_xml = b'<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaaaaaaaa">]><List><Item><HostName>&a;</HostName></Item></List>'
    with pytest.raises(SourceError) as e:
        reader(box).collect()
    assert e.value.key == "source.family.protocol"


# ---------------------------------------------------------------------------- events, capabilities, contract
def test_poll_makes_a_topology_event_and_on_a_full_poll_a_config_event(box):
    r = reader(box)
    light = asyncio.run(r.poll(light=True))
    assert [e["type"] for e in light] == ["topology"]
    full = asyncio.run(r.poll(light=False))
    assert [e["type"] for e in full] == ["topology", "config"]
    cfg = full[1]
    assert cfg["family"] == "fritzbox" and cfg["source"] == "family" and cfg["capabilities"]["write"] == {}
    assert cfg["capabilities"]["api"]["version"] == "7.57"
    assert {"inventory", "clients", "topology", "networks", "wans", "stats"} == set(cfg["capabilities"]["read"])
    assert cfg["state"]["controller"]["class"] == "home_router"


def test_the_capabilities_only_ever_narrow():
    caps = capabilities.validate(read.CAPABILITIES, "fritzbox")
    assert caps["write"] == {} and caps["limits"]["logins_per_hour"] == 60


def test_the_connection_test_reports_a_summary(box):
    ok, key, details = asyncio.run(reader(box).test())
    assert ok and key == "source.family.ok"
    assert details == {"version": "7.57", "model": "FRITZ!Box 7590", "operating_mode": "router", "devices": 5, "equipment": 2, "mesh": True}
    assert "SERIAL" not in repr(details) and fx.PASSWORD not in repr(details)


def test_the_connection_test_names_a_refused_sign_in(box):
    ok, key, _ = asyncio.run(reader(box, password="wrong").test())
    assert not ok and key == "source.family.auth_failed"


def test_the_account_scope_is_unknown(box):
    assert asyncio.run(reader(box).account_scope()) == "unknown"
