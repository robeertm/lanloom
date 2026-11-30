"""The cellular card (M2): signal memory, mast sketch, the routes behind them and the texts the browser needs.

Only invented values: the sample network's modem sits at an invented base station; the only position data that can ever exist is a bearing
(and a distance) an administrator typed in - coordinates are turned into those two numbers and forgotten."""
import json
import re
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lanloom import access, auth
from lanloom import config as config_mod
from lanloom.controlroom import cellbook, cellular
from lanloom.main import create_app

HDR = {"X-Lanloom": "1"}
ROOT = Path(__file__).resolve().parent.parent
NOW = 1_800_000_000.0


class FakeStore:
    def __init__(self):
        self.data = {}

    def get_setting(self, key, default=None):
        return self.data.get(key, default)

    def set_setting(self, key, value):
        self.data[key] = json.loads(json.dumps(value))
        return True


class FakeCore:
    def __init__(self):
        self.store = FakeStore()


def detail(enb=48151, sector=2, pci=312, band="B20"):
    return {"schema": "cellular/1", "cell": {"eci": enb * 256 + sector, "enb": enb, "sector": sector, "pci": pci, "band": band}, "changes": []}


def card(cid="m1", age=5.0, rsrp=-95.0, fresh="fresh"):
    return {"id": cid, "age_s": age, "fresh": fresh, "signal": {"rsrp": rsrp, "rsrq": -12.0, "sinr": 10.0}}


# ---------------------------------------------------------------------------------------------------- geometry and entries
def test_bearing_and_distance_of_two_points():
    b, d = cellbook.bearing_and_distance((10.0, 20.0), (11.0, 20.0))
    assert b == 0.0 and 110000 < d < 112000
    b, d = cellbook.bearing_and_distance((0.0, 0.0), (0.0, 1.0))
    assert b == 90.0 and 110000 < d < 112500
    assert cellbook.bearing_and_distance((10.0, 20.0), (9.0, 20.0))[0] == 180.0
    assert cellbook.bearing_and_distance((0.0, 0.0), (0.0, -1.0))[0] == 270.0


def test_an_entry_is_a_bearing_with_an_optional_distance():
    assert cellbook.parse_entry({"bearing": 62}) == {"bearing": 62.0, "distance_m": None}
    assert cellbook.parse_entry({"bearing": "360", "distance_m": 3200.4}) == {"bearing": 0.0, "distance_m": 3200}
    for bad in ({}, {"bearing": "north"}, {"bearing": -1}, {"bearing": 361}, {"bearing": float("nan")}, None, "x"):
        with pytest.raises(cellbook.MastError) as e:
            cellbook.parse_entry(bad)
        assert str(e.value) == "cell.err.bearing"
    for bad in (5, 400001, "far"):
        with pytest.raises(cellbook.MastError) as e:
            cellbook.parse_entry({"bearing": 10, "distance_m": bad})
        assert str(e.value) == "cell.err.distance"


def test_coordinates_become_bearing_and_distance_only():
    got = cellbook.parse_entry({"router": {"lat": 1.0, "lon": 2.0}, "mast": {"lat": 1.0, "lon": 2.02}})
    assert set(got) == {"bearing", "distance_m"} and got["bearing"] == 90.0 and 2000 < got["distance_m"] < 2300
    for bad in ({"router": {"lat": 1, "lon": 2}}, {"router": {"lat": 91, "lon": 2}, "mast": {"lat": 1, "lon": 2}},
                {"router": {"lat": 1, "lon": 2}, "mast": {"lat": 1, "lon": "x"}}, {"mast": {"lat": 1, "lon": 2}, "router": "here"}):
        with pytest.raises(cellbook.MastError) as e:
            cellbook.parse_entry(bad)
        assert str(e.value) == "cell.err.coords"
    with pytest.raises(cellbook.MastError) as e:
        cellbook.parse_entry({"router": {"lat": 1, "lon": 2}, "mast": {"lat": 1, "lon": 2}})
    assert str(e.value) == "cell.err.same_place"


def test_the_mast_key_is_the_base_station_or_the_physical_cell():
    assert cellbook.cell_key(detail()) == "enb:48151"
    assert cellbook.cell_key({"cell": {"eci": None, "enb": None, "pci": 77, "band": "B3"}}) == "pci:77:B3"
    assert cellbook.cell_key({"cell": {"enb": None, "pci": None}}) is None
    assert cellbook.key_of_change({"eci": 48152 * 256 + 1}) == "enb:48152"


