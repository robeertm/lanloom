"""HiLink-style mobile router family: translation, read half against a local stand-in, allow-list, sign-in handling."""
import asyncio
import base64
import hashlib
import json
import re

import pytest

from lanloom.firewall import neutral
from lanloom.integrations import capabilities
from lanloom.integrations.transport import Forbidden
from lanloom.integrations.hilink import model, read
from lanloom.integrations._mobile import schema
from lanloom.sources._common import SourceError

from ..mobile.fake import FakeDevice, ok_xml
from . import fixtures as fx


def proof_of(user, password, token):
    """The reference computation of the device's page, written out separately from the adapter."""
    inner = base64.b64encode(hashlib.sha256(password.encode()).hexdigest().encode()).decode()
    return base64.b64encode(hashlib.sha256((user + inner + token).encode()).hexdigest().encode()).decode()


class Stick:
    """SesTokInfo gives a session and a token; every answer carries the next token; pages are served while the token is current.
    ``login_required``: the pages answer 125002 until the sign-in worked."""

    def __init__(self, login_required=False, password=fx.PASSWORD, user=fx.USER):
        self.pages = fx.pages()
        self.login_required, self.password, self.user = login_required, password, user
        self.sessions = 0
        self.logins = 0
        self.expire = 0                  # number of page answers that say "session ended" before the page is served
        self.signed_in = False
        self.token = ""
        self.n = 0
        self.dev = FakeDevice(self.handle)
        self.url = self.dev.url

    def _next(self):
        self.n += 1
        self.token = "tok%04d" % self.n
        return {"__RequestVerificationToken": self.token}

    def handle(self, method, path, headers, body):
        if method == "GET" and path == "/api/webserver/SesTokInfo":
            self.sessions += 1
            self.signed_in = False
            self._next()
            return ok_xml("<response><SesInfo>%s</SesInfo><TokInfo>%s</TokInfo></response>" % (fx.SESSION, self.token))
        if headers.get("cookie") != fx.SESSION or headers.get("__requestverificationtoken") != self.token:
            return ok_xml(fx.error_xml("125002"))
        if method == "POST" and path == "/api/user/login":
            self.logins += 1
            m = re.fullmatch(r'<\?xml version="1.0" encoding="UTF-8"\?><request><Username>(.*)</Username><Password>(.*)</Password>'
                             r'<password_type>4</password_type></request>', body)
            if not m or m.group(1) != self.user or m.group(2) != proof_of(self.user, self.password, self.token):
                return ok_xml(fx.error_xml("108006"), headers=self._next())
            self.signed_in = True
            return ok_xml("<response>OK</response>", headers=self._next())
        if method == "GET" and path in self.pages:
            if self.expire > 0:
                self.expire -= 1
                self.signed_in = False
                return ok_xml(fx.error_xml("125002"), headers=self._next())
            if self.login_required and not self.signed_in:
                return ok_xml(fx.error_xml("125002"), headers=self._next())
            return ok_xml(fx.xml_of(self.pages[path]), headers=self._next())
        return 404, {}, b""


@pytest.fixture()
def stick():
    s = Stick()
    yield s
    s.dev.stop()


@pytest.fixture()
def locked():
    s = Stick(login_required=True)
    yield s
    s.dev.stop()


def reader(s, **kw):
    args = {"url": s.url}
    args.update(kw)
    return read.HilinkReader(**args)


def with_login(s, **kw):
    return reader(s, username=fx.USER, password=fx.PASSWORD, **kw)


def parsed():
    return {p: model.parse_reply(fx.xml_of(f).encode(), model.KEEP[p])[1] for p, f in fx.pages().items()}


