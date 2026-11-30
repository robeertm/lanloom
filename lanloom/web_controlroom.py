"""HTTP routes of the control room (lanloom/controlroom): the page, the internet watch, the storage boxes, the UPS and the backup chains.

Everybody who sees the map reads. Admin data of a mobile router (cell id, tracking area, position) is in the answer for administrators
only. An operator keeps the list of backup chains (declare, delete, restore check, report a run); an administrator picks the internet
probe targets (the only traffic the control room makes by itself).

* ``GET /api/controlroom``                       the blocks of the page, what needs a look, freshness of the sources
* ``GET /api/wan``                               internet state with both axes, lines, failover, history, mobile-router cards
* ``PUT /api/wan/probe {enabled, dns, tcp[]}``   targets of the internet probe (admin)
* ``GET /api/cellular[?device=<id>]``            mobile-modem cards with signal history; for an administrator also the mast sketch
* ``PUT /api/cellular/mast {id, bearing, distance_m?}`` or ``{id, router:{lat,lon}, mast:{lat,lon}}``  place the serving cell's mast (admin;
                                                 coordinates are turned into bearing and distance and forgotten at once)
* ``DELETE /api/cellular/mast/{key}``            take a mast out of the sketch (admin)
* ``GET /api/nas``                               storage-box cards
* ``GET /api/ups``                               battery backups
* ``GET /api/backups``                           backup chains with status, progress and "restore last checked"
* ``PUT /api/backups/chains/{id}``               declare or change a chain {name, source, target, expect_hours, devices[]}
* ``DELETE /api/backups/chains/{id}``            forget a declared chain
* ``POST /api/backups/chains/{id}/run``          a script reports a run {ok, size?, duration_s?}
* ``POST /api/backups/chains/{id}/progress``     a script reports progress {pct}
* ``POST /api/backups/restore-check``            {chain, t?}: a person says "restored and checked on ..." (default now)
* ``POST /api/backups/restore-check/undo``       {chain}: take that date back (the chain is "never checked" again)
* ``POST /api/backups/ignore``                   {chain, ignored}: a chain Lanloom found itself is "not used" (kept, listed, out of every
                                                 total, never comes back by itself) or used again; a declared chain is deleted instead
"""
import asyncio
from dataclasses import dataclass
from typing import Any, Callable

from fastapi import FastAPI, Request

from . import access
from .controlroom import cellbook, cellular


@dataclass
class Ctx:
    state: Any
    body: Callable
    err: Callable
    note: Callable


