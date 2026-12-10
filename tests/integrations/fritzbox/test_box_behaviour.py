"""What a real home router does under rights, load and time, replayed by the local fake: the right missing action by action
(UPnP 606 and HTTP 403), the 503 brake under load with and without a ``Retry-After`` header, slow answers of 2 to 5 seconds,
a session that ends (the list path of the box expires, the box restarts and forgets its nonces) - and what the reader sends
meanwhile: requests per minute, sign-ins per hour, how long it stays quiet. The error texts that follow carry the clicks."""
import asyncio
import json
import os
import time

import pytest

from lanloom.integrations.fritzbox import read
from lanloom.sources._common import SourceError

from . import fixtures as fx
from .fake_box import FakeBox
from .test_reader import HOSTS, calls, reader

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
LANGS = ("de", "en", "es", "fr", "it", "nl")


@pytest.fixture(autouse=True)
def fresh_ledger():
    read._reset_for_tests()
    yield
    read._reset_for_tests()


@pytest.fixture()
def box():
    srv = FakeBox()
    yield srv
    srv.stop()


@pytest.fixture()
def clock(monkeypatch):
    now = [time.time()]
    monkeypatch.setattr(read.time, "time", lambda: now[0])
    return now


def _all_actions(srv):
    """Every (control path, action) one full reading calls."""
    reader(srv).collect()
    return sorted({(p, a) for _, p, a in calls(srv)})


# ---------------------------------------------------------------------------- rights, action by action
def test_the_right_missing_for_any_single_action_costs_only_that_part(box):
    actions = _all_actions(box)
    assert len(actions) >= 8
    must = {(HOSTS[0], "X_AVM-DE_GetHostListPath")}
    baseline = len(box.requests)
    for fault in (606, 403):
        for key in actions:
            read._reset_for_tests()
            box.requests.clear()
            box.faults.clear()
            box.faults[key] = fault
            r = reader(box)
            if key in must:
                with pytest.raises(SourceError) as e:
                    r.collect()
                assert e.value.key == "source.family.forbidden", key
            else:
                raw = r.collect()
                assert raw["hosts"], key                      # the host list always shows
            assert len(box.requests) <= baseline + 2, (key, "one refused action must not make the reader ask more")
            assert box.bad_attempts == 0, key
            assert read._LEDGER.get(r._lkey, ([], 0.0))[1] == 0.0, "a missing right is not a refused sign-in"
            assert read._BRAKE.get(r._lkey, [0, 0.0])[1] == 0.0


def test_a_refused_action_is_not_asked_again_in_the_light_polls(box):
    for key in _all_actions(box):
        if key != (HOSTS[0], "X_AVM-DE_GetHostListPath"):
            box.faults[key] = 606
    read._reset_for_tests()
    r = reader(box)
    r.collect()
    box.requests.clear()
    for _ in range(5):
        r.collect(light=True)
    assert {a for _, _, a in calls(box)} <= {"X_AVM-DE_GetHostListPath", "X_AVM-DE_GetMeshListPath"}


# ---------------------------------------------------------------------------- 503 under load
def test_a_retry_after_of_the_box_is_followed_when_it_is_longer_than_the_step(box, clock):
    box.retry_after = 600
    box.busy_next = 1
    r = reader(box)
    with pytest.raises(SourceError) as e:
        r.collect(light=True)
    assert e.value.key == "source.family.busy"
    assert read._BRAKE[r._lkey][1] - clock[0] == 600.0
    clock[0] += 599
    sent = len(box.requests)
    with pytest.raises(SourceError):
        r.collect(light=True)
    assert len(box.requests) == sent, "inside the asked time not one request"
    clock[0] += 2
    assert r.collect(light=True)["hosts"]


@pytest.mark.parametrize("value,wait", [("5", 60.0), ("0", 60.0), ("-3", 60.0), ("soon", 60.0),
                                         ("Wed, 21 Oct 2026 07:28:00 GMT", 60.0), ("999999", read.RETRY_AFTER_MAX_S)])
def test_a_short_or_unusable_retry_after_never_shortens_the_step_and_never_runs_away(box, clock, value, wait):
    box.retry_after = value
    box.busy_next = 1
    r = reader(box)
    with pytest.raises(SourceError):
        r.collect(light=True)
    assert read._BRAKE[r._lkey][1] - clock[0] == wait


def test_a_box_that_stays_busy_is_asked_three_times_in_ten_minutes(box, clock):
    box.busy_next = 10 ** 6
    r = reader(box)
    for _ in range(10):                                           # the poller wants to read every minute
        try:
            r.collect(light=True)
        except SourceError as e:
            assert e.key == "source.family.busy"
        clock[0] += 60
    asked = [x for x in box.requests if x["auth"] == "Digest"]
    assert len(asked) == 3, "1 min, then 5 min, then 15 min of quiet: three tries in ten minutes"
    assert box.bad_attempts == 0


