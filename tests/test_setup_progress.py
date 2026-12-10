"""The first-start assistant remembers where it stands (B11) and the page asks only what its role may read (B12).

* The note (step, chosen networks, agreement for exactly those networks) is checked on input, only for administrators,
  ignored once the assistant is finished, and deleted when it finishes.
* The agreement holds for the same networks only; the page never starts a scan on its own when it carries on.
* B12: a viewer gets no list of connections (403 by design), so the page does not ask for it; the sample network is
  read-only, so the page does not post the time zone there (it would answer 409).
"""
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lanloom import access, auth, setup_progress
from lanloom import config as config_mod
from lanloom.main import create_app

HDR = {"X-Lanloom": "1"}
ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "lanloom" / "web"


@pytest.fixture()
def app_client(tmp_path, monkeypatch):
    monkeypatch.setenv("LANLOOM_DATA", str(tmp_path))
    monkeypatch.setenv("LANLOOM_DEMO", "0")      # a real instance: the sample network exists only there
    monkeypatch.setenv("LANLOOM_UPDATE_CHECK", "0")
    app = create_app(config_mod.load())
    with TestClient(app, base_url="http://lanloom.test") as c:
        st = app.state.ll
        c.st = st
        st.store.set_setting("setup_done", False)        # the assistant is still open
        c.uids = {role: st.accounts.create("user-" + role, "a-long-test-password", role=role) for role in access.ROLES}
        yield c


def as_role(c, role):
    token = c.st.sessions.create(c.uids[role], ip="127.0.0.1", agent="test")
    c.cookies.clear()
    c.cookies.set(auth.SESSION_COOKIE, token)
    return c


# ------------------------------------------------------------------ the note itself
def test_clean_accepts_only_known_steps_cidrs_and_a_bool():
    ok = setup_progress.clean({"step": "review", "cidrs": ["192.168.178.5/24", "10.0.0.0/8", "10.0.0.0/8"], "consent": True})
    assert ok == {"step": "review", "cidrs": ["10.0.0.0/8", "192.168.178.0/24"], "consent": True}
    for bad in ({"step": "account"}, {"step": "nope"}, {"step": None}, {"step": 3}, {"step": "scan", "consent": "yes"},
                {"step": "scan", "consent": 1}, {"step": "scan", "cidrs": "10.0.0.0/8"}, {"step": "scan", "cidrs": ["10.0.0.1"]},
                {"step": "scan", "cidrs": ["evil; rm -rf /"]}, {"step": "scan", "cidrs": [5]}, {"step": "scan", "cidrs": ["10.0.0.0/8"] * 33},
                {"step": "scan", "cidrs": ["10.%d.0.0/16" % i for i in range(33)]}, [], "review", None):
        with pytest.raises(ValueError):
            setup_progress.clean(bad)


def test_agreement_needs_networks_and_counts_for_the_same_networks_only():
    assert setup_progress.clean({"step": "networks", "consent": True})["consent"] is False       # an agreement for nothing is none
    note = setup_progress.clean({"step": "networks", "cidrs": ["192.168.1.0/24", "10.0.0.0/24"], "consent": True})
    assert setup_progress.covers(note, ["10.0.0.0/24", "192.168.1.0/24"])
    assert setup_progress.covers(note, ["192.168.1.7/24", "10.0.0.0/24"])         # the same networks written another way
    assert not setup_progress.covers(note, ["192.168.1.0/24"])                      # fewer networks: ask again
    assert not setup_progress.covers(note, ["192.168.1.0/24", "10.0.0.0/24", "172.16.0.0/24"])   # more networks: ask again
    assert not setup_progress.covers(note, ["nonsense"])
    assert not setup_progress.covers({"step": "scan", "cidrs": ["10.0.0.0/24"], "consent": False}, ["10.0.0.0/24"])
    assert not setup_progress.covers(None, ["10.0.0.0/24"])


# ------------------------------------------------------------------ the routes
def test_progress_round_trip_for_an_administrator(app_client):
    c = as_role(app_client, "admin")
    assert c.get("/api/setup/progress").json() == {"step": None, "cidrs": [], "consent": False}
    r = c.put("/api/setup/progress", json={"step": "review", "cidrs": ["192.168.4.0/24"], "consent": True, "evil": "x"}, headers=HDR)
    assert r.status_code == 200 and r.json()["step"] == "review" and r.json()["consent"] is True
    got = c.get("/api/setup/progress").json()
    assert got["step"] == "review" and got["cidrs"] == ["192.168.4.0/24"] and got["consent"] is True
    assert "evil" not in c.st.store.get_setting(setup_progress.KEY)


def test_progress_refuses_bad_input_and_keeps_the_old_note(app_client):
    c = as_role(app_client, "admin")
    c.put("/api/setup/progress", json={"step": "scan", "cidrs": ["10.1.0.0/24"], "consent": True}, headers=HDR)
    for bad in ({"step": "bogus"}, {"step": "scan", "cidrs": ["x"]}, {"step": "scan", "consent": "true"}):
        r = c.put("/api/setup/progress", json=bad, headers=HDR)
        assert r.status_code == 400 and r.json()["error"] == "setup.err.progress"
    assert c.get("/api/setup/progress").json()["cidrs"] == ["10.1.0.0/24"]


