"""Opt-in map under the cellular card: a map file and a cell list that the administrator brings along.

Lanloom ships **no map data and no cell data**. Everything here starts empty and does nothing until an administrator
supplies one of two things (both optional, both stay on the Lanloom host):

* **A tile file** in the PMTiles format (vector tiles of a base map): uploaded in the browser (size capped) or put into
  ``<data>/cellmap/tiles.pmtiles`` by hand (for the large files). The browser reads it in small pieces with HTTP range
  requests from Lanloom itself; nothing is fetched from a map service. The attribution text is the one the file carries
  in its own metadata (shown as plain text).
* **A cell list**, a local copy of the public cell database of one country: CSV files (plain or gzip) put into
  ``<data>/cellmap/cells/`` by hand, or - when the administrator stores a token of their own - downloaded **once, on
  request** from the provider of that database (the only connection this feature can make; token and file never leave
  the host again). The licence of that data (CC BY-SA 4.0) is shown beside every map that uses it.

Without a tile file the map shows the cell positions on a plain background; without a cell list it shows nothing but
the empty-state help. The router's own position is never stored: when a mast has been placed with a bearing and a distance
(``cellbook``), the map draws the router at that bearing and distance from the mast's position **in the browser's answer only**.

Positions are location data: every route here is for administrators only.

On top of the cell list the map draws an **estimate of every mast's sectors** (``cellsector``: wedges with direction, opening and reach, each
labelled confirmed / estimated / manual), assigns the carriers of the link (carrier aggregation, 5G anchor) to masts and sectors, and answers
the optional "My phone" calculation. Administrators may overrule a mast position or a sector direction; the override is kept in the
setting ``cellmap_overrides`` and is never overwritten by a new import. A phone's place is only ever read from the request, computed on and
dropped: it is not stored, not logged, not part of an audit line.
"""
from __future__ import annotations

import csv
import gzip
import io
import json
import math
import os
import re
import shutil
import sqlite3
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, Iterator, Optional

from . import cellsector

HEADER_LEN = 127
MAGIC = b"PMTiles"
TILE_TYPE_MVT = 1
MAX_TILES_BYTES = int(float(os.environ.get("LANLOOM_CELLMAP_MAX_MB", "4096")) * 1024 * 1024)
MAX_DUMP_BYTES = 1024 * 1024 * 1024
MAX_ATTR_CHARS = 300
TOKEN_NAME = "cellmap:token"
SOURCE_HOST = "opencellid.org"
LICENCE = "CC BY-SA 4.0"
RADIOS = ("LTE", "NR", "UMTS", "GSM", "CDMA")
VIEW_RADIUS_M = 6000.0
MAX_SITES = 300
EARTH_M = 6371008.8
RANGE_RX = re.compile(r"^bytes=(\d{0,15})-(\d{0,15})$")
TAG_RX = re.compile(r"<[^>]*>")


class MapError(ValueError):
    """The action did not work; the text is an i18n key."""


# ------------------------------------------------------------------ geometry
def destination(lat: float, lon: float, bearing: float, dist_m: float) -> tuple:
    """Point ``dist_m`` metres from (lat, lon) in compass direction ``bearing`` (great circle) -> (lat, lon)."""
    d, b = dist_m / EARTH_M, math.radians(bearing)
    p1, l1 = math.radians(lat), math.radians(lon)
    p2 = math.asin(math.sin(p1) * math.cos(d) + math.cos(p1) * math.sin(d) * math.cos(b))
    l2 = l1 + math.atan2(math.sin(b) * math.sin(d) * math.cos(p1), math.cos(d) - math.sin(p1) * math.sin(p2))
    return round(math.degrees(p2), 6), round((math.degrees(l2) + 540.0) % 360.0 - 180.0, 6)


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dl / 2) ** 2
    return 2 * EARTH_M * math.asin(min(1.0, math.sqrt(a)))


# ------------------------------------------------------------------ tile file
def parse_header(head: bytes) -> dict:
    """The 127-byte header of a PMTiles v3 file -> the few facts the map needs. Raises ``MapError`` when it is no usable file."""
    if len(head) < HEADER_LEN or head[:7] != MAGIC:
        raise MapError("cmap.err.not_pmtiles")
    if head[7] != 3:
        raise MapError("cmap.err.version")
    root_off, root_len, meta_off, meta_len, leaf_off, leaf_len, data_off, data_len = struct.unpack_from("<8Q", head, 8)
    _clustered, internal_comp, tile_comp, tile_type, min_zoom, max_zoom = struct.unpack_from("<6B", head, 96)
    bbox = struct.unpack_from("<4i", head, 102)
    if tile_type != TILE_TYPE_MVT:
        raise MapError("cmap.err.tile_type")
    return {"root": (root_off, root_len), "meta": (meta_off, meta_len), "leaf": (leaf_off, leaf_len), "data": (data_off, data_len),
            "internal_compression": internal_comp, "tile_compression": tile_comp, "minzoom": min_zoom, "maxzoom": max_zoom,
            "bbox": [v / 1e7 for v in bbox]}


