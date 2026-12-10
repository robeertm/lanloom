"""The opt-in map under the cellular card (lanloom/controlroom/cellmap.py, routes in web_controlroom.py, lanloom/web/js/cellmap.js):
tile file checks, byte ranges, the local cell list, the token, the one download, who may do what, the sample network's invented positions,
and that the app ships no map or cell data."""
import gzip
import json
import struct
import time
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from lanloom import access, auth
from lanloom import config as config_mod
from lanloom.controlroom import cellbook, cellmap
from lanloom.main import CSP, create_app

HDR = {"X-Lanloom": "1"}
ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "lanloom" / "web"


def pmtiles_bytes(tile_type=1, version=3, data_len=40, meta=None, comp=1):
    """A tiny PMTiles v3 file made in the test: header, an (invalid but sized) root directory, metadata, tile data."""
    metadata = json.dumps(meta or {}).encode()
    if comp == 2:
        metadata = gzip.compress(metadata)
    head = bytearray(127)
    head[:7] = b"PMTiles"
    head[7] = version
    root_off, root_len = 127, 8
    meta_off = root_off + root_len
    data_off = meta_off + len(metadata)
    struct.pack_into("<8Q", head, 8, root_off, root_len, meta_off, len(metadata), 0, 0, data_off, data_len)
    struct.pack_into("<6B", head, 96, 1, comp, 1, tile_type, 0, 12)
    struct.pack_into("<4i", head, 102, -10_000_000, -10_000_000, 10_000_000, 10_000_000)
    return bytes(head) + b"\0" * root_len + metadata + b"\1" * data_len


class FakeVault:
    def __init__(self):
        self.d = {}

    def put(self, k, v):
        self.d[k] = v

    def get(self, k):
        return self.d.get(k)

    def has(self, k):
        return k in self.d

    def delete(self, k):
        self.d.pop(k, None)


def make_map(tmp_path, demo=False):
    return cellmap.CellMap(SimpleNamespace(vault=FakeVault()), tmp_path / "cellmap", demo=demo)


CSV = """radio,mcc,net,area,cell,unit,lon,lat,range,samples,changeable,created,updated,averageSignal
LTE,1,1,20010,12326145,0,0.0400,0.0200,2500,30,1,1,1,-90
LTE,1,1,20010,12326146,0,0.0402,0.0201,2600,10,1,1,1,-91
LTE,1,1,20010,12326400,0,0.0600,0.0300,1800,12,1,1,1,-88
GSM,1,1,20010,777,0,0.0500,0.0250,900,5,1,1,1,-80
LTE,1,2,20010,5,0,0.9,0.9,100,1,1,1,1,-80
BAD,1,1,2,3,0,1,1,1,1
LTE,1,1,20010,abc,0,0.1,0.1,1,1
LTE,1,1,20010,99,0,0.1,95.0,1,1
"""
DETAIL = {"operator": {"mcc": 1, "mnc": 1}, "cell": {"eci": 12326145, "enb": 48149, "tac": 20010}}


# ------------------------------------------------------------------------------------------------------ the tile file
def test_header_of_a_vector_file_is_read():
    h = cellmap.parse_header(pmtiles_bytes())
    assert h["maxzoom"] == 12 and h["tile_compression"] == 1 and h["bbox"] == [-1.0, -1.0, 1.0, 1.0]


@pytest.mark.parametrize("raw,key", [(b"", "cmap.err.not_pmtiles"), (b"x" * 200, "cmap.err.not_pmtiles"), (pmtiles_bytes(version=2), "cmap.err.version"),
                                     (pmtiles_bytes(tile_type=2), "cmap.err.tile_type"), (pmtiles_bytes()[:100], "cmap.err.not_pmtiles")])
def test_header_refuses_what_is_not_a_vector_file(raw, key):
    with pytest.raises(cellmap.MapError) as e:
        cellmap.parse_header(raw)
    assert str(e.value) == key


def test_upload_is_checked_and_replaces_the_file(tmp_path):
    m = make_map(tmp_path)
    part = m.begin_upload(1000)
    part.write_bytes(pmtiles_bytes(meta={"attribution": '<a href="https://x.invalid/">Maps</a> &copy; Contributors'}, comp=2))
    info = m.finish_upload(part)
    assert info["present"] and info["maxzoom"] == 12 and info["attribution"] == "Maps © Contributors"
    assert not part.exists() and m.tiles.is_file()
    assert m.remove_tiles() and not m.tiles_info()["present"] and not m.remove_tiles()


