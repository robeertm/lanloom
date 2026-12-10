"""The box's packet capture as a data paths source: the traffic of the whole home network, per device and per destination.

The box has no NetFlow/IPFIX, no SNMP and no byte counter per device. What it does have is a packet capture for support
cases (the page ``/html/capture.html`` of its web interface). Lanloom can use it - **only when an administrator ticks
the option** for this connection (``capture``, off by default). Then Lanloom:

* signs in to the web interface with the same user (session id, ``/login_sid.lua?version=2``: PBKDF2 challenge-response
  as in AVM's paper "Session ID", MD5 for releases before 7.24; the password never travels, only the answer);
* checks that the user holds the right for the box settings (``BoxAdmin``) - the capture needs it;
* asks the box for a live recording of its interface to the home network (``/cgi-bin/capture_notimeout``,
  ``ifaceorminor=1-lan``, short snap length): a pcap stream the box sends until Lanloom closes the connection;
* reads only the IP header of each packet (source, destination, length) and adds the bytes up in memory. Packets are
  never written anywhere; what reaches the data paths is the same as for NetFlow: device, country, bytes.

Nothing else is sent: the allow-list below names the sign-in page, the sign-in answer, the start of the recording and the
sign-out, each with a strict pattern. Closing the stream ends the recording on the box.

Product names are used only to identify compatible products; no affiliation or endorsement.
"""
import hashlib
import ipaddress
import logging
import re
import struct
import threading
import time
import xml.etree.ElementTree as ET

from ..transport import Forbidden, Transport, TransportError, read_allowlist

log = logging.getLogger("lanloom.integrations.fritzbox.capture")

LOGIN_PATH = "/login_sid.lua?version=2"
IFACE = "1-lan"                               # the box's bridge to the home network: every packet between a device and the box
IFACE_RE = r"[0-9]{1,2}-[a-z0-9]{1,12}"
SNAPLEN = 128                                 # enough for the link, VLAN and IPv6 headers; nothing of the payload is kept anyway
SID_RE = r"[0-9a-f]{16}"
START_RE = r"/cgi-bin/capture_notimeout\?ifaceorminor=%s&snaplen=[0-9]{2,4}&capture=Start&sid=%s" % (IFACE_RE, SID_RE)
LOGOUT_RE = re.escape(LOGIN_PATH) + r"&logout=1&sid=%s" % SID_RE
USER_RE = re.compile(r"\A[^\x00-\x1f\"\\]{1,64}\Z")              # as the reader's user name check
RESPONSE_RE = re.compile(r"\A(?:[0-9a-fA-F]{2,128}\$[0-9a-f]{64}|[0-9a-zA-Z]{8,64}-[0-9a-f]{32})\Z")
ALLOW = read_allowlist(
    (re.escape(LOGIN_PATH), START_RE, LOGOUT_RE),
    form_login=(re.escape(LOGIN_PATH), {"username": lambda v: isinstance(v, str) and USER_RE.match(v) is not None,
                                        "response": lambda v: isinstance(v, str) and RESPONSE_RE.match(v) is not None}))

EMPTY_SID = "0" * 16
MAX_ITER = 2_000_000                          # a sign-in challenge asking for more rounds is not answered
LOGINS_PER_HOUR = 6
REFUSED_PAUSE_S = 900.0                       # after a refused sign-in or a missing right: the box locks out repeated tries
RETRY_S = (10.0, 60.0, 300.0)                 # after a stream ended: try again after these pauses (then the last one)
READ_TIMEOUT_S = 90.0                         # a quiet home network still sends a packet a minute (and the box closes idle streams)
MAX_KEYS = 20000                              # address pairs held between two hand-overs; more are counted as "not booked"
MAX_RECORD = 262144
CHUNK = 65536

STATES = ("starting", "running", "login_failed", "no_right", "blocked", "unreachable", "no_capture", "stopped")


# ---------------------------------------------------------------------------- sign-in (session id)
def _md5_answer(challenge: str, password: str) -> str:
    """The answer of releases before 7.24: ``<challenge>-<md5 of UTF-16LE "<challenge>-<password>">``; code points above
    255 are replaced by a dot, as the paper says."""
    text = "%s-%s" % (challenge, "".join(c if ord(c) < 256 else "." for c in password))
    return "%s-%s" % (challenge, hashlib.md5(text.encode("utf-16-le"), usedforsecurity=False).hexdigest())


