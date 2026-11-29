"""Cell-change tracking of one modem, kept in memory only (a restart starts a fresh list).

``Tracker.feed(record, t)`` compares the serving cell with the last one and puts every difference into
``record["changes"]`` (newest last, at most ``MAX_CHANGES``)::

    {"t", "kind": "cell"|"band"|"tech"|"carriers"|"state", "from": <short text>, "to": <short text>}

``cell`` means another cell identity (another sector or base station); when a device does not tell the identity, a
change of physical cell id with the same band counts as a cell change too. A flapping link is not logged more often
than once per ``MIN_GAP_S`` for the same kind.
"""
from .schema import MAX_CHANGES

MIN_GAP_S = 10.0


def _cell_key(rec):
    c = rec["cell"]
    return (c["eci"], c["pci"]) if c["eci"] is None else (c["eci"], None)


def _short(rec, kind):
    c = rec["cell"]
    if kind == "cell":
        return {"eci": c["eci"], "enb": c["enb"], "sector": c["sector"], "pci": c["pci"], "band": c["band"]}
    if kind == "band":
        return {"band": c["band"]}
    if kind == "tech":
        return {"tech": rec["tech"]}
    if kind == "carriers":
        return {"bands": sorted(x["band"] for x in rec["carriers"])}
    return {"state": rec["state"]}


class Tracker:
    def __init__(self):
        self._last = {}            # record id -> (cell key, band, tech, carrier bands, state)
        self._log = {}             # record id -> list of changes
        self._t = {}               # (record id, kind) -> time of the last entry

    def feed(self, rec: dict, t: float) -> dict:
        """Returns the record with its ``changes`` filled."""
        rid = rec["id"]
        now = (_cell_key(rec), rec["cell"]["band"], rec["tech"], tuple(sorted(c["band"] for c in rec["carriers"])), rec["state"])
        before = self._last.get(rid)
        log = self._log.setdefault(rid, [])
        known = rec["state"] in ("connected", "registered")
        if before is not None:
            for i, kind in enumerate(("cell", "band", "tech", "carriers", "state")):
                if before[i] == now[i] or (kind != "state" and not known):
                    continue
                if kind in ("cell", "band", "carriers") and before[0] == (None, None):
                    continue                                    # no figures before: the first ones are no change
                if t - self._t.get((rid, kind), -1e18) < MIN_GAP_S:
                    continue
                self._t[(rid, kind)] = t
                log.append({"t": t, "kind": kind, "from": self._old(rid, kind, before), "to": _short(rec, kind)})
        # while the modem is searching or down its cell figures are empty: keep the last known ones, only the state moves
        self._last[rid] = now if known or before is None else before[:4] + (now[4],)
        del log[:-MAX_CHANGES]
        rec["changes"] = [dict(c) for c in log]
        return rec

    def _old(self, rid, kind, before):
        if kind == "cell":
            return {"eci": before[0][0], "pci": before[0][1], "band": before[1]}
        return {"band": before[1]} if kind == "band" else {"tech": before[2]} if kind == "tech" else \
            {"bands": list(before[3])} if kind == "carriers" else {"state": before[4]}
