"""Walk-through of the 3D room on the test bench (tests/ui/scene3d.html): photos at 1512 (Chromium) and 390 (WebKit, phone),
light and dark, the demo home network and a large one (140 devices); checks the controls, reduced motion and the frame budget,
and measures frames per second, draw time and memory.

Runs on the test runner of the NAS (nas_rundgang.py ... --skript tests/ui/rundgang_scene3d.py) or anywhere with Playwright:
    python tests/ui/rundgang_scene3d.py [--quick] [--out DIR]
Headless browsers only have a software renderer, so the bench stores "Try anyway" (ll-3d-soft=1) first; Chromium draws with
SwiftShader. Results: photos, scene3d.json (measurements, checks) and, when rundgang_lib is there, its report."""
import argparse
import functools
import http.server
import json
import os
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

REPO = os.environ.get("REPO") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.environ.get("RUNDGANG_OUT") or os.path.join(os.getcwd(), "rundgang-scene3d")
GL_ARGS = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]


def serve(root):
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=root)
    handler.log_message = lambda *a, **k: None
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="photos of the home network only, no measurements")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--app", action="store_true", help="also the real app in demo mode: the documentation pictures of the 3D view")
    ap.add_argument("--only-app", action="store_true", help="only the documentation pictures of the app")
    ap.add_argument("--engines", default="chromium,webkit", help="which cells: chromium (1512) and/or webkit (390)")
    ap.add_argument("--shots", default="", help="only these documentation pictures (comma separated file names)")
    ap.add_argument("--still", action="store_true", help="documentation pictures with reduced motion (a slow host: no packets in flight)")
    ap.add_argument("--themes", default="light,dark")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    from playwright.sync_api import sync_playwright
    try:
        from rundgang_lib import Rundgang
        rg = Rundgang(out=a.out, titel="Lanloom 3D room")
    except Exception:                  # outside the NAS runner: plain photos
        rg = None
    srv, base = serve(REPO)
    res = {"cells": [], "checks": [], "errors": []}

    def check(ok, what, cell=""):
        res["checks"].append({"ok": bool(ok), "what": what, "cell": cell})
        print(("ok   " if ok else "FAIL ") + (cell + ": " if cell else "") + what, flush=True)
        if not ok and rg:
            rg.befund(cell or "-", "scene3d", "pruefung", "hoch", what)

    cells = [c for c in [("chromium", 1512, 982, False), ("webkit", 390, 844, True)] if c[0] in a.engines.split(",")]
    nets = ["home"] if a.quick else ["home", "big"]
    if a.only_app:
        cells, a.app, a.quick = [], True, True
    with sync_playwright() as pw:
        if a.app:
            app_pictures(pw, a.out, check, res, still=a.still, only=[x for x in a.shots.split(",") if x])
        for engine, w, h, mobile in cells:
            browser = getattr(pw, engine).launch(args=GL_ARGS if engine == "chromium" else [])
            for theme in a.themes.split(","):
                for net in nets:
                    name = "%s-%d-%s-%s" % (engine, w, theme, net)
                    opts = dict(viewport={"width": w, "height": h}, color_scheme=theme, locale="en-GB")
                    if mobile:
                        opts.update(is_mobile=True, has_touch=True, device_scale_factor=3 if engine == "webkit" else 2)
                    ctx = browser.new_context(**opts)
                    page = ctx.new_page()
                    page.set_default_timeout(120000)
                    errs = []
                    page.on("pageerror", lambda e, errs=errs: errs.append(str(e)[:200]))
                    page.on("console", lambda m, errs=errs: errs.append(m.text[:200]) if m.type == "error" else None)
                    url = "%s/tests/ui/scene3d.html?net=%s&theme=%s&soft=1&live=0" % (base, net, theme)
                    page.goto(url, wait_until="domcontentloaded")
                    st = page.evaluate("() => window.__ready")
                    if not st:
                        check(False, "scene mounted", name)
                        ctx.close()
                        continue
                    page.wait_for_timeout(4500)          # the flight into the room, live packets
                    st = page.evaluate("() => window.__s3d.stats()")
                    cell = {"name": name, "stats": st}
                    check(st["nodes"] > 10 and st["racks"] >= 1 and st["islands"] >= 2, "room has racks and tables (%d nodes, %d racks, %d tables)" % (st["nodes"], st["racks"], st["islands"]), name)
                    labels = page.evaluate("() => [...document.querySelectorAll('.s3d-label')].filter(e => !e.hidden).length")
                    check(labels >= 3, "names placed (%d)" % labels, name)
                    over = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
                    check(over <= 1, "no sideways scroll (%s px)" % over, name)
                    shot = os.path.join(a.out, "room-%s.png" % name)
                    page.screenshot(path=shot)
                    if net == "home" and not a.quick:
                        # close-up of a table and the rack
                        page.focus(".s3d-stage") if not mobile else None
                        page.evaluate("() => window.__s3d.highlight(window.__view.components.find(c => c.kind === 'ap' && c.status === 'up').id)")
                        page.wait_for_timeout(2500)
                        page.screenshot(path=os.path.join(a.out, "room-%s-ap.png" % name))
                        page.evaluate("() => window.__s3d.highlight(window.__view.components.find(c => c.kind === 'switch').id)")
                        page.wait_for_timeout(2500)
                        page.screenshot(path=os.path.join(a.out, "room-%s-rack.png" % name))
                        page.evaluate("() => window.__s3d.highlight(null)")
                    if not a.quick and not mobile:
                        # keyboard: + zooms, PageDown walks and announces, Enter selects
                        page.focus(".s3d-stage")
                        d0 = page.evaluate("() => window.__s3d.camera().dist")
                        page.keyboard.press("+"); page.wait_for_timeout(250)
                        d1 = page.evaluate("() => window.__s3d.camera().dist")
                        check(d1 < d0, "+ zooms in (%.1f -> %.1f)" % (d0, d1), name)
                        page.keyboard.press("0"); page.wait_for_timeout(300)
                        for _ in range(3):
                            page.keyboard.press("PageDown"); page.wait_for_timeout(200)
                        said = page.evaluate("() => document.querySelector('.s3d [role=status]').textContent")
                        check(bool(said), "Page Down announces (%s)" % said[:60], name)
                        page.keyboard.press("Enter"); page.wait_for_timeout(200)
                        sel = page.evaluate("() => window.__selected.length")
                        check(sel >= 1, "Enter opens the card (%d)" % sel, name)
                    if not a.quick and mobile:
                        d0 = page.evaluate("() => window.__s3d.camera().dist")
                        page.locator(".s3d-tool").first.tap(); page.wait_for_timeout(300)
                        d1 = page.evaluate("() => window.__s3d.camera().dist")
                        check(d1 < d0, "zoom button zooms (%.1f -> %.1f)" % (d0, d1), name)
                        box = page.locator(".s3d-tool").first.bounding_box()
                        check(box["width"] >= 44 and box["height"] >= 44, "tool buttons are big enough to tap (%dx%d)" % (box["width"], box["height"]), name)
                    # live traffic: packets on the cables and through the air (a picture in flight where the host is quick enough)
                    page.evaluate("() => { window.__pump(); window.__timer = setInterval(window.__pump, 1000); }")
                    page.wait_for_timeout(3500)
                    try:
                        page.screenshot(path=os.path.join(a.out, "room-%s-live.png" % name), timeout=60000)
                    except Exception as e:
                        print("note: no live picture on this host (%s)" % str(e).splitlines()[0][:80], flush=True)
                    if not a.quick:
                        # frame budget under live traffic: frames per second over 5 s, draw time, memory
                        m = page.evaluate("""async () => {
                          const s = window.__s3d; const f0 = s.stats().frames; const t0 = performance.now();
                          await new Promise(r => setTimeout(r, 5000));
                          const st = s.stats(); const dt = (performance.now() - t0) / 1000;
                          const mem = performance.memory ? Math.round(performance.memory.usedJSHeapSize / 1048576) : null;
                          return { fps: Math.round((st.frames - f0) / dt * 10) / 10, drawMs: st.drawMs, cap: st.cap, quality: st.quality, packets: st.dots, air: st.air,
                                   rings: st.rings, gpuMB: Math.round(st.gpuBytes / 104857.6) / 10, heapMB: mem, idle: st.idle, lod: st.lod };
                        }""")
                        cell["tempo"] = m
                        print("tempo", name, json.dumps(m), flush=True)
                        check(m["cap"] in (60, 30, 20, 15, 10), "frame cap is a budget step (%s)" % m["cap"], name)
                        check(m["fps"] <= 31, "never more than 30 frames per second on auto (%.1f)" % m["fps"], name)
                    check(not errs, "no page errors %s" % errs[:2], name)
                    res["cells"].append(cell)
                    ctx.close()
            browser.close()
        if not a.quick and cells:
            # reduced motion: nothing flies, nothing blinks, and with nothing changing nothing is drawn
            browser = pw.chromium.launch(args=GL_ARGS)
            ctx = browser.new_context(viewport={"width": 1280, "height": 800}, reduced_motion="reduce")
            page = ctx.new_page()
            page.goto("%s/tests/ui/scene3d.html?net=home&theme=light&soft=1" % base, wait_until="domcontentloaded")
            page.evaluate("() => window.__ready")
            page.wait_for_timeout(3000)
            for _ in range(3):
                page.evaluate("() => window.__pump()"); page.wait_for_timeout(400)
            st = page.evaluate("() => window.__s3d.stats()")
            check(st["dots"] == 0 and st["rings"] == 0, "reduced motion: no packets, no rings (%d, %d)" % (st["dots"], st["rings"]), "reduced")
            check(st["idle"] == 0, "reduced motion: no idle animation", "reduced")
            f0 = st["frames"]; page.wait_for_timeout(2500)
            f1 = page.evaluate("() => window.__s3d.stats().frames")
            check(f1 - f0 <= 4, "reduced motion: nothing drawn while nothing changes (%d frames in 2.5 s)" % (f1 - f0), "reduced")
            page.screenshot(path=os.path.join(a.out, "room-reduced.png"))
            # motion off: no packets either; the hidden tab draws nothing
            ctx.close()
            ctx = browser.new_context(viewport={"width": 1280, "height": 800})
            page = ctx.new_page()
            page.goto("%s/tests/ui/scene3d.html?net=home&theme=light&soft=1&motion=off" % base, wait_until="domcontentloaded")
            page.evaluate("() => window.__ready")
            page.wait_for_timeout(2500)
            page.evaluate("() => window.__pump()"); page.wait_for_timeout(600)
            st = page.evaluate("() => window.__s3d.stats()")
            check(st["dots"] == 0, "motion off: no packets (%d)" % st["dots"], "motion-off")
            ctx.close()
            browser.close()
    srv.shutdown()
    bad = [c for c in res["checks"] if not c["ok"]]
    res["summary"] = "%d checks, %d failed" % (len(res["checks"]), len(bad))
    with open(os.path.join(a.out, "scene3d.json"), "w") as f:
        json.dump(res, f, indent=1)
    print("SCENE3D:", res["summary"], flush=True)
    if rg:
        print(rg.abschliessen())
    return 1 if bad else 0


