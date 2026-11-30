"""Common read half of the mobile-WAN adapters: one device with one or more modems, read only.

A family builds on ``MobileReader``: it names its allow-list (``ALLOW``), says how to sign in (``_sign_in``,
``_auth_headers``) and how to collect what the device tells (``collect``: a list of plain dicts, one per modem, in the
shape ``schema.normalise`` takes). Everything else is here: address and credential checks, the single send path
(``transport.Transport`` with a *read* allow-list: GET on fixed paths, plus at most the sign-in or one checked query
document), pause after a refused sign-in (a wrong password never floods the device's log), the polling loop, the
cell-change tracker, the connection test and the ``config`` event the core books.

Cadence: one poll every 60 seconds by default (the figures of a modem change by the second, the load on the device is
a handful of small requests). No family reads text messages, the SIM's phone number, subscriber or equipment identities
(IMSI, IMEI) or the device's other configuration; a static test checks every allow-list for that.

Event: ``{"type": "config", "source": "family", "family": <id>, "state": <neutral model v2 with ``cellular``>, ...}``.

Product names are used only to identify compatible products; no affiliation or endorsement.
"""
import asyncio
import re
import time

from .. import capabilities
from ..credentials import Secret
from ..transport import Forbidden, Transport, TransportError
from ...sources._common import SourceError, StatusTracker, emit_event, now, run_with_backoff, short_test
from . import schema
from .changes import Tracker

MODULE = "family"
SOURCE = "family"
URL_RE = re.compile(r"\A(https?)://([A-Za-z0-9.-]{1,253}(?::\d{1,5})?|\[[0-9A-Fa-f:.]{2,45}\](?::\d{1,5})?)/?\Z", re.I)
USER_RE = re.compile(r"\A[A-Za-z0-9_.@-]{1,64}\Z")
POLL_S = 60.0
PAUSE_S = 900.0                  # after a refused sign-in
READ_AREAS = ["wans"]


def secret_of(value) -> Secret:
    return value if isinstance(value, Secret) else Secret(value)


def capabilities_of(family: str) -> dict:
    return {"family": family, "api": {"kind": "local", "version": ""}, "read": list(READ_AREAS), "write": {},
            "rollback": {"device_native": False, "object_snapshot": True}, "limits": {"objects_per_plan": 10, "logins_per_hour": 12},
            "lockout": []}


class Unauthorized(Exception):
    """The device answered 401/403 (internal: the half signs in once more, then reports the sign-in)."""


