"""Where the first-start assistant stands (B11).

The assistant remembers its step and the person's agreement on the server, so a new browser session carries on where
the last one stopped instead of starting again at "Which networks belong to you?" and asking the same question twice.

* ``step``    - one of STEPS (the account step is never stored: once it is done the person is signed in).
* ``cidrs``   - the networks the person chose, as normalised CIDR strings (at most MAX_CIDRS).
* ``consent`` - the person agreed that Lanloom looks at exactly these networks.

The agreement counts for the same networks only (``covers``): if the chosen networks change, the assistant asks again.
Nothing here starts a scan; the assistant starts one only when the person presses the button. The note is deleted when
the assistant is finished (``setup_done``) and is ignored once it is.
"""
import ipaddress
import time

KEY = "setup_progress"
STEPS = ("networks", "scan", "review", "connect", "done")
MAX_CIDRS = 32


def clean_cidrs(value) -> list:
    """A list of network addresses (``a.b.c.d/n``) in normal form, sorted, without duplicates. ValueError when anything else."""
    if not isinstance(value, list) or len(value) > MAX_CIDRS:
        raise ValueError("setup.err.progress")
    out = set()
    for item in value:
        if not isinstance(item, str) or "/" not in item or len(item) > 43:
            raise ValueError("setup.err.progress")
        try:
            net = ipaddress.ip_network(item.strip(), strict=False)
        except ValueError:
            raise ValueError("setup.err.progress") from None
        out.add(str(net))
    return sorted(out)


def clean(data) -> dict:
    """The note a request may store: only the three known fields, each checked. ValueError (setup.err.progress) otherwise."""
    if not isinstance(data, dict):
        raise ValueError("setup.err.progress")
    step = data.get("step")
    if not isinstance(step, str) or step not in STEPS:
        raise ValueError("setup.err.progress")
    consent = data.get("consent", False)
    if not isinstance(consent, bool):
        raise ValueError("setup.err.progress")
    cidrs = clean_cidrs(data.get("cidrs", []))
    return {"step": step, "cidrs": cidrs, "consent": consent and bool(cidrs)}


def load(store) -> dict:
    """The stored note, or the empty one (no step) when there is none, it is broken, or the assistant is finished."""
    empty = {"step": None, "cidrs": [], "consent": False}
    if store.get_setting("setup_done", False):
        return empty
    raw = store.get_setting(KEY, None)
    try:
        return dict(clean(raw), updated=raw.get("updated")) if raw else empty
    except (ValueError, AttributeError):
        return empty


def save(store, data) -> dict:
    note = clean(data)
    note["updated"] = time.time()
    store.set_setting(KEY, note)
    return load(store)


def clear(store) -> None:
    if store.get_setting(KEY, None) is not None:
        store.set_setting(KEY, None)


def covers(note: dict, cidrs) -> bool:
    """True when the stored agreement was given for exactly these networks."""
    try:
        return bool(note and note.get("consent")) and set(note.get("cidrs") or []) == set(clean_cidrs(list(cidrs)))
    except ValueError:
        return False
