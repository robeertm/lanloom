"""The box's packet capture as a data paths source: sign-in by session id (the two examples of the vendor's paper), the
recording (classic pcap and pcapng, VLAN, IPv6, PPPoE), the strict allow-list, and a whole round against a stand-in web
interface: devices of the home network to the internet, a user without the right, a refused sign-in, a page instead of a
recording. Nothing of a packet but sender, receiver and length leaves the reader."""
import hashlib
import ipaddress
import struct
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest

from lanloom.integrations import transport
from lanloom.integrations.credentials import Secret
from lanloom.integrations.fritzbox import capture as cap
from lanloom.integrations.fritzbox import read

PASSWORD = "a-long-box-password"
SID = "4f1e2d3c4b5a6978"


# ---------------------------------------------------------------------------- sign-in
def test_answers_match_the_examples_of_the_session_id_paper():
    # PBKDF2 challenge (since 7.24) and the old MD5 challenge, both with the example values of the vendor's paper
    assert cap.answer("2$10000$5A1711$2000$5A1722", "1example!") == \
        "5A1722$1798a1672bca7c6463d6b245f82b53703b0f50813401b03e4045a5861e689adb"
    assert cap.answer("1234567z", "äbc") == "1234567z-9e224a41eeefa284df7bb0f26c2913e2"


@pytest.mark.parametrize("bad", ["", "2$x$aa$1$bb", "2$0$aa$1$bb", "2$%d$aa$1$bb" % (cap.MAX_ITER + 1), "short", "2$1$aa$1"])
def test_challenges_it_cannot_answer(bad):
    with pytest.raises(ValueError):
        cap.answer(bad, "pw")


def test_the_first_round_is_kept_for_the_next_sign_in():
    cache = {}
    a = cap.answer("2$1000$aa11$10$bb22", "pw", cache)
    assert len(cache) == 1 and cap.answer("2$1000$aa11$10$bb22", "pw", cache) == a


def test_session_document_with_rights():
    doc = (b"<SessionInfo><SID>" + SID.encode() + b"</SID><Challenge>2$10$aa$10$bb</Challenge><BlockTime>0</BlockTime>"
           b"<Rights><Name>Dial</Name><Access>2</Access><Name>BoxAdmin</Name><Access>2</Access></Rights></SessionInfo>")
    s = cap.parse_session(doc)
    assert s["sid"] == SID and s["rights"] == {"Dial": 2, "BoxAdmin": 2} and s["block_s"] == 0
    assert cap.parse_session(b"<html></html>") is None and cap.parse_session(b"not xml") is None
    assert cap.parse_session(b"<SessionInfo><SID>0000000000000000</SID><BlockTime>12</BlockTime></SessionInfo>")["block_s"] == 12


# ---------------------------------------------------------------------------- recordings
def eth(src, dst, payload_len=100, vlan=False, v6=False, proto=None):
    """One Ethernet frame with an IPv4/IPv6 header whose length field says ``payload_len`` bytes (the snap length cuts the rest)."""
    if v6:
        ip = struct.pack("!IHBB", 0x60000000, payload_len, 6, 64) + ipaddress.ip_address(src).packed + ipaddress.ip_address(dst).packed
        et = 0x86DD
    else:
        ip = struct.pack("!BBHHHBBH", 0x45, 0, payload_len, 0, 0, 64, 6, 0) + ipaddress.ip_address(src).packed + ipaddress.ip_address(dst).packed
        et = 0x0800
    head = b"\x02" * 6 + b"\x04" * 6
    if vlan:
        head += struct.pack("!HH", 0x8100, 10)
    if proto == "pppoe":
        return head + struct.pack("!H", 0x8864) + b"\x11\x00\x00\x01\x00\x00" + struct.pack("!H", 0x0057 if v6 else 0x0021) + ip
    return head + struct.pack("!H", et) + ip