def answer(challenge: str, password: str, cache: dict = None) -> str:
    """The answer to one challenge of ``login_sid.lua?version=2``. ``2$<iter1>$<salt1>$<iter2>$<salt2>``: PBKDF2-HMAC-SHA256
    twice (the first one depends only on the password and is kept in ``cache``), answer ``<salt2>$<hash2>``. Any other
    challenge is an old release's MD5 challenge. Raises ``ValueError`` for a challenge it cannot answer."""
    challenge = str(challenge or "")
    if challenge.startswith("2$"):
        parts = challenge.split("$")
        if len(parts) != 5:
            raise ValueError("challenge")
        it1, s1, it2, s2 = int(parts[1]), bytes.fromhex(parts[2]), int(parts[3]), bytes.fromhex(parts[4])
        if not (0 < it1 <= MAX_ITER and 0 < it2 <= MAX_ITER and 1 <= len(s1) <= 64 and 1 <= len(s2) <= 64):
            raise ValueError("challenge")
        key = (it1, s1)
        h1 = cache.get(key) if cache is not None else None
        if h1 is None:
            h1 = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), s1, it1)
            if cache is not None:
                cache.clear()
                cache[key] = h1
        h2 = hashlib.pbkdf2_hmac("sha256", h1, s2, it2)
        return "%s$%s" % (parts[4], h2.hex())
    if not re.fullmatch(r"[0-9a-zA-Z]{8,64}", challenge):
        raise ValueError("challenge")
    return _md5_answer(challenge, password)


def parse_session(data) -> dict:
    """``{"sid", "challenge", "block_s", "rights": {name: access}}`` of a ``SessionInfo`` document; None when it is not one."""
    try:
        root = ET.fromstring(data if isinstance(data, (bytes, str)) else b"")
    except ET.ParseError:
        return None
    if root.tag != "SessionInfo":
        return None
    sid = (root.findtext("SID") or "").strip().lower()
    out = {"sid": sid if re.fullmatch(SID_RE, sid) else EMPTY_SID, "challenge": (root.findtext("Challenge") or "").strip()[:200],
           "block_s": 0, "rights": {}}
    try:
        out["block_s"] = max(0, min(3600, int((root.findtext("BlockTime") or "0").strip())))
    except ValueError:
        pass
    rights = root.find("Rights")
    if rights is not None:
        name = None
        for el in rights:                               # <Name>..</Name><Access>..</Access> pairs
            if el.tag == "Name":
                name = (el.text or "").strip()[:32]
            elif el.tag == "Access" and name:
                try:
                    out["rights"][name] = int((el.text or "0").strip())
                except ValueError:
                    pass
                name = None
    return out


# ---------------------------------------------------------------------------- the recording (pcap / pcapng)
ETH, RAW, RAW_ALT, RAW_BSD, SLL, IPV4_LT, IPV6_LT, SLL2 = 1, 101, 12, 14, 113, 228, 229, 276
_VLAN = (0x8100, 0x88A8, 0x9100)


def ip_of_frame(linktype: int, frame: bytes):
    """``(src bytes, dst bytes, ip length)`` of one captured frame, None when it carries no IP packet."""
    off, proto = 0, None
    if linktype == ETH:
        if len(frame) < 14:
            return None
        proto, off = struct.unpack_from("!H", frame, 12)[0], 14
        while proto in _VLAN and len(frame) >= off + 4:
            proto, off = struct.unpack_from("!H", frame, off + 2)[0], off + 4
        if proto == 0x8864 and len(frame) >= off + 8:   # PPPoE session: PPP protocol after the 6 byte header
            ppp = struct.unpack_from("!H", frame, off + 6)[0]
            proto, off = {0x0021: 0x0800, 0x0057: 0x86DD}.get(ppp), off + 8
    elif linktype == SLL:
        if len(frame) < 16:
            return None
        proto, off = struct.unpack_from("!H", frame, 14)[0], 16
    elif linktype == SLL2:
        if len(frame) < 20:
            return None
        proto, off = struct.unpack_from("!H", frame, 0)[0], 20
    elif linktype in (RAW, RAW_ALT, RAW_BSD, IPV4_LT, IPV6_LT):
        if not frame:
            return None
        proto = 0x0800 if frame[0] >> 4 == 4 else 0x86DD if frame[0] >> 4 == 6 else None
    else:
        return None
    if proto == 0x0800 and len(frame) >= off + 20 and frame[off] >> 4 == 4:
        return frame[off + 12:off + 16], frame[off + 16:off + 20], struct.unpack_from("!H", frame, off + 2)[0]
    if proto == 0x86DD and len(frame) >= off + 40 and frame[off] >> 4 == 6:
        return frame[off + 8:off + 24], frame[off + 24:off + 40], struct.unpack_from("!H", frame, off + 4)[0] + 40
    return None


