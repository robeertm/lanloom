"""The line itself in the control room (lanloom/controlroom/inet.py): the ring of readings, levels, dip and drop against the line's own
past, resyncs, the night items. A fixed clock throughout; the gateway's reading is a plain dict as the family's translation module builds it."""
import pytest

from crhelp import T0, FakeCore, gw_entry
from lanloom.controlroom import inet as inet_mod
from lanloom.controlroom.inet import InternetBook, SLOT_S
from lanloom.controlroom.room import ControlRoom


def dsl(snr=7.0, rate=108000, resyncs=3, state="Up", snr_up=6.5):
    return {"access": "dsl", "link": {"access": "dsl", "sync_down_bps": rate * 1000, "tariff_down_bps": 100_000_000, "tariff_up_bps": 40_000_000},
            "dsl": {"state": state, "modulation": "VDSL", "profile": "35b", "rate_down_kbit": rate, "rate_up_kbit": 38000, "snr_down_db": snr,
                    "snr_up_db": snr_up, "atten_down_db": 13.4, "atten_up_db": 10.5, "crc": 17, "fec": 5000, "resyncs": resyncs},
            "fiber": None, "flow": {"down_bps": 8_000_000, "up_bps": 1_000_000, "max_down_bps": 108_000_000, "source": "monitor", "prio": None},
            "ipv6": {"status": "Connected", "uptime_s": 100}}


def fiber(level=-19.5, resyncs=0):
    return {"access": "fiber", "link": {"access": "fiber"}, "dsl": None, "flow": None,
            "fiber": {"mode": "AON", "level_dbm": level, "level_low_dbm": -28.0, "level_high_dbm": -8.0, "tx_dbm": 2.0, "resyncs": resyncs, "errors_rx": 4}}


def entry(inet, t, age=0):
    """A configuration entry whose reading was taken at ``t`` (the history is fed reading by reading, each fresh when it was booked)."""
    e = gw_entry(age=age, internet=inet)
    e["t"] = t
    return e


def make():
    core = FakeCore()
    return core, InternetBook(core, clock=lambda: T0)


def feed(core, book, inet, t):
    core.configs = [entry(inet, t)]
    return book.sample(T0)


def history(core, book, n, snr=7.0, rate=108000, resyncs=3, start=None):
    """n readings five minutes apart, the last one n slots before T0 + (n-1) ... ending at T0 - 10 min."""
    start = start if start is not None else T0 - (n + 1) * SLOT_S
    for i in range(n):
        feed(core, book, dsl(snr=snr, rate=rate, resyncs=resyncs), start + i * SLOT_S)


# ---------------------------------------------------------------------------------------------------- the ring
def test_a_reading_is_booked_once_and_a_gateway_without_a_line_gives_no_card():
    core, book = make()
    assert book.view(T0) is None and book.sample(T0) is False
    assert feed(core, book, dsl(), T0 - 60) is True
    assert feed(core, book, dsl(), T0 - 60) is False, "the same reading is not booked twice"
    assert feed(core, book, dsl(), T0 - 60 + SLOT_S) is True
    assert len(book.rows(T0 - 86400, T0 + SLOT_S)) == 2


