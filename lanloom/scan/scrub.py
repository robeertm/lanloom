"""Free text from the LAN may carry credentials: a camera puts `user:password@` into a stream URL, a device
names itself after an access token. Such parts are replaced before the text is stored or shown.

What is removed:
* the password in `scheme://user:password@host` (the user name stays),
* the value of a URL parameter whose name names a secret (`?token=`, `&key=`, `sig`, `signature`, `password`,
  `secret`, `auth`, `access_token`, ...) and of `token=` / `password=` / `secret=` in plain text (the name stays),
* JSON web tokens (three base64url parts joined by dots) and the value after `Bearer`,
* runs of 32 or more token characters that look like a key (see below).

What stays, so device names and the addresses devices announce survive:
* URL and file paths: a long run is cut at "/" and every piece is judged on its own; a piece is only hidden when it
  looks random (a digit, an upper and a lower case letter, and the kind of character changes in at least a third
  of the neighbouring pairs), when it is pure hex of 32 or more characters, or when it is a 32+ character run of
  letters and digits that switches between them that often. A whole run that ends in base64 padding or looks
  random as a whole is still hidden (a base64 key may contain "/" itself);
* UUIDs in their usual 8-4-4-4-12 form, short commit hashes, pure letters, pure digits and names whose pieces
  between "_" / "-" are all shorter than 16 characters.

``paths=False`` keeps the stricter rule of earlier versions for long runs (no splitting at "/"); the host agent
uses it, so its filter never gets laxer than before.
"""
from __future__ import annotations

import re

HIDDEN = "[hidden]"
_URL_PASSWORD = re.compile(r"(?i)\b([a-z][a-z0-9+.-]{1,15}://[^\s/:@]+:)[^\s/@]+(@)")
_UUID = re.compile(r"\A[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\Z")
_RUN = re.compile(r"[A-Za-z0-9_\-+/]{32,}={0,2}")   # "=" only as base64 padding, so "key=..." keeps its name
_HEX = re.compile(r"\A[0-9a-fA-F]{32,}\Z")
_JWT = re.compile(r"\beyJ[A-Za-z0-9_\-]{5,}\.[A-Za-z0-9_\-]{5,}\.[A-Za-z0-9_\-]*")
_BEARER = re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._~+/=\-]{8,}")
_QUERY_SECRET = re.compile(r"(?i)([?&;](?:access_token|refresh_token|id_token|auth_token|token|api_key|apikey|key|sig|"
                           r"signature|password|passwd|pwd|secret|client_secret|auth)=)[^&#\s]+")
_TEXT_SECRET = re.compile(r"(?i)(?<![\w?&;])((?:access_token|auth_token|token|password|passwd|secret|api_key|apikey)=)"
                          r"(?!\[hidden\])[^&#\s]+")


def _kind(c: str):
    if "a" <= c <= "z":
        return "l"
    if "A" <= c <= "Z":
        return "u"
    if "0" <= c <= "9":
        return "d"
    return None


def _switches(s: str) -> tuple:
    """(letters and digits, changes of kind between neighbours); separators start anew."""
    n = changes = 0
    prev = None
    for c in s:
        k = _kind(c)
        if k is None:
            prev = None
            continue
        n += 1
        if prev is not None and k != prev:
            changes += 1
        prev = k
    return n, changes


def looks_random(s: str) -> bool:
    """A random value (key, token) rather than a word, a path piece or a model number: a digit, an upper and a lower
    case letter at once, at least 24 of them, and the kind of character changes in at least a third of the pairs."""
    if not (re.search(r"\d", s) and re.search(r"[A-Z]", s) and re.search(r"[a-z]", s)):
        return False
    n, changes = _switches(s)
    return n >= 24 and changes * 3 >= n


def looks_random_letters(s: str) -> bool:
    """Upper and lower case letters only, but mixed like a key (base64 without a digit): 32 or more letters and the
    case changes in at least a third of the pairs (CamelCase words change about once every six letters)."""
    if not (re.search(r"[A-Z]", s) and re.search(r"[a-z]", s)) or re.search(r"\d", s):
        return False
    n, changes = _switches(s)
    return n >= 32 and changes * 3 >= n


def _secret_piece(piece: str) -> bool:
    """One piece of a path (between "/"): pure hex of 32+ characters, or a block of 16+ characters with letters and
    digits that does not read like words (the rule for whole runs, applied to the piece)."""
    bare = piece.rstrip("=")
    if len(bare) < 16 or _UUID.match(bare):
        return False
    if _HEX.match(bare):
        return True
    return not _plain(bare) and (_old_rule(bare) or looks_random_letters(bare))


_WORD = re.compile(r"[a-z]+\d{0,4}|\d{1,8}|[a-z]*(?:[A-Z][a-z]{2,}\d{0,4})+")


def _plain(piece: str) -> bool:
    """A path piece that reads like words or a name ("api", "v2", "device_service", "MediaServer1",
    "livingroomlight3"), not like a fragment of a key; an empty piece (leading or double "/") counts as plain."""
    return all(_WORD.fullmatch(part) for part in re.split(r"[_\-]", piece) if part)


def _old_rule(run: str) -> bool:
    """The rule of earlier versions for a whole run: True = hide."""
    if _UUID.match(run) or not (re.search(r"[A-Za-z]", run) and re.search(r"\d", run)):
        return False
    if max(len(piece) for piece in re.split(r"[_-]", run.rstrip("="))) < 16:
        return False             # a long name made of words, e.g. kitchen_light_2024_ceiling_lamp
    return True


def _token(m: re.Match, paths: bool) -> str:
    run = m.group(0)
    bare = run.rstrip("=")
    if len(run) > len(bare) and len(run) % 4 == 0 and re.search(r"[A-Za-z]", bare):
        return HIDDEN            # base64 with padding ("/" and "+" belong to base64)
    if not paths or "/" not in run or "+" in run:
        return HIDDEN if _old_rule(run) or looks_random(bare) or looks_random_letters(bare) else run
    pieces = run.split("/")
    secret = [_secret_piece(p) for p in pieces]
    if any(secret):
        rest = [p for p, hide in zip(pieces, secret) if not hide]
        if any(not _plain(p) for p in rest) or "+" in run or sum(_switches(p)[0] for p in rest) < 16:
            return HIDDEN        # a base64 key with "/" inside: its other pieces are part of it, hide it whole
        return "/".join(HIDDEN if hide else p for p, hide in zip(pieces, secret))
    return HIDDEN if looks_random(bare) or looks_random_letters(bare) else run    # a base64 key whose "/" cut it into short pieces


def scrub(text, paths: bool = True):
    """Text with secret-looking parts replaced by HIDDEN (None and "" pass through)."""
    if not text:
        return text
    text = _URL_PASSWORD.sub(lambda m: m.group(1) + HIDDEN + m.group(2), str(text))
    text = _JWT.sub(HIDDEN, text)
    text = _BEARER.sub(lambda m: m.group(1) + HIDDEN, text)
    text = _QUERY_SECRET.sub(lambda m: m.group(1) + HIDDEN, text)
    text = _TEXT_SECRET.sub(lambda m: m.group(1) + HIDDEN, text)
    return _RUN.sub(lambda m: _token(m, paths), text)
