"""ModemManager family: translation, read half against a local stand-in of the router's ubus endpoint, allow-list, sign-in."""
import asyncio
import json

import pytest

from lanloom.firewall import neutral
from lanloom.integrations import capabilities
from lanloom.integrations.modemmanager import model, read
from lanloom.integrations.transport import Forbidden
from lanloom.integrations._mobile import schema
from lanloom.sources._common import SourceError

from ..mobile.fake import FakeDevice, ok_json
from . import fixtures as fx

ACL = {"ubus": {"file": ["exec"], "session": ["access", "login"]}, "file": {read.COMMAND: ["exec"]}}


class Router:
    """The ubus endpoint: ``session login`` gives a session, ``file exec`` of the script answers while the session is live."""

    def __init__(self, doc=None, password=fx.PASSWORD, acl=ACL):
        self.doc = doc if doc is not None else fx.doc_copy()
        self.password = password
        self.acl = acl
        self.logins = 0
        self.sessions = set()
        self.execs = []                         # the (command, params) of every exec
        self.stdout = None                      # replaces the script's output when set
        self.exec_code = 0
        self.dev = FakeDevice(self.handle)
        self.url = self.dev.url

    def expire_sessions(self):
        self.sessions.clear()

    @staticmethod
    def _answer(rid, result=None, error=None):
        body = {"jsonrpc": "2.0", "id": rid}
        body.update({"error": {"code": error, "message": "Access denied"}} if error else {"result": result})
        return ok_json(body)

    def handle(self, method, path, headers, body):
        if method != "POST" or path != "/ubus":
            return 405, {}, b""
        req = json.loads(body)
        sid, obj, meth, args = req["params"]
        if (obj, meth) == ("session", "login"):
            self.logins += 1
            if args.get("username") != fx.USER or args.get("password") != self.password:
                return self._answer(req["id"], [6])
            new = "%032x" % (len(self.sessions) + 0xabc000 + self.logins)
            self.sessions.add(new)
            return self._answer(req["id"], [0, {"ubus_rpc_session": new, "timeout": args["timeout"], "acls": self.acl}])
        if sid not in self.sessions or (obj, meth) != ("file", "exec") or "exec" not in (self.acl.get("ubus") or {}).get("file", []):
            return self._answer(req["id"], error=-32002)
        self.execs.append((args["command"], args["params"]))
        if self.exec_code:
            return self._answer(req["id"], [0, {"code": self.exec_code, "stdout": ""}])
        out = self.stdout if self.stdout is not None else json.dumps(self.doc, indent=2)
        return self._answer(req["id"], [0, {"code": 0, "stdout": out}])


@pytest.fixture()
def rtr():
    r = Router()
    yield r
    r.dev.stop()


def reader(r, **kw):
    args = {"url": r.url, "username": fx.USER, "password": fx.PASSWORD}
    args.update(kw)
    return read.ModemManagerReader(**args)


def rec_of(doc):
    return schema.normalise(model.to_raw(doc), "modemmanager", "0")


# ---------------------------------------------------------------------------- the translation
def test_non_standalone_link_with_carriers_and_the_five_g_band():
    rec = rec_of(fx.doc_copy())
    assert rec["schema"] == "cellular/1" and rec["state"] == "connected" and rec["tech"] == "5G NSA" and rec["roaming"] is False
    assert rec["operator"] == {"name": "example.net", "mcc": "001", "mnc": "01", "plmn": "00101"}
    assert (rec["cell"]["eci"], rec["cell"]["enb"], rec["cell"]["sector"], rec["cell"]["tac"]) == (fx.ECI, 43981, 18, 4660)
    assert rec["cell"]["band"] == "B20" and rec["cell"]["pci"] is None and rec["cell"]["earfcn"] is None
    assert rec["signal"] == {"rsrp": -96.0, "rsrq": -11.0, "sinr": 9.0, "rssi": -66.0, "cqi": None}
    assert [(c["role"], c["band"]) for c in rec["carriers"]] == [("PCC", "B20"), ("SCC", "B3"), ("SCC", "B1")]
    assert rec["carriers"][0]["rsrp"] == -96.0 and rec["carriers"][1]["rsrp"] is None
    assert rec["nr"] == {"band": "n78", "earfcn": None, "pci": None, "rsrp": -95.0, "rsrq": -10.0, "sinr": 14.0, "rssi": None,
                         "bw_dl_mhz": None}
    assert rec["device"] == {"model": "MODEM-TEST", "firmware": "TEST.01.002"}
    assert rec["traffic"]["rx_bytes"] is None


