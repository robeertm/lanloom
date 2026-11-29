"""Teltonika family: translation, read half against a local stand-in of the REST API, allow-list, sign-in handling."""
import asyncio
import json

import pytest

from lanloom.firewall import neutral
from lanloom.integrations import capabilities
from lanloom.integrations.teltonika import model, read
from lanloom.integrations.transport import Forbidden
from lanloom.integrations._mobile import schema
from lanloom.sources._common import SourceError

from ..mobile.fake import FakeDevice, ok_json
from . import fixtures as fx


class Router:
    """The REST API: /api/login gives a token, the status pages answer while the token is the current one."""

    def __init__(self, modems=None, device=None, password=fx.PASSWORD):
        self.modems = modems if modems is not None else fx.modems_copy()
        self.device = device if device is not None else fx.device_copy()
        self.device_status = 200                # status of the device page (403/404: not offered)
        self.password = password
        self.logins = 0
        self.token = fx.TOKEN
        self.expire = 0                         # number of page answers that say "token expired" before the page is served
        self.dev = FakeDevice(self.handle)
        self.url = self.dev.url

    def handle(self, method, path, headers, body):
        if method == "POST" and path == "/api/login":
            self.logins += 1
            req = json.loads(body)
            if set(req) != {"username", "password"} or req["username"] != fx.USER or req["password"] != self.password:
                return ok_json({"success": False, "errors": [{"code": 121, "error": "Incorrect username or password"}]}, 401)
            self.token = "%s-%d" % (fx.TOKEN, self.logins)
            return ok_json({"success": True, "data": {"token": self.token, "expires": 299}})
        if method == "GET" and path in ("/api/modems/status", "/api/system/device/status"):
            if headers.get("authorization") != "Bearer " + self.token:
                return ok_json({"success": False, "errors": [{"code": 120, "error": "Unauthorized access"}]}, 401)
            if self.expire > 0:
                self.expire -= 1
                return ok_json({"success": False}, 401)
            if path == "/api/modems/status":
                return ok_json(self.modems)
            return ok_json(self.device, self.device_status) if self.device_status == 200 else ok_json({"success": False}, self.device_status)
        return 405, {}, b""


@pytest.fixture()
def rtr():
    r = Router()
    yield r
    r.dev.stop()


def reader(r, **kw):
    args = {"url": r.url, "username": fx.USER, "password": fx.PASSWORD}
    args.update(kw)
    return read.TeltonikaReader(**args)


def recs_of(modems, device=None):
    return [schema.normalise(raw, "teltonika", raw["key"]) for raw in model.to_raw_list(modems, model.device_of(device))]


# ---------------------------------------------------------------------------- the translation
def test_first_modem_with_carriers_and_the_five_g_anchor():
    first = recs_of(fx.modems_copy(), fx.device_copy())[0]
    assert first["schema"] == "cellular/1" and first["state"] == "connected" and first["tech"] == "5G NSA" and first["roaming"] is None
    assert first["name"] == "Internal modem" and first["operator"] == {"name": "example.net", "mcc": "001", "mnc": "01", "plmn": "00101"}
    assert (first["cell"]["eci"], first["cell"]["enb"], first["cell"]["sector"], first["cell"]["tac"]) == (fx.ECI, 43981, 18, 4660)
    assert (first["cell"]["pci"], first["cell"]["earfcn"], first["cell"]["band"], first["cell"]["bw_dl_mhz"]) == (101, 6300, "B20", 20.0)
    assert first["signal"] == {"rsrp": -96.0, "rsrq": -11.0, "sinr": 9.0, "rssi": -66.0, "cqi": 9.0}
    assert [(c["role"], c["band"]) for c in first["carriers"]] == [("PCC", "B20"), ("SCC", "B3"), ("SCC", "B1")]
    assert first["carriers"][1]["rsrp"] == -101.0 and first["carriers"][1]["pci"] == 202 and first["carriers"][2]["rsrp"] is None
    assert first["nr"]["band"] == "n78" and first["nr"]["pci"] == 404 and first["nr"]["bw_dl_mhz"] == 80.0
    assert first["device"] == {"model": "RUTTEST", "firmware": "RUTTEST_R_00.01.02"}        # not from the manufacturing block


def test_placeholders_become_unknown_not_numbers():
    second = recs_of(fx.modems_copy())[1]
    assert second["state"] == "searching" and second["tech"] is None and second["operator"]["name"] == ""
    assert second["signal"] == {"rsrp": None, "rsrq": None, "sinr": None, "rssi": None, "cqi": None}
    assert second["cell"]["eci"] is None and second["cell"]["band"] is None and second["carriers"] == []
    assert second["device"] == {"model": "", "firmware": ""}


def test_two_modems_are_two_records_with_their_own_ids():
    recs = recs_of(fx.modems_copy())
    assert len(recs) == 2 and recs[0]["id"] != recs[1]["id"] and recs[0]["id"].startswith("cm_")


