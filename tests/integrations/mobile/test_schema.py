"""The shared record ``cellular/1``: cleaning, derived fields, cell-change tracking, privacy and the control-room card."""
import json

import pytest

from lanloom.firewall import neutral
from lanloom.integrations._mobile import changes, schema

from crhelp import T0, FakeCore, gw_entry
from lanloom.controlroom import cellular


def rec(**kw):
    raw = {"state": "connected", "tech": "LTE", "operator": {"name": "example.net", "plmn": "00101"},
           "cell": {"eci": 0x00ABCD12, "tac": 4660, "pci": 101, "earfcn": 6300, "band": "20", "bw_dl_mhz": 10},
           "signal": {"rsrp": -96, "rsrq": -11, "sinr": 9, "rssi": -66, "cqi": 9},
           "carriers": [{"role": "PCC", "band": "B20", "pci": 101}, {"role": "SCC", "band": "3", "pci": 202}]}
    raw.update(kw)
    return schema.normalise(raw, "t", "0", "Modem")


def test_a_clean_record_has_every_key_and_derived_cell_numbers():
    r = rec()
    assert r["schema"] == "cellular/1" and r["id"].startswith("cm_") and len(r["id"]) == 19
    assert (r["cell"]["enb"], r["cell"]["sector"], r["cell"]["band"]) == (43981, 18, "B20")
    assert set(r) == {"schema", "id", "name", "state", "tech", "roaming", "operator", "cell", "signal", "carriers", "nr", "traffic", "device", "changes"}
    assert r["operator"] == {"name": "example.net", "mcc": "001", "mnc": "01", "plmn": "00101"}


@pytest.mark.parametrize("measure,value", [("rsrp", -200), ("rsrp", 5), ("rsrq", "x"), ("sinr", float("nan")), ("sinr", 99), ("rssi", True),
                                           ("rssi", None), ("cqi", 16), ("cqi", -1)])
def test_unreal_figures_become_unknown(measure, value):
    assert rec(signal={measure: value})["signal"][measure] is None


def test_figures_with_a_unit_are_numbers():
    assert rec(signal={"rsrp": "-95 dBm", "sinr": "9dB"})["signal"]["rsrp"] == -95.0


@pytest.mark.parametrize("value,expect", [("NR5G-NSA", "5G NSA"), ("LTE-A", "LTE"), ("UMTS", "3G"), ("nr5g-sa", "5G SA"), ("GSM", "2G"), ("", None), ("x", None)])
def test_technology_words(value, expect):
    assert schema.tech_of(value) == expect


@pytest.mark.parametrize("value,nr,expect", [("20", False, "B20"), ("B20", False, "B20"), ("band 3", False, "B3"), ("n78", False, "n78"),
                                              ("78", True, "n78"), ("ngran-78", False, "n78"), ("eutran-3", False, "B3"), ("LTE B3", False, None),
                                              ("", False, None), (True, False, None), ("999", False, None)])
def test_band_names(value, nr, expect):
    assert schema.band_of(value, nr) == expect


def test_eci_split_and_out_of_range():
    assert schema.split_eci(0x00ABCD12) == (43981, 18)
    assert schema.split_eci(0) == (None, None) and schema.split_eci(1 << 28) == (None, None) and schema.split_eci("x") == (None, None)


def test_a_device_that_tells_carriers_only_gives_the_first_one_as_the_link():
    r = schema.normalise({"carriers": [{"role": "PCC", "band": "B1", "rsrp": -90}]}, "t", "0")
    assert r["signal"]["rsrp"] == -90.0


def test_text_is_clipped_and_cleaned_and_lists_are_capped():
    r = schema.normalise({"operator": {"name": "o" * 200 + "\x00"}, "carriers": [{"role": "SCC", "band": "B1"}] * 50}, "t", "0", "n" * 200)
    assert len(r["operator"]["name"]) == 48 and len(r["name"]) == 64 and len(r["carriers"]) == schema.MAX_CARRIERS


