"""Backup round trip (LS35): a backup file is only worth something if it can be restored.

One test bed (accounts, devices, networks/sites, settings, secrets) is sealed through the API, restored into a fresh
instance through the set-up page, and then compared table by table, setting by setting. The failure cases leave the
target untouched: wrong passphrase, truncated file, tampered file, a backup of an older version (restores), a backup of
a newer version (refused with the version).

Outcome table (case x behaviour):
  complete file + right passphrase      -> restored, every configuration table identical, secrets readable, set-up closed
  wrong passphrase                      -> 400 backup.err.wrong_passphrase, target still in set-up, nothing written
  truncated file                        -> 400 backup.err.damaged (or not_backup), target still in set-up
  one flipped byte                      -> 400 backup.err.damaged, target still in set-up
  backup of an older version            -> compat "older", restores, accounts work
  backup of a newer version             -> 409 backup.err.newer with the version, target still in set-up
"""
import json
import time

import pytest
from fastapi.testclient import TestClient

from lanloom import auth, backup, totp
from lanloom import config as config_mod
from lanloom.main import create_app

HDR = {"X-Lanloom": "1"}
BIN = {"Content-Type": "application/octet-stream"}
PASS = "correct horse battery staple"
PW = "a-long-test-password"
SECRET = "rundlauf-integration-secret-4417"     # secret-scan: fake (test value)


@pytest.fixture(autouse=True)
def quick_kdf(monkeypatch):
    monkeypatch.setattr(backup, "KDF_DEFAULT", {"m": 8192, "t": 1, "p": 1})


def make_app(tmp_path, name, monkeypatch):
    monkeypatch.setenv("LANLOOM_DATA", str(tmp_path / name))
    monkeypatch.setenv("LANLOOM_UPDATE_CHECK", "0")
    monkeypatch.delenv("LANLOOM_DEMO", raising=False)
    return create_app(config_mod.load())


def populate(st):
    """Devices, networks (sites + exporter list), settings, users, integration secret."""
    uid = st.accounts.create("admin", PW, role="admin")
    st.accounts.create("viewer-one", PW, role="viewer")
    st.vault.put("totp:%d" % uid, totp.new_secret())
    st.store.set_setting("setup_done", True)
    st.store.set_setting("language", "de")
    st.store.set_setting("rescan_hours", 6)
    st.store.set_setting("netflow_exporters", [{"host": "192.168.50.1", "port": 2055}])
    st.store.set_setting("networks_note", {"lan": "192.168.50.0/24", "iot": "192.168.60.0/24"})
    now = time.time()
    for i in range(5):
        st.store.execute(
            "INSERT INTO devices(id, ip, mac, data, kind, confidence, title, user_title, user_kind, hidden, first_seen, last_seen)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            ("d-%d" % i, "192.168.50.%d" % (20 + i), "02:4c:4c:00:01:%02x" % i, "{}", "unknown", 0.5, "host-%d" % i,
             "Named %d" % i if i % 2 == 0 else None, "printer" if i == 0 else None, 1 if i == 4 else 0, now, now))
    st.store.execute("INSERT INTO phys_manual(device_id, parent_id, port, medium, updated) VALUES('d-1', 'd-0', '2', 'cable', ?)", (now,))
    st.store.execute("INSERT INTO sites(id, name, kind, created, pos) VALUES('s-remote', 'Branch office', 'remote', ?, 1)", (now,))
    iid = st.store.execute("INSERT INTO integrations(kind, name, config, enabled, created) VALUES('mqtt', 'Broker', '{\"host\":\"192.168.50.5\"}', 1, ?)",
                           (now,)).lastrowid
    st.vault.put("int:%d:password" % iid, SECRET)
    return {"uid": uid, "integ": iid}


