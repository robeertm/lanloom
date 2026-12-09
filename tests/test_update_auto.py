"""Automatic update at night (off until an administrator switches it on).

The app decides and writes the very same request.json as a click, so the sidecar runs its whole checked run (signature,
self-test, trial start, backup, swap, health, way back). These tests pin the decision: the window, the off default, and every
reason to stand back (hold, search off, preview channel, a run that is going, a recent failure, a young release, a version
that was rolled back, one try per version and night), plus the audit entries and the settings switch."""
import datetime
import json
import os
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from lanloom import __version__
from lanloom import config as config_mod
from lanloom import updates as U


class MemStore:
    def __init__(self):
        self.settings = {}

    def get_setting(self, key, default=None):
        return self.settings.get(key, default)

    def set_setting(self, key, value):
        self.settings[key] = value


class Audit:
    def __init__(self):
        self.rows = []

    def record(self, action, actor=None, **kw):
        self.rows.append((action, kw))


def bump(v, minor=0, patch=0):
    a, b, c = (int(x) for x in v.split("."))
    return "%d.%d.%d" % (a, b + minor, c + patch)


CUR = __version__
NEXT = bump(CUR, minor=1)
NEXT2 = bump(CUR, minor=2)
DAY = 86400


@pytest.fixture(autouse=True)
def berlin(monkeypatch):
    """The window is local time of the server: pin the zone so the tests do not depend on the machine."""
    monkeypatch.setenv("TZ", "Europe/Berlin")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def at(day, hour, minute=0):
    return datetime.datetime(2026, 12, day, hour, minute).timestamp()


def iso(ts):
    return datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


NIGHT = at(10, 3, 0)        # inside 02:00-05:00


def make(tmp_path, *, on=True, version=NEXT, age=3 * DAY, now=NIGHT, sidecar=True, **cfg_over):
    cfg = SimpleNamespace(data_dir=tmp_path, update_check=True, demo=False, release_feed="https://feed.example/r", image_repo="img",
                          addon=False)
    for k, v in cfg_over.items():
        setattr(cfg, k, v)
    up = U.Updates(cfg, MemStore())
    up.audit = Audit()
    up.dir.mkdir(parents=True, exist_ok=True)
    if sidecar:
        (up.dir / "sidecar.json").write_text(json.dumps({"version": CUR, "t": time.time(), "features": ["signature", "previous", "renew"]}))
    if on:
        up.store.set_setting("update_auto", True)
    if version:
        up.store.set_setting("update_cache", {"checked": now, "latest": version, "notes": "n", "url": None, "error": None, "preview": None,
                                              "published": iso(now - age) if age is not None else None})
    return up


def status(up, **st):
    (up.dir / "status.json").write_text(json.dumps(st))


def consume(up):
    """The sidecar takes the request file away."""
    req = json.loads((up.dir / "request.json").read_text())
    (up.dir / "request.json").unlink()
    return req


# ------------------------------------------------------------------ the window (local time of the server)
def test_the_window_is_two_to_five_local_time():
    assert U.AUTO_WINDOW == (120, 300) and U.window_text() == "02:00-05:00"
    assert U.window_night(at(10, 2, 0)) == "2026-12-10" and U.window_night(at(10, 4, 59)) == "2026-12-10"
    assert U.window_night(at(10, 1, 59)) is None and U.window_night(at(10, 5, 0)) is None and U.window_night(at(10, 14, 0)) is None


def test_a_window_over_midnight_belongs_to_the_night_it_opened():
    w = (22 * 60, 3 * 60)
    assert U.window_night(at(10, 23, 0), w) == "2026-12-10" and U.window_night(at(11, 1, 0), w) == "2026-12-10"
    assert U.window_night(at(11, 3, 0), w) is None and U.window_night(at(10, 12, 0), w) is None


def test_the_window_follows_the_zone_of_the_server(monkeypatch):
    ts = datetime.datetime(2026, 12, 10, 1, 30, tzinfo=datetime.timezone.utc).timestamp()      # 02:30 in Berlin, 20:30 the evening before in New York
    assert U.window_night(ts) == "2026-12-10"
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    assert U.window_night(ts) is None


def test_the_next_window():
    assert U.next_window(at(10, 3, 0)) == at(10, 3, 0)                       # open now
    assert U.next_window(at(10, 1, 0)) == at(10, 2, 0)
    assert U.next_window(at(10, 9, 0)) == at(11, 2, 0)