def register(app: FastAPI, c: Ctx) -> None:
    def is_admin(request: Request) -> bool:
        return access.allows((getattr(request.state, "user", None) or {}).get("role"), "admin")

    @app.get("/api/controlroom")
    async def room(request: Request):
        core = c.state.core
        return await asyncio.to_thread(core.controlroom.snapshot, None, is_admin(request))

    @app.get("/api/wan")
    async def wan(request: Request):
        core = c.state.core
        now = core.controlroom.clock()

        def build():
            v = core.controlroom.wan.view(now)
            v["cellular"] = cellular.cards(core, now, is_admin(request), v["lines"], core.controlroom.cells)
            return v
        return await asyncio.to_thread(build)

    @app.get("/api/cellular")
    async def cellular_cards(request: Request, device: str = ""):
        core = c.state.core
        now = core.controlroom.clock()

        def build():
            rows = cellular.cards(core, now, is_admin(request), core.controlroom.wan.view(now)["lines"], core.controlroom.cells)
            if device:
                rows = [r for r in rows if r.get("device") == device]
            return {"t": now, "cards": rows}
        return await asyncio.to_thread(build)

    @app.put("/api/cellular/mast")
    async def cellular_mast(request: Request):
        data = await c.body(request)
        core = c.state.core
        detail = cellular.detail_of(core, str(data.get("id") or "")[:80])
        c.note(request, target="cellular.mast")             # never the position: the audit line says only that a mast was placed
        if detail is None:
            return c.err("cell.err.no_cell", 404)
        try:
            entry = core.controlroom.cells.set_mast(detail, data)
        except cellbook.MastError as exc:
            return c.err(str(exc))
        return {"ok": True, "bearing": entry["bearing"], "distance_m": entry["distance_m"]}

    @app.delete("/api/cellular/mast/{key}")
    async def cellular_mast_delete(key: str, request: Request):
        c.note(request, target="cellular.mast")
        if not c.state.core.controlroom.cells.remove_mast(key[:64]):
            return c.err("cell.err.missing", 404)
        return {"ok": True}

    @app.put("/api/wan/probe")
    async def wan_probe(request: Request):
        data = await c.body(request)
        try:
            cfg = c.state.core.controlroom.wan.set_probe(data)
        except ValueError as exc:
            return c.err(str(exc))
        c.note(request, target="wan.probe", detail={"enabled": cfg["enabled"], "targets": len(cfg["tcp"]) + (1 if cfg["dns"] else 0)})
        return cfg

    @app.get("/api/nas")
    async def nas(request: Request):
        core = c.state.core
        snap = await asyncio.to_thread(core.controlroom.snapshot, None, False)
        return {"t": snap["t"], "cards": snap["nas"]}

    @app.get("/api/ups")
    async def ups():
        core = c.state.core
        return {"t": core.controlroom.clock(), "units": await asyncio.to_thread(core.controlroom.ups.view)}

    @app.get("/api/backups")
    async def backups():
        core = c.state.core
        return await asyncio.to_thread(core.controlroom.backups.view)

    @app.put("/api/backups/chains/{chain_id}")
    async def chain_save(chain_id: str, request: Request):
        data = await c.body(request)
        c.note(request, target=chain_id[:48])
        try:
            return c.state.core.controlroom.backups.save_chain(chain_id, data)
        except ValueError as exc:
            return c.err(str(exc))

    @app.delete("/api/backups/chains/{chain_id}")
    async def chain_delete(chain_id: str, request: Request):
        c.note(request, target=chain_id[:48])
        if not c.state.core.controlroom.backups.delete_chain(chain_id):
            return c.err("chain.err.missing", 404)
        return {"ok": True}

    @app.post("/api/backups/chains/{chain_id}/run")
    async def chain_run(chain_id: str, request: Request):
        data = await c.body(request)
        c.note(request, target=chain_id[:48], detail={"ok": bool(data.get("ok"))})
        if not c.state.core.controlroom.backups.report_run(chain_id, bool(data.get("ok")), data.get("size"), data.get("duration_s")):
            return c.err("chain.err.missing", 404)
        return {"ok": True}

    @app.post("/api/backups/chains/{chain_id}/progress")
    async def chain_progress(chain_id: str, request: Request):
        data = await c.body(request)
        c.note(request, target=chain_id[:48])
        if not c.state.core.controlroom.backups.report_progress(chain_id, data.get("pct")):
            return c.err("chain.err.missing", 404)
        return {"ok": True}

    @app.post("/api/backups/restore-check")
    async def restore_check(request: Request):
        data = await c.body(request)
        chain = str(data.get("chain") or "")[:120]
        c.note(request, target=chain)
        if chain not in c.state.core.controlroom.backups.known_ids():
            return c.err("chain.err.missing", 404)
        try:
            c.state.core.controlroom.backups.set_restore_checked(chain, data.get("t"))
        except (ValueError, TypeError):
            return c.err("chain.err.date")
        return {"ok": True}

    @app.post("/api/backups/restore-check/undo")
    async def restore_check_undo(request: Request):
        data = await c.body(request)
        chain = str(data.get("chain") or "")[:120]
        c.note(request, target=chain)
        if not c.state.core.controlroom.backups.clear_restore_checked(chain):
            return c.err("chain.err.nodate", 404)
        return {"ok": True}

    @app.post("/api/backups/ignore")
    async def chain_ignore(request: Request):
        data = await c.body(request)
        chain = str(data.get("chain") or "")[:120]
        flag = bool(data.get("ignored", True))
        c.note(request, target=chain, detail={"ignored": flag})
        try:
            found = c.state.core.controlroom.backups.set_ignored(chain, flag)
        except ValueError as exc:
            return c.err(str(exc))
        if not found:
            return c.err("chain.err.missing", 404)
        return {"ok": True, "ignored": flag}