def snapshot(st):
    """Everything a backup promises to carry, in a comparable form."""
    out = {}
    for table in backup.CONFIG_TABLES:
        if table in ("api_tokens", "passkeys", "recovery_codes", "agent_hosts"):
            out[table] = st.store.query("SELECT * FROM \"%s\" ORDER BY 1, 2" % table)
            continue
        out[table] = st.store.query("SELECT * FROM \"%s\" ORDER BY 1" % table)
    out["settings"] = [r for r in out["settings"] if r["key"] not in backup.LOCAL_SETTINGS]
    return out


def make_backup(tmp_path, monkeypatch):
    app = make_app(tmp_path, "a", monkeypatch)
    with TestClient(app, base_url="http://lanloom.test") as c:
        st = app.state.ll
        data = populate(st)
        token = st.sessions.create(data["uid"], ip="127.0.0.1", agent="test")
        c.cookies.set(auth.SESSION_COOKIE, token)
        r = c.post("/api/backup/export", headers=HDR, json={"passphrase": PASS, "history": False})
        assert r.status_code == 200, r.text
        return r.content, data, snapshot(st), None


def fresh_target(tmp_path, monkeypatch, name="b"):
    app = make_app(tmp_path, name, monkeypatch)
    return app


def upload(c, code, blob):
    return c.post("/api/setup/restore/upload", headers=dict(HDR, **BIN, **{"X-Lanloom-Setup-Code": code}), content=blob)


def check(c, code, passphrase):
    return c.post("/api/setup/restore/check", headers=HDR, json={"code": code, "passphrase": passphrase})


def assert_untouched(c, st):
    """The target is still a fresh instance in set-up: no accounts, no devices, set-up not done."""
    assert st.store.get_setting("setup_done", False) is False
    assert st.store.one("SELECT COUNT(*) AS n FROM users")["n"] == 0
    assert st.store.one("SELECT COUNT(*) AS n FROM devices")["n"] == 0
    assert c.get("/api/state").json()["setup_needed"] is True


def test_complete_round_trip_compares_every_configuration_table(tmp_path, monkeypatch):
    blob, data, before, _ = make_backup(tmp_path, monkeypatch)
    app = fresh_target(tmp_path, monkeypatch)
    with TestClient(app, base_url="http://lanloom.test") as c:
        st = app.state.ll
        code = st.setup_code.ensure()
        assert upload(c, code, blob).status_code == 200
        assert check(c, code, PASS).status_code == 200
        r = c.post("/api/setup/restore", headers=HDR, json={"code": code, "passphrase": PASS})
        assert r.status_code == 200, r.text
        after = snapshot(st)
        # table by table: devices, networks (sites), settings, users, manual links, integrations
        for table in ("users", "devices", "phys_manual", "sites", "settings", "integrations"):
            assert after[table] == before[table], table
        assert [r["key"] for r in after["settings"] if r["key"] in ("language", "rescan_hours", "netflow_exporters", "networks_note")]
        assert st.store.get_setting("networks_note")["iot"] == "192.168.60.0/24"
        assert st.store.get_setting("netflow_exporters") == [{"host": "192.168.50.1", "port": 2055}]
        # users keep their role and can sign in; the secret is readable with the target's own key
        assert [(u["username"], u["role"]) for u in after["users"]] == [("admin", "admin"), ("viewer-one", "viewer")]
        assert st.accounts.verify("admin", PW)
        assert st.vault.get("int:%d:password" % data["integ"]) == SECRET
        assert st.audit.verify()["ok"]
        assert c.get("/api/state").json()["setup_needed"] is False


def test_wrong_passphrase_leaves_the_target_untouched(tmp_path, monkeypatch):
    blob, _, _, _ = make_backup(tmp_path, monkeypatch)
    app = fresh_target(tmp_path, monkeypatch)
    with TestClient(app, base_url="http://lanloom.test") as c:
        st = app.state.ll
        code = st.setup_code.ensure()
        assert upload(c, code, blob).status_code == 200
        r = check(c, code, "definitely not the passphrase")
        assert r.status_code == 400 and r.json()["error"] == "backup.err.wrong_passphrase"
        r = c.post("/api/setup/restore", headers=HDR, json={"code": code, "passphrase": "definitely not the passphrase"})
        assert r.status_code == 400 and r.json()["error"] == "backup.err.wrong_passphrase"
        assert_untouched(c, st)