# ------------------------------------------------------------------ off by default
def test_it_is_off_until_switched_on(tmp_path):
    up = make(tmp_path, on=False)
    assert up.auto_on() is False and up.state()["auto"]["on"] is False and up.state()["auto"]["next"] is None
    assert up.auto_step(NIGHT) == {"skipped": "off"}
    assert not (up.dir / "request.json").exists() and up.audit.rows == []


def test_the_default_without_any_setting_is_off(tmp_path):
    up = make(tmp_path, on=False)
    assert up.store.get_setting("update_auto", None) is None and up.auto_on() is False


# ------------------------------------------------------------------ a normal night
def test_it_writes_the_same_request_as_a_click(tmp_path):
    up = make(tmp_path)
    assert up.auto_step(NIGHT) == {"started": NEXT}
    req = json.loads((up.dir / "request.json").read_text())
    assert set(req) == {"version", "nonce", "requested"} and req["version"] == NEXT          # exactly the keys of a click
    click = make(tmp_path / "other", on=False)
    click.dir.mkdir(parents=True, exist_ok=True)
    (click.dir / "sidecar.json").write_text(json.dumps({"version": CUR, "t": time.time()}))
    assert set(click.request(NEXT)) == set(req)
    last = up.auto_last()
    assert last["version"] == NEXT and last["nonce"] == req["nonce"] and last["night"] == "2026-12-10" and last["result"] is None


def test_it_is_audited_as_the_system(tmp_path):
    up = make(tmp_path)
    up.auto_step(NIGHT)
    assert up.audit.rows == [("update.auto", {"target": NEXT, "actor_name": "system", "detail": {"from": CUR}})]


def test_a_click_that_is_faster_wins(tmp_path):
    up = make(tmp_path)
    up.request(NEXT)
    assert up.auto_step(NIGHT) == {"skipped": "busy"} and up.audit.rows == []


def test_it_installs_a_version_without_a_release_date(tmp_path):
    assert make(tmp_path, age=None).auto_step(NIGHT) == {"started": NEXT}                  # the rule is left out, not invented
    up = make(tmp_path / "b")
    up.store.set_setting("update_cache", dict(up.cached(), published="not a date"))
    assert up.auto_step(NIGHT) == {"started": NEXT}


# ------------------------------------------------------------------ standing back
def test_outside_the_window(tmp_path):
    up = make(tmp_path)
    assert up.auto_step(at(10, 14, 0)) == {"skipped": "window"} and not (up.dir / "request.json").exists()


def test_a_held_version(tmp_path):
    up = make(tmp_path)
    up.set_hold(CUR)
    assert up.auto_step(NIGHT) == {"skipped": "hold"} and up.state()["auto"]["paused"] == "hold"
    assert not (up.dir / "request.json").exists()


def test_a_switched_off_search(tmp_path):
    up = make(tmp_path)
    up.store.set_setting("update_check", False)
    assert up.auto_step(NIGHT) == {"skipped": "check_off"} and up.state()["auto"]["paused"] == "check_off"
    hard = make(tmp_path / "b", update_check=False)                    # LANLOOM_UPDATE_CHECK=0
    assert hard.auto_step(NIGHT) == {"skipped": "check_off"}


def test_the_preview_channel_is_never_installed_by_itself(tmp_path):
    up = make(tmp_path)
    up.store.set_setting("update_channel", "preview")
    assert up.auto_step(NIGHT) == {"skipped": "channel"} and up.state()["auto"]["paused"] == "channel"
    up.store.set_setting("update_cache", dict(up.cached(), preview={"version": NEXT2, "notes": "", "url": None}))
    assert up.auto_step(NIGHT) == {"skipped": "channel"} and not (up.dir / "request.json").exists()


def test_a_run_that_is_going(tmp_path):
    up = make(tmp_path)
    status(up, state="swap", version=NEXT, nonce="ab" * 8, t=time.time())
    assert up.auto_step(NIGHT) == {"skipped": "busy"}


def test_no_sidecar_no_update(tmp_path):
    assert make(tmp_path, sidecar=False).auto_step(NIGHT) == {"skipped": "no_sidecar"}