# ---------------------------------------------------------------------------- the translation
def test_primary_cell_signal_and_operator():
    rec = schema.normalise(model.to_raw(parsed()), "hilink", "0")
    assert rec["schema"] == "cellular/1" and rec["state"] == "connected" and rec["tech"] == "LTE" and rec["roaming"] is False
    assert rec["operator"] == {"name": "example.net", "mcc": "001", "mnc": "01", "plmn": "00101"}
    assert (rec["cell"]["eci"], rec["cell"]["enb"], rec["cell"]["sector"]) == (fx.ECI, 43981, 18)
    assert (rec["cell"]["tac"], rec["cell"]["pci"], rec["cell"]["earfcn"], rec["cell"]["band"]) == (4660, 101, 6300, "B20")
    assert (rec["cell"]["bw_dl_mhz"], rec["cell"]["bw_ul_mhz"]) == (10.0, 10.0)
    assert rec["signal"] == {"rsrp": -96.0, "rsrq": -11.0, "sinr": 9.0, "rssi": -66.0, "cqi": None}
    assert [c["band"] for c in rec["carriers"]] == ["B20"] and rec["carriers"][0]["role"] == "PCC" and rec["nr"] is None
    assert rec["traffic"] == {"rx_bytes": 123456789, "tx_bytes": 2345678, "rx_bps": 8000, "tx_bps": 2000, "uptime_s": 86400}
    assert rec["device"] == {"model": "STICK-TEST", "firmware": "1.00.0.TEST"}


def test_units_are_read_and_bounds_and_nonsense_are_unknown():
    p = parsed()
    p["/api/device/signal"].update(rsrp="<=-110dBm", rsrq="n/a", sinr="", rssi="-9999dBm", band="B1", dlbandwidth="1.4MHz",
                                   ulbandwidth="x", pci="zzz", tac="", cell_id="-", earfcn="")
    rec = schema.normalise(model.to_raw(p), "hilink", "0")
    assert rec["signal"] == {"rsrp": None, "rsrq": None, "sinr": None, "rssi": None, "cqi": None}
    assert rec["cell"]["band"] == "B1" and rec["cell"]["bw_dl_mhz"] == 1.4 and rec["cell"]["bw_ul_mhz"] is None
    assert rec["cell"]["pci"] is None and rec["cell"]["tac"] is None and rec["cell"]["eci"] is None and rec["cell"]["earfcn"] is None


def test_cell_identity_decimal_or_hexadecimal():
    for value, want in ((str(fx.ECI), fx.ECI), ("ABCD12", fx.ECI), ("0x00abcd12", fx.ECI), ("0", None), ("", None), ("xyz", None)):
        p = parsed()
        p["/api/device/signal"]["cell_id"] = value
        assert schema.normalise(model.to_raw(p), "hilink", "0")["cell"]["eci"] == want, value


def test_network_types_and_connection_states():
    for number, tech in (("19", "LTE"), ("101", "LTE"), ("41", "3G"), ("45", "3G"), ("1", "2G"), ("3", "2G"), ("111", "5G NSA"),
                         ("112", "5G SA"), ("0", "LTE"), ("999", "LTE"), ("", "LTE")):        # unknown numbers fall back to the signal's mode text
        p = parsed()
        p["/api/monitoring/status"]["CurrentNetworkType"] = number
        assert schema.normalise(model.to_raw(p), "hilink", "0")["tech"] == tech, number
    p = parsed()
    p["/api/monitoring/status"]["CurrentNetworkType"] = "999"
    p["/api/device/signal"]["mode"] = "7"
    assert schema.normalise(model.to_raw(p), "hilink", "0")["tech"] is None
    for code, state in (("901", "connected"), ("900", "searching"), ("902", "disconnected"), ("903", "disconnected"), ("", "unknown"), ("x", "unknown")):
        p = parsed()
        p["/api/monitoring/status"]["ConnectionStatus"] = code
        assert schema.normalise(model.to_raw(p), "hilink", "0")["state"] == state, code


