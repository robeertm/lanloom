"""Read half of the HiLink-style mobile router family: a few small XML pages of the web interface, never writes.

Session: ``GET /api/webserver/SesTokInfo`` gives a session cookie and a request token; the token travels as
``__RequestVerificationToken`` on every later request, and a new token that a reply carries in that header (or its
``One``/``Two`` variants) replaces it. Many devices need nothing more. A device that wants a sign-in gets one when a
password is set: ``POST /api/user/login`` with exactly the three fields of the device's own page (the password goes
through the same salted hash the page uses, never in the clear). An answer that says the session ended or a sign-in is
needed makes one fresh session, a second refusal pauses the half for 15 minutes.
Reads: ``GET`` of the five pages on ``model.PAGES`` and nothing else - the text-message pages and every setting page
answer through other paths and methods, and none of them can leave this process.

Product names are used only to identify compatible products; no affiliation or endorsement.
"""
import re

from . import model
from .._mobile.reader import MobileReader, Unauthorized
from ..transport import read_allowlist
from ...sources._common import SourceError

LOGIN_FIELDS = ("Username", "Password", "password_type")
ALLOW = read_allowlist(tuple(re.escape(p) for p in (model.PATH_TOKEN,) + model.PAGES), xml_login=(re.escape(model.PATH_LOGIN), LOGIN_FIELDS))
TOKEN_HEADERS = ("__requestverificationtoken", "__requestverificationtokenone", "__requestverificationtokentwo")
DEFAULT_USER = "admin"


class HilinkReader(MobileReader):
    family = "hilink"
    ALLOW = ALLOW
    NEEDS_USER = False
    NEEDS_SECRET = False
    MODEL_NAME = "Mobile router"

    def __init__(self, *a, **kw):
        self._cookie = ""
        self._token = ""
        super().__init__(*a, **kw)

    def _auth_headers(self) -> dict:
        heads = {}
        if self._cookie:
            heads["Cookie"] = self._cookie
        if self._token:
            heads["__RequestVerificationToken"] = self._token
        return heads

    def _absorb(self, rheads) -> None:
        """Take over a renewed session cookie or request token from a reply."""
        found = {}
        for name, value in rheads or ():
            low = str(name).lower()
            if low == "set-cookie":
                key, _, rest = str(value).partition("=")
                cookie = "%s=%s" % (key.strip(), rest.split(";", 1)[0].strip())
                if key.strip() == "SessionID" and model.SESSION_RE.match(cookie):
                    self._cookie = cookie
            elif low in TOKEN_HEADERS and model.TOKEN_RE.match(str(value).strip()):
                found[low] = str(value).strip()
        for low in TOKEN_HEADERS:
            if low in found:
                self._token = found[low]
                break

    def _read(self, path: str, optional: bool = False):
        """(error code, fields) of one GET page; ``optional``: a page the device does not have is an empty page."""
        status, heads, data = self._send("GET", path)
        self._absorb(heads)
        if status in (401, 403):
            raise Unauthorized()
        if status == 404 and optional:
            return "", {}
        if not 200 <= status < 300:
            raise SourceError("source.family.protocol", "unexpected status %d" % status)
        try:
            return model.parse_reply(data, model.KEEP[path])
        except model.ReplyError:
            raise SourceError("source.family.protocol", "reply is not a router page") from None

    def _sign_in(self) -> None:
        self._pause_check()
        self._cookie, self._token = "", ""
        try:
            code, fields = self._read(model.PATH_TOKEN)
        except Unauthorized:
            self._pause()
            raise SourceError("source.family.auth_failed", "the device refused a session") from None
        session, token = fields.get("SesInfo") or "", fields.get("TokInfo") or ""
        if code or not model.SESSION_RE.match(session) or not model.TOKEN_RE.match(token):
            raise SourceError("source.family.protocol", "no session from the device")
        self._cookie, self._token = session, token
        if not self._secret:
            return                                                # a device without a sign-in: the session is all it needs
        user = self._user or DEFAULT_USER
        body = {"Username": user, "Password": model.proof(user, self._secret.reveal(), token), "password_type": "4"}
        status, heads, data = self._send("POST", model.PATH_LOGIN, body)
        self._absorb(heads)
        try:
            code, fields = model.parse_reply(data, model.KEEP[model.PATH_LOGIN])
        except model.ReplyError:
            code, fields = "?", {}
        if status != 200 or code or fields.get("") != "OK":
            self._pause()
            raise SourceError("source.family.auth_failed", "sign-in refused")

    def _page(self, path: str, optional: bool = False) -> dict:
        def one():
            if not self._cookie or not self._token:
                raise Unauthorized()
            code, fields = self._read(path, optional)
            if code in model.NEEDS_LOGIN:
                raise Unauthorized()                              # an ended session answers 200 with an error document
            if code:
                if optional:
                    return {}                                     # a page this device does not offer
                raise SourceError("source.family.protocol", "the device refused the page")
            return fields
        return self.with_session(one)

    def collect(self) -> list:
        self._pause_check()
        pages = {path: self._page(path, optional=path != model.PATH_STATUS) for path in model.PAGES}
        try:
            return [model.to_raw(pages)]
        except ValueError:
            raise SourceError("source.family.protocol", "not a mobile router") from None