def test_nothing_newer(tmp_path):
    assert make(tmp_path, version=CUR).auto_step(NIGHT) == {"skipped": "no_update"}
    assert make(tmp_path / "b", version=bump(CUR, patch=-1)).auto_step(NIGHT) == {"skipped": "no_update"}
    assert make(tmp_path / "c", version=None).auto_step(NIGHT) == {"skipped": "no_update"}


def test_a_version_younger_than_a_day_waits(tmp_path):
    up = make(tmp_path, age=DAY - 600)
    assert up.auto_step(NIGHT) == {"skipped": "young"}
    assert make(tmp_path / "b", age=DAY + 600).auto_step(NIGHT) == {"started": NEXT}


def test_a_recent_failure_or_rollback_keeps_it_away_for_24_hours(tmp_path):
    for state in ("failed", "rolled_back"):
        up = make(tmp_path / state)
        status(up, state=state, version=NEXT2, nonce="cd" * 8, t=NIGHT - 3600)
        assert up.auto_step(NIGHT) == {"skipped": "recent_failure"}
        status(up, state=state, version=NEXT2, nonce="cd" * 8, t=NIGHT - DAY - 60)
        assert up.auto_step(NIGHT) == {"started": NEXT}


def test_a_failed_renewal_of_the_updater_keeps_it_away_too(tmp_path):
    up = make(tmp_path)
    (up.dir / "renew.json").write_text(json.dumps({"state": "failed", "from": CUR, "to": NEXT, "t": NIGHT - 600}))
    assert up.auto_step(NIGHT) == {"skipped": "recent_failure"}


def test_a_done_run_is_no_failure(tmp_path):
    up = make(tmp_path)
    status(up, state="done", version=CUR, nonce="ef" * 8, t=NIGHT - 600)
    assert up.auto_step(NIGHT) == {"started": NEXT}


# ------------------------------------------------------------------ one try per version and night
def test_one_try_per_version_and_night(tmp_path):
    up = make(tmp_path)
    assert up.auto_step(NIGHT) == {"started": NEXT}
    req = consume(up)
    status(up, state="idle", version=NEXT, nonce=req["nonce"], t=NIGHT + 60, message_key="update.err.already_current")
    assert up.auto_step(NIGHT + 1800) == {"skipped": "tried_tonight"}                  # same night, same version
    assert up.auto_last()["result"] == "idle"
    assert up.auto_step(at(11, 3, 0)) == {"started": NEXT}                              # the next night may try again


def test_a_new_version_the_same_night_may_follow(tmp_path):
    up = make(tmp_path)
    up.auto_step(NIGHT)
    req = consume(up)
    status(up, state="done", version=NEXT, nonce=req["nonce"], t=NIGHT + 300)
    up.store.set_setting("update_cache", dict(up.cached(), latest=NEXT2, published=iso(NIGHT - 3 * DAY)))
    assert up.auto_step(NIGHT + 1800) == {"started": NEXT2}                            # the running version moved on in the real life; here a newer one


def test_a_version_that_was_rolled_back_is_not_tried_again(tmp_path):
    up = make(tmp_path)
    up.auto_step(NIGHT)
    req = consume(up)
    status(up, state="rolled_back", version=NEXT, nonce=req["nonce"], t=NIGHT + 300, message_key="update.err.health_failed")
    assert up.auto_step(at(11, 3, 0)) == {"skipped": "recent_failure"}                  # the first 24 hours
    for night in (at(12, 3, 0), at(20, 3, 0)):
        assert up.auto_step(night) == {"skipped": "rolled_back_before"}
    assert up.auto_last()["result"] == "rolled_back"
    up.store.set_setting("update_cache", dict(up.cached(), latest=NEXT2, published=iso(at(19, 3, 0))))
    assert up.auto_step(at(20, 3, 0)) == {"started": NEXT2}                            # a newer version is a new chance


def test_the_result_of_a_run_that_was_never_answered_is_unknown(tmp_path):
    up = make(tmp_path)
    up.auto_step(NIGHT)
    consume(up)
    up.auto_step(NIGHT + 2 * 3600)
    assert up.auto_last()["result"] == "unknown"


def test_the_result_waits_for_the_answer_to_its_own_request(tmp_path):
    up = make(tmp_path)
    up.auto_step(NIGHT)
    consume(up)
    status(up, state="done", version=NEXT, nonce="00" * 8, t=NIGHT + 60)               # an answer to another request
    up.auto_step(NIGHT + 600)
    assert up.auto_last()["result"] is None


