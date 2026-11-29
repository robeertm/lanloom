"""Read half of the Zyxel fixed-wireless family: three pages of the device's data layer, never writes.

Sign-in: ``POST /UserLogin`` with exactly the five fields the web page sends (the password travels Base64-coded, as the
device's own page does - the connection should be HTTPS); the answer carries a session key and a cookie that the polls
reuse (a 401 or a refused answer makes one fresh sign-in, a second refusal pauses the half for 15 minutes).
Reads: ``GET /cgi-bin/DAL?oid=<page>`` for the three pages on ``model.OIDS`` and nothing else - the device's data layer
answers changes and the text-message box through other pages and methods, and none of them can leave this process.

Product names are used only to identify compatible products; no affiliation or endorsement.
"""
import base64
import json

from . import model
from .._mobile.reader import MobileReader, Unauthorized
from ..transport import read_allowlist
from ...sources._common import SourceError

LOGIN = "/UserLogin"
LOGIN_FIELDS = ("Input_Account", "Input_Passwd", "currLang", "RememberPassword", "SHA512_password")
ALLOW = read_allowlist((r"/cgi-bin/DAL\?oid=(?:%s)" % "|".join(model.OIDS),), login=(LOGIN, LOGIN_FIELDS))


class ZyxelFwaReader(MobileReader):
    family = "zyxel_fwa"
    ALLOW = ALLOW
    MODEL_NAME = "Zyxel 5G/LTE"

    def __init__(self, *a, **kw):
        self._cookies = {}
        self._key = ""
        super().__init__(*a, **kw)

    def _auth_headers(self) -> dict:
        heads = {}
        if self._cookies:
            heads["Cookie"] = "; ".join("%s=%s" % kv for kv in self._cookies.items())
        if self._key:
            heads["CSRFToken"] = self._key
        return heads

    def _sign_in(self) -> None:
        self._pause_check()
        self._cookies, self._key = {}, ""
        body = {"Input_Account": self._user, "Input_Passwd": base64.b64encode(self._secret.reveal().encode("utf-8")).decode("ascii"),
                "currLang": "en", "RememberPassword": 0, "SHA512_password": False}
        status, heads, data = self._send("POST", LOGIN, body)
        try:
            answer = json.loads(data.decode("utf-8")) if data else {}
        except (ValueError, UnicodeDecodeError):
            answer = {}
        key = answer.get("sessionkey") if isinstance(answer, dict) else None
        if status != 200 or not isinstance(answer, dict) or answer.get("result") != "ZCFG_SUCCESS" or not isinstance(key, str) or not key:
            self._pause()
            raise SourceError("source.family.auth_failed", "sign-in refused")
        for name, value in heads:
            if name.lower() == "set-cookie":
                k, _, rest = str(value).partition("=")
                if k.strip() and rest:
                    self._cookies[k.strip()] = rest.split(";", 1)[0]
        self._key = key[:256] if key.isprintable() else ""

    def _page(self, oid: str):
        def one():
            if not self._key:
                raise Unauthorized()
            body = self.get_json("/cgi-bin/DAL?oid=" + oid)
            if not isinstance(body, dict) or body.get("result") != "ZCFG_SUCCESS":
                raise Unauthorized()                       # an ended session answers 200 with another result
            obj = body.get("Object")
            return obj if isinstance(obj, list) else []
        return self.with_session(one)

    def collect(self) -> list:
        self._pause_check()
        pages = {oid: self._page(oid) for oid in model.OIDS}
        try:
            return [model.to_raw(pages)]
        except ValueError:
            raise SourceError("source.family.protocol", "not a cellular router") from None