def test_lte_only_and_standalone_five_g():
    d = fx.doc_copy()
    d["info"]["modem"]["generic"].update({"access-technologies": ["lte"], "current-bands": ["eutran-7"]})
    rec = rec_of(d)
    assert rec["tech"] == "LTE" and rec["nr"] is None and [c["band"] for c in rec["carriers"]] == ["B7"]
    d = fx.doc_copy()
    d["info"]["modem"]["generic"].update({"access-technologies": ["5gnr"], "current-bands": ["ngran-78", "ngran-41"]})
    d["location"]["modem"]["location"]["3gpp"]["cid"] = "0123456789"[:9]
    rec = rec_of(d)
    assert rec["tech"] == "5G SA" and rec["cell"]["band"] == "n78" and [c["band"] for c in rec["carriers"]] == ["n78", "n41"]
    assert rec["signal"]["rsrp"] == -95.0 and rec["signal"]["rssi"] is None and rec["nr"] is None
    assert rec["cell"]["eci"] is None and rec["cell"]["enb"] is None          # a 5G cell identity is wider than the LTE one


def test_roaming_and_the_states():
    d = fx.doc_copy()
    d["info"]["modem"]["3gpp"]["registration-state"] = "roaming"
    assert rec_of(d)["roaming"] is True
    for word, state in (("registered", "registered"), ("searching", "searching"), ("disabled", "disconnected"),
                        ("connecting", "registered"), ("failed", "disconnected"), ("whatever", "unknown")):
        d["info"]["modem"]["generic"]["state"] = word
        assert rec_of(d)["state"] == state


def test_placeholders_and_missing_parts_become_unknown_not_numbers():
    d = fx.doc_copy()
    d["signal"]["modem"]["signal"]["lte"] = {"rsrp": "--", "rsrq": "-95.00x", "rssi": "", "snr": "999"}
    d["location"] = None
    d["info"]["modem"]["3gpp"].update({"operator-name": "--", "registration-state": "--"})
    rec = rec_of(d)
    assert rec["signal"] == {"rsrp": None, "rsrq": None, "sinr": None, "rssi": None, "cqi": None}
    assert rec["cell"]["eci"] is None and rec["cell"]["tac"] is None and rec["roaming"] is None
    assert rec["operator"]["name"] == "" and rec["operator"]["plmn"] == "00101"       # the code still comes from the registration
    d["signal"] = None
    assert rec_of(d)["signal"]["rsrp"] is None


def test_garbage_in_the_document_does_not_break_the_translation():
    for doc in ({}, {"info": None}, {"info": {"modem": {"generic": None}}}, [], "x", None, {"info": {"modem": []}}):
        with pytest.raises(ValueError):
            model.to_raw(doc)
    d = fx.doc_copy()
    d["info"]["modem"]["generic"].update({"access-technologies": "lte", "current-bands": "eutran-3", "model": {"x": 1}, "revision": ["x"]})
    d["info"]["modem"]["3gpp"]["operator-code"] = {"a": 1}
    d["location"] = {"modem": {"location": {"3gpp": {"cid": "zz", "tac": "12345678", "mcc": 1, "mnc": None}}}}
    d["signal"] = {"modem": {"signal": {"lte": "bad"}}}
    rec = rec_of(d)
    assert rec["tech"] == "LTE" and rec["cell"]["eci"] is None and rec["cell"]["tac"] is None
    assert [c["band"] for c in rec["carriers"]] == ["B3"] and rec["device"] == {"model": "", "firmware": ""}
    d["info"]["modem"]["generic"].update({"access-technologies": ["lte", 5, None], "current-bands": ["eutran-x", "ngran-", 7, "eutran-3"]})
    assert [c["band"] for c in rec_of(d)["carriers"]] == ["B3"]


def test_no_identity_of_a_person_or_sim_reaches_the_record():
    text = json.dumps(rec_of(fx.doc_copy()))
    for secret in (fx.IMEI, fx.IMSI, fx.ICCID, fx.NUMBER, "imei", "own-numbers", "equipment", "000000000000000000"):
        assert secret not in text