def pcap(frames, big=False, linktype=1):
    e = ">" if big else "<"
    out = struct.pack(e + "IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 128, linktype)
    for f in frames:
        out += struct.pack(e + "IIII", 1, 2, len(f), len(f)) + f
    return out


def pcapng(frames):
    def block(t, body):
        body += b"\x00" * (-len(body) % 4)
        n = 12 + len(body)
        return struct.pack("<II", t, n) + body + struct.pack("<I", n)
    out = block(0x0A0D0D0A, struct.pack("<IHHq", 0x1A2B3C4D, 1, 0, -1))
    out += block(1, struct.pack("<HHI", 1, 0, 128))
    for f in frames:
        out += block(6, struct.pack("<IIIII", 0, 0, 0, len(f), len(f)) + f)
    return out


def read_all(data, step=None):
    got = []
    r = cap.PcapReader(lambda s, d, n: got.append((str(ipaddress.ip_address(s)), str(ipaddress.ip_address(d)), n)))
    if step:
        for i in range(0, len(data), step):
            r.feed(data[i:i + step])
    else:
        r.feed(data)
    return got, r


FRAMES = [eth("192.168.178.20", "203.0.113.5", 1400), eth("203.0.113.5", "192.168.178.20", 60, vlan=True),
          eth("2001:db8::20", "2001:db8:ff::1", 500, v6=True), eth("192.168.178.21", "198.51.100.7", 300, proto="pppoe"),
          b"\x02" * 12 + b"\x08\x06" + b"\x00" * 28]                          # an ARP frame: no IP, not counted

WANT = [("192.168.178.20", "203.0.113.5", 1400), ("203.0.113.5", "192.168.178.20", 60), ("2001:db8::20", "2001:db8:ff::1", 540),
        ("192.168.178.21", "198.51.100.7", 300)]


@pytest.mark.parametrize("data", [pcap(FRAMES), pcap(FRAMES, big=True), pcapng(FRAMES)], ids=["pcap-le", "pcap-be", "pcapng"])
def test_recordings_give_sender_receiver_and_ip_length(data):
    got, r = read_all(data)
    assert got == WANT and r.packets == 4 and r.other == 1
    assert read_all(data, step=7)[0] == WANT                 # the stream arrives in pieces of any size


def test_raw_ip_and_cooked_link_types():
    raw = [eth("10.0.0.2", "192.0.2.9", 80)[14:]]
    assert read_all(pcap(raw, linktype=101))[0] == [("10.0.0.2", "192.0.2.9", 80)]
    sll = [b"\x00" * 14 + struct.pack("!H", 0x0800) + eth("10.0.0.2", "192.0.2.9", 80)[14:]]
    assert read_all(pcap(sll, linktype=113))[0] == [("10.0.0.2", "192.0.2.9", 80)]


@pytest.mark.parametrize("data", [b"<!DOCTYPE html><html>", b"HTTP", b"\x00\x01\x02\x03" * 8])
def test_a_page_instead_of_a_recording_is_refused(data):
    with pytest.raises(cap.PcapError):
        read_all(data)


def test_tally_is_bounded():
    t = cap.Tally(max_keys=2)
    a, b, c = (ipaddress.ip_address(x).packed for x in ("10.0.0.1", "10.0.0.2", "10.0.0.3"))
    t.add(a, b, 10); t.add(a, b, 5); t.add(b, a, 1); t.add(c, a, 7)
    assert sorted((str(s), str(d), n) for s, d, n in t.take()) == [("10.0.0.1", "10.0.0.2", 15), ("10.0.0.2", "10.0.0.1", 1)]
    assert t.dropped == 7 and t.take() == []


# ---------------------------------------------------------------------------- allow-list
def test_nothing_outside_the_list_is_sent():
    t = transport.Transport("http://192.0.2.1", cap.ALLOW, timeout=1)
    for method, path, body in (("GET", "/data.lua", None), ("POST", "/data.lua", {"page": "x"}),
                               ("GET", "/cgi-bin/capture_notimeout?iface=stopall&capture=Stop&sid=" + SID, None),
                               ("GET", "/cgi-bin/capture_notimeout?ifaceorminor=1-lan&snaplen=128&capture=Start&sid=" + SID + "&x=1", None),
                               ("GET", "/cgi-bin/capture_notimeout?ifaceorminor=../x&snaplen=128&capture=Start&sid=" + SID, None),
                               ("POST", cap.LOGIN_PATH, {"username": "u", "response": "x"}),
                               ("POST", cap.LOGIN_PATH, {"username": "u", "response": cap.answer("1234567z", "p"), "rights": "1"}),
                               ("PUT", cap.LOGIN_PATH, None)):
        with pytest.raises(transport.Forbidden):
            t.request(method, path, body)
    with pytest.raises(transport.Forbidden):
        t.stream("/cgi-bin/capture_notimeout?iface=stopall&capture=Stop&sid=" + SID)
    assert t.sent == 0 and t.refused == 9


# ---------------------------------------------------------------------------- a whole round against a stand-in
class FakeWeb:
    """The box's web interface: session id sign-in (PBKDF2), rights, sign-out, and the capture page streaming a recording."""

    def __init__(self, recording, rights=(("BoxAdmin", 2),), password=PASSWORD, capture_page=None):
        self.recording, self.rights, self.password, self.capture_page = recording, rights, password, capture_page
        self.requests, self.logged_out = [], []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                outer.requests.append(("GET", self.path))
                q = parse_qs(urlsplit(self.path).query)
                if self.path.startswith("/login_sid.lua"):
                    if "logout" in q:
                        outer.logged_out.append(q.get("sid", [""])[0])
                    return outer.session(self, "0" * 16)
                if self.path.startswith("/cgi-bin/capture_notimeout"):
                    if q.get("sid", [""])[0] != SID:
                        return outer.send(self, 403, b"")
                    if outer.capture_page is not None:
                        return outer.send(self, 200, outer.capture_page, "text/html")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.end_headers()
                    for i in range(0, len(outer.recording), 50):      # in pieces, like a live stream
                        self.wfile.write(outer.recording[i:i + 50])
                        self.wfile.flush()
                    return None
                return outer.send(self, 404, b"")

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
                outer.requests.append(("POST", self.path, "password" in body))
                f = parse_qs(body)
                good = cap.answer(outer.challenge, outer.password)
                ok = f.get("username") == ["lanloom"] and f.get("response") == [good]
                return outer.session(self, SID if ok else "0" * 16)

        self.challenge = "2$1000$5a1711$100$5a1722"
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.httpd.daemon_threads = True
        self.url = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def session(self, h, sid):
        rights = "".join("<Name>%s</Name><Access>%d</Access>" % r for r in self.rights) if sid != "0" * 16 else ""
        doc = ("<?xml version=\"1.0\" encoding=\"utf-8\"?><SessionInfo><SID>%s</SID><Challenge>%s</Challenge><BlockTime>0</BlockTime>"
               "<Rights>%s</Rights></SessionInfo>" % (sid, self.challenge, rights)).encode()
        self.send(h, 200, doc, "text/xml")

    @staticmethod
    def send(h, status, body, ctype="text/xml"):
        h.send_response(status)
        h.send_header("Content-Type", ctype)
        h.send_header("Content-Length", str(len(body)))
        h.end_headers()
        h.wfile.write(body)

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


NET = [eth("192.168.178.20", "203.0.113.5", 1400)] * 3 + [eth("203.0.113.5", "192.168.178.20", 900)] * 2 + \
      [eth("192.168.178.21", "198.51.100.7", 600), eth("2001:db8::21", "2001:db8:ff::9", 200, v6=True)]


def run_round(web, password=PASSWORD):
    c = cap.Capture(web.url, "lanloom", Secret(password))
    wait = c.run_once()
    flows, info = c.take()
    return c, wait, {(str(s), str(d)): n for s, d, n in flows}, info


def test_round_books_every_device_of_the_home_network():
    web = FakeWeb(pcap(NET))
    try:
        c, wait, flows, info = run_round(web)
    finally:
        web.stop()
    assert wait is None
    assert flows == {("192.168.178.20", "203.0.113.5"): 4200, ("203.0.113.5", "192.168.178.20"): 1800,
                     ("192.168.178.21", "198.51.100.7"): 600, ("2001:db8::21", "2001:db8:ff::9"): 240}
    assert info["packets"] == 7 and info["bytes"] == 6840
    assert web.logged_out == [SID]                                       # signed out after the recording
    assert not any(r[0] == "POST" and r[2] for r in web.requests if len(r) > 2)   # the password itself never travels
    paths = [r[1] for r in web.requests]
    assert any(p.startswith("/cgi-bin/capture_notimeout?ifaceorminor=1-lan&snaplen=128&capture=Start&sid=" + SID) for p in paths)


def test_user_without_the_right_for_the_settings_is_named():
    web = FakeWeb(pcap(NET), rights=(("Dial", 2), ("BoxAdmin", 0)))
    try:
        c, wait, flows, info = run_round(web)
    finally:
        web.stop()
    assert info["state"] == "no_right" and wait == cap.REFUSED_PAUSE_S and not flows
    assert not any(p[1].startswith("/cgi-bin/") for p in web.requests)      # no recording is even asked for
    assert web.logged_out == [SID]


def test_refused_sign_in_pauses():
    web = FakeWeb(pcap(NET))
    try:
        c, wait, flows, info = run_round(web, password="wrong")
    finally:
        web.stop()
    assert info["state"] == "login_failed" and wait >= cap.REFUSED_PAUSE_S and not flows


def test_page_instead_of_a_recording_means_no_capture():
    web = FakeWeb(b"", capture_page=b"<!DOCTYPE html><html><title>x</title></html>")
    try:
        c, wait, flows, info = run_round(web)
    finally:
        web.stop()
    assert info["state"] == "no_capture" and info["error"] == "not_pcap" and wait == cap.REFUSED_PAUSE_S


def test_unreachable_web_interface():
    c = cap.Capture("http://127.0.0.1:9", "lanloom", Secret(PASSWORD))
    assert c.run_once() is None and c.take()[1]["state"] == "unreachable"


def test_sign_ins_are_capped_per_hour():
    web = FakeWeb(pcap(NET))
    try:
        c = cap.Capture(web.url, "lanloom", Secret("wrong"))
        for _ in range(cap.LOGINS_PER_HOUR):
            c.run_once()
        assert c.run_once() == 600.0 and c.take()[1]["state"] == "blocked"
        posts = [r for r in web.requests if r[0] == "POST"]
        assert len(posts) == cap.LOGINS_PER_HOUR
    finally:
        web.stop()


def test_thread_starts_and_stops_cleanly():
    web = FakeWeb(pcap(NET))
    try:
        c = cap.Capture(web.url, "lanloom", Secret(PASSWORD), sleep=lambda s: time.sleep(0.05))
        c.start()
        for _ in range(100):
            if c.info["packets"]:
                break
            time.sleep(0.02)
        c.stop()
        flows, info = c.take()
        assert info["state"] == "stopped" and info["packets"] >= 7
    finally:
        web.stop()


# ---------------------------------------------------------------------------- the reader
def test_reader_records_only_after_the_tick_and_with_an_account():
    assert read.FritzboxReader(url="http://192.168.178.1", username="lanloom", password="pw").captures is False
    r = read.FritzboxReader(url="http://192.168.178.1", username="lanloom", password="pw", capture=True)
    assert r.captures and repr(r._capture) == "Capture(Transport(192.168.178.1:80))"
    assert read.FritzboxReader(url="http://192.168.178.1", capture=True).captures is False       # no account: no recording
    assert read.FritzboxReader(url="http://192.168.178.1", username="lanloom", password="pw", capture="yes").captures is False


@pytest.mark.parametrize("scheme, host, port, want", [
    ("http", "192.168.178.1", 49000, "http://192.168.178.1"), ("https", "192.168.178.1", 49443, "https://192.168.178.1"),
    ("http", "box.lan", 8080, "http://box.lan:8080"), ("https", "[fd00::1]", 49443, "https://[fd00::1]"),
    ("http", "fd00::1", 49000, "http://[fd00::1]")])
def test_web_interface_address(scheme, host, port, want):
    assert cap.web_base(scheme, host, port) == want


def test_capture_event_carries_flows_and_state():
    r = read.FritzboxReader(url="http://192.168.178.1", username="lanloom", password="pw", capture=True)
    r._capture.tally.add(ipaddress.ip_address("192.168.178.20").packed, ipaddress.ip_address("203.0.113.5").packed, 10)
    ev = r.capture_event()
    assert ev["type"] == "router_flows" and ev["flows"] == [(ipaddress.ip_address("192.168.178.20"), ipaddress.ip_address("203.0.113.5"), 10)]
    assert ev["capture"]["state"] == "starting" and set(ev["capture"]) >= {"state", "packets", "bytes"}
    assert "password" not in repr(ev) and "pw" not in str(ev["capture"])


# ---------------------------------------------------------------------------- B3: the connection test looks at the recording too
def check_of(web, password=PASSWORD):
    return cap.Capture(web.url, "lanloom", Secret(password)).check()


def test_check_passes_when_the_box_offers_a_recording_and_keeps_nothing():
    web = FakeWeb(pcap(NET))
    try:
        c = cap.Capture(web.url, "lanloom", Secret(PASSWORD))
        assert c.check() == ""
        flows, info = c.take()
    finally:
        web.stop()
    assert not flows and info["packets"] == 0                            # nothing is read on, counted or kept
    assert web.logged_out == [SID]                                       # signed out again
    starts = [r[1] for r in web.requests if r[1].startswith("/cgi-bin/capture_notimeout")]
    assert len(starts) == 1                                              # one look, no recording keeps running


def test_check_names_a_missing_right_without_asking_for_the_recording():
    web = FakeWeb(pcap(NET), rights=(("Dial", 2), ("BoxAdmin", 0)))
    try:
        assert check_of(web) == "no_right"
    finally:
        web.stop()
    assert not any(r[1].startswith("/cgi-bin/") for r in web.requests if len(r) > 1)
    assert web.logged_out == [SID]


def test_check_names_a_page_instead_of_a_recording():
    web = FakeWeb(b"", capture_page=b"<!DOCTYPE html><html><title>x</title></html>")
    try:
        assert check_of(web) == "not_offered"
    finally:
        web.stop()
    assert web.logged_out == [SID]


def test_check_names_a_refused_sign_in_and_an_unreachable_interface():
    web = FakeWeb(pcap(NET))
    try:
        assert check_of(web, password="wrong") == "login_failed"
    finally:
        web.stop()
    assert cap.Capture("http://127.0.0.1:9", "lanloom", Secret(PASSWORD)).check() == "unreachable"


def test_the_reader_test_fails_with_the_clicks_when_the_recording_cannot_start():
    import asyncio
    from tests.integrations.fritzbox.fake_box import FakeBox
    from tests.integrations.fritzbox import fixtures as fx
    box = FakeBox()
    try:
        for web, key in ((FakeWeb(pcap(NET)), "source.family.ok"),
                         (FakeWeb(pcap(NET), rights=(("BoxAdmin", 0),)), "source.family.capture_no_right"),
                         (FakeWeb(b"", capture_page=b"<html></html>"), "source.family.capture_not_offered")):
            try:
                r = read.FritzboxReader(url=box.url, username=fx.USER, password=fx.PASSWORD, capture=True)
                r._capture = cap.Capture(web.url, "lanloom", Secret(PASSWORD))       # the stand-in of the web interface
                ok, got, _ = asyncio.run(r.test())
                assert got == key and ok == (key == "source.family.ok")
            finally:
                web.stop()
    finally:
        box.stop()
    # a connection without the tick tests the interface only: no web sign-in at all
    web = FakeWeb(pcap(NET))
    try:
        box2 = FakeBox()
        try:
            ok, got, _ = asyncio.run(read.FritzboxReader(url=box2.url, username=fx.USER, password=fx.PASSWORD).test())
            assert ok and got == "source.family.ok" and not web.requests
        finally:
            box2.stop()
    finally:
        web.stop()


# ---------------------------------------------------------------------------- B2/B4: the state shown after a change, Lanloom's own limit
def test_own_sign_in_limit_is_told_apart_from_the_box_locking_sign_ins():
    web = FakeWeb(pcap(NET))
    try:
        c = cap.Capture(web.url, "lanloom", Secret("wrong"))
        for _ in range(cap.LOGINS_PER_HOUR):
            c.run_once()
        c.run_once()
        info = c.take()[1]
    finally:
        web.stop()
    assert info["state"] == "blocked" and info["error"] == "logins" and info["until"]


def test_the_core_forgets_the_old_reader_and_shows_the_new_one_as_starting():
    from types import SimpleNamespace
    from lanloom.core import Core
    from lanloom.store import Store
    c = Core(SimpleNamespace(data_dir=None, demo=False, probe=True), Store(":memory:"), None)
    integ = c.save_integration("fritzbox", "Box", {"url": "http://192.0.2.1", "username": "u", "capture": True}, {"password": "pw-pw-pw-pw"})
    st = c.router_capture[integ["id"]]
    assert st["state"] == "starting"
    # the old reader says goodbye late: that must not turn the new one into "Stopped"
    c.on_event("int:%d" % integ["id"], integ["id"], {"type": "router_flows", "capture": {"state": "stopped"}, "flows": []})
    assert c.router_capture[integ["id"]]["state"] == "starting"
    assert [i for i in c.integrations() if i["id"] == integ["id"]][0]["capture"]["state"] == "starting"
    # unticking the recording removes its state at once
    c.save_integration("fritzbox", "Box", {"url": "http://192.0.2.1", "username": "u"}, {"password": "pw-pw-pw-pw"}, existing_id=integ["id"])
    assert integ["id"] not in c.router_capture
