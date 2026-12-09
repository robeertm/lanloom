"""Built-in integrations (device-family adapters) and their registry.

Every adapter is built in: it lives in ``lanloom/integrations/<family>/`` (a package of this package, shipped in the
image) and ends up in ``BUILTIN`` below. There is no way to load anything else - no entry points, no plugin folder
outside this package, no module path from the environment.
Ideas and adapter requests are welcome as issues (see CONTRIBUTING.md).

An adapter has two halves that share one translation module (``<family>/model.py``, vendor <-> neutral):

* the **read half** (``<family>/read.py``) runs in the web app with a read-only account. It never writes: it has
  exactly one send path with a static allow-list (see ``transport.py``), a static test checks every read half;
* the **write half** (``<family>/write.py``) runs only in the executor service, only when real writes are armed,
  with its own credentials the app never sees (see ``credentials.py``). It is a ``ControllerAdapter``.

The web app may import manifests and read halves; it never imports a write half (``load_write`` refuses unless the
process is the executor, and a static test checks the app's imports).

A family may also contribute a section to the night report (``<family>/report.py``, a pure function of the
neutral state of last night and of now; see ``night_sections``). The section appears only when the family's read
half has delivered a state - no source, no section.
"""
import importlib
import pkgutil
import re
from dataclasses import dataclass, field

from . import capabilities as caps_mod

INTEGRATION_API = 1           # contract level of the adapter halves; app and executor show a mismatch
FAMILY_RE = re.compile(r"\A[a-z][a-z0-9_]{1,31}\Z")
_EXECUTOR = {"on": False}     # set by lanloom.executor.main() only
FORM_KEYS = {"k", "type", "ph", "req", "secret", "min", "max", "confirm"}
FORM_TYPES = ("text", "url", "password", "checkbox", "number")
DETECT_KEYS = {"port", "title", "mdns", "ssdp", "name", "vendor"}


class ManifestError(ValueError):
    pass