# ---------------------------------------------------------------------------- the read half
def test_bad_settings_are_refused():
    for kw in ({"url": ""}, {"url": "ftp://x"}, {"url": "https://u:p@x"}, {"password": ""}, {"username": ""}, {"username": "a b"}):
        args = {"url": "https://192.0.2.1", "username": fx.USER, "password": fx.PASSWORD}
        args.update(kw)
        with pytest.raises(SourceError) as e:
            read.ModemManagerReader(**args)
        assert e.value.key == "source.family.config"


def test_poll_signs_in_once_and_runs_only_the_script(rtr):
    r = reader(rtr)
    recs = r.records()
    assert len(recs) == 1 and recs[0]["tech"] == "5G NSA"
    calls = [json.loads(q["body"])["params"][1:3] for q in rtr.dev.requests]
    assert calls == [["session", "login"], ["file", "exec"]] and rtr.logins == 1
    assert rtr.execs == [(read.COMMAND, [])] and rtr.dev.methods == {"POST"}
    assert {q["path"] for q in rtr.dev.requests} == {"/ubus"}
    r.records()
    assert rtr.logins == 1 and len(rtr.execs) == 2                  # the session is reused


def test_the_allow_list_refuses_everything_else(rtr):
    r = reader(rtr)
    sid = fx.SID

    def call(obj, method, args, session=sid):
        return {"jsonrpc": "2.0", "id": 1, "method": "call", "params": [session, obj, method, args]}

    bad = [
        call("file", "exec", {"command": "/bin/sh", "params": []}),
        call("file", "exec", {"command": read.COMMAND, "params": ["-c", "id"]}),
        call("file", "exec", {"command": read.COMMAND, "params": [], "env": {"A": "b"}}),
        call("file", "exec", {"command": read.COMMAND}),
        call("file", "exec", {"command": read.COMMAND + " ", "params": []}),
        call("file", "exec", {"command": "/usr/bin/lanloom-modem2", "params": []}),
        call("file", "exec", {"command": read.COMMAND, "params": ()}),
        call("file", "exec", {"command": read.COMMAND, "params": []}, session="0" * 32),
        call("file", "read", {"path": "/etc/passwd"}),
        call("file", "write", {"path": "/tmp/x", "data": "x"}),
        call("uci", "get", {"config": "network"}),
        call("uci", "set", {"config": "network", "section": "lan", "values": {"a": "b"}}),
        call("system", "reboot", {}),
        call("session", "login", {"username": "u", "password": "p", "timeout": 900}, session=sid),
        call("session", "login", {"username": "u", "password": "p"}, session="0" * 32),
        call("session", "login", {"username": "u", "password": "p", "timeout": 900, "x": 1}, session="0" * 32),
        {"jsonrpc": "2.0", "id": 1, "method": "list", "params": ["*"]},
        {"jsonrpc": "2.0", "id": 1, "method": "call", "params": [sid, "file", "exec", {"command": read.COMMAND, "params": []}], "x": 1},
    ]
    for doc in bad:
        with pytest.raises(Forbidden):
            r._t.request("POST", "/ubus", doc)
    for method, path, body in (("GET", "/ubus", None), ("PUT", "/ubus", {}), ("DELETE", "/ubus", None), ("POST", "/ubus/x", {}),
                               ("GET", "/cgi-bin/luci", None)):
        with pytest.raises(Forbidden):
            r._t.request(method, path, body)
    assert rtr.dev.requests == []
    ok = call("file", "exec", {"command": read.COMMAND, "params": []})
    assert r._t.request("POST", "/ubus", ok)[0] == 200 and len(rtr.dev.requests) == 1       # the one allowed call goes out


def test_an_ended_session_is_replaced_once(rtr):
    r = reader(rtr)
    r.records()
    rtr.expire_sessions()
    assert r.records() and rtr.logins == 2 and len(rtr.execs) == 2


def test_an_account_that_may_not_run_the_script_pauses_the_half(rtr):
    rtr.acl = {"ubus": {"session": ["access", "login"]}}
    r = reader(rtr)
    with pytest.raises(SourceError) as e:
        r.records()
    assert e.value.key == "source.family.forbidden" and rtr.logins == 1
    with pytest.raises(SourceError) as e2:
        r.records()
    assert e2.value.key == "source.family.paused" and rtr.logins == 1 and rtr.execs == []


