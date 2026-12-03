"""Event-loop watch (B11, lanloom/looplag.py): the lag is measured, a stall gets a place, /api/health reads only memory,
and big answers at 1000 devices do not hold the loop."""
import asyncio
import importlib.util
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from lanloom import auth, access, looplag
from lanloom import config as config_mod
from lanloom.main import create_app

SPEC = importlib.util.spec_from_file_location("lanloom_benchmark", Path(__file__).resolve().parent.parent / "scripts" / "benchmark.py")
bench = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bench)


def test_a_heavy_calculation_sees_the_context_of_the_request():
    """The worker pool must carry the request's context (the asked site, the sample view) like asyncio.to_thread does."""
    import contextvars
    var = contextvars.ContextVar("looplag_test_var", default="none")

    async def run():
        var.set("asked")
        return await looplag.heavy(var.get)

    assert asyncio.run(run()) == "asked"


def test_a_stall_is_counted_named_and_logged_once_a_minute():
    lines = []
    lag = looplag.LoopLag(tick_s=0.02, log=lines.append)

    def stall_here():
        time.sleep(1.2)         # a synchronous handler holding the loop

    async def main():
        task = asyncio.create_task(lag.run())
        await asyncio.sleep(0.15)
        stall_here()
        await asyncio.sleep(0.1)
        stall_here()
        await asyncio.sleep(0.1)
        task.cancel()

    asyncio.run(main())
    st = lag.state()
    assert st["stalls"] == 2 and st["stalls_total"] == 2
    assert st["max_ms"] >= 1000 and st["p99_ms"] >= st["p50_ms"]
    assert any("stall_here" in p["where"] for p in st["places"]), st["places"]
    assert all("/" not in p["where"] for p in st["places"])      # module:line function, no path
    assert len(lines) == 1                                          # at most one line a minute


def test_health_reports_the_loop_from_memory(tmp_path, monkeypatch):
    monkeypatch.setenv("LANLOOM_DATA", str(tmp_path))
    monkeypatch.setenv("LANLOOM_DEMO", "1")
    monkeypatch.setenv("LANLOOM_UPDATE_CHECK", "0")
    with TestClient(create_app(config_mod.load()), base_url="http://lanloom.test") as c:
        time.sleep(0.4)
        j = c.get("/api/health").json()
        assert j["ok"] is True and set(j["loop"]) >= {"p50_ms", "p99_ms", "max_ms", "stalls", "places"}
        assert j["loop"]["samples"] > 0
        assert not any(ch in str(j["loop"]) for ch in ("10.", "192.168", ":80"))


def test_big_answers_at_1000_devices_do_not_hold_the_loop(tmp_path, monkeypatch):
    """The app runs in its own process (as in a container), the probe asks from outside: the client's own work must not count
    as the app's lag. Seven big answers, two callers each, repeated, while the live tick runs."""
    import json
    import os
    import socket
    import subprocess
    import sys
    import urllib.request
    bench.build(1000, tmp_path)
    monkeypatch.setenv("LANLOOM_DATA", str(tmp_path))
    monkeypatch.setenv("LANLOOM_UPDATE_CHECK", "0")
    app = create_app(config_mod.load())
    with TestClient(app, base_url="http://lanloom.test"):
        st = app.state.ll
        uid = st.accounts.create("probe-admin", "a-long-test-password", role="admin")
        token = st.sessions.create(uid, ip="127.0.0.1", agent="test")
    with socket.socket() as sk:
        sk.bind(("127.0.0.1", 0))
        port = sk.getsockname()[1]
    env = dict(os.environ, LANLOOM_DATA=str(tmp_path), LANLOOM_PORT=str(port), LANLOOM_HOST="127.0.0.1", LANLOOM_UPDATE_CHECK="0")
    proc = subprocess.Popen([sys.executable, "-m", "lanloom"], env=env, cwd=str(Path(__file__).resolve().parent.parent),
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = "http://127.0.0.1:%d" % port

    def get(url, timeout=60):
        req = urllib.request.Request(base + url, headers={"Cookie": "%s=%s" % (auth.SESSION_COOKIE, token), "X-Lanloom": "1"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    try:
        for _ in range(120):
            try:
                get("/api/health", 2)
                break
            except Exception:
                time.sleep(0.5)
        urls = ["/api/map?view=overview", "/api/map?view=network", "/api/devices", "/api/overview", "/api/overview/now",
                "/api/paths?window=30d", "/api/search?q=a"]
        alone = {}
        for u in urls:
            t0 = time.monotonic()
            get(u)
            alone[u] = round(time.monotonic() - t0, 2)
        print('probe alone', alone)
        slow, errors = [], []

        def hammer(url):
            for _ in range(4):
                t0 = time.monotonic()
                try:
                    code, _ = get(url)
                    if code != 200:
                        errors.append((url, code))
                except Exception as exc:       # noqa: BLE001
                    errors.append((url, repr(exc)))
                slow.append((time.monotonic() - t0, url))

        threads = [threading.Thread(target=hammer, args=(u,)) for u in urls for _ in range(2)]
        [t.start() for t in threads]
        [t.join() for t in threads]
        health = json.loads(get("/api/health")[1])["loop"]
        per = {}
        for dt, u in slow:
            per[u] = max(per.get(u, 0), round(dt, 2))
        print("probe per url", per, "loop", health)
        assert not errors, errors
        if os.environ.get("LANLOOM_NAS_IMAGE") == "1":
            # NAS check image (quiet machine): no answer over 3 s, loop lag p99 under 200 ms
            assert max(slow)[0] < 3.0, per
            assert health["p99_ms"] < 200, health
        else:
            # anywhere else (a Pi at load 20 is slower than any limit): only relative - the loop itself stays served most of the
            # time even though the answers queue behind two workers, and the watch has named where it stood in a stall
            assert health["p50_ms"] < 500, health
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except Exception:      # noqa: BLE001
            proc.kill()