@dataclass(frozen=True)
class IntegrationManifest:
    """What the registry knows about one family. ``read``/``write`` are ``module:Class`` inside the family package."""
    family: str
    label: str                                   # shown in the family selection list
    capabilities: dict
    api_level: int = INTEGRATION_API
    read: str = ""
    write: str = ""
    docs: str = ""                               # docs/integrations/<family>.md, empty for internal families
    selectable: bool = True                      # offered in the integration dialog
    config_fields: tuple = ()                    # plain settings of the read half
    secret_fields: tuple = ()                    # read-only credentials (stored encrypted in the app)
    write_secret_fields: tuple = field(default=())   # credentials of the write half (executor options file only)
    form: tuple = ()                             # dialog form: ({"k", "type"?, "ph"?, "req"?, "secret"?}, ...)
    report: str = ""                             # night report contribution: lanloom.integrations.<family>.report:<function>
    # gentle signs that a scanned device runs this family's API, for the setup assistant's suggestions. One dict per
    # sign; a sign matches when all of its keys match: "port" (open TCP port), "title" (lower-case part of a web page
    # title), "mdns" (announced DNS-SD type), "ssdp" (lower-case part of an SSDP server/type), "name" (a host name of
    # the device ends with it), "vendor" (lower-case word of the manufacturer from the hardware address; a weak sign,
    # the probe confirms it). Never a sign-in.
    detect: tuple = ()
    # the class of the connection catalog this family belongs to (``catalog.json``); empty = controller/hypervisor rules
    catalog: str = ""
    # scheme of the address the setup assistant pre-fills for a detected device (a DNS filter usually has no TLS)
    prefill_scheme: str = "https"
    # the setup assistant's step-by-step guide (``setup.guide.<guide>.*``); empty = chosen from the capabilities
    guide: str = ""
    # the setup assistant's anonymous look at a recognised device: ``lanloom.integrations.<family>.anon:<function>``,
    # ``function(ip, demo=False)`` -> {"seen": bool, "reasons": [{"key", "params"}]}. Never a sign-in; the assistant
    # asks only addresses it recognised by ``detect``, each at most once per scan.
    probe: str = ""
    # the probe may also ask the default gateway of a scanned network that showed none of the signs (one anonymous look
    # per scan): devices of this family are usually the gateway, and a gateway may hide its title and announcements
    probe_gateway: bool = False

    def validate(self) -> "IntegrationManifest":
        if not FAMILY_RE.match(self.family or ""):
            raise ManifestError("family id must match %s" % FAMILY_RE.pattern)
        if not isinstance(self.label, str) or not self.label.strip() or len(self.label) > 64:
            raise ManifestError("label")
        if self.api_level != INTEGRATION_API:
            raise ManifestError("api level %r, this release speaks %d" % (self.api_level, INTEGRATION_API))
        prefix = "lanloom.integrations.%s." % self.family
        for half, spec in (("read", self.read), ("write", self.write), ("report", self.report)):
            if not spec:
                continue
            mod, _, cls = spec.partition(":")
            if not mod.startswith(prefix) or not cls.isidentifier() or mod.rsplit(".", 1)[-1] != half:
                raise ManifestError("%s half must be %s%s:<Class>" % (half, prefix, half))
        if self.probe_gateway and not self.probe:
            raise ManifestError("probe_gateway needs a probe")
        if self.probe:
            mod, _, fn = self.probe.partition(":")
            if mod != prefix + "anon" or not fn.isidentifier():
                raise ManifestError("probe must be %sanon:<function>" % prefix)
        if self.docs and self.docs != "docs/integrations/%s.md" % self.family:
            raise ManifestError("docs")
        if self.prefill_scheme not in ("http", "https") or (self.catalog and not re.fullmatch(r"[a-z][a-z0-9_]{1,31}", self.catalog)):
            raise ManifestError("catalog/prefill")
        if self.guide and not re.fullmatch(r"[a-z][a-z0-9_]{1,23}", self.guide):
            raise ManifestError("guide")
        if set(self.secret_fields) & set(self.write_secret_fields):
            raise ManifestError("read and write credentials must be different fields")
        caps_mod.validate(self.capabilities, self.family)
        known = set(self.config_fields) | set(self.secret_fields)
        for f in self.form:
            if not isinstance(f, dict) or f.get("k") not in known or set(f) - FORM_KEYS \
                    or bool(f.get("secret")) != (f.get("k") in self.secret_fields) \
                    or f.get("type", "text") not in FORM_TYPES:
                raise ManifestError("form field %r" % (f.get("k") if isinstance(f, dict) else f))
            if "confirm" in f and (f.get("type") != "checkbox" or f["confirm"] is not True):
                raise ManifestError("form field %r confirm" % f.get("k"))     # only a tick can ask for a confirmation
            bounds = [f[b] for b in ("min", "max") if b in f]       # only a number field has bounds, and they are numbers
            if bounds and (f.get("type") != "number" or any(isinstance(b, bool) or not isinstance(b, (int, float)) for b in bounds)
                           or ("min" in f and "max" in f and f["min"] > f["max"])):
                raise ManifestError("form field %r bounds" % f.get("k"))
        if self.form and {f["k"] for f in self.form} != known:
            raise ManifestError("form must name every setting and credential once")
        for d in self.detect:
            if not isinstance(d, dict) or not d or set(d) - DETECT_KEYS:
                raise ManifestError("detect sign %r" % (d,))
            if "port" in d and (isinstance(d["port"], bool) or not isinstance(d["port"], int) or not 0 < d["port"] < 65536):
                raise ManifestError("detect port")
            for k in ("title", "mdns", "ssdp", "name", "vendor"):
                if k in d and (not isinstance(d[k], str) or not 2 <= len(d[k]) <= 48 or d[k] != d[k].lower()):
                    raise ManifestError("detect %s" % k)
        return self

    def public(self) -> dict:
        return {"family": self.family, "label": self.label, "api_level": self.api_level, "docs": self.docs or None,
                "read_half": bool(self.read), "write_half": bool(self.write),
                "config_fields": list(self.config_fields), "secret_fields": list(self.secret_fields),
                "form": [dict(f) for f in self.form], "detect": [dict(d) for d in self.detect], "guide": self.guide or None,
                "catalog": self.catalog or None, "capabilities": caps_mod.public(caps_mod.validate(self.capabilities, self.family))}