class PcapError(Exception):
    pass


class PcapReader:
    """Incremental reader of a classic pcap or a pcapng stream: ``feed(bytes)`` calls ``on_packet(src, dst, length)`` for
    every IP packet. Raises ``PcapError`` when the stream is not a recording (for example a web page instead)."""

    def __init__(self, on_packet):
        self._buf = bytearray()
        self._on = on_packet
        self._kind = None                 # "pcap" | "ng"
        self._end = "<"
        self._nano = False
        self._lt = ETH
        self._ifaces = []                 # pcapng: link type per interface
        self.packets = 0
        self.other = 0                    # frames without an IP packet (ARP, ...)

    def feed(self, data: bytes) -> None:
        self._buf += data
        if self._kind is None and not self._head():
            return
        if self._kind == "pcap":
            self._pcap()
        else:
            self._ng()

    def _head(self) -> bool:
        if len(self._buf) < 24 and not (len(self._buf) >= 4 and bytes(self._buf[:4]) == b"\x0a\x0d\x0d\x0a"):
            if len(self._buf) >= 4 and bytes(self._buf[:4]) not in (b"\xd4\xc3\xb2\xa1", b"\xa1\xb2\xc3\xd4", b"\x4d\x3c\xb2\xa1",
                                                                  b"\xa1\xb2\x3c\x4d", b"\x0a\x0d\x0d\x0a"):
                raise PcapError("not a recording")
            return False
        magic = bytes(self._buf[:4])
        if magic == b"\x0a\x0d\x0d\x0a":
            self._kind = "ng"
            return True
        if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1"):
            self._end = "<"
        elif magic in (b"\xa1\xb2\xc3\xd4", b"\xa1\xb2\x3c\x4d"):
            self._end = ">"
        else:
            raise PcapError("not a recording")
        self._nano = magic in (b"\x4d\x3c\xb2\xa1", b"\xa1\xb2\x3c\x4d")
        self._lt = struct.unpack_from(self._end + "I", self._buf, 20)[0] & 0xFFFF
        del self._buf[:24]
        self._kind = "pcap"
        return True

    def _packet(self, linktype: int, frame: bytes) -> None:
        hit = ip_of_frame(linktype, frame)
        if hit is None:
            self.other += 1
            return
        self.packets += 1
        self._on(*hit)

    def _pcap(self) -> None:
        buf, fmt, pos = self._buf, self._end + "IIII", 0
        while len(buf) - pos >= 16:
            _, _, incl, _orig = struct.unpack_from(fmt, buf, pos)
            if incl > MAX_RECORD:
                raise PcapError("record too large")
            if len(buf) - pos < 16 + incl:
                break
            self._packet(self._lt, bytes(buf[pos + 16:pos + 16 + incl]))
            pos += 16 + incl
        del buf[:pos]

    def _ng(self) -> None:
        buf, pos = self._buf, 0
        while len(buf) - pos >= 12:
            if bytes(buf[pos:pos + 4]) == b"\x0a\x0d\x0d\x0a":          # section header: the byte order of the section
                bom = bytes(buf[pos + 8:pos + 12])
                self._end = "<" if bom == b"\x4d\x3c\x2b\x1a" else ">" if bom == b"\x1a\x2b\x3c\x4d" else None
                if self._end is None:
                    raise PcapError("not a recording")
                self._ifaces = []
            btype, blen = struct.unpack_from(self._end + "II", buf, pos)
            if blen < 12 or blen > MAX_RECORD + 64 or blen % 4:
                raise PcapError("bad block")
            if len(buf) - pos < blen:
                break
            body = bytes(buf[pos + 8:pos + blen - 4])
            if btype == 1 and len(body) >= 8:                            # interface description
                self._ifaces.append(struct.unpack_from(self._end + "H", body, 0)[0])
            elif btype == 6 and len(body) >= 20:                         # enhanced packet
                iface, _, _, cap, _orig = struct.unpack_from(self._end + "IIIII", body, 0)
                lt = self._ifaces[iface] if iface < len(self._ifaces) else ETH
                self._packet(lt, body[20:20 + cap])
            elif btype == 3 and len(body) >= 4:                          # simple packet
                self._packet(self._ifaces[0] if self._ifaces else ETH, body[4:])
            pos += blen
        del buf[:pos]