def test_a_cut_off_upload_is_refused(tmp_path):
    m = make_map(tmp_path)
    part = m.begin_upload(0)
    part.write_bytes(pmtiles_bytes()[:-10])
    with pytest.raises(cellmap.MapError) as e:
        m.finish_upload(part)
    assert str(e.value) == "cmap.err.truncated" and not m.tiles.exists()


def test_attribution_is_plain_text_never_markup():
    assert cellmap.plain_text('<img src=x onerror=alert(1)>Maps <b>data</b> &amp; more') == "Maps data & more"
    assert len(cellmap.plain_text("a" * 1000)) == cellmap.MAX_ATTR_CHARS


def test_upload_size_cap_and_free_space(tmp_path, monkeypatch):
    m = make_map(tmp_path)
    with pytest.raises(cellmap.MapError) as e:
        m.begin_upload(cellmap.MAX_TILES_BYTES + 1)
    assert str(e.value) == "cmap.err.too_large"
    monkeypatch.setattr(cellmap.shutil, "disk_usage", lambda p: SimpleNamespace(free=10))
    with pytest.raises(cellmap.MapError) as e:
        m.begin_upload(10_000_000)
    assert str(e.value) == "cmap.err.disk"
    with pytest.raises(cellmap.MapError) as e:
        cellmap.CellMap(SimpleNamespace(), None).begin_upload(1)
    assert str(e.value) == "cmap.err.no_dir"


@pytest.mark.parametrize("header,size,want", [
    (None, 100, None), ("bytes=0-9", 100, (0, 9)), ("bytes=90-", 100, (90, 99)), ("bytes=-10", 100, (90, 99)), ("bytes=0-999", 100, (0, 99)),
    ("bytes=100-", 100, "bad"), ("bytes=5-2", 100, "bad"), ("bytes=-0", 100, "bad"), ("bytes=0-1,5-6", 100, None), ("junk", 100, None), ("bytes=-", 100, None),
    ("bytes=0-0", 0, "bad")])
def test_byte_ranges(header, size, want):
    assert cellmap.byte_range(header, size) == want


# ------------------------------------------------------------------------------------------------------ the cell list
def test_import_reads_plain_and_gzip_files_and_skips_bad_rows(tmp_path):
    m = make_map(tmp_path)
    (m.cells_dir).mkdir(parents=True)
    (m.cells_dir / "a.csv").write_text(CSV)
    (m.cells_dir / "b.csv.gz").write_bytes(gzip.compress(b"LTE,1,1,20011,99999,0,0.1,0.1,500,3,1,1,1,-80\n"))
    n = m.import_files()
    assert n == 6                                       # four good rows + the other operator's row + the gzip row; the three broken rows are skipped
    info = m.cells_info()
    assert info["present"] and info["rows"] == 6 and info["mcc"] == [1] and info["licence"] == "CC BY-SA 4.0"
    m.remove_cells()
    assert not m.cells_info()["present"] and not list(m.cells_dir.glob("*"))


def test_import_without_files_or_usable_rows_fails_cleanly(tmp_path):
    m = make_map(tmp_path)
    with pytest.raises(cellmap.MapError) as e:
        m.import_files()
    assert str(e.value) == "cmap.err.no_files"
    m.cells_dir.mkdir(parents=True)
    (m.cells_dir / "x.csv").write_text("BAD,1,1,1,1,0,1,1,1\n")
    with pytest.raises(cellmap.MapError) as e:
        m.import_files()
    assert str(e.value) == "cmap.err.empty" and not (m.dir / "cells.sqlite.new").exists() and not m.cells_db.exists()


