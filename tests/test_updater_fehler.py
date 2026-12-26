"""Update failure cases: a bad signature, a missing image, the network gone in the middle of the download, a full disk.

Whatever goes wrong before the swap, the sidecar must change nothing that matters: the running container keeps its
name, its image and its state, the database stays as it was, no probe or `-previous` container is left behind, and the
status names the failing stage with a message key the page can translate. After the cause is gone, the same request
succeeds. The registry and the signature are test doubles (the real signature fixture of test_updater_signature.py
behind a fake registry); the container runtime is the in-process fake of test_updater_engine.py."""

from __future__ import annotations

import errno
import json
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from updater import engine as E  # noqa: E402
from updater import sigverify as S  # noqa: E402
from updater.runtimeapi import RuntimeAPIError, Unreachable  # noqa: E402
from test_updater_engine import marker, probe_leftovers  # noqa: E402
from test_updater_signature import DIGEST, OFFICIAL, TAG, FakeRegistry, flip, official_env, send  # noqa: E402

KEYS = E.MESSAGE_KEYS


# ------------------------------------------------------------------ helpers
@pytest.fixture(scope="module")
def root():
    return S.TrustRoot.load()


def real_verify(root, registry):
    """The engine's verify function: the real check against a fake registry (the fixture is signed for TAG)."""
    def verify(repo, tag):
        return S.verify_image(repo, TAG, root, opener=registry)
    return verify


def good_verify(repo, tag):
    return S.Verified(digest=DIGEST, identity=S.IDENTITY, issuer=S.ISSUER, log_index=7, integrated_time=1)


def assert_nothing_changed(fake, upd, data, old, st, key, stage):
    """The invariant of every failure before the swap."""
    assert st["state"] == "failed", st["log"]
    assert st["message_key"] == key and key in KEYS
    assert st.get("stage") == stage, st.get("stage")
    app = fake.by_name("lanloom")
    assert app is not None and app["Id"] == old and app["State"]["Running"], "the running app was touched"
    assert fake.by_name("lanloom-previous") is None, "a -previous container was left behind"
    assert not [c for c in fake.calls if c[0] in ("stop", "rename") and c[1] == "/lanloom"], fake.calls
    assert fake.version_of(app) == "1.0.0"
    assert fake.tags[f"{OFFICIAL}:latest"] == fake.tags[f"{OFFICIAL}:1.0.0"], "the moving tag moved"
    assert marker(data / "lanloom.db") == "keep"
    assert probe_leftovers(fake, data) == []
    assert not upd.request_path.exists()
    assert st["step"] is None


# ----------------------------------------------------- 1. signature is wrong
def tamper_signature(reg):
    b = json.loads(reg.files["bundle"])
    sig = b["messageSignature"]["signature"] if "messageSignature" in b else None
    if sig is not None:
        b["messageSignature"]["signature"] = flip(sig)
    else:
        env = b["dsseEnvelope"]
        env["signatures"][0]["sig"] = flip(env["signatures"][0]["sig"])
    reg.files["bundle"] = json.dumps(b).encode()


def drop_signature(reg):
    reg.files.pop("fallback")


def wrong_index_digest(reg):
    reg.wrong_digest_header = True


def registry_down(reg):
    reg.down = True


SIGNATURE_CASES = [
    ("broken signature", tamper_signature, S.INVALID),
    ("no signature published", drop_signature, S.MISSING),
    ("registry answers another digest", wrong_index_digest, S.INVALID),
    ("registry unreachable for the check", registry_down, S.UNCHECKED),
]


@pytest.mark.parametrize("label,damage,key", SIGNATURE_CASES, ids=[c[0] for c in SIGNATURE_CASES])
def test_bad_signature_never_swaps(tmp_path, root, label, damage, key):
    reg = FakeRegistry()
    damage(reg)
    fake, upd, data, old = official_env(tmp_path, real_verify(root, reg))
    st = send(upd)
    assert_nothing_changed(fake, upd, data, old, st, key, "pulling")
    assert fake.pulls == [], "nothing may be downloaded for an unchecked image"
    assert not (data / "backups").exists()
    assert not any(c[0] == "create" for c in fake.calls), "not even a throwaway container"
    assert any("signature:" in line for line in st["log"])


def test_signature_positive_control(tmp_path, root):
    """Same setup, undamaged: the update goes through, so the cases above fail for the damage, not the setup."""
    fake, upd, data, old = official_env(tmp_path, real_verify(root, FakeRegistry()))
    st = send(upd)
    assert st["state"] == "done", st["log"]
    assert st["signature"]["verified"] is True
    assert fake.by_name("lanloom")["Id"] != old


def test_signature_failure_then_fixed_request_succeeds(tmp_path, root):
    reg = FakeRegistry()
    reg.down = True
    fake, upd, data, old = official_env(tmp_path, real_verify(root, reg))
    assert send(upd)["state"] == "failed"
    reg.down = False
    st = send(upd)
    assert st["state"] == "done", st["log"]


