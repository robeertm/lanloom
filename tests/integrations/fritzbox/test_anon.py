"""The reading without an account: the box's two descriptions for the setup assistant, the UPnP gateway counters of
stage 0, and the proof that nothing here ever signs in or asks for more than the positive list."""
import asyncio
import re

import pytest

from lanloom import setup_assist
from lanloom.integrations import transport
from lanloom.integrations.fritzbox import anon, model, read
from lanloom.sources._common import SourceError

from .fake_description import FakeDescriptions


@pytest.fixture()
def box():
    b = FakeDescriptions()
    yield b
    b.stop()


def ip_port(b):
    return b.url.rsplit(":", 1)[0].replace("http://", ""), int(b.url.rsplit(":", 1)[1])


def probe_at(b, **kw):
    t = transport.Transport(b.url, anon.ALLOW, timeout=3)
    return t


def run_probe(b):
    # the probe asks port 49000 of an address; the stand-in listens on a free port, so drive the same steps by hand
    t = transport.Transport(b.url, anon.ALLOW, timeout=3)
    docs = {}
    for path in anon.DESCRIPTIONS:
        status, _, data = t.request("GET", path)
        docs[path] = anon.parse_description(data) if status == 200 else None
    return docs


def test_descriptions_give_model_version_and_services(box):
    docs = run_probe(box)
    tr, igd = docs["/tr64desc.xml"], docs["/igddesc.xml"]
    assert tr["model"] == "HR-1 Sample" and tr["os"] == "7.57"            # systemVersion/Display (AVM description)
    assert any(s.startswith(anon.TR064_MARK) for s in tr["services"])
    assert anon.IGD_WAN_MARK in igd["services"]


def test_description_with_a_declaration_is_refused():
    bad = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><root><device><modelName>&a;</modelName></device></root>'
    assert anon.parse_description(bad) is None
    assert anon.parse_description(b"<html></html>") is None


def test_probe_in_the_private_range_only(monkeypatch, box):
    monkeypatch.setattr(anon, "PORT", ip_port(box)[1])
    res = anon.probe("127.0.0.1")                  # loopback is not an address of a home network: nothing is asked
    assert res["seen"] is False and not box.requests
    monkeypatch.setattr(anon, "allowed_target", lambda ip: True)
    res = anon.probe("127.0.0.1")
    assert res["seen"] and res["model"] == "HR-1 Sample" and res["os"] == "7.57"
    assert res["tr064"] and res["igd"] and res["security_port"] == 49443 and res["upnp_status"] is True
    assert not any(r["credentials"] for r in box.requests)                 # never a sign-in attempt
    assert {r["action"] for r in box.requests if r["method"] == "POST"} == {"GetSecurityPort", "GetCommonLinkProperties"}


@pytest.mark.parametrize("tr064,igd", [(True, False), (False, True), (False, False)])
def test_probe_variants(monkeypatch, tr064, igd):
    b = FakeDescriptions(tr064=tr064, igd=igd)
    try:
        monkeypatch.setattr(anon, "PORT", ip_port(b)[1])
        monkeypatch.setattr(anon, "allowed_target", lambda ip: True)
        res = anon.probe("127.0.0.1")
        assert res["seen"] is (tr064 or igd)
        assert res["tr064"] is tr064 and res["igd"] is igd
        assert not any(r["credentials"] for r in b.requests)
        keys = [r["key"] for r in anon.reasons_of(res)]
        if tr064 or igd:
            assert ("setup.reason.probe_remote_on" in keys) is tr064
        else:                       # a box that hands out no description: one line what to switch on, never silence
            assert keys == ["setup.reason.probe_no_description"] and res["reach"] == "no_description"
    finally:
        b.stop()


def test_upnp_status_off_is_reported(monkeypatch):
    b = FakeDescriptions(upnp_status=False)
    try:
        monkeypatch.setattr(anon, "PORT", ip_port(b)[1])
        monkeypatch.setattr(anon, "allowed_target", lambda ip: True)
        res = anon.probe("127.0.0.1")
        assert res["igd"] and res["upnp_status"] is False
        assert "setup.reason.probe_upnp" not in [r["key"] for r in anon.reasons_of(res)]
    finally:
        b.stop()


def test_positive_list_only(box):
    t = transport.Transport(box.url, anon.ALLOW, timeout=3)
    for method, path, body in (
            ("GET", "/data.lua", None), ("GET", "/login_sid.lua", None),
            ("POST", "/upnp/control/deviceinfo", {"service": anon.DEVICEINFO[1], "action": "GetInfo", "args": {}}),
            ("POST", "/upnp/control/deviceinfo", {"service": anon.DEVICEINFO[1], "action": "X_AVM-DE_GetDeviceLogPath", "args": {}}),
            ("POST", "/igdupnp/control/WANCommonIFC1", {"service": anon.WANCOMMON[1], "action": "GetExternalIPAddress", "args": {}}),
            ("POST", "/igdupnp/control/WANIPConn1", {"service": anon.WANCOMMON[1], "action": "GetCommonLinkProperties", "args": {}}),
            ("POST", "/upnp/control/deviceconfig", {"service": "urn:dslforum-org:service:DeviceConfig:1", "action": "X_AVM-DE_GetConfigFile", "args": {}}),
            ("POST", "/igdupnp/control/WANIPConn1", {"service": anon.WANCOMMON[1], "action": "SetEnabledForInternet", "args": {}}),
    ):
        with pytest.raises(transport.Forbidden):
            t.request(method, path, body)
    assert not box.requests


