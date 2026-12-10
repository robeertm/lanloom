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
* ``GET /api/cellmap``                           state of the opt-in map: tile file, cell list, whether a token is stored (never the token), job (admin)
* ``GET /api/cellmap/view?id=<card>``            masts around the modem's serving cell from the user's own cell list, the router's estimated place (admin)
* ``PUT /api/cellmap/override {enb, lat?, lon?, sector?, azimuth?, opening?}`` / ``DELETE /api/cellmap/override/{enb}[?what=position|sector&sector=n]``
                                                  overrule a mast position or a sector direction by hand (admin; the audit line names no position)
* ``PUT /api/cellmap/phone {on}``                 switch the optional "My phone" part on or off (admin, default off)
* ``POST /api/cellmap/phone {id, lat, lon, enb?, eci?}``  masts around a place and the probable sector as an estimate; computed from the request
                                                  and dropped: no audit line, nothing stored or logged, answer ``no-store``, body at most 2 KB (admin)
* ``GET /api/cellmap/tiles.pmtiles``             the user's tile file with HTTP range requests (admin)
* ``PUT /api/cellmap/tiles`` / ``DELETE``        upload (raw body, checked, size capped) or remove the tile file (admin)
* ``PUT /api/cellmap/token {token}`` / ``DELETE``  store or forget the user's own token of the cell database provider (admin, encrypted at rest)
* ``POST /api/cellmap/cells/import``             build the local cell list from the CSV files in the data folder (admin, runs in the background)
* ``POST /api/cellmap/cells/download {mcc}``     fetch one country's list from the provider with the stored token, then import it (admin)
* ``DELETE /api/cellmap/cells``                  remove the local cell list and its files (admin)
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
import json
import os
from dataclasses import dataclass
from typing import Any, Callable

from fastapi import FastAPI, Request

from . import access
from fastapi.responses import JSONResponse, Response, StreamingResponse

from .controlroom import cellbook, cellmap, cellsector, cellular