def test_signature_checker_crash_is_a_failed_run_not_a_swap(tmp_path):
    """A verifier that blows up with something unexpected ends in a terminal state with the internal key."""
    def verify(repo, tag):
        raise ZeroDivisionError("boom")
    fake, upd, data, old = official_env(tmp_path, verify)
    st = send(upd)
    assert st["state"] == "failed" and st["message_key"] == "update.err.internal"
    assert fake.by_name("lanloom")["Id"] == old and fake.pulls == []
    assert "boom" not in " ".join(st["log"]), "internal details must not leak"


# ------------------------------------------------------------ 2. image is missing
def test_signed_digest_is_gone_from_the_registry(tmp_path):
    """The signature checks out, but the registry no longer serves the bytes (pull error)."""
    fake, upd, data, old = official_env(tmp_path, good_verify)
    fake.pull_error = "manifest unknown"
    st = send(upd)
    assert_nothing_changed(fake, upd, data, old, st, "update.err.pull_failed", "pulling")
    assert any("manifest unknown" in line for line in st["log"])
    assert not (data / "backups").exists()


def test_pull_reports_success_but_the_image_is_not_there(tmp_path):
    fake, upd, data, old = official_env(tmp_path, good_verify)
    del fake.tags[f"{OFFICIAL}@{DIGEST}"]
    st = send(upd)
    assert_nothing_changed(fake, upd, data, old, st, "update.err.pull_failed", "pulling")
    assert any("missing after pull" in line for line in st["log"])


def test_version_tag_must_point_at_the_checked_image(tmp_path):
    """A pre-existing version tag on other bytes is never trusted: the updater re-points it, or refuses."""
    fake, upd, data, old = official_env(tmp_path, good_verify)
    other = fake.add_image("1.1.0", repo=OFFICIAL, label="1.1.0")
    fake.images[other]["Id"] = other
    st = send(upd)
    # either way the running app is only replaced by the image behind the checked digest
    if st["state"] == "done":
        assert fake.by_name("lanloom")["Image"] == fake.tags[f"{OFFICIAL}@{DIGEST}"]
    else:
        assert_nothing_changed(fake, upd, data, old, st, st["message_key"], "pulling")


def test_image_reports_another_version_than_requested(tmp_path):
    fake, upd, data, old = official_env(tmp_path, good_verify)
    iid = fake.tags[f"{OFFICIAL}@{DIGEST}"]
    fake.images[iid]["Config"]["Labels"]["org.opencontainers.image.version"] = "9.9.9"
    st = send(upd)
    assert_nothing_changed(fake, upd, data, old, st, "update.err.version_label_mismatch", "pulling")


# ------------------------------------------------------ 3. network gone while loading
def drop_during_pull(fake, exc):
    def image_pull(repo, tag, progress=None, deadline_s=900, read_timeout=120):
        fake.pulls.append((repo, tag))
        if progress:
            progress({"status": "Downloading"})
        raise exc
    fake.image_pull = image_pull


@pytest.mark.parametrize("exc", [
    Unreachable("ConnectionResetError: connection reset by peer"),
    RuntimeAPIError(0, "pull deadline exceeded"),
    RuntimeAPIError(500, "net/http: TLS handshake timeout"),
], ids=["connection reset", "deadline", "registry timeout"])
def test_network_lost_in_the_middle_of_the_download(tmp_path, exc):
    fake, upd, data, old = official_env(tmp_path, good_verify)
    drop_during_pull(fake, exc)
    st = send(upd)
    assert_nothing_changed(fake, upd, data, old, st, "update.err.pull_failed", "pulling")
    assert len(fake.pulls) == 1, "no blind retry loop"
    assert not (data / "backups").exists(), "no backup for an update that never started"


def test_network_comes_back_and_the_same_update_goes_through(tmp_path):
    fake, upd, data, old = official_env(tmp_path, good_verify)
    real_pull = fake.image_pull
    drop_during_pull(fake, Unreachable("ConnectionResetError"))
    assert send(upd)["state"] == "failed"
    fake.image_pull = real_pull
    st = send(upd)
    assert st["state"] == "done", st["log"]
    assert fake.by_name("lanloom")["Id"] != old


def test_network_lost_between_check_and_download(tmp_path):
    """The check passed, then the connection dies before the first byte: same outcome as a mid-download drop."""
    fake, upd, data, old = official_env(tmp_path, good_verify)
    drop_during_pull(fake, Unreachable("OSError: network is unreachable"))
    st = send(upd)
    assert_nothing_changed(fake, upd, data, old, st, "update.err.pull_failed", "pulling")
    assert st["signature"]["verified"] is True