def _fits(h: dict, size: int) -> bool:
    return all(off + ln <= size for off, ln in (h["root"], h["meta"], h["leaf"], h["data"]))


def plain_text(value, limit: int = MAX_ATTR_CHARS) -> str:
    """Text of an attribution that may carry markup: tags removed, entities of the common kind decoded, whitespace folded."""
    import html
    s = html.unescape(TAG_RX.sub(" ", str(value or "")))
    return " ".join(s.split())[:limit]


def read_meta(path: Path, h: dict) -> dict:
    off, ln = h["meta"]
    if not ln or ln > 1 << 20:
        return {}
    with open(path, "rb") as f:
        f.seek(off)
        raw = f.read(ln)
    try:
        if h["internal_compression"] == 2:
            raw = gzip.decompress(raw)
        elif h["internal_compression"] not in (0, 1):
            return {}
        data = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def byte_range(header: Optional[str], size: int):
    """``Range`` header -> (first, last) inclusive; None = whole file; "bad" = 416. Several ranges count as none."""
    if not header:
        return None
    m = RANGE_RX.match(header.strip())
    if not m:
        return None
    a, b = m.group(1), m.group(2)
    if a == "" and b == "":
        return None
    if size <= 0:
        return "bad"
    if a == "":
        n = int(b)
        return "bad" if n == 0 else (max(0, size - n), size - 1)
    first = int(a)
    last = int(b) if b != "" else size - 1
    if first >= size or last < first:
        return "bad"
    return first, min(last, size - 1)


# ------------------------------------------------------------------ cell list
TABLE = "CREATE TABLE cells(radio TEXT, mcc INTEGER, mnc INTEGER, area INTEGER, cell INTEGER, lat REAL, lon REAL, range INTEGER, samples INTEGER, pci INTEGER)"
INDEXES = "CREATE INDEX cells_id ON cells(mcc, mnc, radio, cell);\nCREATE INDEX cells_pos ON cells(lat, lon);"


def _open_text(path: Path) -> io.TextIOBase:
    raw = open(path, "rb")
    if raw.read(2) == b"\x1f\x8b":
        raw.seek(0)
        return io.TextIOWrapper(gzip.GzipFile(fileobj=raw), encoding="utf-8", errors="replace", newline="")
    raw.seek(0)
    return io.TextIOWrapper(raw, encoding="utf-8", errors="replace", newline="")


def rows_of(path: Path) -> Iterator[tuple]:
    """Rows of one cell-list CSV (columns radio, mcc, net, area, cell, unit, lon, lat, range, samples, ...); bad rows are skipped.
    ``unit`` (the physical cell id) is kept when it is a plausible one, else None."""
    with _open_text(path) as fh:
        for rec in csv.reader(fh):
            if len(rec) < 9 or rec[0].strip().lower() == "radio":
                continue
            radio = rec[0].strip().upper()
            if radio not in RADIOS:
                continue
            try:
                mcc, mnc, area, cell = int(rec[1]), int(rec[2]), int(rec[3]), int(rec[4])
                lon, lat = float(rec[6]), float(rec[7])
                rng = int(float(rec[8] or 0))
                samples = int(float(rec[9] or 0)) if len(rec) > 9 else 0
            except ValueError:
                continue
            if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                continue
            if not (0 <= mcc <= 999 and 0 <= mnc <= 999 and cell >= 0):
                continue
            try:
                pci = int(float(rec[5])) if rec[5].strip() != "" else None
            except ValueError:
                pci = None
            if pci is not None and not (0 <= pci <= 1007):
                pci = None
            yield radio, mcc, mnc, area, cell, round(lat, 6), round(lon, 6), max(0, min(rng, 100000)), max(0, samples), pci


def plmn_of(detail: dict) -> Optional[tuple]:
    op = (detail or {}).get("operator") or {}
    try:
        return int(op.get("mcc")), int(op.get("mnc"))
    except (TypeError, ValueError):
        return None