def test_unknown_input_yields_an_unknown_record_not_an_error():
    for junk in (None, {}, [], "x", {"cell": "x", "signal": 5, "carriers": [None, 3, {"band": "zz"}], "nr": 7}):
        r = schema.normalise(junk, "t", "0")
        assert r["state"] == "unknown" and r["carriers"] == [] and r["nr"] is None


def test_the_id_is_opaque_and_stable():
    assert rec()["id"] == rec()["id"] and schema.opaque_id("a", "0") != schema.opaque_id("a", "1")
    assert "0" not in rec()["id"][:3]


# ---------------------------------------------------------------------------- tracking
def test_cell_and_band_changes_are_logged_with_a_gap_guard():
    tr = changes.Tracker()
    a = tr.feed(rec(), 1000.0)
    assert a["changes"] == []
    b = tr.feed(rec(cell={"eci": 0x00ABCD13, "band": "3", "pci": 102}), 1100.0)
    kinds = [c["kind"] for c in b["changes"]]
    assert "cell" in kinds and "band" in kinds
    cell = next(c for c in b["changes"] if c["kind"] == "cell")
    assert cell["from"]["eci"] == 0x00ABCD12 and cell["to"]["sector"] == 0x13
    n = len(b["changes"])
    tr.feed(rec(cell={"eci": 0x00ABCD14, "band": "3"}), 1101.0)               # flapping inside 10 s: not logged again
    assert len(tr.feed(rec(cell={"eci": 0x00ABCD14, "band": "3"}), 1102.0)["changes"]) == n


def test_the_state_is_logged_and_a_gap_without_figures_is_no_cell_change():
    tr = changes.Tracker()
    tr.feed(rec(), 1000.0)
    down = tr.feed(rec(state="searching", cell={}, signal={}, carriers=[], tech=None), 1100.0)
    assert [c["kind"] for c in down["changes"]] == ["state"]
    back = tr.feed(rec(), 1200.0)                                              # the same cell comes back: only the state
    assert [c["kind"] for c in back["changes"]] == ["state", "state"]


def test_the_log_is_capped_and_per_modem():
    tr = changes.Tracker()
    for i in range(120):
        tr.feed(rec(cell={"eci": 0x00ABCD00 + i % 2 + 1, "band": "20"}), 1000.0 + 20 * i)
    assert len(tr.feed(rec(), 5000.0)["changes"]) <= schema.MAX_CHANGES
    other = schema.normalise({"state": "connected"}, "t", "1")
    assert tr.feed(other, 5000.0)["changes"] == []


# ---------------------------------------------------------------------------- privacy and the card
def test_public_record_has_no_place_revealing_figures():
    r = rec()
    r = changes.Tracker().feed(r, 1.0)
    r["changes"].append({"t": 2.0, "kind": "cell", "from": {"eci": 5}, "to": {"eci": 6, "pci": 7}})
    text = json.dumps(schema.public(r, False))
    for secret in ("11259154", "43981", "4660", "6300", '"pci": 101', '"eci"', '"tac"', "earfcn\": 6"):
        assert secret not in text, secret
    assert json.dumps(schema.public(r, True)) == json.dumps(r)


def test_neutral_state_is_valid_and_card_shows_the_record():
    r = changes.Tracker().feed(rec(), 1.0)
    st = schema.to_neutral([r], "Model", "1.0")
    neutral.validate(st)
    core = FakeCore()
    core.configs = [gw_entry(None, 30, **{"cellular": st["cellular"]})]
    plain = cellular.cards(core, T0, admin=False)[0]
    assert plain["tech"] == "LTE" and plain["bands"] and plain["cell"]["cell"]["band"] == "B20" and plain["active"] is True
    text = json.dumps(plain)
    for secret in ("11259154", "43981", "4660"):
        assert secret not in text
    adm = cellular.cards(core, T0, admin=True)[0]
    assert adm["cell"]["cell"]["enb"] == 43981 and adm["admin"]["cell_id"] == "11259154"