def test_the_runtime_itself_goes_away_after_the_download(tmp_path):
    """Image pulled, then the runtime socket is gone while the throwaway selftest is created."""
    fake, upd, data, old = official_env(tmp_path, good_verify)
    real_create = fake.container_create

    def create(name, body, _mounts=None):
        if name and "-selftest" in name or "--selftest" in (body.get("Cmd") or []):
            raise Unreachable("runtime socket gone")
        return real_create(name, body, _mounts)
    fake.container_create = create
    st = send(upd)
    assert st["state"] == "failed"
    assert fake.by_name("lanloom") is not None and fake.by_name("lanloom")["Id"] == old
    assert fake.by_name("lanloom")["State"]["Running"]
    assert marker(data / "lanloom.db") == "keep"


# ------------------------------------------------------------------ 4. disk full
def full(where):
    return OSError(errno.ENOSPC, "No space left on device", where)


def test_disk_full_while_pulling(tmp_path):
    fake, upd, data, old = official_env(tmp_path, good_verify)
    fake.pull_error = "write /var/lib/docker/tmp/GetImageBlob: no space left on device"
    st = send(upd)
    assert_nothing_changed(fake, upd, data, old, st, "update.err.pull_failed", "pulling")
    assert any("no space left" in line for line in st["log"])


def test_disk_full_when_copying_the_data_for_the_probe(tmp_path, monkeypatch):
    fake, upd, data, old = official_env(tmp_path, good_verify)

    def broken(probe_dir):
        probe_dir.mkdir(mode=0o755)
        (probe_dir / "half.bin").write_bytes(b"x")
        raise full(str(probe_dir))
    monkeypatch.setattr(upd, "prepare_probe_data", broken)
    st = send(upd)
    assert_nothing_changed(fake, upd, data, old, st, "update.err.probe_failed", "probe")
    assert not list((data / "update").glob("probe-*")), "half-copied probe data was not cleaned up"


def test_disk_full_while_writing_the_backup(tmp_path, monkeypatch):
    fake, upd, data, old = official_env(tmp_path, good_verify)

    def broken(dest):
        dest.mkdir(mode=0o750, parents=False, exist_ok=True)
        (dest / "half.db").write_bytes(b"x")
        raise full(str(dest))
    monkeypatch.setattr(upd, "backup_data", broken)
    st = send(upd)
    assert_nothing_changed(fake, upd, data, old, st, "update.err.backup_failed", "backup")
    # no backup that could be mistaken for a complete one
    complete = [p for p in (data / "backups").glob("*") if (p / "backup.json").exists()]
    assert complete == []


def test_disk_full_when_the_database_cannot_be_copied(tmp_path, monkeypatch):
    fake, upd, data, old = official_env(tmp_path, good_verify)

    def broken(src, dst):
        raise E.sqlite3.OperationalError("database or disk is full")
    monkeypatch.setattr(E, "sqlite_backup", broken)
    st = send(upd)
    assert st["state"] == "failed" and st["message_key"] in (
        "update.err.probe_failed", "update.err.backup_failed"), st["log"]
    assert fake.by_name("lanloom")["Id"] == old and fake.by_name("lanloom")["State"]["Running"]
    assert marker(data / "lanloom.db") == "keep"
    assert probe_leftovers(fake, data) == []


def test_disk_full_for_the_status_file_does_not_kill_the_updater(tmp_path, monkeypatch):
    """The status is the only voice the sidecar has; a write error there must not take the poll loop down."""
    fake, upd, data, old = official_env(tmp_path, good_verify)
    fake.pull_error = "no space left on device"
    real = E.atomic_write_json
    state = {"n": 0}

    def flaky(path, obj, owner=None):
        state["n"] += 1
        if state["n"] == 2:
            raise full(str(path))
        return real(path, obj, owner)
    monkeypatch.setattr(E, "atomic_write_json", flaky)
    upd.ensure_update_dir()
    upd.request_path.write_text(json.dumps({"version": "1.1.0", "nonce": "a1b2c3d4e5f60718", "requested": time.time()}))
    try:
        upd.poll_once()
    except OSError:
        pytest.fail("a full disk escaped the poll loop")
    assert fake.by_name("lanloom")["Id"] == old


def test_disk_full_for_the_refresh_of_the_backup_keeps_the_first_copy(tmp_path, monkeypatch):
    """The late refresh (old app stopped) is best effort: a full disk keeps the first copy and the update goes on."""
    fake, upd, data, old = official_env(tmp_path, good_verify)
    calls = {"n": 0}
    real = E.sqlite_backup

    def sometimes(src, dst):
        calls["n"] += 1
        if calls["n"] >= 3:       # 1 = probe copy, 2 = first backup, 3 = refresh
            raise full(str(dst))
        return real(src, dst)
    monkeypatch.setattr(E, "sqlite_backup", sometimes)
    st = send(upd)
    assert st["state"] == "done", st["log"]
    backups = sorted((data / "backups").iterdir())
    assert len(backups) == 1 and marker(backups[0] / "lanloom.db") == "keep"
    assert any("refreshing the backup failed" in line for line in st["log"])