# ------------------------------------------------------------------ the page state and the switch
def test_the_state_tells_the_page(tmp_path):
    up = make(tmp_path)
    st = up.state()
    assert st["auto"] == {"on": True, "window": "02:00-05:00", "open": U.window_night(time.time()) is not None,
                          "next": st["auto"]["next"], "paused": None, "last": None}
    assert st["auto"]["next"] >= time.time() - 1
    up.auto_step(NIGHT)
    assert up.state()["auto"]["last"] == {"version": NEXT, "t": NIGHT, "result": None}


def test_the_switch_takes_booleans_only(tmp_path):
    up = make(tmp_path, on=False)
    assert up.settings({"auto": True})["auto"]["on"] is True
    assert up.settings({"auto": False})["auto"]["on"] is False
    for bad in ("true", 1, None, "on"):
        with pytest.raises(ValueError, match="update.err.invalid_request"):
            up.settings({"auto": bad})
    assert up.auto_on() is False


def test_the_addon_and_the_sample_instance_never_update_by_themselves(tmp_path):
    assert make(tmp_path, addon=True).auto_step(NIGHT) == {"skipped": "mode"}
    assert make(tmp_path / "b", demo=True).auto_step(NIGHT) == {"skipped": "mode"}
    assert make(tmp_path / "c", addon=True).state()["auto"] is None


def test_the_loop_does_nothing_outside_the_window_or_while_off(tmp_path):
    import asyncio
    assert asyncio.run(make(tmp_path).auto_tick(at(10, 14, 0))) is None
    assert asyncio.run(make(tmp_path / "c", on=False).auto_tick(NIGHT)) is None


def test_the_loop_refreshes_the_list_inside_the_window_only(tmp_path):
    import asyncio
    up = make(tmp_path)
    calls = []

    async def fake_check(force=False):
        calls.append(force)
        return up.state()

    up.check = fake_check
    assert asyncio.run(up.auto_tick(NIGHT)) == {"started": NEXT} and calls == [False]      # the cache keeps the feed from being asked too often
    assert asyncio.run(up.auto_tick(at(10, 14, 0))) is None and calls == [False]


# ------------------------------------------------------------------ the API: audit entries of the switch and of the run
@pytest.fixture()
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from lanloom.main import create_app
    monkeypatch.setenv("LANLOOM_DATA", str(tmp_path))
    monkeypatch.setenv("LANLOOM_DEMO", "0")
    monkeypatch.setenv("LANLOOM_UPDATE_CHECK", "1")
    app = create_app(config_mod.load())
    with TestClient(app, base_url="http://lanloom.test") as c:
        c.st = app.state.ll
        code = (Path(tmp_path) / "setup-code.txt").read_text().strip()
        r = c.post("/api/setup/account", json={"code": code, "username": "admin", "password": "a-long-test-password"},
                   headers={"X-Lanloom": "1"})
        assert r.status_code == 200, r.text
        yield c


def test_the_switch_has_its_own_audit_entry_and_the_run_too(client):
    hdr = {"X-Lanloom": "1"}
    r = client.put("/api/update/settings", json={"auto": True}, headers=hdr)
    assert r.status_code == 200 and r.json()["auto"]["on"] is True
    assert client.put("/api/update/settings", json={"auto": "yes"}, headers=hdr).json()["error"] == "update.err.invalid_request"
    rows = client.st.store.query("SELECT action, target, outcome, detail FROM audit ORDER BY id")
    sw = [x for x in rows if x["action"] == "update.auto_switch"]
    assert len(sw) == 2 and sw[0]["target"] == "auto" and sw[0]["outcome"] == "ok" and json.loads(sw[0]["detail"]) == {"auto": True}
    assert sw[1]["outcome"] == "failed"
    up = client.st.updates
    up.dir.mkdir(parents=True, exist_ok=True)
    (up.dir / "sidecar.json").write_text(json.dumps({"version": CUR, "t": time.time()}))
    up.store.set_setting("update_cache", {"checked": NIGHT, "latest": NEXT, "notes": "", "url": None, "error": None, "preview": None,
                                          "published": iso(NIGHT - 3 * DAY)})
    assert up.auto_step(NIGHT) == {"started": NEXT}
    row = client.st.store.one("SELECT actor, role, target, outcome, detail FROM audit WHERE action='update.auto'")
    assert row["actor"] == "system" and row["target"] == NEXT and row["outcome"] == "ok" and json.loads(row["detail"]) == {"from": CUR}


