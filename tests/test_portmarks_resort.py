"""Port marks never drop a known port silently (#51): when no usual spot at the cable end fits (narrow gap between two tiles of one
row, another label right at the end), the mark takes the nearest free spot and hangs on a thin leash back to the end. With room at
the end nothing changes. Runs the real placement of portmarks.js under Node (tests/js/portmarks_resort_test.js)."""
import os
import re

from _board_node import run_node

BOARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lanloom", "web", "board")


def _read(name):
    with open(os.path.join(BOARD, name), encoding="utf-8") as f:
        return f.read()


def test_room_at_the_end_keeps_the_mark_there_without_a_leash():
    w = run_node("portmarks_resort_test.js")["wide"]
    assert w["placed"] and w["short"] == "4" and w["spot"] == "edge" and w["leash"] is None
    assert not w["overForeignTile"] and not w["overOwnTile"]


def test_narrow_gap_between_two_tiles_still_shows_the_port_on_a_leash():
    out = run_node("portmarks_resort_test.js")
    for case in ("narrow", "narrowSelected"):          # at rest and with the switch selected (the report: selecting did not help)
        n = out[case]
        assert n["placed"], case
        assert n["short"] == "4" and n["spot"] == "leash", case
        assert n["leashFromEnd"] and n["leashToMark"], case            # the leash starts at the cable end and ends at the mark's edge
        assert not n["overForeignTile"] and not n["overOwnTile"], case  # the mark itself never lies over a tile
        assert n["dist"] <= 72 + 20, case                               # close to its end


def test_a_label_at_the_end_pushes_the_mark_aside_never_under_it():
    out = run_node("portmarks_resort_test.js")
    assert out["blocked"]["placed"] and out["blocked"]["spot"] == "leash"
    assert out["blockedClear"]


def test_last_resort_helper():
    p = run_node("portmarks_resort_test.js")["pure"]
    assert p["none"] is None                                           # everything taken: nothing (never over something)
    f = p["found"]
    assert f["r"]["y1"] <= 90 and f["leash"][:2] == [100, 100] and f["leash"][3] == 90
    assert p["radii"][-1] <= 72                                        # never far from the end


def test_leash_is_drawn_and_styled():
    js, css = _read("portmarks.js"), _read("portmarks.css")
    assert "lastResort(E," in js and "leash: pl.leash || null" in js
    assert re.search(r"\.ll-pm-leash\s*\{[^}]*stroke-width", css)
    assert ".ll-pm-leash.ll-pm-off" in css