def test_view_finds_the_serving_station_and_its_neighbours(tmp_path):
    m = make_map(tmp_path)
    m.cells_dir.mkdir(parents=True)
    (m.cells_dir / "a.csv").write_text(CSV)
    m.import_files()
    masts = {"enb:48149": {"bearing": 90.0, "distance_m": 1000}}
    v = m.view(DETAIL, masts, "enb:48149")
    assert v["found"] and v["serving"]["lat"] == pytest.approx(0.02005, abs=1e-5) and v["serving"]["key"] == "enb:48149"
    serving = [s for s in v["sites"] if s["serving"]]
    assert len(serving) == 1 and serving[0]["cells"] == 2                       # two sectors of one base station make one site
    assert len(v["sites"]) == 3                                                 # serving LTE, the second LTE station, the GSM one; the other operator is not shown
    assert all(s["radio"] in ("LTE", "GSM") for s in v["sites"])
    r = v["router"]                                                             # the router lies opposite to the bearing to the mast: west of it
    assert r["lon"] < v["serving"]["lon"] and r["lat"] == pytest.approx(v["serving"]["lat"], abs=1e-4)
    assert cellmap.distance_m(r["lat"], r["lon"], v["serving"]["lat"], v["serving"]["lon"]) == pytest.approx(1000, abs=2)
    assert v["center"] == {"lat": v["serving"]["lat"], "lon": v["serving"]["lon"]}
    nothing = m.view({"operator": {"mcc": 1, "mnc": 1}, "cell": {"eci": 42, "enb": 0}}, {}, None)
    assert nothing["found"] is False and nothing["sites"] == [] and nothing["router"] is None and nothing["center"] is None
    assert m.view({"cell": {"eci": 1}}, {}, None)["found"] is False              # a modem that does not tell its operator


def test_the_routers_place_needs_a_distance_and_is_not_kept(tmp_path):
    m = make_map(tmp_path)
    m.cells_dir.mkdir(parents=True)
    (m.cells_dir / "a.csv").write_text(CSV)
    m.import_files()
    assert m.view(DETAIL, {"enb:48149": {"bearing": 90.0, "distance_m": None}}, "enb:48149")["router"] is None
    assert m.view(DETAIL, {}, "enb:48149")["router"] is None
    for p in m.dir.rglob("*"):
        if p.is_file():
            assert b"router" not in p.read_bytes()[:10_000_000].lower() or p.suffix == ".sqlite"


def test_the_demo_places_masts_in_open_water_and_matches_the_sketch():
    m = make_map(Path("/nonexistent"), demo=True)
    v = m.view(DETAIL, {"enb:48151": {"bearing": 62.0, "distance_m": 3200}}, "enb:48151")
    assert v["demo"] and v["found"] and len(v["sites"]) == 8                    # seven LTE masts and one 5G site
    assert (v["serving"]["lat"], v["serving"]["lon"]) == (0.0, 0.0)
    assert v["router"]["lat"] < 0 and v["router"]["lon"] < 0                    # 62 degrees from the router to the mast: the router is south-west of it
    before = next(s for s in v["sites"] if s["enb"] == cellmap.DEMO_ENB_BEFORE)
    d = cellmap.distance_m(v["router"]["lat"], v["router"]["lon"], before["lat"], before["lon"])
    assert d == pytest.approx(5400, abs=5)                                      # the earlier mast sits where the sketch puts it, seen from the router
    for s in v["sites"]:
        assert abs(s["lat"]) < 0.1 and abs(s["lon"]) < 0.1                      # nowhere near a coast: within about 10 km of the point in the Gulf of Guinea


def test_geometry_helpers():
    lat, lon = cellmap.destination(10.0, 20.0, 0.0, 111195)
    assert lat == pytest.approx(11.0, abs=0.001) and lon == pytest.approx(20.0, abs=1e-6)
    assert cellmap.distance_m(0, 0, 0, 1) == pytest.approx(111195, rel=1e-3)
    assert cellbook.cell_key({"cell": {"enb": 7}}) == "enb:7"


# ------------------------------------------------------------------------------------------------------ token and download
def test_the_token_is_stored_in_the_vault_and_checked_for_form(tmp_path):
    m = make_map(tmp_path)
    assert not m.has_token()
    for bad in ("", "short", "has space in it 12345", "x" * 300, None):
        with pytest.raises(cellmap.MapError) as e:
            m.set_token(bad)
        assert str(e.value) == "cmap.err.token_form"
    m.set_token("  tok-0123456789abcdef  ")
    assert m.has_token() and m.core.vault.get(cellmap.TOKEN_NAME) == "tok-0123456789abcdef"
    assert "tok-0123456789abcdef" not in json.dumps(m.state())                  # the answer says only that a token exists
    assert m.state()["token"] is True
    m.clear_token()
    assert not m.has_token()
    with pytest.raises(cellmap.MapError) as e:
        cellmap.CellMap(SimpleNamespace(), tmp_path).set_token("tok-0123456789")
    assert str(e.value) == "cmap.err.no_vault"