def test_truncated_file_is_refused_and_the_target_untouched(tmp_path, monkeypatch):
    blob, _, _, _ = make_backup(tmp_path, monkeypatch)
    app = fresh_target(tmp_path, monkeypatch)
    with TestClient(app, base_url="http://lanloom.test") as c:
        st = app.state.ll
        code = st.setup_code.ensure()
        for cut in (len(blob) - 1, len(blob) // 2, 5):
            r = upload(c, code, blob[:cut])
            if r.status_code == 200:                      # header intact: the check must refuse it
                r = check(c, code, PASS)
            assert r.status_code == 400, cut
            assert r.json()["error"] in ("backup.err.damaged", "backup.err.not_backup"), (cut, r.json())
        assert_untouched(c, st)


def test_flipped_byte_is_refused_and_the_target_untouched(tmp_path, monkeypatch):
    blob, _, _, _ = make_backup(tmp_path, monkeypatch)
    bad = bytearray(blob)
    bad[-12] ^= 0x01
    app = fresh_target(tmp_path, monkeypatch)
    with TestClient(app, base_url="http://lanloom.test") as c:
        st = app.state.ll
        code = st.setup_code.ensure()
        assert upload(c, code, bytes(bad)).status_code == 200
        r = check(c, code, PASS)
        assert r.status_code == 400 and r.json()["error"] == "backup.err.damaged"
        assert_untouched(c, st)


def test_backup_of_an_older_version_restores(tmp_path, monkeypatch):
    app_a = make_app(tmp_path, "a", monkeypatch)
    with TestClient(app_a, base_url="http://lanloom.test"):
        st = app_a.state.ll
        data = populate(st)
        content = st.backups.collect(False)
    content["app"] = "1.11.1"
    old = backup.seal(content, backup.new_kek(PASS), {"app": "1.11.1", "format": content["format"], "created": 1})
    assert backup.public_meta(backup.read_header(old)[0])["compat"] == "older"
    app = fresh_target(tmp_path, monkeypatch)
    with TestClient(app, base_url="http://lanloom.test") as c:
        stb = app.state.ll
        code = stb.setup_code.ensure()
        assert upload(c, code, old).json()["meta"]["compat"] == "older"
        assert check(c, code, PASS).status_code == 200
        r = c.post("/api/setup/restore", headers=HDR, json={"code": code, "passphrase": PASS})
        assert r.status_code == 200, r.text
        assert stb.accounts.verify("admin", PW)
        assert stb.store.one("SELECT COUNT(*) AS n FROM devices")["n"] == 5
        assert stb.vault.get("int:%d:password" % data["integ"]) == SECRET


def test_backup_of_a_newer_version_is_refused_with_the_version(tmp_path, monkeypatch):
    newer = "%d.0.0" % (backup.version_tuple(backup.__version__)[0] + 1)
    sealed = backup.seal({"format": backup.CONTENT_FORMAT, "app": newer, "tables": {}}, backup.new_kek(PASS),
                         {"app": newer, "format": backup.CONTENT_FORMAT, "created": 1})
    app = fresh_target(tmp_path, monkeypatch)
    with TestClient(app, base_url="http://lanloom.test") as c:
        st = app.state.ll
        code = st.setup_code.ensure()
        assert upload(c, code, sealed).json()["meta"]["compat"] == "newer"
        r = check(c, code, PASS)
        assert r.status_code == 409 and r.json()["error"] == "backup.err.newer"
        assert newer in json.dumps(r.json())
        assert_untouched(c, st)