def test_five_g_anchor_of_a_non_standalone_link():
    p = parsed()
    p["/api/device/signal"].update(nrband="n78", nrpci="404", nrrsrp="-95dBm", nrrsrq="-10dB", nrsinr="14dB", nrdlbandwidth="80MHz")
    rec = schema.normalise(model.to_raw(p), "hilink", "0")
    assert rec["tech"] == "5G NSA" and rec["nr"]["band"] == "n78" and rec["nr"]["pci"] == 404 and rec["nr"]["bw_dl_mhz"] == 80.0
    p["/api/monitoring/status"]["CurrentNetworkType"] = "112"
    p["/api/device/signal"]["band"] = "78"
    rec = schema.normalise(model.to_raw(p), "hilink", "0")
    assert rec["tech"] == "5G SA" and rec["cell"]["band"] == "n78" and rec["cell"]["eci"] is None


def test_missing_optional_pages_still_make_a_record_and_no_status_does_not():
    p = parsed()
    for path in ("/api/device/signal", "/api/net/current-plmn", "/api/monitoring/traffic-statistics", "/api/device/information"):
        p[path] = {}
    rec = schema.normalise(model.to_raw(p), "hilink", "0")
    assert rec["state"] == "connected" and rec["carriers"] == [] and rec["operator"]["name"] == "" and rec["traffic"]["rx_bytes"] is None
    with pytest.raises(ValueError):
        model.to_raw({"/api/monitoring/status": {}})
    with pytest.raises(ValueError):
        model.to_raw({})


def test_identities_are_never_picked_up_from_a_reply():
    xml = fx.xml_of(fx.INFO).encode()
    code, fields = model.parse_reply(xml, model.KEEP["/api/device/information"])
    assert code == "" and set(fields) == {"", "DeviceName", "SoftwareVersion"}
    text = json.dumps(schema.normalise(model.to_raw(parsed()), "hilink", "0"))
    for secret in ("000000000000000", "001010000000000", "00000000000000000000", "SN00000000", "Imei", "Imsi", "Iccid", "Msisdn"):
        assert secret not in text
    assert not {"Imei", "Imsi", "Iccid", "Msisdn", "SerialNumber"} & {t for tags in model.KEEP.values() for t in tags}


def test_reply_parsing_refuses_declarations_and_junk():
    for data in (b"", b"   ", b"not xml", b"<html></html>", b'<!DOCTYPE x [<!ENTITY a "b">]><response/>', b"<response><a>"):
        with pytest.raises(model.ReplyError):
            model.parse_reply(data, ("a",))
    assert model.parse_reply(fx.error_xml("125003").encode()) == ("125003", {})
    assert model.parse_reply(b"<error></error>") == ("?", {})
    assert model.parse_reply(b"<response>OK</response>") == ("", {"": "OK"})


def test_the_sign_in_value_matches_the_reference():
    assert model.proof("admin", "pw", "tok") == proof_of("admin", "pw", "tok")
    assert model.proof("admin", "pw", "tok1") != model.proof("admin", "pw", "tok2")


# ---------------------------------------------------------------------------- the read half
def test_bad_settings_are_refused():
    for kw in ({"url": ""}, {"url": "ftp://x"}, {"url": "https://u:p@x"}, {"username": "a b"}, {"password": "x" * 300}):
        args = {"url": "https://192.0.2.1"}
        args.update(kw)
        with pytest.raises(SourceError) as e:
            read.HilinkReader(**args)
        assert e.value.key == "source.family.config"
    read.HilinkReader(url="https://192.0.2.1")                          # no user and no password is fine
    read.HilinkReader(url="https://192.0.2.1", password="x")


def test_a_device_without_sign_in_is_read_with_reads_only(stick):
    r = reader(stick)
    recs = r.records()
    assert len(recs) == 1 and recs[0]["tech"] == "LTE" and recs[0]["cell"]["enb"] == 43981
    reqs = [(q["method"], q["path"]) for q in stick.dev.requests]
    assert reqs[0] == ("GET", "/api/webserver/SesTokInfo") and stick.sessions == 1 and stick.logins == 0
    assert sorted(p for m, p in reqs[1:]) == sorted(model.PAGES) and stick.dev.methods == {"GET"}
    r.records()
    assert stick.sessions == 1                                              # the session is reused