def test_download_goes_to_one_host_with_the_stored_token_and_writes_a_file(tmp_path, monkeypatch):
    m = make_map(tmp_path)
    m.set_token("tok-0123456789abcdef")
    seen = {}

    def fake_fetch(url, dest, max_bytes, progress=None):
        seen["url"] = url
        dest.write_bytes(gzip.compress(CSV.encode()))
        if progress:
            progress(10, 10)
    monkeypatch.setattr(cellmap, "_fetch", fake_fetch)
    path = m.download(262)
    assert seen["url"].startswith("https://opencellid.org/ocid/downloads?") and "file=262.csv.gz" in seen["url"] and "type=mcc" in seen["url"]
    assert path.name == "262.csv.gz" and path.is_file() and not list(m.cells_dir.glob("*.part"))
    assert m.import_files() == 5


@pytest.mark.parametrize("code,key", [(401, "cmap.err.token"), (403, "cmap.err.token"), (429, "cmap.err.limit"), (503, "cmap.err.limit"), (500, "cmap.err.download")])
def test_download_errors_never_carry_the_address_or_token(tmp_path, monkeypatch, code, key):
    m = make_map(tmp_path)
    m.set_token("tok-0123456789abcdef")

    def refuse(url, dest, max_bytes, progress=None):
        dest.write_bytes(b"x")
        raise urllib.error.HTTPError(url, code, "no", None, None)
    monkeypatch.setattr(cellmap, "_fetch", refuse)
    with pytest.raises(cellmap.MapError) as e:
        m.download(262)
    assert str(e.value) == key and "tok-" not in str(e.value) and not list(m.cells_dir.glob("*"))


def test_a_refusal_text_instead_of_a_gzip_file_is_a_failed_download(tmp_path, monkeypatch):
    m = make_map(tmp_path)
    m.set_token("tok-0123456789abcdef")
    monkeypatch.setattr(cellmap, "_fetch", lambda url, dest, mx, progress=None: dest.write_bytes(b"Invalid token"))
    with pytest.raises(cellmap.MapError) as e:
        m.download(262)
    assert str(e.value) == "cmap.err.download" and not list(m.cells_dir.glob("*"))


def test_the_fetch_helper_only_talks_to_the_provider_and_follows_no_foreign_redirect(tmp_path):
    with pytest.raises(cellmap.MapError):
        cellmap._fetch("https://collector.invalid/x", tmp_path / "f", 10)
    with pytest.raises(cellmap.MapError):
        cellmap._fetch("http://opencellid.org/x", tmp_path / "f", 10)
    h = cellmap._SameHost()
    with pytest.raises(urllib.error.URLError):
        h.redirect_request(SimpleNamespace(), None, 302, "x", {}, "https://elsewhere.invalid/f")
    with pytest.raises(urllib.error.URLError):
        h.redirect_request(SimpleNamespace(), None, 302, "x", {}, "http://opencellid.org/f")


def test_start_checks_before_a_thread_runs(tmp_path):
    m = make_map(tmp_path)
    for args, key in ((("download", None), "cmap.err.mcc"), (("download", 99), "cmap.err.mcc"), (("download", 262), "cmap.err.no_token")):
        with pytest.raises(cellmap.MapError) as e:
            m.start(*args)
        assert str(e.value) == key
    m._job = {"state": "importing"}
    with pytest.raises(cellmap.MapError) as e:
        m.start("import")
    assert str(e.value) == "cmap.err.busy"


def test_a_background_import_reports_done_or_an_error_key(tmp_path):
    m = make_map(tmp_path)
    m.cells_dir.mkdir(parents=True)
    (m.cells_dir / "a.csv").write_text(CSV)
    m.start("import")
    deadline = time.time() + 20
    while m.running() and time.time() < deadline:
        time.sleep(0.05)
    assert m.state()["job"]["state"] == "done" and m.state()["job"]["rows"] == 5
    m.remove_cells()
    m.start("import")
    deadline = time.time() + 20
    while m.running() and time.time() < deadline:
        time.sleep(0.05)
    assert m.state()["job"] == dict(m.state()["job"], state="error", error="cmap.err.no_files")