class CellMap:
    def __init__(self, core, directory: Optional[Path] = None, demo: bool = False):
        self.core = core
        self.dir = Path(directory) if directory else None
        self.demo = bool(demo)
        self._lock = threading.Lock()
        self._job = {"state": "idle"}

    # ------------------------------------------------------------------ places
    @property
    def tiles(self) -> Optional[Path]:
        return self.dir / "tiles.pmtiles" if self.dir else None

    @property
    def cells_dir(self) -> Optional[Path]:
        return self.dir / "cells" if self.dir else None

    @property
    def cells_db(self) -> Optional[Path]:
        return self.dir / "cells.sqlite" if self.dir else None

    # ------------------------------------------------------------------ token (encrypted at rest, never in an answer)
    def has_token(self) -> bool:
        v = getattr(self.core, "vault", None)
        return bool(v and v.has(TOKEN_NAME))

    def set_token(self, value) -> None:
        v = getattr(self.core, "vault", None)
        text = str(value or "").strip()
        if v is None:
            raise MapError("cmap.err.no_vault")
        if not re.fullmatch(r"[A-Za-z0-9._\-]{8,200}", text):
            raise MapError("cmap.err.token_form")
        v.put(TOKEN_NAME, text)

    def clear_token(self) -> None:
        v = getattr(self.core, "vault", None)
        if v is not None:
            v.delete(TOKEN_NAME)

    # ------------------------------------------------------------------ state
    def tiles_info(self) -> dict:
        p = self.tiles
        if not p or not p.is_file():
            return {"present": False}
        try:
            size = p.stat().st_size
            with open(p, "rb") as f:
                h = parse_header(f.read(HEADER_LEN))
            if not _fits(h, size):
                return {"present": False, "broken": True}
            meta = read_meta(p, h)
        except (OSError, MapError):
            return {"present": False, "broken": True}
        return {"present": True, "bytes": size, "stand": time.strftime("%Y-%m-%d", time.localtime(p.stat().st_mtime)),
                "etag": '"%x-%x"' % (size, int(p.stat().st_mtime)), "minzoom": h["minzoom"], "maxzoom": h["maxzoom"], "bbox": h["bbox"],
                "attribution": plain_text(meta.get("attribution"))}

    def cells_info(self) -> dict:
        info = {"present": False, "files": 0, "licence": LICENCE}
        d = self.cells_dir
        if d and d.is_dir():
            info["files"] = len([x for x in d.iterdir() if x.is_file() and x.name.endswith((".csv", ".csv.gz"))])
        db = self.cells_db
        if db and db.is_file():
            try:
                with sqlite3.connect("file:%s?mode=ro" % db, uri=True) as c:
                    n = c.execute("SELECT COUNT(*) FROM cells").fetchone()[0]
                    plmn = c.execute("SELECT DISTINCT mcc FROM cells ORDER BY mcc LIMIT 20").fetchall()
                info.update({"present": n > 0, "rows": n, "mcc": [r[0] for r in plmn], "built": time.strftime("%Y-%m-%d", time.localtime(db.stat().st_mtime))})
            except sqlite3.Error:
                info["broken"] = True
        return info

    def state(self) -> dict:
        with self._lock:
            job = dict(self._job)
        out = {"enabled_dir": self.dir is not None, "demo": self.demo, "tiles": self.tiles_info(), "cells": self.cells_info(), "token": self.has_token(),
               "job": job, "max_tiles_bytes": MAX_TILES_BYTES, "licence": {"cells": LICENCE, "source": SOURCE_HOST}}
        if self.demo:
            out["cells"] = {"present": True, "demo": True, "files": 0, "licence": LICENCE}
        return out

    # ------------------------------------------------------------------ tile file: store / remove
    def begin_upload(self, declared: int) -> Path:
        if not self.dir:
            raise MapError("cmap.err.no_dir")
        if declared and declared > MAX_TILES_BYTES:
            raise MapError("cmap.err.too_large")
        self.dir.mkdir(parents=True, exist_ok=True)
        if declared:
            free = shutil.disk_usage(self.dir).free
            if free < declared * 1.05 + 64 * 1024 * 1024:
                raise MapError("cmap.err.disk")
        return self.dir / "tiles.pmtiles.part"

    def finish_upload(self, part: Path) -> dict:
        try:
            size = part.stat().st_size
            with open(part, "rb") as f:
                h = parse_header(f.read(HEADER_LEN))
            if not _fits(h, size):
                raise MapError("cmap.err.truncated")
        except OSError:
            raise MapError("cmap.err.not_pmtiles") from None
        os.replace(part, self.tiles)
        return self.tiles_info()

    def remove_tiles(self) -> bool:
        p = self.tiles
        if p and p.is_file():
            p.unlink()
            return True
        return False

    # ------------------------------------------------------------------ cell list: import / download
    def _set_job(self, **kw) -> None:
        with self._lock:
            self._job = dict(kw, t=time.time())

    def running(self) -> bool:
        with self._lock:
            return self._job.get("state") in ("downloading", "importing")

    def start(self, action: str, mcc: Optional[int] = None) -> None:
        """Start an import (``import``) or a download followed by an import (``download``) in a worker thread."""
        if not self.dir:
            raise MapError("cmap.err.no_dir")
        if self.running():
            raise MapError("cmap.err.busy")
        if action == "download":
            if mcc is None or not (100 <= mcc <= 999):
                raise MapError("cmap.err.mcc")
            if not self.has_token():
                raise MapError("cmap.err.no_token")
        self._set_job(state="downloading" if action == "download" else "importing")
        threading.Thread(target=self._work, args=(action, mcc), daemon=True, name="cellmap-job").start()

    def _work(self, action: str, mcc: Optional[int]) -> None:
        try:
            if action == "download":
                self.download(mcc, lambda n, total: self._set_job(state="downloading", bytes=n, total=total))
            self._set_job(state="importing")
            rows = self.import_files(lambda n: self._set_job(state="importing", rows=n))
            self._set_job(state="done", rows=rows)
        except MapError as exc:
            self._set_job(state="error", error=str(exc))
        except Exception:                                                  # noqa: BLE001 - nothing of it may reach the caller (token, paths)
            self._set_job(state="error", error="cmap.err.failed")

    def download(self, mcc: int, progress: Optional[Callable[[int, int], None]] = None) -> Path:
        """One country's list from its provider, with the stored token. Only https to the provider's host; a redirect elsewhere is refused."""
        v = getattr(self.core, "vault", None)
        token = v.get(TOKEN_NAME) if v else None
        if not token:
            raise MapError("cmap.err.no_token")
        d = self.cells_dir
        d.mkdir(parents=True, exist_ok=True)
        query = urllib.parse.urlencode({"token": token, "type": "mcc", "file": "%d.csv.gz" % mcc})
        url = "https://opencellid.org/ocid/downloads?" + query
        dest = d / ("%d.csv.gz" % mcc)
        part = d / ("%d.csv.gz.part" % mcc)
        try:
            _fetch(url, part, MAX_DUMP_BYTES, progress)
            with gzip.open(part, "rb") as gz:                              # a refusal comes as a short text, not as a gzip file
                gz.read(64)
        except urllib.error.HTTPError as exc:
            part.unlink(missing_ok=True)
            raise MapError("cmap.err.token" if exc.code in (401, 403) else "cmap.err.limit" if exc.code in (429, 503) else "cmap.err.download") from None
        except (OSError, urllib.error.URLError, ValueError, EOFError):
            part.unlink(missing_ok=True)
            raise MapError("cmap.err.download") from None
        os.replace(part, dest)
        return dest

    def import_files(self, progress: Optional[Callable[[int], None]] = None) -> int:
        d = self.cells_dir
        files = sorted(x for x in d.iterdir() if x.is_file() and x.name.endswith((".csv", ".csv.gz"))) if d and d.is_dir() else []
        if not files:
            raise MapError("cmap.err.no_files")
        tmp = self.dir / "cells.sqlite.new"
        tmp.unlink(missing_ok=True)
        n = 0
        con = sqlite3.connect(tmp)
        try:
            con.execute(TABLE)
            batch = []
            for path in files:
                for row in rows_of(path):
                    batch.append(row)
                    if len(batch) >= 5000:
                        con.executemany("INSERT INTO cells VALUES (?,?,?,?,?,?,?,?,?,?)", batch)
                        n += len(batch)
                        batch = []
                        if progress:
                            progress(n)
            if batch:
                con.executemany("INSERT INTO cells VALUES (?,?,?,?,?,?,?,?,?,?)", batch)
                n += len(batch)
            if n == 0:
                raise MapError("cmap.err.empty")
            con.executescript(INDEXES)
            con.commit()
        except BaseException:
            con.close()
            tmp.unlink(missing_ok=True)
            raise
        con.close()
        os.replace(tmp, self.cells_db)
        return n

    def remove_cells(self) -> None:
        for p in (self.cells_db,):
            if p and p.is_file():
                p.unlink()
        d = self.cells_dir
        if d and d.is_dir():
            for x in d.iterdir():
                if x.is_file() and x.name.endswith((".csv", ".csv.gz", ".part")):
                    x.unlink()

    # ------------------------------------------------------------------ overrides and the phone switch (settings of the map)
    def _store(self):
        return getattr(self.core, "store", None)

    def overrides(self) -> dict:
        st = self._store()
        data = st.get_setting(cellsector.OVERRIDE_SETTING, {}) if st else {}
        return data if isinstance(data, dict) else {}

    def set_override(self, data: dict) -> dict:
        """Remember a hand-set mast position and/or sector direction (administrators). Raises ``cellsector.OverrideError``."""
        entry = cellsector.parse_override(data)
        book = cellsector.store_override(self.overrides(), entry)
        st = self._store()
        if st is None:
            raise cellsector.OverrideError("cmap.err.override")
        st.set_setting(cellsector.OVERRIDE_SETTING, book)
        return {"enb": entry["enb"]}

    def clear_override(self, enb: int, what: str = "all", sector: Optional[int] = None) -> bool:
        book, changed = cellsector.drop_override(self.overrides(), "enb:%d" % int(enb), what, sector)
        if changed and self._store() is not None:
            self._store().set_setting(cellsector.OVERRIDE_SETTING, book)
        return changed

    def phone_enabled(self) -> bool:
        st = self._store()
        return bool(st.get_setting(PHONE_SETTING, False)) if st else False

    def set_phone_enabled(self, on: bool) -> None:
        if self._store() is not None:
            self._store().set_setting(PHONE_SETTING, bool(on))

    # ------------------------------------------------------------------ the picture for one modem
    def view(self, detail: dict, masts: dict, cell_key: Optional[str]) -> dict:
        """Masts around the serving cell: ``{"found", "center", "serving", "router", "sites": [...], "carriers": [...], "router_wedge"}``
        (administrators only). Every LTE mast carries its estimated ``wedges``; the carriers of the link are assigned to masts."""
        placed = masts.get(cell_key) if cell_key and isinstance(masts, dict) else None
        over = self.overrides()
        cell = (detail or {}).get("cell") or {}
        if self.demo:
            sites, serving = demo_sites(placed, over)
        else:
            sites, serving = self._sites_around(detail, over)
        router = None
        if serving and isinstance(placed, dict) and placed.get("bearing") is not None and placed.get("distance_m"):
            router = dict(zip(("lat", "lon"), destination(serving["lat"], serving["lon"], (float(placed["bearing"]) + 180.0) % 360.0, float(placed["distance_m"]))))
        center = serving or (sites[0] if sites else None)
        carriers, router_wedge = [], None
        if serving:
            ref = (router["lat"], router["lon"]) if router else (serving["lat"], serving["lon"])
            serving_site = next((s for s in sites if s["key"] == serving.get("key")), None)
            for c in list(((detail or {}).get("carriers") or [])) + ([dict(detail["nr"], role="NR")] if (detail or {}).get("nr") else []):
                m = cellsector.match_carrier(c, sites, serving.get("key"), ref)
                carriers.append(dict(m, role=c.get("role"), band=c.get("band"), pci=c.get("pci")))
            if router and serving_site and serving_site.get("wedges"):
                w = cellsector.wedge_of_cell(serving_site["wedges"], cell.get("sector"), cell.get("pci"))
                if w:
                    direction = cellsector.bearing(serving["lat"], serving["lon"], router["lat"], router["lon"])
                    state, dev = cellsector.state_in_wedge(w, direction)
                    router_wedge = {"state": state, "deviation": dev, "sector": w["id"], "quality": w["quality"]}
            if serving_site and serving_site.get("wedges"):
                w = cellsector.wedge_of_cell(serving_site["wedges"], cell.get("sector"), cell.get("pci"))
                serving["sector"] = w["id"] if w else None
        for s in sites:
            s.pop("members", None)
            for w in s.get("wedges") or []:
                w["pcis"] = sorted({c["pci"] for c in w.pop("cells", []) if c.get("pci") is not None})
        return {"found": bool(serving), "serving": serving, "router": router, "center": {"lat": center["lat"], "lon": center["lon"]} if center else None,
                "sites": sites, "carriers": carriers, "router_wedge": router_wedge, "demo": self.demo, "licence": LICENCE,
                "phone": self.phone_enabled(), "overrides": _override_list(over)}

    def _sites_around(self, detail: dict, over: Optional[dict] = None) -> tuple:
        db, plmn = self.cells_db, plmn_of(detail)
        cell = (detail or {}).get("cell") or {}
        if not db or not db.is_file() or plmn is None:
            return [], None
        mcc, mnc = plmn
        eci, enb = cell.get("eci"), cell.get("enb")
        try:
            con = sqlite3.connect("file:%s?mode=ro" % db, uri=True)
        except sqlite3.Error:
            return [], None
        try:
            here = None
            if enb is not None:
                rows = con.execute("SELECT cell, lat, lon, range FROM cells WHERE mcc=? AND mnc=? AND radio='LTE' AND cell BETWEEN ? AND ?",
                                   (mcc, mnc, int(enb) * 256, int(enb) * 256 + 255)).fetchall()
                if rows:
                    here = (sum(r[1] for r in rows) / len(rows), sum(r[2] for r in rows) / len(rows), max(r[3] for r in rows))
            if here is None and eci:
                r = con.execute("SELECT lat, lon, range FROM cells WHERE mcc=? AND mnc=? AND cell=? LIMIT 1", (mcc, mnc, int(eci))).fetchone()
                if r:
                    here = (r[0], r[1], r[2])
            if here is None:
                return [], None
            lat, lon = here[0], here[1]
            near = self._near(con, mcc, mnc, lat, lon, VIEW_RADIUS_M)
        except sqlite3.Error:
            return [], None
        finally:
            con.close()
        sites = finish_sites(group_sites(near, enb), over or {})
        serving = {"lat": round(here[0], 6), "lon": round(here[1], 6), "range_m": here[2], "key": "enb:%d" % enb if enb is not None else None}
        mine = next((s for s in sites if s.get("serving")), None)
        if mine is not None:                                   # a hand-set position of the serving mast is the one the picture is drawn from
            serving["lat"], serving["lon"] = mine["lat"], mine["lon"]
            lat, lon = mine["lat"], mine["lon"]
        sites.sort(key=lambda s: distance_m(lat, lon, s["lat"], s["lon"]))
        return sites[:MAX_SITES], serving

    @staticmethod
    def _near(con, mcc: int, mnc: int, lat: float, lon: float, radius_m: float, limit: int = 20000) -> list:
        """Cells of one operator in a box around a place: (radio, cell, lat, lon, range, samples, pci)."""
        dlat = radius_m / 111320.0
        dlon = dlat / max(0.2, math.cos(math.radians(lat)))
        has_pci = any(r[1] == "pci" for r in con.execute("PRAGMA table_info(cells)"))              # a list built before the sectors existed has none
        cols = "radio, cell, lat, lon, range, samples, " + ("pci" if has_pci else "NULL")
        return con.execute("SELECT %s FROM cells WHERE mcc=? AND mnc=? AND lat BETWEEN ? AND ? AND lon BETWEEN ? AND ? LIMIT ?" % cols,
                           (mcc, mnc, lat - dlat, lat + dlat, lon - dlon, lon + dlon, limit)).fetchall()

    # ------------------------------------------------------------------ "My phone": one calculation, nothing kept
    def phone(self, detail: Optional[dict], data: dict) -> tuple:
        """Masts around a place and the probable sector as an estimate. ``data``: ``lat``, ``lon``, optional ``enb``/``eci`` from the phone's own
        field test, ``radius_m``. Returns (answer, status). Nothing of the place is stored or written anywhere."""
        if not self.phone_enabled():
            return {"error": "cmap.phone.off"}, 403
        try:
            lat, lon = data.get("lat"), data.get("lon")
            if any(isinstance(x, bool) or not isinstance(x, (int, float)) or x != x for x in (lat, lon)) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
                return {"error": "cmap.phone.place"}, 400
            enb = eci = None
            for name in ("enb", "eci"):
                v = data.get(name)
                if v is None or v == "":
                    continue
                if isinstance(v, bool) or not isinstance(v, int) or not (0 <= v < (1 << 28)):
                    return {"error": "cmap.phone.cell"}, 400
                if name == "eci":
                    eci = v
                else:
                    enb = v
            if eci is not None:
                enb = eci >> 8
            radius = data.get("radius_m", PHONE_RADIUS_M)
            if isinstance(radius, bool) or not isinstance(radius, (int, float)):
                return {"error": "cmap.phone.place"}, 400
            radius = float(max(500.0, min(PHONE_RADIUS_M, radius)))
        except (TypeError, ValueError):
            return {"error": "cmap.phone.place"}, 400
        if self.demo:
            sites, _ = demo_sites(None, self.overrides())
            near_sites = [s for s in sites if distance_m(lat, lon, s["lat"], s["lon"]) <= radius]
        else:
            db, plmn = self.cells_db, plmn_of(detail)
            if not db or not db.is_file() or plmn is None:
                return {"error": "cmap.phone.nocells"}, 409
            try:
                con = sqlite3.connect("file:%s?mode=ro" % db, uri=True)
                try:
                    near = self._near(con, plmn[0], plmn[1], lat, lon, radius)
                finally:
                    con.close()
            except sqlite3.Error:
                return {"error": "cmap.phone.nocells"}, 409
            near_sites = finish_sites(group_sites(near, None), self.overrides())
        sector = (eci & 255) if eci is not None else None
        out = cellsector.phone_check(near_sites, float(lat), float(lon), enb, sector)
        out["radius_m"] = int(radius)
        for m in out["masts"]:
            m.pop("faces", None)
        return out, 200