def test_no_identity_of_a_person_or_sim_reaches_the_record():
    text = json.dumps(recs_of(fx.modems_copy(), fx.device_copy()))
    for secret in (fx.IMEI, fx.IMSI, fx.ICCID, fx.NUMBER, fx.SERIAL, "RUTTEST0000", "00:00:00:00:00:00", "imei", "iccid"):
        assert secret not in text


def test_other_names_and_shapes_of_the_same_figures():
    one = {"id": 1, "state": "Registered (roaming)", "network_type": "NR5G-SA", "operator_name": "example.net", "plmn": "00101",
           "active_band": "n78", "snr": "12.5 dB", "signal": -70, "cell_id": 5000, "tracking_area": "ABCDEF"}
    rec = recs_of({"success": True, "data": one})[0]
    assert rec["state"] == "registered" and rec["roaming"] is True and rec["tech"] == "5G SA"
    assert rec["cell"]["band"] == "n78" and rec["signal"]["sinr"] == 12.5 and rec["signal"]["rssi"] == -70.0
    assert rec["cell"]["eci"] is None and rec["cell"]["tac"] == 0xABCDEF                  # a 5G cell identity is no LTE one
    assert rec["operator"]["plmn"] == "00101"
    lte = {"modems": [{"modem": "usb1", "state": "connected", "conntype": "LTE", "band": "20", "cellid": 5000, "mcc": 1, "mnc": 1}]}
    rec = recs_of(lte)[0]
    assert rec["tech"] == "LTE" and rec["cell"]["band"] == "B20" and rec["cell"]["eci"] == 5000 and rec["operator"]["plmn"] == "00101"
    assert recs_of([{"state": "x"}])[0]["state"] == "unknown"


def test_states_and_technology_words():
    for word, state in (("Connected", "connected"), ("Disconnected", "disconnected"), ("Registered", "registered"),
                        ("Searching", "searching"), ("Not registered", "disconnected"), ("Connecting", "searching"), ("?", "unknown")):
        assert model.state_of(word)[0] == state, word
    for word, tech in (("5G NSA", "5G NSA"), ("NR5G-NSA", "5G NSA"), ("NR5G-SA", "5G SA"), ("5G-SA", "5G SA"), ("LTE", "LTE"),
                       ("WCDMA", "3G"), ("EDGE", "2G"), ("N/A", None), ("", None), (None, None)):
        assert model.tech_of(word) == tech, word


def test_garbage_in_the_reply_does_not_break_the_translation():
    for body in (None, [], {}, {"data": []}, {"data": None}, {"data": "x"}, "x", {"data": [1, "a", None]}, {"modems": []}):
        with pytest.raises(ValueError):
            model.to_raw_list(body)
    weird = {"data": [{"id": {"a": 1}, "name": ["x"], "state": True, "band": ["B3"], "rsrp": {"v": 1}, "cellid": "zz", "tac": "ffffffffff",
                       "ca": "B3", "nr": "x", "mcc": [1], "plmn": None}]}
    rec = recs_of(weird)[0]
    assert rec["state"] == "unknown" and rec["carriers"] == [] and rec["cell"]["eci"] is None and rec["cell"]["tac"] is None
    assert recs_of({"data": [{"id": "a", "state": "x"}, {"id": "a", "state": "y"}]})[1]["id"] != recs_of({"data": [{"id": "a"}]})[0]["id"]
    assert model.device_of(None) == {} and model.device_of({"data": {"static": 5}}) == {}


# ---------------------------------------------------------------------------- the read half
def test_bad_settings_are_refused():
    for kw in ({"url": ""}, {"url": "ftp://x"}, {"url": "https://u:p@x"}, {"password": ""}, {"username": ""}, {"username": "a b"}):
        args = {"url": "https://192.0.2.1", "username": fx.USER, "password": fx.PASSWORD}
        args.update(kw)
        with pytest.raises(SourceError) as e:
            read.TeltonikaReader(**args)
        assert e.value.key == "source.family.config"


def test_poll_signs_in_once_and_sends_reads_only(rtr):
    r = reader(rtr)
    recs = r.records()
    assert [x["tech"] for x in recs] == ["5G NSA", None] and recs[0]["device"]["model"] == "RUTTEST"
    reqs = [(q["method"], q["path"]) for q in rtr.dev.requests]
    assert reqs == [("POST", "/api/login"), ("GET", "/api/modems/status"), ("GET", "/api/system/device/status")] and rtr.logins == 1
    assert json.loads(rtr.dev.requests[0]["body"]) == {"username": fx.USER, "password": fx.PASSWORD}
    r.records()
    assert rtr.logins == 1                                                  # the token is reused
    assert [p for m, p in [(q["method"], q["path"]) for q in rtr.dev.requests[3:]]] == ["/api/modems/status"]     # device page once an hour