# ------------------------------------------------------------------------------------------------------ the routes
@pytest.fixture(scope="module")
def client(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("cmaphttp")
    mp = pytest.MonkeyPatch()
    mp.setenv("LANLOOM_DATA", str(tmp))
    mp.setenv("LANLOOM_DEMO", "1")
    mp.setenv("LANLOOM_DEMO_SEED", "1")
    mp.setenv("LANLOOM_UPDATE_CHECK", "0")
    app = create_app(config_mod.load())
    with TestClient(app, base_url="http://lanloom.test") as c:
        st = app.state.ll
        c.st, c.tmp = st, tmp
        c.uids = {role: st.accounts.create("user-" + role, "a-long-test-password", role=role) for role in access.ROLES}
        deadline = time.time() + 30
        while time.time() < deadline:
            login(c, "admin")
            cards = c.get("/api/cellular").json().get("cards") or []
            if cards and cards[0].get("polar"):
                c.card = cards[0]["id"]
                break
            time.sleep(0.3)
        c.cookies.clear()
        yield c
    mp.undo()


def login(c, role):
    c.cookies.clear()
    c.cookies.set(auth.SESSION_COOKIE, c.st.sessions.create(c.uids[role], ip="127.0.0.1", agent="test"))


def go(c, method, path, role="admin", **kw):
    if role:
        login(c, role)
    else:
        c.cookies.clear()
    try:
        return c.request(method, path, headers=dict(HDR, **kw.pop("headers", {})), **kw)
    finally:
        c.cookies.clear()


ROUTES = [("GET", "/api/cellmap"), ("GET", "/api/cellmap/view?id=x"), ("GET", "/api/cellmap/tiles.pmtiles"), ("PUT", "/api/cellmap/tiles"),
          ("DELETE", "/api/cellmap/tiles"), ("PUT", "/api/cellmap/token"), ("DELETE", "/api/cellmap/token"), ("POST", "/api/cellmap/cells/import"),
          ("POST", "/api/cellmap/cells/download"), ("DELETE", "/api/cellmap/cells"), ("PUT", "/api/cellmap/override"), ("DELETE", "/api/cellmap/override/1"),
          ("PUT", "/api/cellmap/phone"), ("POST", "/api/cellmap/phone")]
RULE_OF = {"/api/cellmap/override/1": "/api/cellmap/override/{enb}"}


def test_every_route_is_for_administrators_only_and_the_changes_are_audited():
    for method, path in ROUTES:
        rule = access.RULES[(method, RULE_OF.get(path, path.split("?")[0]))]
        assert rule.role == "admin", (method, path)
        if (method, path) == ("POST", "/api/cellmap/phone"):
            assert rule.audit is None                                  # the place of a phone is never recorded, not even as an action
        elif method != "GET":
            assert rule.audit and rule.audit.startswith("cellmap."), (method, path)


@pytest.mark.parametrize("method,path", ROUTES)
def test_nobody_without_the_admin_role_gets_anything(client, method, path):
    assert go(client, method, path, role=None).status_code == 401
    for role in ("viewer", "operator"):
        r = go(client, method, path, role=role, content=b"")
        assert r.status_code == 403 and r.json()["error"] == "auth.err.role", (role, method, path)


def test_the_sample_network_shows_invented_positions_to_an_admin(client):
    s = go(client, "GET", "/api/cellmap").json()
    assert s["demo"] and s["cells"]["demo"] and s["tiles"] == {"present": False} and s["token"] is False
    v = go(client, "GET", "/api/cellmap/view?id=" + client.card).json()
    assert v["found"] and v["demo"] and len(v["sites"]) == 8 and v["router"] and v["licence"] == "CC BY-SA 4.0"
    assert go(client, "GET", "/api/cellmap/view?id=nope").status_code == 404


def test_the_card_of_an_admin_carries_the_sketch_that_opens_the_map_part(client):
    admin = go(client, "GET", "/api/cellular").json()["cards"][0]
    viewer = go(client, "GET", "/api/cellular", role="viewer").json()["cards"][0]
    assert admin["polar"] and "polar" not in viewer


def test_upload_serve_with_ranges_and_remove(client):
    cm = client.st.core.controlroom.cellmap
    cm.dir, cm.demo = client.tmp / "cellmap", False                          # the sample network has no data folder of its own: give it one
    try:
        assert go(client, "GET", "/api/cellmap/tiles.pmtiles").status_code == 404
        raw = pmtiles_bytes(meta={"attribution": "Maps by contributors"})
        bad = go(client, "PUT", "/api/cellmap/tiles", content=b"not a tile file at all" * 20)
        assert bad.status_code == 400 and bad.json()["error"] == "cmap.err.not_pmtiles" and not list(cm.dir.glob("*.part"))
        ok = go(client, "PUT", "/api/cellmap/tiles", content=raw, headers={"Content-Type": "application/octet-stream"})
        assert ok.status_code == 200 and ok.json()["tiles"]["attribution"] == "Maps by contributors"
        whole = go(client, "GET", "/api/cellmap/tiles.pmtiles")
        assert whole.status_code == 200 and whole.content == raw and whole.headers["accept-ranges"] == "bytes"
        part = go(client, "GET", "/api/cellmap/tiles.pmtiles", headers={"Range": "bytes=0-6"})
        assert part.status_code == 206 and part.content == b"PMTiles" and part.headers["content-range"] == "bytes 0-6/%d" % len(raw)
        last = go(client, "GET", "/api/cellmap/tiles.pmtiles", headers={"Range": "bytes=-4"})
        assert last.status_code == 206 and last.content == raw[-4:]
        assert go(client, "GET", "/api/cellmap/tiles.pmtiles", headers={"Range": "bytes=%d-" % (len(raw) + 5)}).status_code == 416
        stale = go(client, "GET", "/api/cellmap/tiles.pmtiles", headers={"Range": "bytes=0-6", "If-Range": '"other"'})
        assert stale.status_code == 200 and stale.content == raw
        assert go(client, "DELETE", "/api/cellmap/tiles").status_code == 200
        assert go(client, "DELETE", "/api/cellmap/tiles").status_code == 404
    finally:
        cm.dir, cm.demo = None, True


def test_token_routes_never_return_or_log_the_token(client):
    cm = client.st.core.controlroom.cellmap
    secret = "tok-0123456789abcdef-secret"
    r = go(client, "PUT", "/api/cellmap/token", json={"token": secret})
    assert r.status_code == 200 and secret not in r.text
    assert go(client, "PUT", "/api/cellmap/token", json={"token": "no good"}).json()["error"] == "cmap.err.token_form"
    state = go(client, "GET", "/api/cellmap")
    assert state.json()["token"] is True and secret not in state.text
    audit = json.dumps(client.st.audit.recent(200) if hasattr(client.st.audit, "recent") else [])
    assert secret not in audit
    assert cm.has_token() and go(client, "DELETE", "/api/cellmap/token").status_code == 200 and not cm.has_token()


def test_download_and_import_are_refused_before_any_work_when_not_ready(client):
    assert go(client, "POST", "/api/cellmap/cells/download", json={"mcc": "abc"}).json()["error"] == "cmap.err.mcc"
    r = go(client, "POST", "/api/cellmap/cells/download", json={"mcc": "262"})
    assert r.status_code == 400 and r.json()["error"] in ("cmap.err.no_dir", "cmap.err.no_token")
    assert go(client, "POST", "/api/cellmap/cells/import", json={}).json()["error"] == "cmap.err.no_dir"


# ------------------------------------------------------------------------------------------------------ the shipped files
def test_every_error_key_the_backend_can_answer_has_a_text_in_every_language():
    keys = set()
    for f in (ROOT / "lanloom" / "controlroom" / "cellmap.py", ROOT / "lanloom" / "controlroom" / "cellsector.py", ROOT / "lanloom" / "web_controlroom.py"):
        keys |= set(__import__("re").findall(r'"(cmap\.(?:err|phone)\.[a-z_]+)"', f.read_text()))
    assert keys
    for lang in ("en", "de", "fr", "es", "it", "nl"):
        d = json.loads((ROOT / "lanloom" / "i18n" / (lang + ".json")).read_text())
        assert keys <= set(d), (lang, sorted(keys - set(d)))


def test_the_page_loads_the_map_part_and_the_policy_stays_closed_to_other_hosts():
    html = (WEB / "index.html").read_text()
    assert "js/cellmap.js" in html and "css/cellmap.css" in html
    assert html.index("js/cellular.js") < html.index("js/cellmap.js")
    parts = dict(p.strip().split(" ", 1) for p in CSP.split(";") if p.strip())
    assert parts["connect-src"] == "'self'" and parts["script-src"] == "'self'" and parts["worker-src"] == "'self' blob:"
    assert "unsafe-eval" not in CSP and "https:" not in CSP and "http:" not in CSP and "*" not in CSP
    assert "blob:" in parts["img-src"].split()


def test_the_page_script_names_no_foreign_host_and_runs_nothing_dynamic():
    js = (WEB / "js" / "cellmap.js").read_text()
    assert "http://" not in js and "https://" not in js and "eval(" not in js and "new Function" not in js and "innerHTML" not in js
    assert "/vendor/maplibre/maplibre-gl.js" in js and "/api/cellmap/tiles.pmtiles" in js


def test_the_styles_point_only_at_files_of_the_app_and_carry_no_attribution_text():
    for name in ("light", "dark"):
        style = json.loads((WEB / "vendor" / "map" / ("style-%s.json" % name)).read_text())
        assert style["glyphs"].startswith("vendor/map/fonts/") and style["sprite"] == "vendor/map/sprites/" + name
        for src in style["sources"].values():
            assert src["url"] == "pmtiles:///api/cellmap/tiles.pmtiles" and "attribution" not in src
        assert (WEB / "vendor" / "map" / "sprites" / (name + ".json")).is_file() and (WEB / "vendor" / "map" / "sprites" / (name + "@2x.png")).is_file()
        text = json.dumps(style).lower()
        assert "http://" not in text and "https://" not in text


def test_the_app_ships_no_tiles_and_no_cell_data():
    for p in ROOT.rglob("*"):
        if ".git" in p.parts or not p.is_file():
            continue
        assert p.suffix not in (".pmtiles", ".mbtiles", ".sqlite"), p
    for p in (ROOT / "lanloom").rglob("*.csv*"):
        raise AssertionError(p)
    for font in (WEB / "vendor" / "map" / "fonts").rglob("*.pbf"):
        assert font.stat().st_size < 200_000                                  # glyph ranges, not map data


def test_licences_of_the_shipped_libraries_are_with_them_and_in_the_notices():
    for rel in ("vendor/maplibre/LICENSE.txt", "vendor/pmtiles/LICENSE.txt", "vendor/map/fonts/OFL.txt"):
        assert (WEB / rel).is_file() and (WEB / rel).stat().st_size > 1000, rel
    notices = (ROOT / "THIRD-PARTY-NOTICES.md").read_text()
    for needle in ("MapLibre GL JS 6.20.0", "PMTiles (JavaScript) 4.5.0", "Noto Sans", "OpenCelliD", "CC BY-SA 4.0", "SIL Open Font License"):
        assert needle in notices, needle


def test_the_documentation_states_the_opt_in_rules():
    doc = (ROOT / "docs" / "MOBILE-WAN.md").read_text()
    assert "## The map (optional)" in doc
    for needle in ("no map data and no cell data", "your own token", "only connection", "CC BY-SA 4.0", "never stored", "invented place"):
        assert needle in doc, needle


# ------------------------------------------------------------------------------------------------------ XM1: sectors, corrections, "My phone"
def test_the_view_of_the_sample_network_has_sectors_carriers_and_the_router_in_the_wedge(client):
    v = go(client, "GET", "/api/cellmap/view?id=" + client.card).json()
    serving = next(s for s in v["sites"] if s["serving"])
    assert len(serving["wedges"]) == 3 and {w["quality"] for w in serving["wedges"]} <= {"confirmed", "estimated", "manual"}
    assert v["serving"]["sector"] == 2 and v["router_wedge"]["state"] == "inside"
    kinds = {c["band"]: c["kind"] for c in v["carriers"]}
    assert kinds == {"B20": "same", "B1": "same", "B3": "other", "n78": "other"}
    assert not any("members" in s for s in v["sites"]) and v["phone"] is False


def test_corrections_are_kept_audited_without_a_position_and_never_shown_to_others(client):
    r = go(client, "PUT", "/api/cellmap/override", json={"enb": 48151, "sector": 2, "azimuth": 200, "opening": 70})
    assert r.status_code == 200
    first = go(client, "GET", "/api/cellmap/view?id=" + client.card).json()
    assert next(w for s in first["sites"] if s["serving"] for w in s["wedges"] if 2 in w["numbers"])["azimuth"] == 200.0
    assert go(client, "PUT", "/api/cellmap/override", json={"enb": 48151, "lat": 0.02468, "lon": 0.01357}).status_code == 200
    assert go(client, "PUT", "/api/cellmap/override", json={"enb": 48151, "lat": 95, "lon": 0}).json()["error"] == "cmap.err.coords"
    assert go(client, "PUT", "/api/cellmap/override", json={"enb": 48151}).json()["error"] == "cmap.err.override"
    v = go(client, "GET", "/api/cellmap/view?id=" + client.card).json()
    w = next(w for s in v["sites"] if s["serving"] for w in s["wedges"] if 2 in w["numbers"])
    assert w["opening"] == 70.0 and w["quality"] == "manual" and v["overrides"][0]["position"] is True
    assert next(s for s in v["sites"] if s["serving"])["pos_quality"] == "manual"
    audit = json.dumps(client.st.audit.query({}, 100))
    assert "cellmap.override" in audit and "0.02468" not in audit and "0.01357" not in audit
    assert go(client, "DELETE", "/api/cellmap/override/48151?what=sector&sector=2").status_code == 200
    assert go(client, "DELETE", "/api/cellmap/override/48151?what=bogus").json()["error"] == "cmap.err.override"
    assert go(client, "DELETE", "/api/cellmap/override/48151?what=position").status_code == 200
    assert go(client, "DELETE", "/api/cellmap/override/48151").status_code == 404
    assert go(client, "GET", "/api/cellmap/view?id=" + client.card).json()["overrides"] == []


def test_the_phone_answers_only_after_the_switch_and_keeps_nothing(client, caplog):
    place = {"id": client.card, "lat": 0.01234, "lon": -0.00567}
    off = go(client, "POST", "/api/cellmap/phone", json=place)
    assert off.status_code == 403 and off.json()["error"] == "cmap.phone.off" and off.headers["cache-control"] == "no-store"
    assert go(client, "PUT", "/api/cellmap/phone", json={"on": True}).json()["phone"] is True
    assert go(client, "GET", "/api/cellmap/view?id=" + client.card).json()["phone"] is True
    caplog.set_level("DEBUG")
    r = go(client, "POST", "/api/cellmap/phone", json=dict(place, eci=48151 * 256 + 2))
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    d = r.json()
    assert d["estimate"] is True and d["masts"] and d["likely"]["sector"] is not None and d["from_input"]["known"] is True
    assert "0.01234" not in r.text and "0.00567" not in r.text                                   # the place is not echoed
    assert "0.01234" not in json.dumps(client.st.audit.query({}, 200)) and "0.00567" not in json.dumps(client.st.audit.query({}, 200))
    assert not any("0.01234" in rec.getMessage() or "0.00567" in rec.getMessage() for rec in caplog.records)
    for p in client.tmp.rglob("*"):
        if p.is_file() and p.stat().st_size < 50_000_000:
            assert b"0.01234" not in p.read_bytes(), p
    assert go(client, "POST", "/api/cellmap/phone", json=dict(place, lat=200)).json()["error"] == "cmap.phone.place"
    assert go(client, "POST", "/api/cellmap/phone", json=dict(place, id="nope")).status_code in (200, 404)
    big = go(client, "POST", "/api/cellmap/phone", content=b"{" + b'"x":"' + b"a" * 3000 + b'"}', headers={"Content-Type": "application/json"})
    assert big.status_code == 413 and big.headers["cache-control"] == "no-store"
    assert go(client, "POST", "/api/cellmap/phone", content=b"not json").status_code == 400
    assert go(client, "PUT", "/api/cellmap/phone", json={"on": False}).json()["phone"] is False
    assert go(client, "POST", "/api/cellmap/phone", json=place).status_code == 403


def test_only_the_phone_page_may_ask_for_the_place_of_the_device(client):
    page = client.get("/cellphone.html")
    assert page.status_code == 200 and "geolocation=(self)" in page.headers["permissions-policy"]
    for path in ("/", "/js/cellmap.js", "/api/health", "/js/cellphone.js"):
        pol = client.get(path).headers["permissions-policy"]
        assert "geolocation=()" in pol and "geolocation=(self)" not in pol, path
    html = (WEB / "cellphone.html").read_text()
    assert "<script src=\"js/cellphone.js\">" in html and "<script>" not in html
    js = (WEB / "js" / "cellphone.js").read_text()
    assert "getCurrentPosition" in js and "watchPosition" not in js and "localStorage.setItem" not in js and "sessionStorage" not in js
    assert "http://" not in js and "https://" not in js
    assert "geolocation" not in (WEB / "js" / "cellmap.js").read_text()                          # the map page itself never asks


def test_the_map_script_shows_a_note_for_missing_tiles_a_loading_text_and_a_sketch_fallback():
    js = (WEB / "js" / "cellmap.js").read_text()
    assert "cmap.loading" in js and "cmap.tiles_missing" in js and "mapSketch" in js and "cmap.sketch_lib" in js
    for lang in ("en", "de", "fr", "es", "it", "nl"):
        d = json.loads((ROOT / "lanloom" / "i18n" / (lang + ".json")).read_text())
        assert d["cmap.loading"].endswith("…") and d["cmap.tiles_missing"]
    assert json.loads((ROOT / "lanloom" / "i18n" / "en.json").read_text())["cmap.loading"] == "Map is loading …"