@pytest.mark.parametrize("role", ["viewer", "operator"])
def test_progress_is_for_administrators_only(app_client, role):
    c = as_role(app_client, role)
    assert c.get("/api/setup/progress").json()["error"] == "auth.err.role"
    r = c.put("/api/setup/progress", json={"step": "scan"}, headers=HDR)
    assert r.status_code == 403 and r.json()["error"] == "auth.err.role"
    assert access.RULES[("GET", "/api/setup/progress")].role == "admin"
    assert access.RULES[("PUT", "/api/setup/progress")].role == "admin"


def test_progress_needs_a_session_and_the_header(app_client):
    app_client.cookies.clear()
    assert app_client.get("/api/setup/progress").status_code == 401
    c = as_role(app_client, "admin")
    assert c.put("/api/setup/progress", json={"step": "scan"}).status_code == 403          # no X-Lanloom header


def test_note_goes_when_the_assistant_is_finished(app_client):
    c = as_role(app_client, "admin")
    c.put("/api/setup/progress", json={"step": "connect", "cidrs": ["10.1.0.0/24"], "consent": True}, headers=HDR)
    assert c.get("/api/setup/progress").json()["step"] == "connect"
    assert c.put("/api/settings", json={"setup_done": True}, headers=HDR).status_code == 200
    assert c.st.store.get_setting(setup_progress.KEY, None) is None
    assert c.get("/api/setup/progress").json() == {"step": None, "cidrs": [], "consent": False}
    # a finished assistant keeps no new note, and an old one that is still around is not shown
    c.put("/api/setup/progress", json={"step": "scan"}, headers=HDR)
    assert c.st.store.get_setting(setup_progress.KEY, None) is None
    c.st.store.set_setting(setup_progress.KEY, {"step": "scan", "cidrs": [], "consent": False})
    assert setup_progress.load(c.st.store)["step"] is None


def test_a_broken_note_in_the_store_reads_as_no_note(app_client):
    c = as_role(app_client, "admin")
    for raw in ("junk", 5, {"step": "bogus"}, {"step": "scan", "cidrs": "x"}, {"step": "scan", "consent": "yes"}):
        c.st.store.set_setting(setup_progress.KEY, raw)
        assert c.get("/api/setup/progress").json()["step"] is None, raw


# ------------------------------------------------------------------ the page carries on, but never scans on its own
def wizard():
    return (WEB / "js" / "wizard.js").read_text(encoding="utf-8")


def test_wizard_resume_starts_no_scan_and_asks_again_for_other_networks():
    src = wizard()
    load = src[src.index("async function loadMemo()"):src.index("function stepKey()")]
    assert "/api/scan" not in load, "carrying on never starts a scan"
    assert "api('/api/setup/progress')" in load
    keep = src[src.index("function keep()"):src.index("async function loadMemo()")]
    assert "/api/scan" not in keep and "method: 'PUT'" in keep
    # the stored agreement pre-ticks the box only for exactly the same networks, and a changed choice clears it again
    assert "memo.consent && sameNets(memo.cidrs, [...chosen])" in src
    assert "recheckConsent" in src and src.count("recheckConsent()") >= 2
    # every scan start of the networks step stays behind the button and the agreement check
    nets = src[src.index("async function networksStep"):src.index("// ------------------------------------------------------------------ 3 scan")]
    assert nets.count("api('/api/scan', { method: 'POST'") == 1
    assert nets.index("const cidrs = pick(); if (!cidrs) return;") < nets.index("api('/api/scan', { method: 'POST'")
    assert "if (!consent.checked)" in nets
    # the setup view reads the note once before it picks the step, and only for a person who may write it (no 403 in the console)
    assert re.search(r"if \(st\.setup_needed\) return accountStep\(app\);\s*await loadMemo\(\);", src)
    assert "LL.can('admin')" in src[src.index("function canKeep()"):src.index("function keep()")]


# ------------------------------------------------------------------ B12: no refused request when a page opens
def test_viewer_is_refused_the_connection_list_so_the_page_does_not_ask(app_client):
    assert access.RULES[("GET", "/api/integrations")].role == "operator"
    r = as_role(app_client, "viewer").get("/api/integrations")
    assert r.status_code == 403 and r.json()["error"] == "auth.err.role"
    assert as_role(app_client, "operator").get("/api/integrations").status_code == 200
    # the pages every role opens (Settings > Network, a device card) ask for it only with the right to read it
    src = (WEB / "js" / "discovery.js").read_text(encoding="utf-8")
    calls = [m.start() for m in re.finditer(r"LL\.loadIntegrations\(\)", src)]
    assert len(calls) == 2
    for pos in calls:
        assert "LL.can('operate')" in src[max(0, pos - 40):pos], "a viewer must not ask for the list of connections"


def test_sample_network_is_read_only_so_the_page_does_not_post_the_time_zone(app_client):
    c = as_role(app_client, "admin")
    assert c.post("/api/setup/demo", json={"on": True}, headers=HDR).status_code == 200
    r = c.post("/api/reports/tz", json={"tz": "Europe/Berlin"}, headers=HDR)
    assert r.status_code == 409 and r.json()["error"] == "demo.err.read_only"
    assert c.get("/api/state").json()["demo"] is True
    views = (WEB / "js" / "views.js").read_text(encoding="utf-8")
    start = views.index("api('/api/reports/tz'")
    cond = views[views.rindex("if (LL.state && LL.state.authenticated", 0, start):start]
    assert "!LL.state.demo" in cond, "no time zone is posted into the sample network"