def _builtin() -> tuple:
    """The family packages shipped inside this package folder (part of the image; the container's root file
    system is read-only). Only sub-packages of this package's own path whose name is a valid family id; nothing
    from the environment, no other folder. The sample network comes first, the rest in name order."""
    names = sorted(m.name for m in pkgutil.iter_modules(__path__) if m.ispkg and FAMILY_RE.match(m.name))
    names.sort(key=lambda n: n != "simulation")
    out = []
    for name in names:
        manifest = getattr(importlib.import_module("%s.%s" % (__name__, name)), "MANIFEST", None)
        if not isinstance(manifest, IntegrationManifest) or manifest.family != name:
            raise ManifestError("package %s has no matching MANIFEST" % name)
        out.append(manifest)
    return tuple(out)


BUILTIN = tuple(m.validate() for m in _builtin())
_BY_FAMILY = {m.family: m for m in BUILTIN}
if len(_BY_FAMILY) != len(BUILTIN):
    raise ManifestError("duplicate family id")


def families(selectable_only: bool = False) -> list:
    return [m for m in BUILTIN if m.selectable or not selectable_only]


def get(family: str) -> IntegrationManifest:
    m = _BY_FAMILY.get(family)
    if m is None:
        raise KeyError(family)
    return m


def _load(spec: str):
    mod, _, cls = spec.partition(":")
    return getattr(importlib.import_module(mod), cls)      # spec comes from a validated built-in manifest only


def load_read(family: str, **options):
    """Instance of the family's read half (web app)."""
    m = get(family)
    if not m.read:
        raise KeyError("%s has no read half" % family)
    return _load(m.read)(**options)


def mark_executor_process() -> None:
    """Called once by ``python -m lanloom.executor``; the web app never calls it."""
    _EXECUTOR["on"] = True


def load_write(family: str, **options):
    """Instance of the family's write half. Only inside the executor process."""
    if not _EXECUTOR["on"]:
        raise PermissionError("write halves load only in the executor service")
    m = get(family)
    if not m.write:
        raise KeyError("%s has no write half" % family)
    from ..firewall.adapter import ControllerAdapter
    inst = _load(m.write)(**options)
    if not isinstance(inst, ControllerAdapter):
        raise TypeError("write half must subclass ControllerAdapter")
    return inst


def load_model(family: str):
    """Translation module (``<family>/model.py``) of a built-in family, for core helpers that need the family's own
    mapping (hashes, cross-source checks) without naming a family in core code."""
    get(family)
    return importlib.import_module("%s.%s.model" % (__name__, family))


def families_reading(area: str) -> list:
    """Ids of the built-in device families (not the internal sample family) whose read half reads ``area``
    (``guests``: hypervisor families), in registry order. Core code uses this instead of naming a family."""
    return [m.family for m in BUILTIN if m.read and m.selectable and area in (m.capabilities.get("read") or [])]


def guest_mac_hashes(mac) -> set:
    """The hashes the hypervisor families give this hardware address in their neutral model (``mac_hash`` of their
    translation module), so core code can match a guest's network card without seeing hardware addresses there."""
    out = set()
    for fam in families_reading("guests"):
        fn = getattr(load_model(fam), "mac_hash", None)
        h = fn(mac) if fn else None
        if h:
            out.add(h)
    return out


def night_sections() -> list:
    """Registered night report contributions of the built-in families: [(family, function)], in registry order.
    ``function(previous_state, state, now, name)`` returns ``{"family", "title": key, "items": [{level, key, params}]}``
    or None; ``previous_state`` is the state at the last report (None the first time), ``now`` the report's clock."""
    return [(m.family, _load(m.report)) for m in BUILTIN if m.report]


def public_list() -> list:
    """The family selection list for the integration dialog (selectable families only)."""
    return [m.public() for m in families(selectable_only=True)]