class Tally:
    """Bytes per (source, destination) between two hand-overs."""

    def __init__(self, max_keys: int = MAX_KEYS):
        self._d = {}
        self._max = max_keys
        self.dropped = 0
        self._lock = threading.Lock()

    def add(self, src: bytes, dst: bytes, size: int) -> None:
        key = (src, dst)
        with self._lock:
            if key in self._d:
                self._d[key] += size
            elif len(self._d) < self._max:
                self._d[key] = size
            else:
                self.dropped += size

    def take(self) -> list:
        """``[(source address, destination address, bytes)]`` since the last call (``ipaddress`` objects)."""
        with self._lock:
            d, self._d = self._d, {}
        out = []
        for (s, t), n in d.items():
            try:
                out.append((ipaddress.ip_address(s), ipaddress.ip_address(t), int(n)))
            except ValueError:
                continue
        return out


# ---------------------------------------------------------------------------- the running recording
class Capture:
    """One recording of one box, in a thread of its own. ``start()``, ``take()`` (flows since the last call plus the
    state), ``stop()``. Never raises into the caller."""

    def __init__(self, base_url: str, user: str, secret, allow_self_signed: bool = False, iface: str = IFACE,
                 clock=time.time, sleep=None):
        if not re.fullmatch(IFACE_RE, iface):
            raise ValueError("interface")
        self._t = Transport(base_url, ALLOW, allow_self_signed=bool(allow_self_signed), timeout=15.0)
        self._user = str(user or "")
        self._secret = secret
        self._iface = iface
        self._clock = clock
        self._stop = threading.Event()
        self._sleep = sleep or (lambda s: self._stop.wait(s))
        self._thread = None
        self._stream = None
        self._sid = None
        self._cache = {}
        self._logins = []
        self._ran = False
        self.tally = Tally()
        self._lock = threading.Lock()
        self.info = {"state": "starting", "since": None, "packets": 0, "bytes": 0, "error": None, "until": None}

    def __repr__(self):
        return "Capture(%r)" % self._t

    # -- state
    def _set(self, state: str, error=None, until=None) -> None:
        with self._lock:
            if self.info["state"] != state:
                self.info["since"] = self._clock()
            self.info.update(state=state, error=error, until=until)

    def take(self):
        flows = self.tally.take()
        with self._lock:
            info = dict(self.info)
        info["dropped"] = self.tally.dropped
        return flows, info

    # -- lifecycle
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="box-capture", daemon=True)
        self._thread.start()

    def stop(self, wait: float = 5.0) -> None:
        self._stop.set()
        st = self._stream
        if st is not None:
            st.close()
        if self._thread and self._thread is not threading.current_thread():
            self._thread.join(wait)
        self._logout()
        self._set("stopped")

    # -- one round
    def _loop(self) -> None:
        fails = 0
        while not self._stop.is_set():
            self._ran = False
            try:
                wait = self.run_once()
                if self._ran:
                    fails = 0                    # a recording ran: the next pause starts short again
            except Exception:                    # never let the thread die silently
                log.exception("box capture failed")
                self._set("unreachable", "internal")
                wait = None
            if self._stop.is_set():
                break
            if wait is None:
                wait = RETRY_S[min(fails, len(RETRY_S) - 1)]
                fails += 1
            self._sleep(wait)

    def run_once(self):
        """Sign in, record until the stream ends. Returns the pause before the next try in seconds, or None for the
        normal retry pause."""
        sid, pause = self._login()
        if sid is None:
            return pause
        self._sid = sid
        path = "/cgi-bin/capture_notimeout?ifaceorminor=%s&snaplen=%d&capture=Start&sid=%s" % (self._iface, SNAPLEN, sid)
        try:
            st = self._t.stream(path, read_timeout=READ_TIMEOUT_S)
        except Forbidden:
            self._set("no_capture", "refused")
            return REFUSED_PAUSE_S
        except TransportError:
            self._set("unreachable", "web")
            return None
        self._stream = st
        try:
            if st.status in (401, 403):
                self._set("no_right", "capture")
                return REFUSED_PAUSE_S
            if st.status != 200:
                self._set("no_capture", "http_%d" % st.status)
                return REFUSED_PAUSE_S
            reader = PcapReader(self._on_packet)
            got = False
            while not self._stop.is_set():
                try:
                    data = st.read(CHUNK)
                except TransportError:
                    break
                if not data:
                    break
                try:
                    reader.feed(data)
                except PcapError:
                    self._set("no_capture", "not_pcap")     # a web page instead of a recording: no capture on this release
                    return REFUSED_PAUSE_S
                if not got and reader._kind is not None:
                    got = self._ran = True
                    self._set("running")
            return None
        finally:
            self._stream = None
            st.close()
            self._logout()
            if not self._stop.is_set() and self.info["state"] == "running":
                self._set("starting")

    def check(self) -> str:
        """The connection test of a connection with the recording ticked: ``""`` when the recording would work, else why
        not (``login_failed``, ``no_right``, ``blocked``, ``unreachable``, ``not_offered``). Signs in once, looks at the
        first bytes of the answer to the start request and closes it at once: nothing is read on, booked or kept, no
        recording keeps running, and the session is signed out again. Blocking."""
        sid, _ = self._login()
        if sid is None:
            return {"login_failed": "login_failed", "no_right": "no_right", "blocked": "blocked",
                    "unreachable": "unreachable"}.get(self.info["state"], "not_offered")
        self._sid = sid
        stream = None
        try:
            try:
                stream = self._t.stream("/cgi-bin/capture_notimeout?ifaceorminor=%s&snaplen=%d&capture=Start&sid=%s"
                                        % (self._iface, SNAPLEN, sid), read_timeout=8.0)
            except Forbidden:
                return "not_offered"
            except TransportError:
                return "unreachable"
            if stream.status in (401, 403):
                return "no_right"
            if stream.status != 200:
                return "not_offered"
            reader = PcapReader(lambda *a: None)
            for _ in range(4):                  # the file header is 24 bytes: usually the first piece, never more than a few
                try:
                    data = stream.read(4096)
                except TransportError:
                    return "not_offered"
                if not data:
                    return "not_offered"
                try:
                    reader.feed(data)
                except PcapError:
                    return "not_offered"        # a web page instead of a recording
                if reader._kind is not None:
                    return ""
            return "not_offered"
        finally:
            if stream is not None:
                stream.close()
            self._logout()

    def _on_packet(self, src: bytes, dst: bytes, size: int) -> None:
        self.tally.add(src, dst, size)
        with self._lock:
            self.info["packets"] += 1
            self.info["bytes"] += size

    def _login(self):
        """``(sid, None)`` or ``(None, pause seconds)``."""
        now = self._clock()
        self._logins = [x for x in self._logins if now - x < 3600]
        if len(self._logins) >= LOGINS_PER_HOUR:
            self._set("blocked", "logins", now + 600)
            return None, 600.0
        try:
            status, _, data = self._t.request("GET", LOGIN_PATH, headers={"Accept": "text/xml"})
            first = parse_session(data) if status == 200 else None
            if first is None:
                self._set("no_capture", "no_login_page")
                return None, REFUSED_PAUSE_S
            if first["block_s"]:
                self._set("blocked", "box", now + first["block_s"])
                return None, float(first["block_s"]) + 1
            try:
                resp = answer(first["challenge"], self._secret.reveal() if hasattr(self._secret, "reveal") else str(self._secret),
                              self._cache)
            except ValueError:
                self._set("no_capture", "challenge")
                return None, REFUSED_PAUSE_S
            self._logins.append(now)
            status, _, data = self._t.request("POST", LOGIN_PATH, {"username": self._user, "response": resp},
                                              headers={"Accept": "text/xml"})
        except Forbidden:
            self._set("no_capture", "refused")
            return None, REFUSED_PAUSE_S
        except TransportError:
            self._set("unreachable", "web")
            return None, None
        sess = parse_session(data) if status == 200 else None
        if sess is None:
            self._set("no_capture", "no_login_page")
            return None, REFUSED_PAUSE_S
        if sess["sid"] == EMPTY_SID:
            if sess["block_s"]:
                self._set("blocked", "box", now + sess["block_s"])
            else:
                self._set("login_failed", None, now + REFUSED_PAUSE_S)
            return None, max(REFUSED_PAUSE_S, float(sess["block_s"]))
        if sess["rights"] and sess["rights"].get("BoxAdmin", 0) < 1:
            self._sid = sess["sid"]
            self._logout()
            self._set("no_right", "settings", now + REFUSED_PAUSE_S)
            return None, REFUSED_PAUSE_S
        return sess["sid"], None

    def _logout(self) -> None:
        sid, self._sid = self._sid, None
        if not sid or sid == EMPTY_SID:
            return
        try:
            self._t.request("GET", "%s&logout=1&sid=%s" % (LOGIN_PATH, sid), headers={"Accept": "text/xml"})
        except (Forbidden, TransportError):
            pass


def web_base(scheme: str, host: str, port: int) -> str:
    """The web interface of the box the connection reads: the same host, port 80/443 unless the address names another
    port than the interface's own (49000/49443)."""
    tls = scheme == "https"
    std = 443 if tls else 80
    p = std if port in (49000, 49443) else port
    host = host if ":" not in host or host.startswith("[") else "[%s]" % host      # a bare IPv6 address gets its brackets
    return "%s://%s%s" % ("https" if tls else "http", host, "" if p == std else ":%d" % p)
