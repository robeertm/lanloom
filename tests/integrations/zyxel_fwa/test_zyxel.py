"""Zyxel fixed-wireless family: translation, read half against a local stand-in, allow-list, sign-in handling."""
import asyncio
import json

import pytest

from lanloom.firewall import neutral
from lanloom.integrations import capabilities
from lanloom.integrations.transport import Forbidden
from lanloom.integrations.zyxel_fwa import model, read
from lanloom.integrations._mobile import schema
from lanloom.sources._common import SourceError

from ..mobile.fake import FakeDevice, ok_json
from . import fixtures as fx


class Router:
    """The data layer: /UserLogin gives a key, /cgi-bin/DAL?oid=... answers pages while the key is the current one."""

    def __init__(self, pages=None, password=fx.PASSWORD):
        self.pages = pages if pages is not None else fx.pages_copy()
        self.password = password
        self.logins = 0
        self.expire = 0                 # number of DAL answers that say "session ended" before the page is served
        self.dev = FakeDevice(self.handle)
        self.url = self.dev.url

    def handle(self, method, path, headers, body):
        if method == "POST" and path == "/UserLogin":
            self.logins += 1
            req = json.loads(body)
            import base64
            if req.get("Input_Account") != fx.USER or base64.b64decode(req.get("Input_Passwd", "")).decode() != self.password:
                return ok_json({"result": "ZCFG_AUTH_FAIL"})
            return ok_json({"result": "ZCFG_SUCCESS", "sessionkey": fx.SESSION_KEY}, headers={"Set-Cookie": "Session=abc123; Path=/; HttpOnly"})
        if method == "GET" and path.startswith("/cgi-bin/DAL?oid="):
            if headers.get("csrftoken") != fx.SESSION_KEY or "Session=abc123" not in headers.get("cookie", ""):
                return ok_json({"result": "ZCFG_NO_SESSION"})
            if self.expire > 0:
                self.expire -= 1
                return ok_json({"result": "ZCFG_SESSION_TIMEOUT"})
            oid = path.split("=", 1)[1]
            return ok_json({"result": "ZCFG_SUCCESS", "Object": self.pages.get(oid, [])})
        return 405, {}, b""


@pytest.fixture()
def rtr():
    r = Router()
    yield r
    r.dev.stop()


def reader(r, **kw):
    args = {"url": r.url, "username": fx.USER, "password": fx.PASSWORD}
    args.update(kw)
    return read.ZyxelFwaReader(**args)


# ---------------------------------------------------------------------------- the translation
def test_primary_carriers_and_the_five_g_anchor():
    rec = schema.normalise(model.to_raw(fx.pages_copy()), "zyxel_fwa", "0")
    assert rec["schema"] == "cellular/1" and rec["state"] == "connected" and rec["tech"] == "5G NSA"
    assert rec["operator"] == {"name": "example.net", "mcc": "001", "mnc": "01", "plmn": "00101"}
    assert (rec["cell"]["eci"], rec["cell"]["enb"], rec["cell"]["sector"]) == (fx.ECI, 43981, 18)
    assert (rec["cell"]["tac"], rec["cell"]["pci"], rec["cell"]["earfcn"], rec["cell"]["band"]) == (4660, 101, 6300, "B20")
    assert rec["signal"] == {"rsrp": -96.0, "rsrq": -11.0, "sinr": 9.0, "rssi": -66.0, "cqi": 9.0}
    assert [c["band"] for c in rec["carriers"]] == ["B20", "B3", "B1"]            # the disabled B7 is no carrier
    assert rec["carriers"][0]["role"] == "PCC" and rec["carriers"][1]["role"] == "SCC"
    assert rec["nr"]["band"] == "n78" and rec["nr"]["pci"] == 404 and rec["nr"]["bw_dl_mhz"] == 80.0 and rec["nr"]["rssi"] is None
    assert rec["traffic"] == {"rx_bytes": 123456789, "tx_bytes": 2345678, "rx_bps": None, "tx_bps": None, "uptime_s": 86400}
    assert rec["device"] == {"model": "FWA-TEST", "firmware": "V1.00(TEST.0)C0"}


def test_placeholders_become_unknown_not_numbers():
    rec = schema.normalise(model.to_raw(fx.pages_copy()), "zyxel_fwa", "0")
    third = rec["carriers"][2]
    assert (third["rsrp"], third["rsrq"], third["sinr"], third["rssi"], third["cqi"]) == (None, None, None, None, None)
    assert third["bw_ul_mhz"] is None


def test_no_identity_of_a_person_or_sim_reaches_the_record():
    text = json.dumps(schema.normalise(model.to_raw(fx.pages_copy()), "zyxel_fwa", "0"))
    for secret in ("000000000000000", "001010000000000", "00000000000000000000", "IMEI", "IMSI", "ICCID"):
        assert secret not in text