# ---------------------------------------------------------------------------------------------------- the sketch store
def test_a_placed_mast_is_stored_as_bearing_and_distance_and_nothing_else():
    book = cellbook.CellBook(FakeCore())
    book.set_mast(detail(), {"router": {"lat": 1.234567, "lon": 2.345678}, "mast": {"lat": 1.25, "lon": 2.36}})
    raw = json.dumps(book.core.store.data)
    assert "1.234567" not in raw and "2.345678" not in raw and "1.25" not in raw and "2.36" not in raw
    assert set(book.masts()["enb:48151"]) == {"bearing", "distance_m", "enb", "pci", "band"}
    p = book.polar(detail())
    assert p["serving"] == "enb:48151" and p["placed"] is True and p["masts"][0]["serving"] is True
    other = book.polar(detail(enb=48152))
    assert other["placed"] is False and other["masts"][0]["serving"] is False


def test_a_modem_without_a_cell_cannot_be_placed_and_the_sketch_is_limited():
    book = cellbook.CellBook(FakeCore())
    with pytest.raises(cellbook.MastError) as e:
        book.set_mast({"cell": {}}, {"bearing": 10})
    assert str(e.value) == "cell.err.no_cell"
    for n in range(cellbook.MAX_MASTS):
        book.set_mast(detail(enb=1000 + n), {"bearing": n})
    with pytest.raises(cellbook.MastError) as e:
        book.set_mast(detail(enb=5000), {"bearing": 1})
    assert str(e.value) == "cell.err.too_many"
    book.set_mast(detail(enb=1000), {"bearing": 99})                      # changing one that exists is fine
    assert book.remove_mast("enb:1000") is True and book.remove_mast("enb:1000") is False


def test_without_an_entry_there_is_no_position():
    p = cellbook.CellBook(FakeCore()).polar(detail())
    assert p["masts"] == [] and p["placed"] is False and p["serving"] == "enb:48151"


# ---------------------------------------------------------------------------------------------------- the signal line
def test_the_line_collects_fresh_readings_with_a_minimum_gap_and_skips_stale_ones():
    book = cellbook.CellBook(FakeCore())
    for i in range(10):
        book.sample([card(age=0.0)], NOW + i * 5)                         # five-second ticks: one sample per gap only
    assert book.history("m1", NOW + 60)["n"] == 3
    book.sample([card("m2", fresh="stale", age=900.0)], NOW)
    book.sample([{"id": "m3", "age_s": 1.0, "fresh": "fresh", "signal": {}}], NOW)
    assert book.history("m2", NOW)["n"] == 0 and book.history("m3", NOW)["n"] == 0


def test_the_line_is_thinned_for_the_browser_and_keeps_the_newest_point():
    book = cellbook.CellBook(FakeCore())
    book.seed("m1", [(NOW - 3600 + i * 10, -90.0 - (i % 7), -10.0, 10.0) for i in range(360)])
    h = book.history("m1", NOW)
    assert h["n"] == 360 and len(h["points"]) == cellbook.MAX_POINTS
    assert h["points"][-1][0] == NOW - 3600 + 359 * 10 and h["points"][0][0] == NOW - 3600
    assert book.history("m1", NOW, window_s=600)["n"] == 60


def test_a_reading_older_than_the_window_is_not_in_the_answer():
    book = cellbook.CellBook(FakeCore())
    book.seed("m1", [(NOW - 7 * 3600, -90.0, -10.0, 10.0), (NOW - 60, -91.0, -10.0, 10.0)])
    assert book.history("m1", NOW)["n"] == 1


# ---------------------------------------------------------------------------------------------------- carriers get a grade
def test_every_carrier_of_the_card_carries_the_grade_of_its_worst_measure():
    c = {"cell": {"carriers": [{"band": "B1", "rsrp": -75.0, "rsrq": -8.0, "sinr": 25.0}, {"band": "B3", "rsrp": -108.0, "rsrq": -14.0, "sinr": 8.0},
                               {"band": "B7", "rsrp": None, "rsrq": None, "sinr": None}], "nr": {"band": "n78", "rsrp": -85.0, "rsrq": -9.0, "sinr": 15.0}}}
    cellular._grade_carriers(c)
    assert [x["grade"] for x in c["cell"]["carriers"]] == ["excellent", "poor", None] and c["cell"]["nr"]["grade"] == "good"