def test_allowed_target():
    assert anon.allowed_target("192.168.178.1") and anon.allowed_target("fe80::1")
    for bad in ("8.8.8.8", "127.0.0.1", "224.0.0.1", "0.0.0.0", "example.org", ""):
        assert not anon.allowed_target(bad)


def test_verbotene_aktionen_nicht_in_den_listen():
    """Only reading actions, and none of the ones the plan forbids (keys, passwords, calls, logs, smart home, data.lua)."""
    actions = {a for acts in list(anon.CALLS.values()) + list(read.CALLS.values()) for a in acts}
    assert all(re.fullmatch(r"(?:X_AVM-DE_)?Get[A-Za-z]*", a) for a in actions)
    forbidden = re.compile(r"SecurityKeys|SSID|Password|Passphrase|Key|OnTel|Call|Log|Voice|Phone|Dect|Tam|Aha|Homeauto|DeviceLog|Config|data\.lua", re.I)
    assert not [a for a in actions if forbidden.search(a)]
    assert "GetExternalIPAddress" not in actions
    for patt in read.ALLOW.rules if hasattr(read.ALLOW, "rules") else ():
        assert "data.lua" not in patt.path.pattern


def test_counter_delta():
    assert anon.counter_delta(100, 400) == 300
    assert anon.counter_delta(4_294_967_000, 200) == 496                  # wrap of the 32 bit counter
    assert anon.counter_delta(1000, 10) == 0                              # new dial-in: nothing counted
    assert anon.counter_delta(None, 10) == 0


# ------------------------------------------------------------------ stage 0 reader
def test_igd_reader_without_account(box):
    r = read.FritzboxReader(url=box.url)
    assert r.upnp_only
    raw = r.collect()
    assert raw["igd"] == {"up_bps": 50000000, "down_bps": 250000000, "link": "up", "access": "Ethernet",
                          "sent": 4_000_000_000, "received": 123_456}
    st = model.to_neutral(raw)
    assert st["controller"]["upnp"]["reading"] == "upnp-no-account"
    assert st["controller"]["upnp"]["sent_bytes"] == 4_000_000_000
    assert st["wans"] and st["wans"][0]["up"] is True
    assert "external" not in repr(st).lower()
    assert not any(r["credentials"] for r in box.requests)
    assert {r["action"] for r in box.requests} == {"GetCommonLinkProperties", "GetTotalBytesSent", "GetTotalBytesReceived"}
    assert asyncio.run(r.account_scope()) == "none"


def test_igd_reader_status_off_is_a_plain_error():
    b = FakeDescriptions(upnp_status=False)
    try:
        r = read.FritzboxReader(url=b.url)
        with pytest.raises(SourceError) as e:
            r.collect()
        assert e.value.key == "source.family.upnp_off"
    finally:
        b.stop()


def test_user_without_password_is_still_refused():
    with pytest.raises(SourceError):
        read.FritzboxReader(url="http://192.0.2.1", username="lanloom")
    with pytest.raises(SourceError):
        read.FritzboxReader(url="http://192.0.2.1", password="x")


def test_igd_reader_event_has_no_topology(box):
    r = read.FritzboxReader(url=box.url)
    events = asyncio.run(r.poll())
    assert [e["type"] for e in events] == ["config"]
    assert events[0]["state"]["controller"]["upnp"]["link"] == "up"


# ------------------------------------------------------------------ the assistant
def test_assistant_reasons_and_once_per_scan(monkeypatch, box):
    monkeypatch.setattr(anon, "PORT", ip_port(box)[1])
    monkeypatch.setattr(anon, "allowed_target", lambda ip: True)
    from lanloom import integrations
    fam = integrations.get("fritzbox")
    dev = {"id": "d1", "ip": "127.0.0.1", "hidden": False,
           "ports": [{"port": 80, "banner": {"title": "FRITZ!Box 1234"}}]}

    class Core:
        demo = False
        scan_state = {"id": 7, "finished": 11.0}

        def devices(self):
            return [dev]

        def integrations(self):
            return []

    setup_assist.reset_probes()
    assert setup_assist.probe_boxes(Core(), [fam]) == 1
    n = len(box.requests)
    assert setup_assist.probe_boxes(Core(), [fam]) == 0 and len(box.requests) == n        # same scan: not asked again
    Core.scan_state = {"id": 8, "finished": 99.0}
    assert setup_assist.probe_boxes(Core(), [fam]) == 1                                   # next scan: once more
    sug = [s for s in setup_assist.suggestions(Core(), [fam]) if s["kind"] == "fritzbox"][0]
    keys = [r["key"] for r in sug["reasons"]]
    assert "setup.reason.probe_box" in keys and "setup.reason.probe_remote_on" in keys
    assert sug["facts"]["model"] == "HR-1 Sample" and sug["facts"]["os"] == "7.57" and sug["certainty"] == "sure"
    setup_assist.reset_probes()


def test_unrecognised_device_is_not_asked(box):
    from lanloom import integrations
    fam = integrations.get("fritzbox")

    class Core:
        demo = False
        scan_state = {"id": 1, "finished": 1.0}

        def devices(self):
            return [{"id": "d2", "ip": "127.0.0.1", "ports": [{"port": 80, "banner": {"title": "Some NAS"}}]}]

    setup_assist.reset_probes()
    assert setup_assist.probe_boxes(Core(), [fam]) == 0 and not box.requests