def free_port():
    with socket.socket() as so:
        so.bind(("127.0.0.1", 0))
        return so.getsockname()[1]


def app_pictures(pw, out, check, res, still=False, only=None):
    """The documentation pictures from the real app in demo mode (signed in through a trusted header, as behind an auth proxy):
    docs/screenshots/network-3d-light.png (1512, light), network-3d-dark-card.png (1512, dark, an access point with its card open),
    network-3d-phone-dark.png (393 x 852 at 2x, dark, WebKit). The note about the software renderer is hidden: a real graphics card
    never shows it."""
    data = tempfile.mkdtemp(prefix="ll3d-app-")
    port = free_port()
    env = dict(os.environ, LANLOOM_DATA=data, LANLOOM_DEMO="1", LANLOOM_DEMO_SEED="1", LANLOOM_PORT=str(port), LANLOOM_HOST="127.0.0.1",
               LANLOOM_UPDATE_CHECK="0", PYTHONDONTWRITEBYTECODE="1")
    user, password = "admin", "correct-horse-battery"
    log = open(os.path.join(out, "app.log"), "w")
    proc = subprocess.Popen([sys.executable, "-m", "lanloom"], cwd=REPO, env=env, stdout=log, stderr=log)
    base = "http://127.0.0.1:%d" % port
    try:
        for _ in range(240):
            try:
                urllib.request.urlopen(base + "/api/health", timeout=2)
                break
            except Exception:
                time.sleep(0.5)
        time.sleep(40)                                   # the demo's devices, controller and live feed settle
        code = open(os.path.join(data, "setup-code.txt")).read().strip()
        first = True
        init = ("try { localStorage.setItem('ll-3d-soft', '1'); localStorage.setItem('ll-rail-about', '0'); localStorage.setItem('ll-rail-now', '0');"
                " localStorage.setItem('ll-netview', '3d'); } catch (e) {}")
        hide = ".s3d-soft { display: none !important; }"
        shots = [("chromium", 1512, 980, "light", False, "network-3d-light.png", None),
                 ("chromium", 1512, 980, "dark", False, "network-3d-dark-card.png", "ap"),
                 ("webkit", 393, 852, "dark", True, "network-3d-phone-dark.png", None)]
        for engine, w, h, theme, mobile, name, card in shots:
            if only and name not in only:
                continue
            browser = getattr(pw, engine).launch(args=GL_ARGS if engine == "chromium" else [])
            opts = dict(viewport={"width": w, "height": h}, color_scheme=theme, locale="en-GB",
                        reduced_motion="reduce" if still else "no-preference")
            if mobile:
                opts.update(is_mobile=True, has_touch=True, device_scale_factor=2)
            ctx = browser.new_context(**opts)
            ctx.add_init_script(init)
            # sign in like a person: the first account with the setup code, then the password (the session also carries the live feed)
            hdr = {"X-Lanloom": "1", "Content-Type": "application/json"}
            if first:
                r = ctx.request.post(base + "/api/setup/account", data=json.dumps({"code": code, "username": user, "password": password, "language": "en"}), headers=hdr)
                first = False
            else:
                r = ctx.request.post(base + "/api/login", data=json.dumps({"username": user, "password": password}), headers=hdr)
            check(r.ok, "app: signed in (%s)" % r.status, "app")
            ctx.request.post(base + "/api/account/notices/seen", data="{}", headers=hdr)
            page = ctx.new_page()
            page.set_default_timeout(120000)
            errs = []
            page.on("pageerror", lambda e, errs=errs: errs.append(str(e)[:200]))
            page.goto(base + "/#/network?v=3d", wait_until="domcontentloaded")
            try:
                page.wait_for_selector(".s3d canvas", timeout=60000)
            except Exception:
                check(False, "app: the 3D view opens (%s)" % name, "app")
                ctx.close(); browser.close()
                continue
            page.add_style_tag(content=hide)
            page.wait_for_timeout(7000)
            st = page.evaluate("() => document.querySelector('.s3d').__s3d.stats()")
            print("app stats", name, json.dumps({k: st[k] for k in ("nodes", "links", "racks", "islands", "airLinks", "asleep", "alarms", "dots", "air", "fps", "cap")}), flush=True)
            res.setdefault("app", {})[name] = st
            check(st["nodes"] > 20 and st["racks"] >= 1 and st["islands"] >= 4, "app: demo room (%d nodes, %d tables)" % (st["nodes"], st["islands"]), "app")
            if card:
                page.focus(".s3d-stage")
                for _ in range(4):
                    page.keyboard.press("PageDown"); page.wait_for_timeout(250)
                page.keyboard.press("Enter")
                try:
                    page.wait_for_selector(".detail.is-open", timeout=15000)
                except Exception:
                    check(False, "app: Enter opens the card", "app")
                page.wait_for_timeout(3500)
            if still:
                # a slow host: the live feed rests for the picture, so the page has a quiet frame to give
                page.evaluate("() => { const s = document.querySelector('.s3d').__s3d; s.live = () => {}; }")
                page.wait_for_timeout(4000)
            page.screenshot(path=os.path.join(out, name), timeout=300000)
            check(not errs, "app: no page errors %s" % errs[:2], "app")
            ctx.close()
            browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(10)
        except Exception:
            proc.kill()
        log.close()


if __name__ == "__main__":
    sys.exit(main())