def test_the_box_busy_for_a_moment_is_read_again_and_the_pause_starts_over(box, clock):
    box.busy_next = 1
    r = reader(box)
    with pytest.raises(SourceError):
        r.collect(light=True)
    clock[0] += 61
    assert r.collect(light=True)["hosts"]
    assert read._BRAKE[r._lkey][0] == 0


# ---------------------------------------------------------------------------- slow answers
def test_answers_of_two_to_five_seconds_are_waited_for_and_nothing_is_paused(box):
    box.delay[(HOSTS[0], "X_AVM-DE_GetHostListPath")] = 2.0
    box.delay[(read.DEVICEINFO[0], "GetInfo")] = 5.0
    r = reader(box)
    t0 = time.monotonic()
    raw = r.collect()
    took = time.monotonic() - t0
    assert 7.0 <= took < 20.0
    assert raw["hosts"] and raw["info"] and r.denied_areas == ()
    assert read._LEDGER.get(r._lkey, ([], 0.0))[1] == 0.0 and read._BRAKE.get(r._lkey, [0, 0.0])[1] == 0.0


def test_a_box_slower_than_the_time_limit_is_a_reason_key_not_a_refused_sign_in(box):
    box.delay[(HOSTS[0], "X_AVM-DE_GetHostListPath")] = 2.4
    r = reader(box, timeout=1.0)
    with pytest.raises(SourceError) as e:
        r.collect()
    assert e.value.key in ("source.family.unreachable", "source.family.timeout")
    assert read._LEDGER.get(r._lkey, ([], 0.0))[1] == 0.0, "a slow box does not pause the sign-in"
    assert box.bad_attempts == 0


# ---------------------------------------------------------------------------- the session ends
def test_a_list_path_of_the_box_that_ran_out_is_one_failed_poll_and_the_next_one_works(box):
    r = reader(box)
    assert r.collect(light=True)["hosts"]
    box.sid_expired = True                                        # the box forgets the session behind the path it handed out
    with pytest.raises(SourceError) as e:
        r.collect(light=True)
    assert e.value.key == "source.family.protocol"
    box.sid_expired = False
    assert r.collect(light=True)["hosts"], "the path is asked for again on every poll"
    assert box.bad_attempts == 0
    assert read._LEDGER.get(r._lkey, ([], 0.0))[1] == 0.0


def test_a_box_that_restarts_and_forgets_its_nonces_is_answered_without_a_refusal(box):
    r = reader(box)
    r.collect()
    for _ in range(3):
        box.nonces.clear()                                        # a restart: every nonce of before is gone
        assert r.collect(light=True)["hosts"]
    assert read._LEDGER.get(r._lkey, ([], 0.0))[1] == 0.0, "a new challenge is not a refused sign-in"


# ---------------------------------------------------------------------------- what the reader sends
def test_requests_per_minute_over_an_hour_stay_low_and_sign_ins_stay_under_the_cap(box, clock):
    r = reader(box)
    per_minute = []
    for minute in range(60):
        box.requests.clear()
        r.collect(light=minute % 5 != 0)                          # the poller: light every minute, a full poll every 5th
        per_minute.append(len(box.requests))
        clock[0] += 60
    assert max(per_minute) <= 60, per_minute
    assert sum(per_minute) / 60.0 <= 12.0, "on average a few requests a minute"
    assert r._t.challenges <= read.LOGINS_PER_HOUR // 2, "the nonce is reused: far below the hourly cap of fresh sign-ins"
    assert read._LEDGER[r._lkey][1] == 0.0


def test_the_light_poll_is_cheap(box):
    r = reader(box)
    r.collect()
    full = len(box.requests)
    box.requests.clear()
    r.collect(light=True)
    assert len(box.requests) <= 6 < full


# ---------------------------------------------------------------------------- the texts that follow
def _lang(code):
    with open(os.path.join(ROOT, "lanloom", "i18n", code + ".json"), encoding="utf-8") as fh:
        return json.load(fh)


@pytest.mark.parametrize("tail", ["busy", "forbidden", "paused", "auth_failed"])
def test_each_reason_gets_a_fix_text_with_the_clicks_in_every_language(tail):
    for code in LANGS:
        text = _lang(code).get("setup.fix.tr064." + tail)
        assert text, (code, tail)
        assert "›" in text or tail in ("busy", "paused"), (code, tail, "the clicks in the box")
    en = _lang("en")["setup.fix.tr064." + tail]
    assert len(en) > 60


def test_the_busy_text_says_what_lanloom_does_and_what_to_look_at():
    for code in LANGS:
        text = _lang(code)["setup.fix.tr064.busy"]
        assert "15" in text and "›" in text, code