PHONE_SETTING = "cellmap_phone"
PHONE_RADIUS_M = 6000.0


def _override_list(over: dict) -> list:
    """What the browser lists of the overrides: mast number, whether the position was set by hand, the sectors set by hand (no coordinates)."""
    out = []
    for key, v in sorted((over or {}).items()):
        try:
            enb = int(key.split(":", 1)[1])
        except (IndexError, ValueError):
            continue
        out.append({"enb": enb, "position": v.get("lat") is not None, "sectors": sorted(int(k) for k in (v.get("sectors") or {}) if str(k).isdigit())})
    return out


def group_sites(rows: list, serving_enb) -> list:
    """Cells of one base station (LTE: same cell number above the lowest eight bits) make one site, others one site each.
    ``rows`` are (radio, cell, lat, lon, range, samples[, pci]); a site keeps its cells as ``members`` until the view is finished."""
    groups: dict = {}
    for row in rows:
        radio, cell, lat, lon, rng, samples = row[:6]
        pci = row[6] if len(row) > 6 else None
        key = ("enb", cell >> 8) if radio == "LTE" else (radio, round(lat, 4), round(lon, 4))
        g = groups.setdefault(key, {"radio": radio, "n": 0, "lat": 0.0, "lon": 0.0, "range_m": 0, "samples": 0, "enb": key[1] if key[0] == "enb" else None,
                                    "key": "enb:%d" % key[1] if key[0] == "enb" else "%s:%.4f:%.4f" % key, "members": []})
        g["n"] += 1
        g["lat"] += lat
        g["lon"] += lon
        g["range_m"] = max(g["range_m"], rng)
        g["samples"] += samples
        g["members"].append({"cell": cell, "lat": lat, "lon": lon, "range": rng, "samples": samples, "pci": pci})
    out = []
    for g in groups.values():
        n = g.pop("n")
        g["lat"], g["lon"] = round(g["lat"] / n, 6), round(g["lon"] / n, 6)
        g["cells"] = n
        g["serving"] = serving_enb is not None and g["enb"] == serving_enb
        out.append(g)
    return out


