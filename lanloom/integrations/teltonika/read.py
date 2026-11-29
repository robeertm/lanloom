"""Read half of the Teltonika family: two pages of the router's REST API, never writes.

Sign-in: ``POST /api/login`` with exactly ``{"username", "password"}``; the answer carries a token that every further
request sends as ``Authorization: Bearer <token>`` (the connection should be HTTPS). A token runs out after a few minutes:
a 401 makes one fresh sign-in; a refused sign-in (or a second refusal) pauses the half for 15 minutes.
Reads: ``GET /api/modems/status`` every poll, and ``GET /api/system/device/status`` (model and firmware) about once an
hour - a router or login that does not offer it (403, 404) simply leaves it out. Nothing else is on the allow-list: the
API changes settings and sends text messages through other paths and methods, and none of them can leave this process.

Product names are used only to identify compatible products; no affiliation or endorsement.
"""
import json
import re
import time

from . import model
from .._mobile.reader import MobileReader, Unauthorized
from ..transport import read_allowlist
from ...sources._common import SourceError

LOGIN = "/api/login"
MODEMS = "/api/modems/status"
DEVICE = "/api/system/device/status"
ALLOW = read_allowlist((re.escape(MODEMS), re.escape(DEVICE)), login=(LOGIN, ("username", "password")))
LOGINS_PER_HOUR = 20             # a token of a few minutes is renewed on its own; this only stops a loop
DEVICE_EVERY_S = 3600.0
MAX_TOKEN = 2048


class TeltonikaReader(MobileReader):
    family = "teltonika"
    ALLOW = ALLOW
    MODEL_NAME = "Teltonika"

    def __init__(self, *a, clock=time.monotonic, **kw):
        self._clock = clock
        self._token = ""                 # a bearer secret: never logged, never in repr
        self._logins = []
        self._device = {}
        self._device_t = float("-inf")
        super().__init__(*a, **kw)

    def _auth_headers(self) -> dict:
        return {"Authorization": "Bearer " + self._token} if self._token else {}

    def _sign_in(self) -> None:
        self._pause_check()
        t = self._clock()
        self._logins = [x for x in self._logins if t - x < 3600]
        if len(self._logins) >= LOGINS_PER_HOUR:
            raise SourceError("source.family.paused", "sign-in limit of the hour reached")
        self._logins.append(t)
        self._token = ""                  # a sign-in carries no token
        status, _, data = self._send("POST", LOGIN, {"username": self._user, "password": self._secret.reveal()})
        try:
            body = self._json_of(data)
        except SourceError:
            body = None
        if status in (401, 403) or (isinstance(body, dict) and body.get("success") is False):
            self._pause()
            raise SourceError("source.family.auth_failed", "sign-in refused")
        got = body.get("data") if isinstance(body, dict) and isinstance(body.get("data"), dict) else {}
        token = got.get("token")
        if status != 200 or not isinstance(body, dict) or body.get("success") is not True or not isinstance(token, str) or not token.isprintable() \
                or not 0 < len(token) <= MAX_TOKEN:
            raise SourceError("source.family.protocol", "sign-in failed")
        self._token = token

    @staticmethod
    def _json_of(data: bytes):
        try:
            return json.loads(data.decode("utf-8")) if data else None
        except (ValueError, UnicodeDecodeError):
            raise SourceError("source.family.protocol", "reply is not JSON") from None

    def _read(self, path: str, optional: bool = False):
        if not self._token:
            raise Unauthorized()
        self._pause_check()
        status, _, data = self._send("GET", path)
        if status == 401:
            raise Unauthorized()
        if status in (403, 404):
            if optional:
                return None
            raise SourceError("source.family.forbidden", "the account may not read the modem status")
        body = self._json(status, data)
        if isinstance(body, dict) and body.get("success") is False:
            raise SourceError("source.family.protocol", "the router refused the request")
        return body

    def _poll(self):
        modems = self._read(MODEMS)
        if self._clock() - self._device_t >= DEVICE_EVERY_S:
            try:
                self._device = model.device_of(self._read(DEVICE, optional=True))
            except SourceError as exc:
                if exc.key != "source.family.protocol":
                    raise
                self._device = {}
            self._device_t = self._clock()
        return modems

    def collect(self) -> list:
        self._pause_check()
        modems = self.with_session(self._poll)
        try:
            return model.to_raw_list(modems, self._device)
        except ValueError:
            raise SourceError("source.family.protocol", "the router reports no modem") from None
