"""Read half of the ModemManager family: one status script through the router's ubus JSON-RPC endpoint, never writes.

Every request goes through ``transport.Transport`` with a *read* allow-list that holds one rule: a JSON-RPC ``call``
document POSTed to ``/ubus`` whose object, method and arguments are on ``READ_CALLS`` - the sign-in, and ``file exec`` of
exactly ``/usr/bin/lanloom-modem`` with an empty argument list. Any other program, any argument, any other object or
method is refused before a byte is sent. The script is the administrator's own (see docs/integrations/modemmanager.md);
it prints one JSON document that ``model.to_raw`` translates.

The sign-in opens a session of 15 minutes that the polls reuse; at most four sign-ins an hour, and a refused password
(or an account that may not run the script) pauses the half for 15 minutes, so a wrong setting never floods the router's
log. One poll every minute.

Product names are used only to identify compatible products; no affiliation or endorsement.
"""
import asyncio
import json
import re
import time

from . import model
from .._mobile.reader import MobileReader, Unauthorized
from ..openwrt import model as ubus
from ..transport import read_allowlist
from ...sources._common import SourceError

PATH = "/ubus"
COMMAND = "/usr/bin/lanloom-modem"
SESSION_S = 900                  # session length asked at sign-in (the polls reuse it)
LOGINS_PER_HOUR = 4
MAX_OUTPUT = 256 * 1024
DENIED = -32002                  # ubus "access denied": the session is gone or its access list leaves the call out

READ_CALLS = {
    ("session", "login"): ubus.LOGIN_ARGS,
    ("file", "exec"): {"command": lambda v: v == COMMAND, "params": lambda v: isinstance(v, list) and v == []},
}
ALLOW = read_allowlist((), json_query=(re.escape(PATH), dict(ubus.ENVELOPE, params=ubus.call_check(READ_CALLS))))
# what the account's access list may hold besides running the script (harmless session housekeeping)
HARMLESS = {("file", "exec"), ("session", "access"), ("session", "login"), ("session", "get"), ("session", "list")}


def scope_of(acls) -> str:
    """read_only | can_write | unknown, from the access list the router returns at sign-in."""
    if not isinstance(acls, dict) or not acls:
        return "unknown"
    ubus_acl = acls.get("ubus") if isinstance(acls.get("ubus"), dict) else {}
    for obj, methods in ubus_acl.items():
        for m in (methods if isinstance(methods, list) else [methods]):
            if obj == "*" or m == "*" or (str(obj), str(m)) not in HARMLESS:
                return "can_write"
    uci = acls.get("uci") if isinstance(acls.get("uci"), dict) else {}
    if any("write" in (r if isinstance(r, list) else [r]) for r in uci.values()):
        return "can_write"
    for area in ("file", "cgi-io"):
        got = acls.get(area)
        if isinstance(got, dict):
            for path, rights in got.items():
                if path != COMMAND or set(rights if isinstance(rights, list) else [rights]) != {"exec"}:
                    return "can_write"
    return "read_only" if ubus_acl else "unknown"


class ModemManagerReader(MobileReader):
    family = "modemmanager"
    ALLOW = ALLOW
    MODEL_NAME = "OpenWrt modem"

    def __init__(self, *a, clock=time.monotonic, **kw):
        self._clock = clock
        self._sid = None                 # the session id (a bearer secret: never logged, never in repr)
        self._acls = None
        self._fresh = False              # the session was opened in this very attempt
        self._logins = []                # monotonic times of the sign-ins of the last hour
        self._n = 0
        super().__init__(*a, **kw)

    # ------------------------------------------------------------------ one call
    def _rpc(self, sid, obj, method, args):
        """(ubus status, data) of one allowed call; 0 is success. An HTTP 401/403 counts as access denied."""
        self._n = self._n % 999_999_999 + 1
        status, _, data = self._send("POST", PATH, ubus.call_body(sid, obj, method, args, self._n))
        if status in (401, 403):
            return DENIED, None
        if status == 404:
            raise SourceError("source.family.protocol", "no ubus endpoint at this address")
        if not 200 <= status < 300:
            raise SourceError("source.family.protocol", "unexpected status %d" % status)
        try:
            body = json.loads(data.decode("utf-8")) if data else None
        except (ValueError, UnicodeDecodeError):
            raise SourceError("source.family.protocol", "reply is not JSON") from None
        return ubus.reply(body)

    def _sign_in(self) -> None:
        self._pause_check()
        t = self._clock()
        self._logins = [x for x in self._logins if t - x < 3600]
        if len(self._logins) >= LOGINS_PER_HOUR:
            raise SourceError("source.family.paused", "sign-in limit of the hour reached")
        self._logins.append(t)
        self._sid, self._acls = None, None
        code, data = self._rpc(ubus.ZERO_SID, "session", "login",
                               {"username": self._user, "password": self._secret.reveal(), "timeout": SESSION_S})
        sid = data.get("ubus_rpc_session") if isinstance(data, dict) else None
        if code != 0 or not isinstance(sid, str) or not ubus.SID_RE.match(sid):
            if code in (0, 6, DENIED):
                self._pause()
                raise SourceError("source.family.auth_failed", "sign-in refused")
            raise SourceError("source.family.protocol", "sign-in failed")
        self._sid, self._fresh = sid, True
        self._acls = data.get("acls") if isinstance(data.get("acls"), dict) else None

    def _run(self) -> dict:
        if self._sid is None:
            raise Unauthorized()
        code, data = self._rpc(self._sid, "file", "exec", {"command": COMMAND, "params": []})
        if code == DENIED or code == 6:
            if self._fresh or code == 6:                   # a session of this attempt: the access list leaves the script out
                self._sid = None
                self._pause()
                raise SourceError("source.family.forbidden", "the account may not run the modem script")
            raise Unauthorized()                           # an old session: it ran out (or the router restarted)
        if code != 0:
            raise SourceError("source.family.protocol", "script could not be run (status %d)" % code)
        self._fresh = False
        out = data.get("stdout") if isinstance(data, dict) else None
        if not isinstance(data, dict) or data.get("code") not in (0, None) or not isinstance(out, str) or len(out) > MAX_OUTPUT:
            raise SourceError("source.family.protocol", "the modem script failed")
        try:
            doc = json.loads(out)
        except ValueError:
            raise SourceError("source.family.protocol", "the modem script printed no JSON") from None
        if not isinstance(doc, dict):
            raise SourceError("source.family.protocol", "the modem script printed no document")
        return doc

    def collect(self) -> list:
        self._pause_check()
        doc = self.with_session(self._run)
        try:
            return [model.to_raw(doc)]
        except ValueError:
            raise SourceError("source.family.protocol", "no modem in the script's document") from None

    # ------------------------------------------------------------------ scope of the account
    def scope(self) -> str:
        """Blocking: read_only | can_write | unknown, from the access list of the session."""
        if self._acls is None:
            try:
                self._sign_in()
            except SourceError:
                return "unknown"
        return scope_of(self._acls)

    async def account_scope(self) -> str:
        """An account whose access list allows more than running the script is refused by the app (read-only logins only)."""
        return await asyncio.to_thread(self.scope)