def finish_sites(sites: list, over: dict) -> list:
    """Put the estimated wedges on every LTE mast and apply the administrator's hand-set position. A mast keeps the position it was
    estimated from for its wedges unless an override moves it (then the wedges are worked out again from the new place)."""
    for s in sites:
        ov = (over or {}).get(s["key"]) or {}
        if ov.get("lat") is not None:
            s["lat"], s["lon"] = ov["lat"], ov["lon"]
        s["pos_quality"] = "manual" if ov.get("lat") is not None else "estimated"
        if s["radio"] == "LTE":
            s["wedges"] = cellsector.build_wedges(s, s["members"], ov)
    return sites


# ------------------------------------------------------------------ download helper
class _SameHost(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).hostname != SOURCE_HOST or not newurl.startswith("https://"):
            raise urllib.error.URLError("redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fetch(url: str, dest: Path, max_bytes: int, progress: Optional[Callable[[int, int], None]] = None) -> None:
    """Streams one file to ``dest`` (https to the provider only, size capped). The address carries the token: it is never logged or raised."""
    if not url.startswith("https://opencellid.org/"):
        raise MapError("cmap.err.download")
    opener = urllib.request.build_opener(_SameHost)
    req = urllib.request.Request(url, headers={"User-Agent": "lanloom-cellmap/1"})
    n = 0
    with opener.open(req, timeout=60) as r, open(dest, "wb") as f:      # noqa: S310 - fixed https host of the provider
        total = int(r.headers.get("Content-Length") or 0)
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            n += len(b)
            if n > max_bytes:
                raise MapError("cmap.err.too_large")
            f.write(b)
            if progress:
                progress(n, total)


# ------------------------------------------------------------------ demo: invented masts at an invented place at sea
DEMO_BASE = (0.0, 0.0)                      # open water in the Gulf of Guinea, no coast within reach
DEMO_OTHERS = ((90.0, 2600), (205.0, 3000), (262.0, 4700), (318.0, 3600), (35.0, 5200))     # (bearing, metres) from the serving mast
DEMO_ENB_NOW, DEMO_ENB_BEFORE = 48151, 48152                                                # the numbers the sample modem reports
DEMO_PCI_FAR = 205                                                                          # the physical cell id of the sample's B3 carrier: a mast 3 km away
DEMO_NR_PCI = 77                                                                            # the 5G anchor of the sample: a pure 5G site in the west


def _demo_cells(enb: int, lat: float, lon: float, first_az: float, pci0: int, pci_override: Optional[dict] = None, thin: bool = False) -> list:
    """Six cells of an invented mast: three sectors (120 degrees apart), each with a second band (+10 on the sector number), the cells
    placed 450 m from the mast in the sector's direction."""
    out = []
    for k in range(3):
        az = (first_az + 120.0 * k) % 360.0
        cl, co = destination(lat, lon, az, 450)
        for number in (k + 1, k + 11):
            pci = (pci_override or {}).get(number, pci0 + k)
            out.append({"cell": enb * 256 + number, "lat": cl, "lon": co, "range": 3000 + 100 * k, "samples": 3 if thin else 30 + 5 * k, "pci": pci})
    return out


def demo_sites(placed: Optional[dict], over: Optional[dict] = None) -> tuple:
    """Invented positions for the sample network: the serving mast sits at the point (0, 0), the earlier one where the sketch puts it
    (seen from the router), the others around; every LTE mast has three invented sectors, one 5G site stands alone."""
    def site(enb, lat, lon, i, first_az, pci0, serving=False, pci_override=None):
        members = _demo_cells(enb, lat, lon, first_az, pci0, pci_override, thin=i == 2)          # one mast with few measurements: its sectors stay "estimated"
        return {"radio": "LTE", "enb": enb, "key": "enb:%d" % enb, "lat": lat, "lon": lon, "range_m": 3000 + 450 * i, "samples": 40 + 7 * i,
                "cells": len(members), "serving": serving, "members": members}
    sites = [site(DEMO_ENB_NOW, DEMO_BASE[0], DEMO_BASE[1], 0, 115.0, 310, True)]          # sector 2 (PCI 311... see below) points to the south-west
    sites[0]["members"] = _demo_cells(DEMO_ENB_NOW, DEMO_BASE[0], DEMO_BASE[1], 115.0, 310, {2: 312, 12: 312, 1: 310, 11: 310, 3: 314, 13: 314})
    rl, ro = destination(DEMO_BASE[0], DEMO_BASE[1], 242.0, 3200)                    # the router of the sample (mast placed at 62 degrees, 3.2 km)
    bl, bo = destination(rl, ro, 138.0, 5400)
    sites.append(site(DEMO_ENB_BEFORE, bl, bo, 1, 20.0, 118))
    for i, (bearing, dist) in enumerate(DEMO_OTHERS, 2):
        lat, lon = destination(DEMO_BASE[0], DEMO_BASE[1], bearing, dist)
        far = i == 3
        sites.append(site(DEMO_ENB_NOW + 100 + i, lat, lon, i, (bearing + 60.0) % 360.0, 100 + 10 * i, pci_override={1: DEMO_PCI_FAR, 11: DEMO_PCI_FAR} if far else None))
    nl, no = destination(DEMO_BASE[0], DEMO_BASE[1], 262.0, 4650)
    sites.append({"radio": "NR", "enb": None, "key": "NR:%.4f:%.4f" % (nl, no), "lat": nl, "lon": no, "range_m": 1200, "samples": 25, "cells": 1, "serving": False,
                  "members": [{"cell": 70001, "lat": nl, "lon": no, "range": 1200, "samples": 25, "pci": DEMO_NR_PCI}]})
    finish_sites(sites, over or {})
    return sites, {"lat": sites[0]["lat"], "lon": sites[0]["lon"], "range_m": 3000, "key": "enb:%d" % DEMO_ENB_NOW}