PHONE_BODY_MAX = 2048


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

    # ------------------------------------------------------------------ opt-in map (administrators only: positions are location data)
    def cmap():
        return c.state.core.controlroom.cellmap

    @app.get("/api/cellmap")
    async def cellmap_state():
        return await asyncio.to_thread(cmap().state)

    @app.get("/api/cellmap/view")
    async def cellmap_view(id: str = ""):
        core = c.state.core
        detail = cellular.detail_of(core, id[:80])
        if detail is None:
            return c.err("cell.err.no_cell", 404)
        masts = core.controlroom.cells.masts()
        return await asyncio.to_thread(cmap().view, detail, masts, cellbook.cell_key(detail))

    @app.put("/api/cellmap/override")
    async def cellmap_override_put(request: Request):
        data = await c.body(request)
        c.note(request, target="cellmap.override", detail={"kind": "sector" if data.get("sector") not in (None, "") else "position"})      # never a position
        try:
            return {"ok": True, **cmap().set_override(data)}
        except cellsector.OverrideError as exc:
            return c.err(str(exc))

    @app.delete("/api/cellmap/override/{enb}")
    async def cellmap_override_delete(enb: int, request: Request, what: str = "all", sector: int = -1):
        c.note(request, target="cellmap.override", detail={"kind": what if what in ("position", "sector") else "all"})
        if what not in ("all", "position", "sector"):
            return c.err("cmap.err.override")
        if not cmap().clear_override(enb, what, sector if sector >= 0 else None):
            return c.err("cell.err.missing", 404)
        return {"ok": True}

    @app.put("/api/cellmap/phone")
    async def cellmap_phone_switch(request: Request):
        data = await c.body(request)
        c.note(request, target="cellmap.phone", detail={"on": bool(data.get("on"))})
        cmap().set_phone_enabled(bool(data.get("on")))
        return {"ok": True, "phone": cmap().phone_enabled()}

    @app.post("/api/cellmap/phone")
    async def cellmap_phone(request: Request):
        """No ``c.note``, no log line, no store: the place of a phone is read, used once and dropped. The answer is never cached."""
        raw = await request.body()
        if len(raw) > PHONE_BODY_MAX:
            return JSONResponse({"error": "cmap.phone.place"}, status_code=413, headers={"Cache-Control": "no-store"})
        try:
            data = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            data = None
        if not isinstance(data, dict):
            return JSONResponse({"error": "cmap.phone.place"}, status_code=400, headers={"Cache-Control": "no-store"})
        detail = cellular.detail_of(c.state.core, str(data.get("id") or "")[:80]) if not cmap().demo else {}
        if detail is None:
            return JSONResponse({"error": "cell.err.no_cell"}, status_code=404, headers={"Cache-Control": "no-store"})
        out, status = await asyncio.to_thread(cmap().phone, detail, data)
        return JSONResponse(out, status_code=status, headers={"Cache-Control": "no-store"})

    @app.get("/api/cellmap/tiles.pmtiles")
    async def cellmap_tiles(request: Request):
        info = await asyncio.to_thread(cmap().tiles_info)
        if not info.get("present"):
            return JSONResponse({"error": "cmap.err.no_tiles"}, status_code=404, headers={"Cache-Control": "no-store"})
        path = cmap().tiles
        size = info["bytes"]
        head = {"ETag": info["etag"], "Accept-Ranges": "bytes", "Cache-Control": "private, max-age=0, must-revalidate", "Content-Type": "application/octet-stream"}
        rng = request.headers.get("range")
        if request.headers.get("if-range") and request.headers.get("if-range") != info["etag"]:
            rng = None                                              # the file was replaced: the whole new one, not a piece of it
        part = cellmap.byte_range(rng, size)
        if part == "bad":
            return Response(status_code=416, headers=dict(head, **{"Content-Range": "bytes */%d" % size}))
        first, last = (0, size - 1) if part is None else part
        length = last - first + 1
        head["Content-Length"] = str(length)
        if part is not None:
            head["Content-Range"] = "bytes %d-%d/%d" % (first, last, size)

        def chunks():
            left = length
            with open(path, "rb") as f:
                f.seek(first)
                while left > 0:
                    b = f.read(min(256 * 1024, left))
                    if not b:
                        break
                    left -= len(b)
                    yield b
        return StreamingResponse(chunks(), status_code=200 if part is None else 206, headers=head)

    @app.put("/api/cellmap/tiles")
    async def cellmap_tiles_put(request: Request):
        c.note(request, target="cellmap.tiles")
        try:
            declared = int(request.headers.get("content-length") or 0)
        except ValueError:
            declared = 0
        m = cmap()
        try:
            part = m.begin_upload(declared)
        except cellmap.MapError as exc:
            return c.err(str(exc), 413 if str(exc) == "cmap.err.too_large" else 400)
        n, ok = 0, False
        try:
            with open(part, "wb") as f:
                async for chunk in request.stream():
                    n += len(chunk)
                    if n > cellmap.MAX_TILES_BYTES:
                        return c.err("cmap.err.too_large", 413)
                    await asyncio.to_thread(f.write, chunk)
            info = await asyncio.to_thread(m.finish_upload, part)
            ok = True
        except cellmap.MapError as exc:
            return c.err(str(exc))
        finally:
            if not ok:
                try:
                    os.unlink(part)
                except OSError:
                    pass
        return {"ok": True, "tiles": info}

    @app.delete("/api/cellmap/tiles")
    async def cellmap_tiles_delete(request: Request):
        c.note(request, target="cellmap.tiles")
        if not cmap().remove_tiles():
            return c.err("cmap.err.no_tiles", 404)
        return {"ok": True}

    @app.put("/api/cellmap/token")
    async def cellmap_token_put(request: Request):
        data = await c.body(request)
        c.note(request, target="cellmap.token")                     # the token itself is never part of an audit line
        try:
            cmap().set_token(data.get("token"))
        except cellmap.MapError as exc:
            return c.err(str(exc))
        return {"ok": True}

    @app.delete("/api/cellmap/token")
    async def cellmap_token_delete(request: Request):
        c.note(request, target="cellmap.token")
        cmap().clear_token()
        return {"ok": True}

    @app.post("/api/cellmap/cells/import")
    async def cellmap_cells_import(request: Request):
        c.note(request, target="cellmap.cells", detail={"action": "import"})
        try:
            cmap().start("import")
        except cellmap.MapError as exc:
            return c.err(str(exc), 409 if str(exc) == "cmap.err.busy" else 400)
        return {"ok": True}

    @app.post("/api/cellmap/cells/download")
    async def cellmap_cells_download(request: Request):
        data = await c.body(request)
        c.note(request, target="cellmap.cells", detail={"action": "download"})
        try:
            mcc = int(str(data.get("mcc") or "").strip())
        except ValueError:
            return c.err("cmap.err.mcc")
        try:
            cmap().start("download", mcc)
        except cellmap.MapError as exc:
            return c.err(str(exc), 409 if str(exc) == "cmap.err.busy" else 400)
        return {"ok": True}

    @app.delete("/api/cellmap/cells")
    async def cellmap_cells_delete(request: Request):
        c.note(request, target="cellmap.cells", detail={"action": "remove"})
        if cmap().running():
            return c.err("cmap.err.busy", 409)
        await asyncio.to_thread(cmap().remove_cells)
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
