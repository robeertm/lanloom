"""XM1: sectors of a mast, carriers on masts, the router in the wedge, the best mast and the phone calculation.

Everything here uses invented cells at an invented place (around 0/0, open water): pure functions of ``lanloom/controlroom/cellsector.py`` and
``cellbook.py``, plus the view of ``cellmap.CellMap`` on a tiny cell list. No server needed."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from lanloom.controlroom import cellbook, cellmap, cellsector as cs


def cell(enb, number, az, dist_m, samples=10, pci=None, rng=2500, base=(0.0, 0.0)):
    lat, lon = cellmap.destination(base[0], base[1], az, dist_m)
    return {"cell": enb * 256 + number, "lat": lat, "lon": lon, "range": rng, "samples": samples, "pci": pci}


def three_sectors(enb=1000, samples=10, bands=(0, 10), dist=400):
    return [cell(enb, k + 1 + b, az, dist, samples, 100 + k) for k, az in enumerate((20.0, 140.0, 260.0)) for b in bands]


# ------------------------------------------------------------------------------------------------------ wedges
def test_three_sectors_make_three_wedges_with_the_usual_opening():
    site = {"lat": 0.0, "lon": 0.0}
    w = cs.build_wedges(site, three_sectors())
    assert [x["id"] for x in w] == [1, 2, 3] and all(x["opening"] == 120.0 for x in w)
    assert [round(x["azimuth"]) for x in w] == [20, 140, 260]
    assert all(x["quality"] == "confirmed" for x in w)                          # two bands per sector, ten measurements each
    assert w[0]["numbers"] == [1, 11] and all(40 <= x["reach_m"] <= cs.REACH_MAX_M for x in w)


def test_few_measurements_or_a_single_cell_stay_estimated():
    site = {"lat": 0.0, "lon": 0.0}
    thin = cs.build_wedges(site, three_sectors(samples=2))
    assert {x["quality"] for x in thin} == {"estimated"}
    single = cs.build_wedges(site, [cell(5, 1, 90.0, 400, 50)])
    assert len(single) == 1 and single[0]["quality"] == "estimated" and single[0]["opening"] == 65.0       # one direction: the narrow default
    assert cs.build_wedges(site, [cell(5, 1, 0.0, 0.0)]) == []                                              # a cell on the mast says nothing about a direction


def test_directions_across_north_join_into_one_wedge():
    site = {"lat": 0.0, "lon": 0.0}
    w = cs.build_wedges(site, [cell(7, 1, 350.0, 400), cell(7, 11, 10.0, 400), cell(7, 2, 180.0, 400)])
    assert len(w) == 2
    north = next(x for x in w if x["id"] == 1)
    assert cs.angle_gap(north["azimuth"], 0.0) < 3.0 and sorted(north["numbers"]) == [1, 11]


def test_four_sectors_open_90_degrees():
    site = {"lat": 0.0, "lon": 0.0}
    w = cs.build_wedges(site, [cell(9, k + 1, az, 400) for k, az in enumerate((0.0, 90.0, 180.0, 270.0))])
    assert len(w) == 4 and {x["opening"] for x in w} == {90.0}


def test_a_hand_set_direction_wins_and_is_marked():
    site = {"lat": 0.0, "lon": 0.0}
    ov = {"sectors": {"2": {"azimuth": 200.0, "opening": 80.0}, "9": {"azimuth": 45.0}}}
    w = {x["id"]: x for x in cs.build_wedges(site, three_sectors(), ov)}
    assert w[2]["azimuth"] == 200.0 and w[2]["opening"] == 80.0 and w[2]["quality"] == "manual"
    assert w[1]["quality"] == "confirmed" and w[9]["quality"] == "manual" and w[9]["cells"] == []         # a sector only the administrator knows


def test_a_hand_set_mast_position_moves_the_wedges():
    site = {"lat": 0.0, "lon": 0.0}
    cells = three_sectors()
    moved = cs.build_wedges(site, cells, {"lat": 0.004, "lon": 0.0})            # the mast is 440 m north of where the cells' mean lies
    plain = cs.build_wedges(site, cells)
    assert moved[0]["azimuth"] != plain[0]["azimuth"]


def test_override_entries_are_checked_and_merged():
    assert cs.parse_override({"enb": "12", "lat": "1.5", "lon": "2.5"}) == {"enb": 12, "lat": 1.5, "lon": 2.5}
    assert cs.parse_override({"enb": 12, "sector": 3, "azimuth": 360.0, "opening": 70}) == {"enb": 12, "sector": 3, "azimuth": 0.0, "opening": 70.0}
    for bad in ({}, {"enb": "x", "lat": 1, "lon": 1}, {"enb": 1}, {"enb": 1, "lat": 91, "lon": 0}, {"enb": 1, "lat": 1}, {"enb": 1, "sector": 1, "azimuth": 361},
                {"enb": 1, "sector": 300, "azimuth": 10}, {"enb": 1, "sector": 1, "azimuth": 10, "opening": 5}, {"enb": -1, "lat": 1, "lon": 1}):
        with pytest.raises(cs.OverrideError):
            cs.parse_override(bad)
    book = cs.store_override({}, cs.parse_override({"enb": 4, "lat": 1.0, "lon": 2.0}))
    book = cs.store_override(book, cs.parse_override({"enb": 4, "sector": 2, "azimuth": 90}))
    assert book == {"enb:4": {"lat": 1.0, "lon": 2.0, "sectors": {"2": {"azimuth": 90.0}}}}
    book, changed = cs.drop_override(book, "enb:4", "position")
    assert changed and "lat" not in book["enb:4"]
    book, changed = cs.drop_override(book, "enb:4", "sector", 2)
    assert changed and book == {}
    assert cs.drop_override({}, "enb:4")[1] is False
    many = {"enb:%d" % i: {"lat": 1.0, "lon": 1.0} for i in range(cs.MAX_OVERRIDES)}
    with pytest.raises(cs.OverrideError):
        cs.store_override(many, {"enb": 9999, "lat": 1.0, "lon": 1.0})


@pytest.mark.parametrize("direction,state", [(140.0, "inside"), (140.0 + 59.0, "inside"), (140.0 + 65.0, "edge"), (140.0 + 74.0, "edge"), (140.0 + 90.0, "outside"), (320.0, "outside")])
def test_router_in_the_wedge_inside_edge_or_outside(direction, state):
    wedge = {"azimuth": 140.0, "opening": 120.0}
    assert cs.state_in_wedge(wedge, direction % 360.0)[0] == state


# ------------------------------------------------------------------------------------------------------ carriers on masts
def sites_for_matching():
    near = {"key": "enb:1000", "radio": "LTE", "enb": 1000, "lat": 0.0, "lon": 0.0}
    near["wedges"] = cs.build_wedges(near, three_sectors(1000))
    far_lat, far_lon = cellmap.destination(0.0, 0.0, 200.0, 3000)
    far = {"key": "enb:2000", "radio": "LTE", "enb": 2000, "lat": far_lat, "lon": far_lon}
    far["wedges"] = cs.build_wedges(far, [cell(2000, 1, 20.0, 400, 10, 777, base=(far_lat, far_lon)), cell(2000, 2, 140.0, 400, 10, 778, base=(far_lat, far_lon))])
    nr_lat, nr_lon = cellmap.destination(0.0, 0.0, 270.0, 2000)
    nr = {"key": "NR:site", "radio": "NR", "enb": None, "lat": nr_lat, "lon": nr_lon, "wedges": [], "members": [{"cell": 1, "pci": 55, "lat": nr_lat, "lon": nr_lon}]}
    return [near, far, nr]


def test_carrier_on_the_serving_mast_is_sure_when_one_sector_has_that_pci():
    m = cs.match_carrier({"band": "B3", "pci": 101}, sites_for_matching(), "enb:1000", (0.0, 0.0))
    assert (m["kind"], m["quality"], m["site"], m["sector"]) == ("same", "sure", "enb:1000", 2)


def test_carrier_on_another_mast_is_likely_and_gets_its_distance():
    m = cs.match_carrier({"band": "B3", "pci": 777}, sites_for_matching(), "enb:1000", (0.0, 0.0))
    assert (m["kind"], m["quality"], m["site"], m["sector"]) == ("other", "likely", "enb:2000", 1) and 2900 <= m["distance_m"] <= 3100


def test_a_high_band_does_not_reach_a_mast_that_far_away():
    far_site = sites_for_matching()
    m = cs.match_carrier({"band": "B3", "pci": 777}, far_site, "enb:1000", (0.0, 0.0))
    assert m["kind"] == "other"
    for s in far_site:
        if s["key"] == "enb:2000":
            s["lat"], s["lon"] = cellmap.destination(0.0, 0.0, 200.0, 9000)                  # nine kilometres: out of reach of band 3, in reach of band 20
    assert cs.match_carrier({"band": "B3", "pci": 777}, far_site, "enb:1000", (0.0, 0.0))["kind"] == "unknown"
    assert cs.match_carrier({"band": "B20", "pci": 777}, far_site, "enb:1000", (0.0, 0.0))["kind"] == "other"


def test_several_masts_with_the_same_pci_are_only_possible():
    sites = sites_for_matching()
    twin = json.loads(json.dumps(sites[1]))
    twin["key"], twin["enb"] = "enb:3000", 3000
    twin["lat"], twin["lon"] = cellmap.destination(0.0, 0.0, 90.0, 3500)
    sites.append(twin)
    m = cs.match_carrier({"band": "B3", "pci": 777}, sites, "enb:1000", (0.0, 0.0))
    assert m["kind"] == "other" and m["quality"] == "possible" and m["candidates"] == 2 and m["site"] == "enb:2000"      # the nearer one


def test_the_5g_anchor_is_looked_for_among_5g_cells_only():
    sites = sites_for_matching()
    assert cs.match_carrier({"band": "n78", "pci": 55}, sites, "enb:1000", (0.0, 0.0))["site"] == "NR:site"
    assert cs.match_carrier({"band": "n78", "pci": 101}, sites, "enb:1000", (0.0, 0.0))["kind"] == "unknown"       # a 4G PCI is no 5G anchor
    assert cs.match_carrier({"band": "B1", "pci": 55}, sites, "enb:1000", (0.0, 0.0))["kind"] == "unknown"
    assert cs.match_carrier({"band": "B1", "pci": None}, sites, "enb:1000", (0.0, 0.0))["kind"] == "unknown"


# ------------------------------------------------------------------------------------------------------ the phone calculation
def test_the_phone_gets_the_probable_sector_as_an_estimate_and_the_masts_around():
    sites = sites_for_matching()
    lat, lon = cellmap.destination(0.0, 0.0, 142.0, 900)                   # south-east of the near mast, in the wedge of sector 2
    out = cs.phone_check(sites, lat, lon, enb=1000, sector=2)
    assert out["estimate"] is True and out["likely"]["key"] == "enb:1000" and out["likely"]["sector"] == 2 and out["likely"]["basis"] == "wedge"
    assert out["masts"][0]["key"] == "enb:1000" and out["from_input"] == {"enb": 1000, "sector": 2, "known": True, "key": "enb:1000", "distance_m": out["masts"][0]["distance_m"]}
    away = cs.phone_check(sites, *cellmap.destination(0.0, 0.0, 80.0, 900))
    assert away["likely"]["basis"] in ("wedge", "nearest")
    assert cs.phone_check([], 1.0, 1.0)["likely"] is None
    unknown = cs.phone_check(sites, lat, lon, enb=424242)
    assert unknown["from_input"]["known"] is False


# ------------------------------------------------------------------------------------------------------ the view on a cell list
CSV = "radio,mcc,net,area,cell,unit,lon,lat,range,samples\n" + "\n".join(
    "LTE,1,1,5,%d,%d,%.6f,%.6f,2500,12" % (1000 * 256 + n, pci, lon, lat)
    for n, pci, (lat, lon) in ((1, 101, cellmap.destination(0.0, 0.0, 20.0, 400)), (11, 101, cellmap.destination(0.0, 0.0, 22.0, 420)),
                               (2, 102, cellmap.destination(0.0, 0.0, 140.0, 400)), (12, 102, cellmap.destination(0.0, 0.0, 138.0, 430)),
                               (3, 103, cellmap.destination(0.0, 0.0, 260.0, 400)), (13, 103, cellmap.destination(0.0, 0.0, 262.0, 380)))) + "\n"
DETAIL = {"operator": {"mcc": 1, "mnc": 1}, "cell": {"eci": 1000 * 256 + 2, "enb": 1000, "sector": 2, "pci": 102, "band": "B20"},
          "carriers": [{"role": "PCC", "band": "B20", "pci": 102}, {"role": "SCC", "band": "B3", "pci": 555}], "nr": None}


class Store:
    def __init__(self):
        self.d = {}

    def get_setting(self, k, default=None):
        return self.d.get(k, default)

    def set_setting(self, k, v):
        self.d[k] = v


def listed(tmp_path):
    m = cellmap.CellMap(SimpleNamespace(store=Store()), tmp_path / "cellmap")
    m.cells_dir.mkdir(parents=True)
    (m.cells_dir / "a.csv").write_text(CSV)
    m.import_files()
    return m


def test_the_view_estimates_sectors_and_says_where_the_router_stands(tmp_path):
    m = listed(tmp_path)
    plain = m.view(DETAIL, {}, "enb:1000")
    serving = next(s for s in plain["sites"] if s["serving"])
    assert [w["id"] for w in serving["wedges"]] == [1, 2, 3] and serving["pos_quality"] == "estimated"
    assert plain["serving"]["sector"] == 2 and plain["router_wedge"] is None           # no bearing entered: no statement about the router
    assert [c["kind"] for c in plain["carriers"]] == ["same", "unknown"] and plain["carriers"][0]["quality"] == "sure"
    inside = m.view(DETAIL, {"enb:1000": {"bearing": 320.0, "distance_m": 900}}, "enb:1000")           # the router lies 140 degrees from the mast: the centre line of sector 2
    assert inside["router_wedge"]["state"] == "inside" and inside["router_wedge"]["sector"] == 2
    outside = m.view(DETAIL, {"enb:1000": {"bearing": 90.0, "distance_m": 900}}, "enb:1000")
    assert outside["router_wedge"]["state"] == "outside"
    assert "members" not in serving and "cells" not in serving["wedges"][0] and serving["wedges"][0]["pcis"] == [101]


def test_a_cell_list_from_before_the_sectors_still_works(tmp_path):
    m = listed(tmp_path)
    import sqlite3
    con = sqlite3.connect(m.cells_db)
    con.executescript("ALTER TABLE cells RENAME TO old; CREATE TABLE cells(radio TEXT, mcc INTEGER, mnc INTEGER, area INTEGER, cell INTEGER, lat REAL, lon REAL, range INTEGER, samples INTEGER);"
                      "INSERT INTO cells SELECT radio, mcc, mnc, area, cell, lat, lon, range, samples FROM old; DROP TABLE old;")
    con.commit()
    con.close()
    v = m.view(DETAIL, {}, "enb:1000")
    assert v["found"] and next(s for s in v["sites"] if s["serving"])["wedges"] and [c["kind"] for c in v["carriers"]] == ["unknown", "unknown"]


def test_an_override_survives_a_new_import_and_is_marked_manual(tmp_path):
    m = listed(tmp_path)
    m.set_override({"enb": 1000, "sector": 2, "azimuth": 200})
    m.import_files()                                                                    # a new import never overwrites what was set by hand
    v = m.view(DETAIL, {}, "enb:1000")
    w = next(w for s in v["sites"] if s["serving"] for w in s["wedges"] if w["id"] == 2)
    assert w["azimuth"] == 200.0 and w["quality"] == "manual" and v["overrides"] == [{"enb": 1000, "position": False, "sectors": [2]}]
    m.set_override({"enb": 1000, "lat": 0.0005, "lon": 0.0})
    v = m.view(DETAIL, {}, "enb:1000")
    assert next(s for s in v["sites"] if s["serving"])["pos_quality"] == "manual" and v["serving"]["lat"] == 0.0005
    assert m.clear_override(1000, "all") and m.view(DETAIL, {}, "enb:1000")["overrides"] == []
    assert not m.clear_override(1000, "all")


def test_the_phone_is_off_by_default_and_answers_only_after_the_switch(tmp_path):
    m = listed(tmp_path)
    lat, lon = cellmap.destination(0.0, 0.0, 142.0, 900)
    body = {"lat": lat, "lon": lon, "eci": 1000 * 256 + 2}
    out, status = m.phone(DETAIL, body)
    assert status == 403 and out["error"] == "cmap.phone.off"
    m.set_phone_enabled(True)
    out, status = m.phone(DETAIL, body)
    assert status == 200 and out["estimate"] and out["likely"]["sector"] == 2 and out["from_input"]["known"] and "lat" not in json.dumps(out["masts"][0]["sectors"])
    assert m.phone(DETAIL, {"lat": 95.0, "lon": 0.0})[1] == 400 and m.phone(DETAIL, {"lat": "x", "lon": 0})[1] == 400
    assert m.phone(DETAIL, dict(body, eci=-1))[1] == 400 and m.phone(DETAIL, dict(body, radius_m="far"))[1] == 400
    assert m.phone({"operator": {}}, body)[0]["error"] == "cmap.phone.nocells"
    for p in m.dir.rglob("*"):                                                           # the place is nowhere on disk, not even inside the setting store
        if p.is_file() and p.suffix != ".sqlite":
            assert ("%.5f" % lat).encode() not in p.read_bytes()
    assert ("%.5f" % lat) not in json.dumps(m.core.store.d)


# ------------------------------------------------------------------------------------------------------ the best mast
def book_with(rows):
    b = cellbook.CellBook(SimpleNamespace(store=Store()))
    b.seed("c1", rows)
    return b


def run(key, start, minutes, sinr, ping=None, bps=None):
    return [(start + 30 * i, -95.0, -12.0, sinr, key, bps, ping) for i in range(int(minutes * 2))]


def test_the_best_mast_needs_half_an_hour_on_each_of_two_masts():
    now = 100000.0
    short = book_with(run("enb:1", now - 7200, 20, 5.0) + run("enb:2", now - 3000, 20, 12.0))
    s = short.mast_stats("c1", now)
    assert s["best"] is None and all(not m["enough"] for m in s["masts"]) and s["min_s"] == 1800
    one = book_with(run("enb:1", now - 7200, 40, 5.0) + run("enb:2", now - 3000, 20, 12.0)).mast_stats("c1", now)
    assert one["best"] is None                                                           # one mast alone is no comparison
    full = book_with(run("enb:1", now - 7200, 40, 5.0, ping=52.0) + run("enb:2", now - 4000, 40, 12.0, ping=38.0, bps=2_000_000)).mast_stats("c1", now)
    assert full["best"] == "enb:2"
    two = next(m for m in full["masts"] if m["key"] == "enb:2")
    assert two["enough"] and two["sinr"] == 12.0 and two["ping"] == 38.0 and two["bps"] == 2_000_000 and 2300 <= two["seconds"] <= 2500
    one_only = next(m for m in full["masts"] if m["key"] == "enb:1")
    assert one_only["bps"] is None                                                       # no traffic, no throughput figure


def test_a_hole_in_the_line_is_no_measuring_time_and_a_restart_starts_empty():
    now = 100000.0
    rows = [(now - 20000, -95.0, -12.0, 9.0, "enb:1", None, None), (now - 100, -95.0, -12.0, 9.0, "enb:1", None, None)]
    assert book_with(rows).mast_stats("c1", now)["masts"][0]["seconds"] <= 2 * cellbook.SLOT_MAX_S
    fresh = cellbook.CellBook(SimpleNamespace(store=Store()))
    assert fresh.mast_stats("c1", now) == {"masts": [], "best": None, "min_s": 1800}
    assert fresh.strips("c1", now)["runs"] == []


def test_samples_carry_the_mast_in_memory_only_and_the_plot_line_stays_as_it_was():
    b = cellbook.CellBook(SimpleNamespace(store=Store()))
    card = {"id": "c1", "fresh": "fresh", "age_s": 0.0, "active": True, "line": "L", "signal": {"rsrp": -90.0, "rsrq": -10.0, "sinr": 12.0},
            "cell": {"cell": {"enb": 77, "pci": 1, "band": "B20"}, "traffic": {"rx_bps": 100000, "tx_bps": 20000}}}
    b.sample([card], 1000.0, {"L": 31.0})
    assert b.mast_stats("c1", 1000.0)["masts"][0]["key"] == "enb:77" and b.mast_stats("c1", 1000.0)["masts"][0]["ping"] == 31.0
    assert b.history("c1", 1000.0)["points"][0][4:] == [] and len(b.history("c1", 1000.0)["points"][0]) == 4
    anon = dict(card, id="c2", cell={"cell": {"band": "B20"}, "traffic": {}})
    b.sample([anon], 1000.0)
    assert b.mast_stats("c2", 1000.0)["masts"] == []                                     # the public card has no cell identity: nothing to key a mast by


def test_strips_join_runs_and_name_the_masts_in_order_of_appearance():
    now = 100000.0
    st = book_with(run("enb:1", now - 3600, 10, 5.0) + run("enb:2", now - 3000, 10, 12.0) + run("enb:1", now - 2200, 5, 5.0)).strips("c1", now)
    assert st["masts"] == ["enb:1", "enb:2"] and [r[0] for r in st["runs"]] == [0, 1, 0]