def test_only_administrators_reach_the_switch():
    from lanloom import access
    rule = access.RULES[("PUT", "/api/update/settings")]
    assert rule.role == access.A
    assert {"update.auto", "update.auto_switch"} <= access.AUDIT_ACTIONS


# ------------------------------------------------------------------ the page and the texts
ROOT = Path(__file__).resolve().parents[1]
LANGS = ("en", "de", "es", "fr", "it", "nl")
KEYS = ("update.auto", "update.auto.hint", "update.auto.last", "update.auto.last_open", "update.auto.next", "update.auto.none",
        "update.auto.open", "update.auto.paused.channel", "update.auto.paused.check_off", "update.auto.paused.hold",
        "update.manual.link", "audit.action.update.auto", "audit.action.update.auto_switch", "audit.d.auto",
        "report.self.updated_auto")


def test_the_new_texts_exist_in_every_language_and_are_translated():
    en = json.loads((ROOT / "lanloom" / "i18n" / "en.json").read_text(encoding="utf-8"))
    for lang in LANGS:
        d = json.loads((ROOT / "lanloom" / "i18n" / (lang + ".json")).read_text(encoding="utf-8"))
        for k in KEYS:
            assert d.get(k, "").strip(), (lang, k)
            if lang != "en":
                assert d[k] != en[k], (lang, k)


def test_no_command_is_left_in_the_page_or_its_texts():
    src = (ROOT / "lanloom" / "web" / "js" / "views.js").read_text(encoding="utf-8")
    assert "docker compose" not in src and "PULL_CMD" not in src and "SIDECAR_CMD" not in src and "cmdCallout" not in src
    for lang in LANGS:
        d = json.loads((ROOT / "lanloom" / "i18n" / (lang + ".json")).read_text(encoding="utf-8"))
        for k, v in d.items():
            if k.startswith("update."):
                assert "docker compose" not in v and "&&" not in v, (lang, k)


def test_the_updates_page_has_the_switch_and_two_calm_lines():
    src = (ROOT / "lanloom" / "web" / "js" / "views.js").read_text(encoding="utf-8")
    page = src[src.index("async function updatesPage("):src.index("function diagnosticsCard(")]
    assert "put({ auto: auto.checked })" in page and "'upd-group upd-auto'" in page
    for key in ("update.auto.hint", "update.auto.next", "update.auto.open", "update.auto.last", "update.auto.last_open", "update.auto.none"):
        assert "'%s'" % key in page, key
    assert "'update.auto.paused.' + au.paused" in page
    assert "UPDATING_MANUAL" in src and "docs/manual/updating.md" in src


def test_the_nightly_report_names_an_update_by_itself_as_maintenance_without_a_second_line():
    from lanloom.nightly import contrib as C
    now = time.time()

    class Core:
        @staticmethod
        def source_list():
            return []

    def keys(auto):
        ev = {"t": now - 3600, "data": {"version": NEXT, "prev": CUR, "down_s": 30}}
        ctx = SimpleNamespace(update={"auto": auto, "status": {}, "renew": None}, since=now - 86400, until=now + 1, core=Core(),
                              events=lambda kind: [ev] if kind == "app_start" else [], data_dir=None)
        return [(i["id"], i["key"]) for i in C._lanloom(ctx)["items"] if i["id"].startswith("ver:")]

    assert keys({"last": {"version": NEXT, "t": now - 3900, "result": "done"}}) == [("ver:%s" % NEXT, "report.self.updated_auto")]
    assert keys({"last": {"version": NEXT2, "t": now - 3900, "result": "done"}}) == [("ver:%s" % NEXT, "report.self.updated")]
    assert keys({"last": {"version": NEXT, "t": now - 5 * DAY, "result": "done"}}) == [("ver:%s" % NEXT, "report.self.updated")]
    assert keys(None) == [("ver:%s" % NEXT, "report.self.updated")]


def test_the_docs_describe_the_switch():
    manual = (ROOT / "docs" / "manual" / "updating.md").read_text(encoding="utf-8")
    assert "Automatic update" in manual and "02:00" in manual
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "automatic update" in readme.lower()
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    assert "Settings > Updates" in compose or "automatic" in compose.lower()