def test_standalone_five_g_has_no_lte_cell_split():
    p = fx.pages_copy()
    cs = p["cellwan_status"][0]
    cs.update(INTF_Current_Access_Technology="NR5G-SA", INTF_Current_Band="n78", NSA_Enable=False, SCC_Info=[])
    rec = schema.normalise(model.to_raw(p), "zyxel_fwa", "0")
    assert rec["tech"] == "5G SA" and rec["cell"]["band"] == "n78"
    assert rec["cell"]["eci"] is None and rec["cell"]["enb"] is None and rec["cell"]["sector"] is None


def test_a_down_modem_and_a_missing_page():
    p = fx.pages_copy()
    p["cellwan_status"][0]["INTF_Status"] = "Down"
    assert schema.normalise(model.to_raw(p), "zyxel_fwa", "0")["state"] == "disconnected"
    with pytest.raises(ValueError):
        model.to_raw({"cellwan_status": []})


# ---------------------------------------------------------------------------- the read half
def test_bad_settings_are_refused():
    for kw in ({"url": ""}, {"url": "ftp://x"}, {"url": "https://u:p@x"}, {"password": ""}, {"username": ""}, {"username": "a b"}):
        args = {"url": "https://192.0.2.1", "username": fx.USER, "password": fx.PASSWORD}
        args.update(kw)
        with pytest.raises(SourceError) as e:
            read.ZyxelFwaReader(**args)
        assert e.value.key == "source.family.config"


def test_poll_signs_in_once_and_sends_reads_only(rtr):
    r = reader(rtr)
    recs = r.records()
    assert len(recs) == 1 and recs[0]["tech"] == "5G NSA"
    reqs = [(q["method"], q["path"]) for q in rtr.dev.requests]
    assert reqs[0] == ("POST", "/UserLogin") and rtr.logins == 1
    assert sorted(p for m, p in reqs[1:]) == sorted("/cgi-bin/DAL?oid=" + o for o in model.OIDS)
    assert all(m == "GET" for m, _ in reqs[1:])
    r.records()
    assert rtr.logins == 1                                         # the session is reused
    rtr.dev.stop()


def test_the_allow_list_refuses_everything_else(rtr):
    r = reader(rtr)
    for method, path, body in (("GET", "/cgi-bin/DAL?oid=sms", None), ("GET", "/cgi-bin/DAL?oid=cellwan_status&x=1", None),
                               ("POST", "/cgi-bin/DAL?oid=cellwan_status", {"a": 1}), ("PUT", "/cgi-bin/DAL?oid=cellwan_status", {"a": 1}),
                               ("DELETE", "/cgi-bin/DAL?oid=cellwan_status", None), ("POST", "/UserLogin", {"Input_Account": "x"}),
                               ("GET", "/cgi-bin/DAL?oid=cellwan_status/../x", None)):
        with pytest.raises(Forbidden):
            r._t.request(method, path, body)
    assert rtr.dev.requests == []
    rtr.dev.stop()


def test_an_ended_session_is_replaced_once(rtr):
    r = reader(rtr)
    r.records()
    rtr.expire = 1
    r.records()
    assert rtr.logins == 2
    rtr.dev.stop()


def test_a_wrong_password_pauses_the_half(rtr):
    r = reader(rtr, password="nope")
    with pytest.raises(SourceError) as e:
        r.records()
    assert e.value.key == "source.family.auth_failed"
    n = rtr.logins
    with pytest.raises(SourceError) as e2:
        r.records()
    assert e2.value.key == "source.family.paused" and rtr.logins == n          # no second sign-in while paused
    rtr.dev.stop()


def test_a_page_that_is_not_a_modem_is_a_protocol_error(rtr):
    rtr.pages["cellwan_status"] = []
    with pytest.raises(SourceError) as e:
        reader(rtr).records()
    assert e.value.key == "source.family.protocol"
    rtr.dev.stop()


def test_nothing_shows_the_password(rtr):
    r = reader(rtr)
    r.records()
    for text in (repr(r), str(r), repr(r._t), repr(read.ALLOW.rules)):
        assert fx.PASSWORD not in text
    rtr.dev.stop()


def test_the_connection_test_reports_figures(rtr):
    ok, key, details = asyncio.run(reader(rtr).test())
    assert ok and key == "source.family.ok"
    assert details == {"model": "FWA-TEST", "devices": 1, "tech": "5G NSA", "carriers": 4}
    rtr.dev.stop()


def test_the_event_is_a_valid_config_with_a_cellular_list(rtr):
    r = reader(rtr)
    ev = asyncio.run(r.poll())[0]
    neutral.validate(ev["state"])
    capabilities.validate(ev["capabilities"], "zyxel_fwa")
    entry = ev["state"]["cellular"][0]
    assert entry["tech"] == "5G NSA" and entry["bands"] == "B20 B3 B1 n78" and entry["rsrp"] == -96.0 and entry["active"] is True
    assert entry["carrier"] == "example.net" and entry["detail"]["cell"]["enb"] == 43981
    rtr.dev.stop()