def test_tokens_follow_the_device(stick):
    r = reader(stick)
    r.records()
    n = stick.n
    assert r._token == stick.token and n >= 6 and stick.dev.methods == {"GET"}      # a token per answer, every one was accepted
    r.records()
    assert r._token == stick.token and stick.sessions == 1


def test_a_token_variant_header_is_taken_over(stick):
    class Variant(Stick):
        def _next(self):
            super()._next()
            return {"__RequestVerificationTokenone": self.token}
    s = Variant()
    try:
        r = reader(s)
        r.records()
        r.records()
        assert s.sessions == 1 and r._token == s.token
    finally:
        s.dev.stop()


def test_a_device_that_asks_for_a_sign_in_gets_it_once_with_the_exact_document(locked):
    r = with_login(locked)
    assert r.records()[0]["tech"] == "LTE"
    reqs = [(q["method"], q["path"]) for q in locked.dev.requests]
    assert reqs[:2] == [("GET", "/api/webserver/SesTokInfo"), ("POST", "/api/user/login")] and locked.logins == 1
    assert [m for m, _ in reqs].count("POST") == 1 and locked.dev.methods == {"GET", "POST"}
    post = [q for q in locked.dev.requests if q["method"] == "POST"][0]
    assert fx.PASSWORD not in post["body"] and post["path"] == "/api/user/login"
    r.records()
    assert locked.logins == 1


def test_the_default_user_name_is_admin():
    s = Stick(login_required=True, user="admin")
    try:
        assert reader(s, password=fx.PASSWORD).records()
        assert s.logins == 1
    finally:
        s.dev.stop()


def test_a_device_that_needs_a_sign_in_without_a_password_pauses(locked):
    r = reader(locked)
    with pytest.raises(SourceError) as e:
        r.records()
    assert e.value.key == "source.family.auth_failed" and locked.logins == 0 and locked.dev.methods == {"GET"}
    with pytest.raises(SourceError) as e2:
        r.records()
    assert e2.value.key == "source.family.paused"


def test_a_wrong_password_pauses_the_half(locked):
    r = reader(locked, username=fx.USER, password="nope")
    with pytest.raises(SourceError) as e:
        r.records()
    assert e.value.key == "source.family.auth_failed" and locked.logins == 1
    with pytest.raises(SourceError) as e2:
        r.records()
    assert e2.value.key == "source.family.paused" and locked.logins == 1       # no second sign-in while paused
    assert locked.dev.methods <= {"GET", "POST"}


def test_an_ended_session_is_replaced_once(stick):
    r = reader(stick)
    r.records()
    stick.expire = 1
    r.records()
    assert stick.sessions == 2
    s = Stick(login_required=True)
    try:
        r2 = with_login(s)
        r2.records()
        s.expire = 1
        r2.records()
        assert s.sessions == 2 and s.logins == 2
    finally:
        s.dev.stop()


def test_a_session_that_keeps_ending_pauses(stick):
    r = reader(stick)
    r.records()
    stick.expire = 1000
    with pytest.raises(SourceError) as e:
        r.records()
    assert e.value.key == "source.family.auth_failed"
    with pytest.raises(SourceError) as e2:
        r.records()
    assert e2.value.key == "source.family.paused"