class MobileReader:
    family = ""
    ALLOW = None                  # read allow-list (set by the family)
    NEEDS_USER = True             # a family whose device has a password only sets this False
    NEEDS_SECRET = True           # a family whose devices mostly need no sign-in sets this False (the password is optional)
    MODEL_NAME = ""

    def __init__(self, url=None, username=None, password=None, allow_self_signed=False, interval=POLL_S, timeout=15.0):
        m = URL_RE.match(str(url or "").strip())
        if not m:
            raise SourceError("source.family.config", "address missing or invalid")
        self._base = "%s://%s" % (m.group(1).lower(), m.group(2))
        self._host = m.group(2)
        self._user = str(username.reveal() if isinstance(username, Secret) else username or "").strip()
        self._secret = secret_of(password)
        if self.NEEDS_USER and not self._user:
            raise SourceError("source.family.config", "user name and password are needed")
        if self._user and not USER_RE.match(self._user):
            raise SourceError("source.family.config", "user name invalid")
        if (self.NEEDS_SECRET and not self._secret) or len(self._secret.reveal()) > 256:
            raise SourceError("source.family.config", "password missing or invalid")
        self._t = Transport(self._base, self.ALLOW, auth_headers=self._auth_headers, allow_self_signed=bool(allow_self_signed),
                            timeout=timeout)
        self.interval = max(15.0, float(interval))
        self._paused_until = 0.0
        self._tracker = Tracker()
        self._caps = capabilities.validate(capabilities_of(self.family), self.family)

    def __repr__(self):
        return "%s(%s)" % (type(self).__name__, self._host)

    __str__ = __repr__

    def _bare_host(self) -> str:
        """The device's address without port and brackets (an IPv6 literal keeps its colons)."""
        h = self._host
        if h.startswith("["):
            return h[1:h.find("]")] if "]" in h else h
        return h.rsplit(":", 1)[0] if h.count(":") == 1 else h

    # ------------------------------------------------------------------ to be provided by a family
    def _auth_headers(self) -> dict:
        return {}

    def _sign_in(self) -> None:
        """Open a session (families that have one). Raises SourceError."""

    def collect(self) -> list:
        """Blocking: one plain dict per modem (``key``, ``name`` and the record parts). Call from a thread."""
        raise NotImplementedError

    # ------------------------------------------------------------------ one request
    def _pause_check(self) -> None:
        if time.monotonic() < self._paused_until:
            raise SourceError("source.family.paused", "paused after a refused sign-in")

    def _pause(self) -> None:
        self._paused_until = time.monotonic() + PAUSE_S

    def _send(self, method: str, path: str, body=None, *, headers=None):
        """(status, response headers, bytes) of one allowed request; transport faults become reason keys."""
        try:
            return self._t.request(method, path, body, headers=headers)
        except Forbidden:
            raise SourceError("source.family.refused", "request outside the allow-list") from None
        except TransportError as exc:
            raise SourceError("source.family.unreachable" if exc.key.endswith("unreachable") else
                              "source.family.tls" if exc.key.endswith("certificate") else "source.family.protocol") from None

    def get_json(self, path: str, *, optional: bool = False):
        """GET one page as JSON. ``optional``: a 404 (the device does not have it) is None."""
        self._pause_check()
        status, _, data = self._send("GET", path)
        return self._json(status, data, optional)

    def _json(self, status: int, data: bytes, optional: bool = False):
        import json
        if status in (401, 403):
            raise Unauthorized()
        if status == 404 and optional:
            return None
        if not 200 <= status < 300:
            raise SourceError("source.family.protocol", "unexpected status %d" % status)
        try:
            return json.loads(data.decode("utf-8")) if data else None
        except (ValueError, UnicodeDecodeError):
            raise SourceError("source.family.protocol", "reply is not JSON") from None

    def with_session(self, fn):
        """Run ``fn()`` (a read) once; when the session ran out sign in again and repeat it once."""
        try:
            return fn()
        except Unauthorized:
            self._sign_in()
            try:
                return fn()
            except Unauthorized:
                self._pause()
                raise SourceError("source.family.auth_failed", "sign-in refused") from None

    # ------------------------------------------------------------------ polls
    def capabilities(self) -> dict:
        return self._caps

    def records(self, t: float = None) -> list:
        """Blocking: clean ``cellular/1`` records, with their change lists."""
        t = now() if t is None else t
        out = []
        for raw in self.collect()[:schema.MAX_RECORDS]:
            rec = schema.normalise(raw, self.family, raw.get("key") or "0", raw.get("name") or self.MODEL_NAME)
            out.append(self._tracker.feed(rec, t))
        if not out:
            raise SourceError("source.family.protocol", "the device reports no modem")
        return out

    def config_event(self, records: list) -> dict:
        dev = records[0]["device"]
        return {"type": "config", "source": SOURCE, "family": self.family, "t": now(),
                "state": schema.to_neutral(records, dev["model"], dev["firmware"], self._bare_host()), "capabilities": self._caps}

    async def poll(self, light: bool = False) -> list:
        records = await asyncio.to_thread(self.records)
        return [self.config_event(records)]

    async def run(self, emit):
        async def one_session(emit_, status: StatusTracker):
            while True:
                for ev in await self.poll():
                    await emit_event(emit_, ev)
                await status.set(emit_, True, "source.family.ok")
                await asyncio.sleep(self.interval)

        await run_with_backoff(SOURCE, MODULE, emit, one_session)

    async def test(self):
        async def probe():
            records = await asyncio.to_thread(self.records)
            first = records[0]
            return {"model": first["device"]["model"] or None, "devices": len(records), "tech": first["tech"],
                    "carriers": len(first["carriers"]) + (1 if first["nr"] else 0)}

        return await short_test(MODULE, probe(), self._t.timeout * 8 + 10)

    async def account_scope(self) -> str:
        """These devices do not tell the rights of the account; the transport cannot send a change either way."""
        return "unknown"