def test_the_ring_keeps_seven_days():
    core, book = make()
    feed(core, book, dsl(), T0 - 8 * 86400)
    feed(core, book, dsl(), T0 - 60)
    assert [r["slot"] for r in book.rows(T0 - 10 * 86400, T0)] == [int((T0 - 60) // SLOT_S)]


def test_a_stale_reading_does_not_feed_the_ring_but_is_still_shown_dimmed():
    core, book = make()
    core.configs = [entry(dsl(), T0 - 3000, age=3000)]
    assert book.sample(T0) is False, "older than twenty minutes: not a fresh reading"
    v = book.view(T0)
    assert v["fresh"] == "stale" and v["level"] == "unknown"


def test_nothing_identifying_is_in_the_ring_or_the_view():
    core, book = make()
    feed(core, book, dsl(), T0 - 60)
    text = repr([dict(r) for r in core.store.query("SELECT * FROM inet_ring")]) + repr(book.view(T0))
    assert "203.0.113" not in text and "serial" not in text.lower()


# ---------------------------------------------------------------------------------------------------- levels
@pytest.mark.parametrize("snr,level", [(9.0, "ok"), (6.0, "ok"), (5.9, "warn"), (3.0, "warn"), (2.9, "danger")])
def test_the_noise_margin_has_a_level(snr, level):
    core, book = make()
    feed(core, book, dsl(snr=snr, snr_up=9.0), T0 - 60)
    v = book.view(T0)
    row = next(x for x in v["values"] if x["id"] == "snr_down")
    assert row["level"] == level
    assert [c["key"] for c in v["checks"]] == ([] if level == "ok" else ["cr.inet.snr_low"])


def test_a_dip_of_the_margin_is_seen_against_the_lines_own_median():
    core, book = make()
    history(core, book, 40, snr=12.0)
    feed(core, book, dsl(snr=8.5, snr_up=9.0), T0 - 60)                  # still above the limit of 6 dB, but 3.5 dB below its usual
    checks = book.view(T0)["checks"]
    assert [(c["key"], c["level"]) for c in checks] == [("cr.inet.snr_dip", "warn")]
    assert checks[0]["vars"] == {"drop": 3.5, "now": 8.5}


def test_a_dip_needs_enough_history_and_a_big_enough_fall():
    core, book = make()
    history(core, book, 5, snr=14.0)
    feed(core, book, dsl(snr=8.0, snr_up=9.0), T0 - 60)
    assert book.view(T0)["checks"] == [], "five readings are no baseline"
    core2, book2 = make()
    history(core2, book2, 40, snr=12.0)
    feed(core2, book2, dsl(snr=9.5, snr_up=9.0), T0 - 60)
    assert book2.view(T0)["checks"] == [], "2.5 dB is within what a line does"
    core3, book3 = make()
    history(core3, book3, 40, snr=15.0)
    feed(core3, book3, dsl(snr=8.5, snr_up=9.0), T0 - 60)
    assert [c["level"] for c in book3.view(T0)["checks"]] == ["danger"]


def test_a_drop_of_the_line_rate_is_seen_against_its_best():
    core, book = make()
    history(core, book, 40, rate=108000)
    feed(core, book, dsl(rate=80000, snr_up=9.0), T0 - 60)
    assert [(c["key"], c["level"], c["vars"]["pct"]) for c in book.view(T0)["checks"]] == [("cr.inet.rate_drop", "warn", 26)]
    core2, book2 = make()
    history(core2, book2, 40, rate=108000)
    feed(core2, book2, dsl(rate=50000, snr_up=9.0), T0 - 60)
    assert [c["level"] for c in book2.view(T0)["checks"]] == ["danger"]
    core3, book3 = make()
    history(core3, book3, 40, rate=108000)
    feed(core3, book3, dsl(rate=100000, snr_up=9.0), T0 - 60)
    assert book3.view(T0)["checks"] == [], "7 % is within what a line does"


def test_resyncs_in_24_hours_are_counted_from_the_counter_and_a_restart_counts_once():
    core, book = make()
    for i, c in enumerate([3, 3, 4, 4, 6, 1, 1]):          # +1, +2, then the box restarted (1 < 6), then quiet
        feed(core, book, dsl(resyncs=c), T0 - 3600 + i * SLOT_S)
    assert book.resyncs_in(book.rows(T0 - 86400, T0)) == 1 + 2 + 1
    v = book.view(T0)
    assert next(x for x in v["values"] if x["id"] == "resyncs_24h")["value"] == 4
    assert [(c["key"], c["level"]) for c in v["checks"] if c["key"] == "cr.inet.resyncs"] == [("cr.inet.resyncs", "warn")]


@pytest.mark.parametrize("n,level", [(0, "ok"), (1, "ok"), (2, "warn"), (5, "warn"), (6, "danger")])
def test_the_resync_level(n, level):
    assert inet_mod.resync_level(n) == level


@pytest.mark.parametrize("level,expect", [(-19.5, "ok"), (-26.5, "warn"), (-28.5, "danger"), (-9.0, "warn"), (-7.0, "danger")])
def test_an_optical_level_near_a_threshold_has_a_level(level, expect):
    core, book = make()
    feed(core, book, fiber(level), T0 - 60)
    v = book.view(T0)
    row = next(x for x in v["values"] if x["id"] == "level")
    assert row["level"] == expect and row["low"] == -28.0 and row["high"] == -8.0
    assert [c["key"] for c in v["checks"]] == ([] if expect == "ok" else ["cr.inet.fiber_low" if level < -18 else "cr.inet.fiber_high"])


def test_a_cable_line_shows_its_kind_and_no_levels():
    core, book = make()
    feed(core, book, {"access": "cable", "link": {"access": "cable"}, "flow": None}, T0 - 60)
    v = book.view(T0)
    assert v["access"] == "cable" and v["values"] == [] and v["checks"] == [] and v["plot"] is None and v["level"] == "ok"


def test_the_plot_holds_the_last_24_hours_in_five_minute_steps():
    core, book = make()
    history(core, book, 300)                                    # 25 hours of readings
    v = book.view(T0)
    p = v["plot"]
    assert p["step_s"] == 300 and 280 <= len(p["rx"]) <= 290 and len(p["rx"]) == len(p["tx"]) == len(p["slots"])
    assert p["rx"][-1] == 8_000_000 and p["hours"] == 24


# ---------------------------------------------------------------------------------------------------- the night
def test_a_quiet_night_has_nothing_to_report():
    core, book = make()
    history(core, book, 400, start=T0 - 400 * SLOT_S)
    assert book.night(T0 - 8 * 3600, T0) == []


def test_the_night_names_resyncs_a_dip_and_a_drop():
    core, book = make()
    since = T0 - 8 * 3600
    for i in range(60):                                          # before the window: steady
        feed(core, book, dsl(snr=8.0, rate=108000, resyncs=3), since - (60 - i) * SLOT_S)
    for i in range(20):                                          # inside: two resyncs, a dip to 4.0, a drop to 60 Mbit/s
        bad = 8 <= i <= 12
        feed(core, book, dsl(snr=4.0 if bad else 8.0, rate=60000 if bad else 108000, resyncs=3 + (1 if i >= 8 else 0) + (1 if i >= 12 else 0)),
             since + i * SLOT_S)
    got = {e["kind"]: e for e in book.night(since, T0)}
    assert got["resyncs"]["n"] == 2 and got["resyncs"]["point"] is True and got["resyncs"]["level"] == "warn"
    assert got["snr_dip"]["drop"] == 4.0 and got["snr_dip"]["low"] == 4.0 and got["snr_dip"]["level"] == "warn"
    assert got["rate_drop"]["pct"] == 44 and got["rate_drop"]["level"] == "danger"


def test_a_single_resync_is_a_note_not_a_point():
    core, book = make()
    since = T0 - 8 * 3600
    feed(core, book, dsl(resyncs=3), since - 600)
    feed(core, book, dsl(resyncs=4), since + 600)
    ev = book.night(since, T0)
    assert [(e["kind"], e["level"], e["point"]) for e in ev] == [("resyncs", "info", False)]


def test_the_night_section_carries_the_items_with_their_texts(tmp_path):
    from lanloom.controlroom import report as cr_report
    core, book = make()
    since = T0 - 8 * 3600
    feed(core, book, dsl(resyncs=3), since - 600)
    for i in range(3):
        feed(core, book, dsl(resyncs=3 + i + 1), since + 600 + i * SLOT_S)
    core.controlroom = ControlRoom(core, clock=lambda: T0)
    core.controlroom.inet = book
    ctx = type("Ctx", (), {"core": core, "since": since, "until": T0})()
    assert cr_report._available(ctx) is True
    sec = cr_report._build(ctx)
    keys = [i["key"] for i in sec["items"]]
    assert "cr.report.inet_resyncs" in keys
    assert [i for i in sec["items"] if i["key"] == "cr.report.inet_resyncs"][0]["vars"] == {"n": 3}


# ---------------------------------------------------------------------------------------------------- in the page
def test_the_page_carries_the_line_and_its_checks_in_the_internet_block():
    core, book = make()
    history(core, book, 40, snr=8.0)
    feed(core, book, dsl(snr=2.5, snr_up=9.0), T0 - 60)
    core.configs = [dict(entry(dsl(snr=2.5, snr_up=9.0), T0 - 60, age=60), state={"wans": [{"id": "w1", "name": "Internet", "kind": "cable", "role": "primary", "up": True}],
                                                                       "internet": dsl(snr=2.5, snr_up=9.0)})]
    room = ControlRoom(core, clock=lambda: T0)
    room.inet = book
    snap = room.snapshot(T0)
    assert snap["inet"]["access"] == "dsl"
    wan = next(b for b in snap["blocks"] if b["id"] == "wan")
    assert "cr.inet.snr_low" in [ln["key"] for ln in wan["lines"]]
    assert "wan:cr.inet.snr_low" in [p["id"] for p in snap["points"]]