def test_a_wrong_password_pauses_the_half(rtr):
    r = reader(rtr, password="nope")
    with pytest.raises(SourceError) as e:
        r.records()
    assert e.value.key == "source.family.auth_failed" and rtr.logins == 1
    with pytest.raises(SourceError) as e2:
        r.records()
    assert e2.value.key == "source.family.paused" and rtr.logins == 1          # no second sign-in while paused


def test_at_most_four_sign_ins_an_hour(rtr):
    now = [1000.0]
    r = reader(rtr, clock=lambda: now[0])
    for _ in range(4):
        rtr.expire_sessions()
        r.records()
        now[0] += 60
    rtr.expire_sessions()
    with pytest.raises(SourceError) as e:
        r.records()
    assert e.value.key == "source.family.paused" and rtr.logins == 4
    now[0] += 3600
    assert r.records() and rtr.logins == 5


def test_a_script_that_fails_or_prints_no_document_is_a_protocol_error(rtr):
    r = reader(rtr)
    for set_up in (lambda: setattr(rtr, "exec_code", 1), lambda: (setattr(rtr, "exec_code", 0), setattr(rtr, "stdout", "not json")),
                   lambda: setattr(rtr, "stdout", "[1, 2]"), lambda: setattr(rtr, "stdout", "{}"),
                   lambda: setattr(rtr, "stdout", json.dumps({"info": {"modem": {"generic": {}}}}))):
        set_up()
        with pytest.raises(SourceError) as e:
            r.records()
        assert e.value.key == "source.family.protocol"


def test_scope_of_the_account():
    assert read.scope_of(ACL) == "read_only"
    assert read.scope_of({}) == "unknown" and read.scope_of(None) == "unknown"
    assert read.scope_of({"ubus": {"file": ["exec", "write"]}}) == "can_write"
    assert read.scope_of({"ubus": {"*": ["*"]}}) == "can_write"
    assert read.scope_of({"ubus": {"file": ["exec"]}, "file": {"/bin/sh": ["exec"]}}) == "can_write"
    assert read.scope_of({"ubus": {"file": ["exec"]}, "file": {read.COMMAND: ["exec", "write"]}}) == "can_write"
    assert read.scope_of(dict(ACL, uci={"network": ["read", "write"]})) == "can_write"
    r = Router()
    try:
        assert asyncio.run(reader(r).account_scope()) == "read_only"
        r.acl = dict(ACL, ubus={"*": ["*"]})
        assert asyncio.run(reader(r).account_scope()) == "can_write"
    finally:
        r.dev.stop()


def test_nothing_shows_the_password_or_the_session(rtr):
    r = reader(rtr)
    r.records()
    for text in (repr(r), str(r), repr(r._t), repr(read.ALLOW.rules)):
        assert fx.PASSWORD not in text and r._sid not in text


def test_the_connection_test_reports_figures(rtr):
    ok, key, details = asyncio.run(reader(rtr).test())
    assert ok and key == "source.family.ok"
    assert details == {"model": "MODEM-TEST", "devices": 1, "tech": "5G NSA", "carriers": 4}


def test_the_event_is_a_valid_config_with_a_cellular_list(rtr):
    r = reader(rtr)
    ev = asyncio.run(r.poll())[0]
    neutral.validate(ev["state"])
    capabilities.validate(ev["capabilities"], "modemmanager")
    entry = ev["state"]["cellular"][0]
    assert entry["tech"] == "5G NSA" and entry["bands"] == "B20 B3 B1 n78" and entry["rsrp"] == -96.0 and entry["active"] is True
    assert entry["carrier"] == "example.net" and entry["detail"]["cell"]["enb"] == 43981
    assert ev["family"] == "modemmanager"


def test_a_change_of_band_is_logged_in_memory(rtr):
    r = reader(rtr)
    r.records(t=1000.0)
    rtr.doc["info"]["modem"]["generic"]["current-bands"] = ["eutran-3", "eutran-20", "eutran-1", "ngran-78"]
    recs = r.records(t=1100.0)
    assert [c["kind"] for c in recs[0]["changes"]] == ["band"] and recs[0]["changes"][0]["to"] == {"band": "B3"}