# ---------------------------------------------------------------------------------------------------- routes (the sample network)
@pytest.fixture(scope="module")
def client(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("cellcard")
    mp = pytest.MonkeyPatch()
    mp.setenv("LANLOOM_DATA", str(tmp))
    mp.setenv("LANLOOM_DEMO", "1")
    mp.setenv("LANLOOM_DEMO_SEED", "1")
    mp.setenv("LANLOOM_UPDATE_CHECK", "0")
    app = create_app(config_mod.load())
    with TestClient(app, base_url="http://lanloom.test") as c:
        st = app.state.ll
        c.st = st
        c.uids = {role: st.accounts.create("user-" + role, "a-long-test-password", role=role) for role in access.ROLES}
        deadline = time.time() + 30
        while time.time() < deadline:
            c.cookies.clear()
            c.cookies.set(auth.SESSION_COOKIE, st.sessions.create(c.uids["admin"], ip="127.0.0.1", agent="test"))
            cards = c.get("/api/cellular").json().get("cards") if c.get("/api/cellular").status_code == 200 else None
            if cards and cards[0].get("history", {}).get("n"):
                break
            time.sleep(0.3)
        c.cookies.clear()
        yield c
    mp.undo()


def call(c, method, path, body=None, role=None):
    c.cookies.clear()
    if role:
        c.cookies.set(auth.SESSION_COOKIE, c.st.sessions.create(c.uids[role], ip="127.0.0.1", agent="test"))
    try:
        return c.request(method, path, headers=HDR, json=body if body is not None else {})
    finally:
        c.cookies.clear()


def test_the_rights_table_has_the_new_routes():
    assert access.RULES[("GET", "/api/cellular")].role == "viewer"
    for key in (("PUT", "/api/cellular/mast"), ("DELETE", "/api/cellular/mast/{key}")):
        assert access.RULES[key].role == "admin" and access.RULES[key].audit == "cellular.mast"


def test_reads_need_a_sign_in_and_changes_need_an_administrator(client):
    assert call(client, "GET", "/api/cellular").status_code == 401
    assert call(client, "PUT", "/api/cellular/mast", {"id": "x", "bearing": 1}).status_code == 401
    for role in ("viewer", "operator"):
        assert call(client, "PUT", "/api/cellular/mast", {"id": "x", "bearing": 1}, role=role).status_code == 403
        assert call(client, "DELETE", "/api/cellular/mast/enb:1", role=role).status_code == 403


def test_the_card_has_history_carriers_with_grades_and_a_change_list(client):
    j = call(client, "GET", "/api/cellular", role="viewer").json()
    c = j["cards"][0]
    assert c["history"]["n"] > 100 and all(len(p) == 4 for p in c["history"]["points"])
    cell = c["cell"]
    assert [x["band"] for x in cell["carriers"]] == ["B20", "B1", "B3"] and all(x["grade"] for x in cell["carriers"]) and cell["nr"]["grade"]
    assert [x["kind"] for x in cell["changes"]] == ["tech", "carriers", "cell", "band"]
    assert c["device"]                                                   # the card is tied to the sample gateway on the map


def test_a_viewer_gets_no_cell_identity_no_position_and_no_sketch(client):
    for role in ("viewer", "operator"):
        r = call(client, "GET", "/api/cellular", role=role)
        c = r.json()["cards"][0]
        assert "polar" not in c and "admin" not in c
        assert all(k not in c["cell"] for k in ("eci", "enb", "tac", "pci", "earfcn", "sector"))
        assert all(set(ch) == {"t", "kind"} for ch in c["cell"]["changes"])
        assert all("pci" not in x and "earfcn" not in x for x in c["cell"]["carriers"])
        assert "48151" not in r.text and "bearing" not in r.text and "4F2A" not in r.text


def test_an_administrator_gets_the_sketch_the_sample_network_has(client):
    c = call(client, "GET", "/api/cellular", role="admin").json()["cards"][0]
    p = c["polar"]
    assert p["serving"] == "enb:48151" and p["placed"] is True
    assert {m["key"] for m in p["masts"]} == {"enb:48151", "enb:48152"} and [m["serving"] for m in p["masts"]].count(True) == 1


def test_the_device_filter_answers_only_the_cards_of_that_device(client):
    all_cards = call(client, "GET", "/api/cellular", role="viewer").json()["cards"]
    dev = all_cards[0]["device"]
    assert dev
    assert len(call(client, "GET", "/api/cellular?device=" + dev, role="viewer").json()["cards"]) == 1
    assert call(client, "GET", "/api/cellular?device=nothing-here", role="viewer").json()["cards"] == []


def test_placing_and_removing_a_mast_by_coordinates_stores_no_coordinates(client):
    cid = call(client, "GET", "/api/cellular", role="admin").json()["cards"][0]["id"]
    body = {"id": cid, "router": {"lat": 3.141592, "lon": 1.618033}, "mast": {"lat": 3.16, "lon": 1.618033}}
    r = call(client, "PUT", "/api/cellular/mast", body, role="admin")
    assert r.status_code == 200 and r.json()["bearing"] == 0.0 and 1900 < r.json()["distance_m"] < 2100
    assert "3.141592" not in json.dumps(client.st.store.get_setting("cellular_masts")) and "1.618033" not in json.dumps(client.st.store.get_setting("cellular_masts"))
    audit = json.dumps(client.st.audit.query({}, 50), default=str)
    assert "3.141592" not in audit and "1.618033" not in audit and "cellular.mast" in audit
    assert call(client, "PUT", "/api/cellular/mast", {"id": cid, "bearing": 62, "distance_m": 3200}, role="admin").status_code == 200   # back to the sample entry
    assert call(client, "PUT", "/api/cellular/mast", {"id": cid, "bearing": 999}, role="admin").json() == {"error": "cell.err.bearing"}
    assert call(client, "PUT", "/api/cellular/mast", {"id": "nope", "bearing": 1}, role="admin").status_code == 404
    assert call(client, "DELETE", "/api/cellular/mast/enb:99999", role="admin").status_code == 404
    assert call(client, "PUT", "/api/cellular/mast", {"id": cid, "bearing": 138, "distance_m": 5400}, role="admin").status_code == 200


def test_the_overview_pages_still_carry_the_history(client):
    w = call(client, "GET", "/api/wan", role="viewer").json()
    assert w["cellular"][0]["history"]["n"] > 100
    snap = call(client, "GET", "/api/controlroom", role="viewer").json()
    assert snap["wan"]["cellular"][0]["history"]["n"] > 100


# ---------------------------------------------------------------------------------------------------- texts
def strings(lang):
    return json.loads((ROOT / "lanloom" / "i18n" / ("%s.json" % lang)).read_text(encoding="utf-8"))


def used_keys():
    js = (ROOT / "lanloom" / "web" / "js" / "cellular.js").read_text(encoding="utf-8")
    keys = set(re.findall(r"""t\('(cell\.[a-z_.A-Z]+)'""", js)) | set(re.findall(r"""'(cell\.polar\.[a-z_.]+)'""", js))
    keys |= {"cell.compass." + d for d in "nesw"} | {"cell.role." + r for r in ("PCC", "SCC", "NR")}
    keys |= {"cell.kind." + k for k in ("cell", "band", "tech", "carriers", "state")}
    keys |= {"cell.state." + s for s in ("connected", "registered", "searching", "disconnected", "unknown")}
    for name in ("cellbook", "../web_controlroom"):
        src = (ROOT / "lanloom" / "controlroom" / (name + ".py")).read_text(encoding="utf-8")
        keys |= set(re.findall(r'"(cell\.err\.[a-z_]+)"', src))
    keys.add("audit.action.cellular.mast")
    return {k for k in keys if not k.endswith((".", "_"))}


@pytest.mark.parametrize("lang", ["en", "de", "es", "fr", "it", "nl"])
def test_every_text_of_the_card_exists_in_every_language(lang):
    texts = strings(lang)
    keys = used_keys()
    assert len(keys) > 60
    assert [k for k in sorted(keys) if not str(texts.get(k, "")).strip()] == []


def test_the_texts_keep_their_variables_in_every_language():
    en = strings("en")
    for lang in ("de", "es", "fr", "it", "nl"):
        texts = strings(lang)
        for k in used_keys():
            want = set(re.findall(r"\{(\w+)[,}]", en[k]))
            assert want == set(re.findall(r"\{(\w+)[,}]", texts[k])), (lang, k)