def test_the_allow_list_refuses_everything_else(stick):
    r = with_login(stick)
    login = {"Username": "a", "Password": "b", "password_type": "4"}
    for method, path, body in (("GET", "/api/sms/sms-list", None), ("POST", "/api/sms/sms-list", {"PageIndex": "1"}),
                               ("POST", "/api/sms/send-sms", login), ("POST", "/api/sms/delete-sms", {"Index": "1"}),
                               ("GET", "/api/monitoring/status?x=1", None), ("GET", "/api/device/control", None),
                               ("POST", "/api/device/control", {"Control": "1"}), ("POST", "/api/monitoring/status", login),
                               ("PUT", "/api/user/login", login), ("DELETE", "/api/user/login", None), ("GET", "/api/user/login", None),
                               ("POST", "/api/webserver/SesTokInfo", login),
                               ("POST", "/api/user/login", dict(login, extra="x")), ("POST", "/api/user/login", {"Username": "a"}),
                               ("POST", "/api/user/login", dict(login, password_type="3")), ("POST", "/api/user/login", "<request/>"),
                               ("GET", "/api/device/information/../x", None), ("GET", "/api/net/current-plmn/", None)):
        with pytest.raises(Forbidden):
            r._t.request(method, path, body)
    assert stick.dev.requests == []


def test_the_fake_never_sees_another_write_than_the_sign_in(locked):
    r = with_login(locked)
    r.records()
    locked.expire = 1
    r.records()
    writes = [q for q in locked.dev.requests if q["method"] != "GET"]
    assert writes and all(q["method"] == "POST" and q["path"] == "/api/user/login" for q in writes)
    assert not [q for q in locked.dev.requests if "/sms" in q["path"] or "control" in q["path"]]


def test_an_optional_page_the_device_lacks_is_skipped(stick):
    del stick.pages["/api/net/current-plmn"]                          # the stand-in answers 404
    stick.pages.pop("/api/monitoring/traffic-statistics")
    rec = reader(stick).records()[0]
    assert rec["operator"]["name"] == "" and rec["operator"]["plmn"] == "00101" and rec["traffic"]["rx_bytes"] is None
    assert rec["state"] == "connected"


def test_a_page_that_is_not_a_router_is_a_protocol_error(stick):
    stick.pages["/api/monitoring/status"] = {}
    with pytest.raises(SourceError) as e:
        reader(stick).records()
    assert e.value.key == "source.family.protocol"
    del stick.pages["/api/monitoring/status"]
    with pytest.raises(SourceError) as e:
        reader(stick).records()
    assert e.value.key == "source.family.protocol"


def test_a_device_that_is_no_router_at_all_is_a_protocol_error():
    dev = FakeDevice(lambda m, p, h, b: ok_xml("<html><body>hello</body></html>"))
    try:
        with pytest.raises(SourceError) as e:
            read.HilinkReader(url=dev.url).records()
        assert e.value.key == "source.family.protocol"
        assert dev.methods == {"GET"}
    finally:
        dev.stop()


def test_nothing_shows_the_password(locked):
    r = with_login(locked)
    r.records()
    for text in (repr(r), str(r), repr(r._t), repr(read.ALLOW.rules), repr(r._secret)):
        assert fx.PASSWORD not in text
    assert fx.PASSWORD not in "".join(q["body"] + q["path"] for q in locked.dev.requests)


def test_the_connection_test_reports_figures(stick):
    ok, key, details = asyncio.run(reader(stick).test())
    assert ok and key == "source.family.ok"
    assert details == {"model": "STICK-TEST", "devices": 1, "tech": "LTE", "carriers": 1}


def test_the_connection_test_with_a_sign_in(locked):
    ok, key, details = asyncio.run(with_login(locked).test())
    assert ok and key == "source.family.ok" and details["model"] == "STICK-TEST"


def test_the_event_is_a_valid_config_with_a_cellular_list(stick):
    r = reader(stick)
    ev = asyncio.run(r.poll())[0]
    neutral.validate(ev["state"])
    capabilities.validate(ev["capabilities"], "hilink")
    entry = ev["state"]["cellular"][0]
    assert entry["tech"] == "LTE" and entry["bands"] == "B20" and entry["rsrp"] == -96.0 and entry["active"] is True
    assert entry["carrier"] == "example.net" and entry["detail"]["cell"]["enb"] == 43981