def test_the_device_page_is_asked_again_after_an_hour_and_may_be_missing():
    now = [0.0]
    r = Router()
    try:
        r.device_status = 404
        rd = reader(r, clock=lambda: now[0])
        assert rd.records()[0]["device"] == {"model": "", "firmware": ""}
        r.device_status = 403
        now[0] += 3600
        assert rd.records()[0]["device"] == {"model": "", "firmware": ""}
        r.device_status = 200
        now[0] += 3600
        assert rd.records()[0]["device"]["model"] == "RUTTEST"
        assert r.logins == 1
    finally:
        r.dev.stop()


def test_the_allow_list_refuses_everything_else(rtr):
    r = reader(rtr)
    for method, path, body in (("GET", "/api/sms/messages", None), ("GET", "/api/modems/status?x=1", None), ("GET", "/api/modems", None),
                               ("GET", "/api/modems/status/../x", None), ("GET", "/api/system/device/status/x", None),
                               ("POST", "/api/modems/status", {"a": 1}), ("PUT", "/api/modems/status", {"a": 1}),
                               ("DELETE", "/api/modems/status", None), ("PATCH", "/api/modems/status", {}),
                               ("POST", "/api/login", {"username": "x"}), ("POST", "/api/login", {"username": "x", "password": "y", "z": 1}),
                               ("POST", "/api/logout", {}), ("POST", "/api/sms/send", {"number": "1", "message": "x"}),
                               ("GET", "/api/modems/status", {"a": 1})):
        with pytest.raises(Forbidden):
            r._t.request(method, path, body)
    assert rtr.dev.requests == []
    assert r._t.request("POST", "/api/login", {"username": fx.USER, "password": fx.PASSWORD})[0] == 200      # the sign-in goes out


def test_an_ended_token_is_replaced_once(rtr):
    r = reader(rtr)
    r.records()
    rtr.expire = 1
    assert len(r.records()) == 2 and rtr.logins == 2
    rtr.expire = 5                                   # the router keeps refusing: one fresh sign-in, then the pause
    with pytest.raises(SourceError) as e:
        r.records()
    assert e.value.key == "source.family.auth_failed" and rtr.logins == 3
    with pytest.raises(SourceError) as e2:
        r.records()
    assert e2.value.key == "source.family.paused" and rtr.logins == 3


def test_a_wrong_password_pauses_the_half(rtr):
    r = reader(rtr, password="nope")
    with pytest.raises(SourceError) as e:
        r.records()
    assert e.value.key == "source.family.auth_failed" and rtr.logins == 1
    with pytest.raises(SourceError) as e2:
        r.records()
    assert e2.value.key == "source.family.paused" and rtr.logins == 1          # no second sign-in while paused


def test_sign_ins_are_capped_per_hour(rtr):
    now = [1000.0]
    r = reader(rtr, clock=lambda: now[0])
    for _ in range(read.LOGINS_PER_HOUR):
        r._token = ""
        r.records()
        now[0] += 10
    r._token = ""
    with pytest.raises(SourceError) as e:
        r.records()
    assert e.value.key == "source.family.paused"
    now[0] += 3600
    assert r.records()


def test_a_page_that_is_not_a_modem_list_is_a_protocol_error(rtr):
    for body in ({"success": True, "data": []}, {"success": False}):
        rtr.modems = body
        with pytest.raises(SourceError) as e:
            reader(rtr).records()
        assert e.value.key == "source.family.protocol"


def test_an_account_that_may_not_read_the_modems_gets_a_reason(rtr):
    rtr.dev.handler = lambda m, p, h, b: ok_json({"success": True, "data": {"token": "t"}}) if p == "/api/login" else ok_json({"success": False}, 403)
    with pytest.raises(SourceError) as e:
        reader(rtr).records()
    assert e.value.key == "source.family.forbidden"


def test_nothing_shows_the_password_or_the_token(rtr):
    r = reader(rtr)
    r.records()
    for text in (repr(r), str(r), repr(r._t), repr(read.ALLOW.rules)):
        assert fx.PASSWORD not in text and r._token not in text


def test_the_connection_test_reports_figures(rtr):
    ok, key, details = asyncio.run(reader(rtr).test())
    assert ok and key == "source.family.ok"
    assert details == {"model": "RUTTEST", "devices": 2, "tech": "5G NSA", "carriers": 4}


def test_the_event_is_a_valid_config_with_a_cellular_list(rtr):
    ev = asyncio.run(reader(rtr).poll())[0]
    neutral.validate(ev["state"])
    capabilities.validate(ev["capabilities"], "teltonika")
    first, second = ev["state"]["cellular"]
    assert first["tech"] == "5G NSA" and first["bands"] == "B20 B3 B1 n78" and first["rsrp"] == -96.0 and first["active"] is True
    assert first["carrier"] == "example.net" and first["detail"]["cell"]["enb"] == 43981
    assert second["active"] is False and second["tech"] == "" and second["bands"] == ""
    assert ev["family"] == "teltonika"
